"""Engine adapters. Every adapter turns one engine session into the same small event stream the gateway understands:

  {"t": "audio", "pcm": np.float32 mono, "sr": int, "rid": str|None}   assistant audio
  {"t": "text", "delta": str, "rid": str|None}                         assistant transcript (spoken text only, no tool calls)
  {"t": "done", "rid": str|None, "status": str}                        a reply finished (completed / cancelled ...)
  {"t": "cancel", "rid": str (optional)}                              audio cancellation; scope only if native provided it
  {"t": "tool_call", "call_id", "name", "arguments"}                   the model called a tool (e.g. delegate)
  {"t": "error", "message": str}

and offers: send_audio(f32 16 kHz), set_instructions(text) -> (ok, error), tool_result(call_id, output, speak), say(text), close()."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import time
import uuid
from types import MappingProxyType

import aiohttp
import numpy as np
import websockets

from .logging_utils import Context, Output, configure

log = logging.getLogger("sophon_live.adapter")
configure(log)


class VllmOmniAdapter:
    """Sophon-Realtime served by vLLM-Omni (/v1/realtime + the plugin's client tool bridge)."""

    _KEEP_INPUT_OWNER = object()  # Omitted send_audio owner never changes native metadata.

    def __init__(self, url: str, bridge_url: str):
        self.url, self.bridge_url = url, bridge_url.rstrip("/")
        self._diag = Context(log, "adapter")
        self._outputs = {}
        self.key = "bk_" + uuid.uuid4().hex[:16]
        self.ws = None
        self._speech_enabled = os.environ.get("SOPHON_LIVE_NATIVE_SPEECH_CONTROL_V1", "0") == "1"
        self._control_session = "scs_" + uuid.uuid4().hex if self._speech_enabled else None
        self._native_session_id = None
        self._control_lock = asyncio.Lock() if self._speech_enabled else None
        self._controls = set() if self._speech_enabled else None
        self._speech_rids = {} if self._speech_enabled else None
        self._speech_state = None
        self._close_future = None
        self._close_failure = None
        self._close_task = None               # cleanup owner; callers only shield/observe
        self._closing = asyncio.Event()       # releases receive-side queue backpressure
        self._native_session_started = False  # only start() owns explicit Native close
        self._recv_task = None
        self._recv_ended = False
        self._native_close_ack = None
        self._native_close_requested = False
        self._native_close_deadline = None
        self._native_close_timeout_s = 2       # TOTAL write-lock/send/receipt budget, not per step
        self._native_close_reason = "no_binding"
        self._native_close_receipt = None
        self.q: asyncio.Queue = asyncio.Queue(maxsize=32 if self._speech_enabled else 0)
        self.cfg: dict = {}
        self._tasks: list = []
        self._http: aiohttp.ClientSession | None = None
        self._closed = False
        self._acks: dict = {}                 # session.update event_id -> future (ok, error)
        self._write_lock = asyncio.Lock()      # all native WS control/audio writes, including acceptance
        self._input_owner = self._KEEP_INPUT_OWNER
        self._input_ack = None                # single metadata-only transaction under _write_lock
        self._input_ack_timeout_s = 15
        self._input_cancel_event_id = None    # ordered lifecycle control, NOT a response alias
        self._input_failed = False            # uncertain ownership cannot fall back to legacy/idle PCM
        self._input_generation = 0            # LOCAL receive fence, never a native request owner
        self._input_output_fenced = False
        self._input_rids = {}                  # immutable alias -> local generation (None = fenced)

    async def start(self, *, instructions: str, voice: str, lang: str, tools: list, history: list) -> None:
        if self._closed:
            raise RuntimeError("native input connection is closed")
        self._diag.event("session_open", "start", "attempt", operation="connect")
        self._diag.event("session_request", "start", "attempt", debug=True, operation="update",
                         has_tools=bool(tools), has_history=bool(history), has_instructions=bool(instructions))
        self.ws = await websockets.connect(self.url, max_size=None, compression=None, open_timeout=15)
        self._native_session_started = True
        self.cfg = {"modalities": ["audio", "text"], "input_audio_format": "pcm_f32le", "output_audio_format": "pcm16", "voice": voice,
                    "instructions": instructions,
                    "turn_detection": {"type": "server_vad", "threshold": 0.5, "silence_duration_ms": 500, "min_speech_duration_ms": 250, "prefix_padding_ms": 300},
                    "extra_body": {"auto_response": True, "language": lang, "tools": tools, "tool_mode": "client", "bridge_key": self.key, "history": history}}
        if self._speech_enabled:
            self.cfg["extra_body"]["native_speech_control"] = {"version": 1, "session_id": self._control_session}
        async with self._write_lock:
            await self.ws.send(json.dumps({"type": "session.update", "session": self.cfg}))
        while True:
            e = json.loads(await asyncio.wait_for(self.ws.recv(), 30))
            if e.get("type") == "session.created":
                self._native_session_id = (e.get("session") or {}).get("id")
                self._diag.bind(native_session=self._native_session_id)
                self._diag.event("session_open", "terminal", "confirmed", mapping="exact")
                break
            if e.get("type") == "error":
                raise RuntimeError(f"engine refused the session: {e.get('error')}")
        self._http = aiohttp.ClientSession()
        self._recv_task = asyncio.create_task(self._recv())
        self._tasks = [self._recv_task, asyncio.create_task(self._poll())]

    async def send_audio(self, f32: np.ndarray, *, input_item_id=_KEEP_INPUT_OWNER) -> None:
        """Send ordered 16k PCM. An explicit owner (None clears) must echo before
        its PCM; omission keeps the owner, including idle silence and legacy callers.
        Empty PCM performs only the requested metadata transaction. Explicit
        None with empty PCM always requests a fresh clear receipt (also when
        already cleared); ordinary same-owner silence retains its cached latch.
        Metadata-only control never resends frozen instructions/tools/extra_body.
        The caller owns this await; cancellation after a write fences future PCM.
        """
        if input_item_id is not self._KEEP_INPUT_OWNER and input_item_id is not None:
            if not (type(input_item_id) is str and 1 <= len(input_item_id) <= 128 and input_item_id.isascii()
                    and all(c.isalnum() or c in "_-" for c in input_item_id)):
                raise ValueError("input_item_id must be 1..128 ASCII characters or None")
        if self._closed:
            if input_item_id is not self._KEEP_INPUT_OWNER:
                raise RuntimeError("native input connection is closed")
            return
        async with self._write_lock:
            if self._input_failed:
                raise RuntimeError("native input ownership is unconfirmed")
            if self.ws is None or self._closed:
                if input_item_id is not self._KEEP_INPUT_OWNER:
                    raise RuntimeError("native input connection is closed")
                return
            try:
                if input_item_id is not self._KEEP_INPUT_OWNER and (input_item_id != self._input_owner
                        or input_item_id is None and not f32.size):
                    await self._latch_input_owner_locked(input_item_id)
                if f32.size:                  # empty input is a metadata-only transaction, NOT a synthetic append
                    await self.ws.send(json.dumps({"type": "input_audio_buffer.append", "audio": base64.b64encode(f32.astype("<f4").tobytes()).decode(),
                                                   "format": "pcm_f32le", "sample_rate_hz": 16000}))
            except BaseException:
                self._input_failed = True
                raise

    async def _latch_input_owner_locked(self, input_item_id, *, cancel=False):
        # Caller holds _write_lock. input.cancel has no standalone success ACK:
        # the subsequent exact metadata receipt is its ordered-dispatch barrier.
        # Never substitute input_audio_buffer.clear or idle-unsafe response.cancel.
        if not cancel: self._input_generation += 1
        self._input_output_fenced = True
        eid = "evt_" + uuid.uuid4().hex
        future = asyncio.get_running_loop().create_future()
        self._input_ack = {"event_id": eid, "owner": input_item_id, "future": future,
                           "generation": self._input_generation, "cancel": cancel}
        try:
            if cancel:
                self._input_cancel_event_id = "evt_" + uuid.uuid4().hex
                await self.ws.send(json.dumps({"type": "input.cancel", "event_id": self._input_cancel_event_id}))
            await asyncio.wait_for(self.ws.send(json.dumps({"type": "session.update", "event_id": eid,
                                   "session": {"metadata": {"input_item_id": input_item_id}}})),
                                   self._input_ack_timeout_s)
            confirmed = await asyncio.wait_for(future, self._input_ack_timeout_s)
            if not confirmed or self._input_failed or self._closed:
                raise RuntimeError("native input ownership was not confirmed")
            self._input_owner = input_item_id
        except asyncio.TimeoutError:
            raise RuntimeError("native input ownership confirmation timed out") from None
        finally:
            if not future.done(): future.cancel()
            self._input_ack = None

    async def cancel_input(self) -> None:
        """Fence locally, cancel Native lifecycle, then ACK explicit owner-clear.

        One caller owns the bounded lock/write/receipt await and its cleanup.
        The installed input.cancel accepts idle/repeated cancellation without an
        alias join. Its ordered clear receipt is NOT GPU stop/drain/history proof.
        No PCM or new owner can interleave with this transaction.
        """
        self._input_generation += 1
        self._input_output_fenced = True
        try:
            await asyncio.wait_for(self._cancel_input_ordered(), self._input_ack_timeout_s)
        except asyncio.TimeoutError:
            self._input_failed = True
            raise RuntimeError("native input cancellation confirmation timed out") from None
        except BaseException:
            self._input_failed = True
            raise

    async def _cancel_input_ordered(self):
        async with self._write_lock:
            if self._input_failed:
                raise RuntimeError("native input ownership is unconfirmed")
            if self.ws is None or self._closed:
                raise RuntimeError("native input connection is closed")
            await self._latch_input_owner_locked(None, cancel=True)

    @property
    def input_generation(self) -> int:
        return self._input_generation

    def _input_event(self, event):
        """Snapshot at wire receipt, before speech-control I/O/queue awaits.

        This only fences local delivery, not proof that a native request used
        this input. Source project owns that check. An alias first seen before
        clear or in the owner-less window must never acquire the next epoch.
        """
        rid = event.get("rid")
        valid = type(rid) is str and 0 < len(rid) <= 4096
        fenced = self._input_output_fenced or self._input_failed or self._closed
        if valid:
            if rid not in self._input_rids:
                if len(self._input_rids) >= 256: return None
                self._input_rids[rid] = None if fenced else self._input_generation
            if self._input_rids[rid] != self._input_generation: return None
        elif self._input_generation:
            return None
        if fenced: return None
        return dict(event, _input_generation=self._input_generation)

    async def set_instructions(self, text: str) -> tuple[bool, dict | None]:
        """Change instructions / tools mid-call. Sends only what may change (never the voice: the engine refuses any voice in
        session.update once audio has started) and waits for the engine's answer: (True, None) or (False, error)."""
        if self._closed:
            return False, {"code": "engine_closed", "message": "native input connection is closed"}
        async with self._write_lock:
            if self._closed:
                return False, {"code": "engine_closed", "message": "native input connection is closed"}
            self.cfg["instructions"] = text
            eid = "evt_" + uuid.uuid4().hex[:16]
            fut = asyncio.get_running_loop().create_future(); self._acks[eid] = fut
            started = time.monotonic()
            self._diag.event("session_update", "start", "attempt", debug=True, update_id=eid, operation="update", has_instructions=bool(text))
            try:
                await self.ws.send(json.dumps({"type": "session.update", "event_id": eid,
                                               "session": {"instructions": text, "extra_body": self.cfg["extra_body"]}}))
                result = await asyncio.wait_for(fut, 15)
                self._diag.event("session_update", "terminal", "confirmed" if result[0] else "rejected", update_id=eid,
                                 mapping="unbound" if result[0] else "exact", elapsed_ms=(time.monotonic() - started) * 1000)
                return result
            except asyncio.TimeoutError:
                self._diag.event("session_update", "terminal", "timeout", update_id=eid, elapsed_ms=(time.monotonic() - started) * 1000)
                return False, {"code": "engine_timeout", "message": "the engine did not confirm session.update within 15 s"}
            finally:
                self._acks.pop(eid, None)

    def _speech_id(self, value, limit=96, *, nullable=False):
        return ((nullable and value is None) or (type(value) is str and 1 <= len(value) <= limit
                and value.isascii() and all(c.isalnum() or c in "_.:-" for c in value)))

    async def _speech_http(self, method, command=None):
        if not self._speech_enabled or self._http is None:
            return None
        try:
            async with self._http.request(method, f"{self.bridge_url}/bridge/{self.key}/speech-control",
                                          json=command, timeout=aiohttp.ClientTimeout(total=2)) as response:
                if response.status != 200:
                    self._diag.once("speech_transport", reason="refusal", status_code=response.status)
                    return None
                try:
                    body = await response.content.readexactly(4097)
                except asyncio.IncompleteReadError as exc:
                    body = exc.partial
                if len(body) > 4096: return None
                def unique(pairs):
                    result = {}
                    for key, value in pairs:
                        if key in result: raise ValueError("duplicate field")
                        result[key] = value
                    return result
                result = json.loads(body.decode("utf-8"), object_pairs_hook=unique)
                return result if type(result) is dict else None
        except (OSError, ValueError, UnicodeError, RecursionError, asyncio.TimeoutError, aiohttp.ClientError) as exc:
            self._diag.once("speech_transport", reason="timeout" if isinstance(exc, asyncio.TimeoutError) else "transport", exception_type=type(exc).__name__)
            return None

    async def _speech_capabilities(self):
        if not self._speech_enabled or not self._speech_id(self._native_session_id):
            return None
        cap = await self._speech_http("GET")
        fields = {"version", "enabled", "session_id", "native_session_id", "bridge_key", "generation",
                  "current_owner", "request_id", "lease_active", "projection_fencing", "output_binding",
                  "native_stop", "native_drain", "history_truncate", "max_control_bytes"}
        if (cap is None or set(cap) != fields or type(cap["version"]) is not int or cap["version"] != 1
                or cap["enabled"] is not True or cap["session_id"] != self._control_session
                or cap["native_session_id"] != self._native_session_id or cap["bridge_key"] != self.key
                or type(cap["generation"]) is not int or not 0 <= cap["generation"] < 2147483647
                or not self._speech_id(cap["current_owner"], nullable=True)
                or not self._speech_id(cap["request_id"], 256, nullable=True)
                or cap["lease_active"] is not (cap["current_owner"] is not None)
                or cap["projection_fencing"] is not True or cap["output_binding"] != "capabilities_request_id_v1"
                or cap["native_stop"] != "unverified" or cap["native_drain"] != "unsupported"
                or cap["history_truncate"] != "unsupported" or type(cap["max_control_bytes"]) is not int
                or cap["max_control_bytes"] != 4096):
            self._diag.once("speech_control", reason="invalid_capabilities", operation="capabilities")
            return None
        old = self._speech_state
        if old is not None and (cap["generation"] < old["generation"]
                or cap["generation"] == old["generation"] and cap["current_owner"] != old["current_owner"]):
            return None
        self._speech_state = cap
        return cap

    async def _speech_command(self, op, cap, **values):
        command = dict(version=1, session_id=self._control_session, native_session_id=self._native_session_id,
                       control_id="sc_" + uuid.uuid4().hex, generation=cap["generation"],
                       current_owner=cap["current_owner"], op=op, **values)
        if len(json.dumps(command, ensure_ascii=False).encode("utf-8")) > 4096:
            return {"status": "unsupported"}
        self._diag.event("speech_control", "start", "attempt", debug=True, operation=op, control_id=command["control_id"],
                         generation=cap["generation"], owner_id=cap["current_owner"], native_request=cap["request_id"])
        receipt = await self._speech_http("POST", command)
        fields = {"version", "session_id", "native_session_id", "control_id", "generation", "current_owner",
                  "status", "replayed", "native_stop", "native_drain", "device_playback", "history", "position_source"}
        expected_owner = values["owner"] if op == "claim" else None if op == "release" else cap["current_owner"]
        if (receipt is None or set(receipt) != fields or type(receipt["version"]) is not int or receipt["version"] != 1
                or receipt["session_id"] != self._control_session or receipt["native_session_id"] != self._native_session_id
                or receipt["control_id"] != command["control_id"] or type(receipt["generation"]) is not int
                or receipt["generation"] != cap["generation"] + (op != "say")
                or receipt["current_owner"] != expected_owner or receipt["replayed"] is not False
                or receipt["status"] != ("accepted" if op in ("claim", "say") else "fenced")
                or receipt["native_stop"] != "unsupported" or receipt["native_drain"] != "unsupported"
                or receipt["device_playback"] != "unknown" or receipt["history"] != "unsupported"
                or receipt["position_source"] != ("client_claimed" if op == "truncate" else "unknown")):
            self._diag.once("speech_control", reason="invalid_receipt", operation=op, control_id=command["control_id"])
            return {"status": "unsupported"}
        self._diag.event("speech_control", "receipt", "validated", operation=op, control_id=command["control_id"],
                         generation=receipt["generation"], owner_id=expected_owner, control_status=receipt["status"], native_stop="unsupported",
                         native_drain="unsupported", history="unsupported", playback="unknown",
                         position_source="client_claimed" if op == "truncate" else "unknown")
        self._speech_state = dict(cap, generation=receipt["generation"], current_owner=expected_owner)
        return receipt

    async def speech_say(self, text, owner):
        """One lease/utterance; accepted is not generated, drained or played."""
        if (not self._speech_enabled or self._closed or not self._speech_id(owner)
                or type(text) is not str or not text.strip() or len(text) > 2048
                or any(0xD800 <= ord(c) <= 0xDFFF for c in text) or len(text.encode("utf-8")) > 2048):
            return {"status": "unsupported"}
        task = asyncio.current_task()
        if len(self._controls) >= 2: return {"status": "unsupported"}
        self._controls.add(task)
        try:
            async with self._control_lock:
                if self._closed: return {"status": "unsupported"}
                cap = await self._speech_capabilities()
                if cap is None: return {"status": "unsupported"}
                claim = await self._speech_command("claim", cap, owner=owner, lease_ms=30000)
                if claim["status"] != "accepted": return claim
                receipt = await self._speech_command("say", self._speech_state, text=text)
                return receipt if receipt["status"] == "accepted" else dict(receipt, generation=claim["generation"])
        finally:
            self._controls.discard(task)

    async def speech_control(self, op, owner, *, target_rid=None, audio_end_ms=None, content_index=0):
        if (not self._speech_enabled or self._closed or op not in ("cancel", "truncate", "release")
                or not self._speech_id(owner) or not self._speech_id(target_rid, 256, nullable=True)
                or op == "truncate" and (type(audio_end_ms) is not int or not 0 <= audio_end_ms <= 3600000
                    or type(content_index) is not int or content_index != 0)):
            return {"status": "unsupported"}
        task = asyncio.current_task()
        if len(self._controls) >= 2: return {"status": "unsupported"}
        self._controls.add(task)
        try:
            async with self._control_lock:
                if self._closed: return {"status": "unsupported"}
                cap = await self._speech_capabilities()
                if cap is None or cap["current_owner"] != owner: return {"status": "unsupported"}
                if target_rid is not None and target_rid != cap["request_id"]: return {"status": "unsupported"}
                values = {} if op == "release" else {"target_rid": cap["request_id"]}
                if op == "truncate": values.update(audio_end_ms=audio_end_ms, content_index=content_index)
                return await self._speech_command(op, cap, **values)
        finally:
            self._controls.discard(task)

    async def _speech_event(self, event):
        if self._closed: return None
        if not self._speech_enabled: return event
        rid = event.get("rid")
        if not self._speech_id(rid, 256): return None
        async with self._control_lock:
            cap = await self._speech_capabilities()
            if cap is None or cap["request_id"] != rid:
                self._diag.once("stale_output", reason="owner_changed", native_request=rid)
                return None
            previous = self._speech_rids.get(rid)
            identity = (cap["generation"], cap["current_owner"])
            if previous is not None and previous != identity:
                self._diag.once("stale_output", reason="owner_changed", native_request=rid)
                return None
            if previous is None and len(self._speech_rids) >= 256: return None
            self._speech_rids[rid] = identity
            return dict(event, speech_generation=identity[0], speech_owner=identity[1])

    async def say(self, text: str) -> bool:
        """Speak this text verbatim in the session voice as the next reply (it is kept in the conversation history)."""
        if self._closed: return False
        try:
            async with self._http.post(f"{self.bridge_url}/bridge/{self.key}/say", json={"text": text}, timeout=aiohttp.ClientTimeout(total=10)) as r:
                self._diag.event("bridge_request", "terminal", "accepted" if r.status == 200 else "not_accepted", operation="say", status_code=r.status)
                return r.status == 200
        except Exception as e:  # noqa: BLE001
            self._diag.event("bridge_request", "terminal", "failed", operation="say", exception_type=type(e).__name__)
            return False

    async def tool_result(self, call_id: str | None, output: str, speak: bool = True) -> bool:
        if self._closed: return False
        try:
            async with self._http.post(f"{self.bridge_url}/bridge/{self.key}/result", json={"call_id": call_id, "output": output, "speak": speak},
                                       timeout=aiohttp.ClientTimeout(total=10)) as r:
                accepted = False
                if r.status == 200:
                    # Same bounded stream-read contract as speech-control. HTTP
                    # success alone is not bridge acceptance of the original call.
                    try:
                        body = await r.content.readexactly(4097)
                    except asyncio.IncompleteReadError as exc:
                        body = exc.partial
                    if len(body) <= 4096:
                        def unique(pairs):
                            result = {}
                            for key, value in pairs:
                                if key in result: raise ValueError("duplicate field")
                                result[key] = value
                            return result
                        def nonfinite(_):
                            raise ValueError("nonfinite field")
                        result = json.loads(body.decode("utf-8"), object_pairs_hook=unique, parse_constant=nonfinite)
                        accepted = type(result) is dict and result.get("ok") is True
                self._diag.event("bridge_request", "terminal", "accepted" if accepted else "not_accepted", operation="tool_result", call_id=call_id, status_code=r.status)
                return accepted
        except Exception as e:  # noqa: BLE001
            self._diag.event("bridge_request", "terminal", "failed", operation="tool_result", call_id=call_id, exception_type=type(e).__name__)
            return False

    def _observe(self, rid, kind, **counts):
        # Native receipt/generation, before local projection fencing. No PCM copy.
        if type(rid) is not str or not 0 < len(rid) <= 128:
            self._diag.once("output_binding", reason="no_binding", mapping="unbound")
            return
        span = self._outputs.get(rid)
        if span is None:
            if len(self._outputs) >= 256:
                self._diag.once("output_binding", reason="capacity")
                return
            span = self._outputs[rid] = Output(self._diag, native_request=rid, mapping="exact")
        if kind == "done":
            span.finish(counts.get("outcome", "unknown"))
        else:
            if span.done: self._diag.once("stale_output", reason="retired", native_request=rid)
            span.chunk(kind, **counts)

    @property
    def native_close_receipt(self) -> MappingProxyType | None:
        """Immutable matching Native session.closed observation, or None.

        This is NOT GPU cancellation/drain, capture-footer persistence, or a
        four-hop join. close() still returns None only after successful cleanup.
        """
        return self._native_close_receipt

    async def _enqueue(self, event):
        """Normal backpressure, but never strand the receiver during close."""
        if self._closed: return
        if not self.q.full():
            self.q.put_nowait(event)
            return
        put = asyncio.create_task(self.q.put(event))
        closing = asyncio.create_task(self._closing.wait())
        try:
            await asyncio.wait((put, closing), return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in (put, closing):
                if not task.done(): task.cancel()
            await asyncio.gather(put, closing, return_exceptions=True)

    def _settle_native_close(self, reason):
        future = self._native_close_ack
        if future is not None and not future.done():
            self._native_close_reason = reason
            future.set_result(False)

    def _observe_native_close(self, event):
        future = self._native_close_ack
        if (future is None or future.done() or not self._native_close_requested
                or time.monotonic() >= self._native_close_deadline
                or type(event.get("session_id")) is not str
                or event["session_id"] != self._native_session_id):
            return
        # Installed SessionClosed uses top-level session_id, not a request-ID
        # echo. Snapshot AFTER matching this pending close and BEFORE teardown.
        # Do not retain raw reason/details: terminal is not proof of GPU drain
        # or of the off-thread capture footer having reached disk.
        snapshot = self._diag.timed_event("native_session_closed", "receipt", "observed",
            native_session=event["session_id"], mapping="exact", operation="close",
            native_stop="unverified", native_drain="unverified", playback="unknown")
        self._native_close_receipt = MappingProxyType(snapshot)
        future.set_result(True)

    async def _request_native_close(self):
        async with self._write_lock:
            if self._recv_ended: return False
            if time.monotonic() >= self._native_close_deadline:
                self._native_close_reason = "timeout"
                return False
            self._native_close_requested = True
            await self.ws.send(json.dumps({"type": "session.close"}))
            return await self._native_close_ack

    async def _close_native_session(self):
        # Plain WS disconnect detaches a resumable lease. Only adapter-owned
        # connections opt into the installed explicit session.close command.
        # Bound TOTAL lock/send/ack wait to 2000 ms within the 12000 ms caller
        # cleanup budget; never add a footer/GPU wait here.
        if (not self._speech_id(self._native_session_id, 128)
                or self._diag.fields.get("native_session") != self._native_session_id):
            self._native_close_reason = "no_binding"
            return False
        if self._recv_task is None or self._recv_task.done() or self._recv_ended:
            self._native_close_reason = "disconnected"
            return False
        future = asyncio.get_running_loop().create_future()
        self._native_close_ack = future
        self._native_close_deadline = time.monotonic() + self._native_close_timeout_s
        self._diag.timed_event("native_session_close", "start", "attempt", operation="close", mapping="exact")
        try:
            remaining_s = self._native_close_deadline - time.monotonic()
            if remaining_s <= 0:
                self._native_close_reason = "timeout"
                return False
            return await asyncio.wait_for(self._request_native_close(), remaining_s)
        except asyncio.TimeoutError:
            self._native_close_reason = "timeout"
            return False
        except Exception:
            self._native_close_reason = "send_failure"
            return False
        finally:
            if not future.done(): future.cancel()
            self._native_close_ack = None
            self._native_close_requested = False
            self._native_close_deadline = None

    async def _recv(self) -> None:
        try:
            async for raw in self.ws:
                e = json.loads(raw); t = e.get("type", "")
                if t == "session.closed":
                    self._observe_native_close(e)
                    continue
                if self._closed:
                    if t == "error": self._settle_native_close("native_error")
                    continue
                rid = e.get("response_id") or (e.get("response") or {}).get("id")
                if t == "response.created":
                    self._input_event({"rid": rid})  # reserve alias epoch; NOT a forwarded gateway event
                    continue
                if t in ("response.output_audio.delta", "response.output_audio_transcript.delta",
                         "response.output_text.delta", "response.text.delta", "response.done", "audio.cancelled"):
                    snapshot = self._input_event({"rid": rid})
                    if snapshot is None: continue
                if t == "response.output_audio.delta":
                    b = base64.b64decode(e.get("delta") or "")
                    if b:
                        self._observe(rid, "audio", samples=len(b) // 2, rate=int(e.get("sample_rate_hz") or 24000), byte_count=len(b))
                        pcm = np.frombuffer(b, "<i2").astype(np.float32) / 32768.0
                        event = await self._speech_event({**snapshot, "t": "audio", "pcm": pcm, "sr": int(e.get("sample_rate_hz") or 24000)})
                        if event is not None: await self._enqueue(event)
                elif t in ("response.output_audio_transcript.delta", "response.output_text.delta", "response.text.delta"):
                    if e.get("delta"):
                        self._observe(rid, "text", count=len(e["delta"]) if isinstance(e["delta"], str) else 0)
                        event = await self._speech_event({**snapshot, "t": "text", "delta": e["delta"]})
                        if event is not None: await self._enqueue(event)
                elif t == "response.done":
                    status = (e.get("response") or {}).get("status")
                    self._observe(rid, "done", outcome=status if status in ("completed", "failed", "cancelled", "incomplete") else "unknown")
                    event = await self._speech_event({**snapshot, "t": "done", "status": (e.get("response") or {}).get("status", "completed")})
                    if event is not None: await self._enqueue(event)
                elif t == "audio.cancelled":
                    event = {"t": "cancel", "_input_generation": snapshot["_input_generation"]}
                    # Preserve explicit native scope; never infer it from the
                    # latest output or a speech-control generation counter.
                    if type(rid) is str and 0 < len(rid) <= 128 and rid.strip():
                        event["rid"] = rid
                    await self._enqueue(event)
                elif t == "session.updated":
                    pending = self._input_ack
                    if pending is not None:
                        # The Tag state-aware adapter echoes this request ID ONLY
                        # after buffer latching. Old native generic metadata echoes
                        # preserve owner values too, but are not a binding receipt.
                        if e.get("event_id") != pending["event_id"]:
                            continue
                        session = e.get("session")
                        metadata = session.get("metadata") if type(session) is dict else None
                        if type(metadata) is dict and "input_item_id" in metadata:
                            future = pending["future"]
                            matches = metadata["input_item_id"] == pending["owner"]
                            if not matches: self._input_failed = True
                            elif (not future.done() and not self._input_failed
                                  and pending["generation"] == self._input_generation):
                                # Publish admission in the ordered receiver BEFORE
                                # waking the writer or observing the next wire event.
                                self._input_owner = pending["owner"]
                                self._input_output_fenced = pending["owner"] is None
                            if not future.done(): future.set_result(matches)
                        continue
                    fut = next((f for f in self._acks.values() if not f.done()), None)
                    self._diag.event("session_update_ack", "receipt", "received", debug=True, mapping="unbound", operation="update")
                    if fut is not None: fut.set_result((True, None))
                elif t == "error":
                    err = e.get("error") or {}
                    pending = self._input_ack
                    error_id = err.get("event_id") or e.get("event_id")
                    # A lifecycle error without an event ID cannot establish
                    # successful cancellation. Fail closed, not clear-ACK-only.
                    if ((self._input_cancel_event_id is not None and error_id == self._input_cancel_event_id)
                            or pending is not None and pending["cancel"] and error_id is None):
                        self._input_failed = True
                        if pending is not None and not pending["future"].done(): pending["future"].set_result(False)
                        continue
                    if pending is not None and error_id == pending["event_id"]:
                        self._input_failed = True
                        if not pending["future"].done(): pending["future"].set_result(False)
                        continue
                    fut = self._acks.get(err.get("event_id") or e.get("event_id"))
                    if fut is not None and not fut.done():
                        fut.set_result((False, err)); continue
                    await self._enqueue({"t": "error", "message": json.dumps(e.get("error"), ensure_ascii=False)[:300]})
        except websockets.ConnectionClosed:
            pass
        finally:
            self._recv_ended = True
            self._settle_native_close("disconnected")
            pending = self._input_ack
            if pending is not None:
                self._input_failed = True
                if not pending["future"].done(): pending["future"].set_result(False)
            if not self._closed:
                await self._enqueue({"t": "error", "message": "engine connection closed"})

    async def _poll(self) -> None:
        while not self._closed:
            try:
                async with self._http.get(f"{self.bridge_url}/bridge/{self.key}/events?wait=20", timeout=aiohttp.ClientTimeout(total=30)) as r:
                    j = await r.json()
                for ev in j.get("events", []):
                    if ev.get("type") == "tool_call":
                        event = {"t": "tool_call", "call_id": ev.get("call_id"), "name": ev.get("name"), "arguments": ev.get("arguments") or {}}
                        if "input_item_id" in ev:
                            event["input_item_id"] = ev["input_item_id"]
                        await self._enqueue(event)
            except asyncio.CancelledError:
                return
            except Exception as e:  # noqa: BLE001
                if not self._closed:
                    self._diag.once("bridge_request", reason="transport", operation="poll", exception_type=type(e).__name__); await asyncio.sleep(1)

    async def close(self) -> None:
        first = self._close_future is None
        if first:
            # This completion marker is LOCAL cleanup only, never a Native ACK.
            self._close_future = asyncio.get_running_loop().create_future()
            self._closed = True
            self._closing.set()
            pending = self._input_ack
            if pending is not None and not pending["future"].done(): pending["future"].cancel()
            for future in self._acks.values():
                if not future.done(): future.cancel()
            self._close_task = asyncio.create_task(self._finish_close(asyncio.current_task()))
        interrupted = False
        while not self._close_task.done():
            try:
                await asyncio.shield(self._close_task)
            except asyncio.CancelledError:
                interrupted = True
        error = self._close_task.result()
        if interrupted:
            raise asyncio.CancelledError
        if self._native_session_started and self._native_close_receipt is None:
            raise RuntimeError("native_close_pending")
        if self._close_failure is not None:
            # Keep never-started fixtures' original first-call resource error.
            # Real Native close has one consistent outcome for every caller.
            if first and not self._native_session_started and error is not None: raise error
            raise RuntimeError("adapter cleanup remains incomplete")

    async def _finish_close(self, caller):
        current = asyncio.current_task()
        owned = set(self._tasks) | (self._controls or set())
        owned.difference_update((current, caller))
        error = None
        try:
            for task in owned:
                if not self._native_session_started or task is not self._recv_task:
                    task.cancel()
            if self._native_session_started:
                try:
                    confirmed = await self._close_native_session()
                except BaseException as exc:
                    error = exc
                    confirmed = False
                    self._native_close_reason = "cancelled" if isinstance(exc, asyncio.CancelledError) else "transport"
                if not confirmed:
                    self._close_failure = "native_close_pending"
                    self._diag.timed_event("native_session_close", "terminal", "native_close_pending",
                        operation="close", reason=self._native_close_reason,
                        native_stop="unverified", native_drain="unverified")
            for task in owned: task.cancel()
            if owned:
                finished, pending = await asyncio.wait(owned, timeout=2)
                for task in finished:
                    if not task.cancelled(): task.exception()
                if pending:
                    error = error or RuntimeError("owned adapter tasks still draining")
                    self._close_failure = self._close_failure or "RuntimeError"
            self._acks.clear()
            # An explicit Native terminal closes the lease itself. Do not send
            # another HTTP release against an already closing Native session.
            if not self._native_session_started and self._speech_enabled and self._http is not None:
                cap = await self._speech_capabilities()
                if cap is not None and cap["current_owner"] is not None:
                    await self._speech_command("release", cap)
        except BaseException as exc:
            error = error or exc
            self._close_failure = self._close_failure or type(exc).__name__
        finally:
            # Even failed acknowledgement/task draining must reach both resource
            # owners. Each remaining transport operation has its own 2000 ms cap.
            try:
                if self.ws is not None:
                    await asyncio.wait_for(self.ws.close(), 2)
            except (OSError, asyncio.TimeoutError, websockets.ConnectionClosed) as exc:
                if self._native_session_started:
                    error = error or exc
                    self._close_failure = self._close_failure or type(exc).__name__
            except BaseException as exc:
                error = error or exc
                self._close_failure = self._close_failure or type(exc).__name__
            try:
                if self._http is not None: await asyncio.wait_for(self._http.close(), 2)
            except BaseException as exc:
                error = error or exc
                self._close_failure = self._close_failure or type(exc).__name__
            finally:
                self._tasks = [task for task in self._tasks if not task.done()]
                if self._speech_enabled:
                    for _ in range(32):
                        if self.q.empty(): break
                        self.q.get_nowait()
                if self._controls is not None: self._controls.intersection_update(t for t in self._controls if not t.done())
                if self._speech_rids is not None: self._speech_rids.clear()
                for span in self._outputs.values(): span.finish("disconnected")
                self._outputs.clear(); self._input_rids.clear()
                self._diag.event("cleanup", "terminal", "incomplete" if self._close_failure else "completed")
                self._diag.close()
                if not self._close_future.done(): self._close_future.set_result(None)
        return error
