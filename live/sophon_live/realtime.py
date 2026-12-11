"""OpenAI Realtime compatible face (wss://<host>/v1/realtime) on the same Sophon engine as the GPT-Live face.

Implemented (GA event names): session.created / session.update -> session.updated; input_audio_buffer.append / commit / clear;
input_audio_buffer.speech_started / speech_stopped / committed; conversation.item.input_audio_transcription.completed;
response.created / output_item.added / content_part.added / output_audio.delta / output_audio_transcript.delta /
output_audio.done / output_audio_transcript.done / content_part.done / output_item.done / response.done;
function calling: response.output_item.added(function_call) / function_call_arguments.delta / .done, then the client's
conversation.item.create(function_call_output) + response.create makes the model answer from the result;
conversation.item.truncate -> conversation.item.truncated; response.cancel. Audio: audio/pcm 24 kHz, audio/pcmu, audio/pcma
(8 kHz G.711), plus the beta names pcm16 / g711_ulaw / g711_alaw.
Turn-taking is the engine's own (DuplexJev); speech_started / stopped are reported from an input energy detector so clients can
truncate playback on barge-in."""
from __future__ import annotations

import asyncio
import base64
import copy
from datetime import datetime, timezone
import json
import logging
import os
import time
import uuid

import numpy as np
import websockets

from .adapters import VllmOmniAdapter
from .ui_mode import presentation, select_mode, validate_mode
from .s1_policy import DIRECT_POLICY, is_direct_action, is_direct_contract
from . import grounding
from . import backend
from .logging_utils import Context, Output, configure, emit

log = logging.getLogger("sophon_live.realtime")
configure(log)

_DIRECT_PREROLL_SAMPLES = 32000
_PREROLL_LOG_INTERVAL_NS = 5_000_000_000
_PREROLL_CLOCK_ORIGIN = f"process-{os.getpid()}-{uuid.uuid4().hex}"

# speech_started / stopped drive client-side truncation (OpenAI Realtime clients cut our playback on speech_started),
# so false starts from background noise mute the agent. Use Silero (robust to steady noise and bursts) when available.
SILERO_PATH = os.environ.get("SOPHON_LIVE_SILERO", os.path.join(os.path.dirname(os.path.abspath(__file__)), "silero_vad.onnx"))
GROUND = os.environ.get("SOPHON_LIVE_GROUND", "1") != "0"          # tool-argument grounding guard (see grounding.py)
VAD_KIND = os.environ.get("SOPHON_LIVE_VAD", "energy")              # energy | silero (silero misses band-limited telephony speech)
VAD_RMS = float(os.environ.get("SOPHON_LIVE_VAD_RMS", "0.015"))       # energy VAD: minimum frame RMS threshold
VAD_K = float(os.environ.get("SOPHON_LIVE_VAD_K", "3.0"))             # threshold = max(VAD_RMS, K x noise floor); floor = 20th pct of the last 5 s
VAD_E_START_MS = int(os.environ.get("SOPHON_LIVE_VAD_E_START_MS", "300"))  # voiced this long before speech_started (horns, sneezes, "mm-hm" don't cut the agent)


def _energy_vad_stop_ms() -> int:
    value = None
    try:
        value = int(os.environ.get("SOPHON_LIVE_VAD_E_STOP_MS", "900"))
    except ValueError:
        pass
    if value is None or not 20 <= value <= 10000:
        raise ValueError("SOPHON_LIVE_VAD_E_STOP_MS must be an integer from 20 to 10000")
    return value


VAD_E_STOP_MS = _energy_vad_stop_ms()  # energy endpoint, sampled at 20ms frame boundaries
VAD_ON_P = float(os.environ.get("SOPHON_LIVE_VAD_ON", "0.6"))      # speech prob to count a frame as voiced
VAD_OFF_P = float(os.environ.get("SOPHON_LIVE_VAD_OFF", "0.35"))
VAD_START_MS = int(os.environ.get("SOPHON_LIVE_VAD_START_MS", "250"))  # voiced this long -> speech_started (filters coughs, horns)
VAD_STOP_MS = int(os.environ.get("SOPHON_LIVE_VAD_STOP_MS", "500"))
_silero_sess = None


def _silero():
    global _silero_sess
    if _silero_sess is None:
        try:
            import onnxruntime as ort
            o = ort.SessionOptions(); o.intra_op_num_threads = 1; o.inter_op_num_threads = 1
            _silero_sess = ort.InferenceSession(SILERO_PATH, sess_options=o, providers=["CPUExecutionProvider"])
        except Exception:  # noqa: BLE001
            emit(log, "realtime", "vad_fallback", "decision", "fallback", detector="energy", reason="unavailable"); _silero_sess = False
    return _silero_sess or None


class SileroVAD:
    """Streaming Silero v5 at 16 kHz, 512-sample (32 ms) frames; returns per-frame speech probabilities."""
    def __init__(self, sess):
        self.sess = sess; self.state = np.zeros((2, 1, 128), np.float32); self.ctx = np.zeros(64, np.float32); self.rem = np.zeros(0, np.float32)
        self.sr = np.array(16000, np.int64)

    def feed(self, a: np.ndarray) -> list:
        x = np.concatenate([self.rem, a]) if self.rem.size else a
        n = x.size // 512; self.rem = x[n * 512:].copy(); out = []
        for i in range(n):
            fr = x[i * 512:(i + 1) * 512]
            inp = np.concatenate([self.ctx, fr])[None, :].astype(np.float32); self.ctx = fr[-64:]
            p, self.state = self.sess.run(None, {"input": inp, "state": self.state, "sr": self.sr})
            out.append(float(p[0][0]))
        return out
DEFAULT_VOICE = os.environ.get("SOPHON_LIVE_VOICE", "chelsie")
CJK_MIN = 4

# ---------------------------------------------------------------- G.711
_SEG_END = np.array([0xFF, 0x1FF, 0x3FF, 0x7FF, 0xFFF, 0x1FFF, 0x3FFF, 0x7FFF])


def ulaw_decode(b: bytes) -> np.ndarray:
    u = ~np.frombuffer(b, np.uint8).astype(np.int32) & 0xFF
    sign, exp, man = u & 0x80, (u >> 4) & 0x07, u & 0x0F
    x = ((man << 3) + 0x84) << exp
    x = np.where(sign != 0, 0x84 - x, x - 0x84)
    return (x / 32768.0).astype(np.float32)


def ulaw_encode(x: np.ndarray) -> bytes:
    s = np.clip(x * 32768.0, -32635, 32635).astype(np.int32)
    sign = np.where(s < 0, 0x80, 0); s = np.abs(s) + 0x84
    exp = np.searchsorted(_SEG_END, s, side="left"); exp = np.minimum(exp, 7)
    man = (s >> (exp + 3)) & 0x0F
    return (~(sign | (exp << 4) | man) & 0xFF).astype(np.uint8).tobytes()


def alaw_decode(b: bytes) -> np.ndarray:
    a = np.frombuffer(b, np.uint8).astype(np.int32) ^ 0x55
    sign, exp, man = a & 0x80, (a >> 4) & 0x07, a & 0x0F
    x = np.where(exp == 0, (man << 4) + 8, ((man << 4) + 0x108) << np.maximum(exp - 1, 0))
    x = np.where(sign != 0, x, -x)
    return (x / 32768.0).astype(np.float32)


def alaw_encode(x: np.ndarray) -> bytes:
    s = np.clip(x * 32768.0, -32767, 32767).astype(np.int32)
    sign = np.where(s >= 0, 0x80, 0); s = np.abs(s)
    exp = np.zeros_like(s); man = (s >> 4) & 0x0F
    big = s >= 256
    e = np.floor(np.log2(np.maximum(s, 1))).astype(np.int32) - 7
    e = np.clip(e, 1, 7)
    exp = np.where(big, e, 0)
    man = np.where(big, (s >> (exp + 3)) & 0x0F, (s >> 4) & 0x0F)
    return ((sign | (exp << 4) | man) ^ 0x55).astype(np.uint8).tobytes()


FORMATS = {"audio/pcm": ("pcm", 24000), "pcm16": ("pcm", 24000), "audio/pcmu": ("ulaw", 8000), "g711_ulaw": ("ulaw", 8000),
           "audio/pcma": ("alaw", 8000), "g711_alaw": ("alaw", 8000)}


def _fmt(spec) -> tuple[str, int]:
    if isinstance(spec, dict):
        kind, rate = FORMATS.get(spec.get("type", "audio/pcm"), ("pcm", 24000))
        return kind, int(spec.get("rate") or rate)
    if isinstance(spec, str):
        return FORMATS.get(spec, ("pcm", 24000))
    return ("pcm", 24000)


def decode_audio(b64: str, fmt: tuple[str, int]) -> tuple[np.ndarray, int]:
    raw = base64.b64decode(b64 or "")
    kind, rate = fmt
    if kind == "ulaw":
        return ulaw_decode(raw), rate
    if kind == "alaw":
        return alaw_decode(raw), rate
    return np.frombuffer(raw[: len(raw) // 2 * 2], "<i2").astype(np.float32) / 32768.0, rate


def encode_audio(x: np.ndarray, fmt: tuple[str, int]) -> str:
    kind, _ = fmt
    if kind == "ulaw":
        return base64.b64encode(ulaw_encode(x)).decode()
    if kind == "alaw":
        return base64.b64encode(alaw_encode(x)).decode()
    return base64.b64encode(np.clip(x * 32768, -32768, 32767).astype("<i2").tobytes()).decode()


def _id(p: str) -> str:
    return f"{p}_{uuid.uuid4().hex[:20]}"


# 有工具时默认附加的调用守则（接口层产品行为，可用 SOPHON_LIVE_TOOL_RULES=0 关闭）。
# 针对的问题：用户还没说就拿编造的值调工具；姓名/邮箱听写错了不让用户拼。
TOOL_RULES_EN = (
    "\n\nTool-use rules:"
    "\n- Only call a tool with argument values the user actually said or that came from an earlier tool result. "
    "Never guess, invent or use placeholder values (no example names, emails, zip codes or IDs). If something is missing, ask for it first and wait for the answer."
    "\n- Names, emails and IDs are easy to mishear. When a lookup fails, ask the user to spell it letter by letter, read it back, then try again with the spelled version."
    "\n- Before any action that changes something (cancel, exchange, return, modify, book, pay), summarize the exact details and get an explicit yes first."
    "\n- Say one thing at a time and keep each reply short; do not start a new reply before the previous one is finished."
)
TOOL_RULES_ZH = (
    "\n\n调用工具的守则："
    "\n- 工具参数只能用用户亲口说过的内容，或者之前工具返回的结果；绝不猜测、编造或用示例值（姓名、邮箱、邮编、编号都一样）。缺什么先问，等用户回答。"
    "\n- 姓名、邮箱、编号容易听错。查不到时请用户逐字（逐个字母）拼一遍，复述确认后再用拼写的版本重查。"
    "\n- 取消、换货、退货、修改、预订、付款这类会改动东西的操作，先把具体细节复述一遍，得到用户明确同意再执行。"
    "\n- 一次只说一件事，回复简短；上一句没说完不要开始新的回复。"
)


class RealtimeSession:
    def __init__(self, ws, args, asr, asr_lock, resample, model: str):
        self.ws, self.args, self.asr, self.asr_lock, self.resample = ws, args, asr, asr_lock, resample
        self.id = _id("sess"); self.model = model or "sophon-realtime"
        self._diag = Context(log, "realtime", gateway_session=self.id)
        self.ui_mode = validate_mode(getattr(args, "mode", "debug"))
        self._timing = None
        timing = getattr(args, 'realtime_timing', None)
        if timing is not None:
            from .s1_diagnostics import DiagnosticsError
            try:
                self._timing = timing.session()
                self._timing.bind(self.id)
            except DiagnosticsError:
                self._diag.once('timing', reason='capacity')
        self._ui_mode_selected = False
        self.tool_execution_policy = None
        self.cfg = {"type": "realtime", "object": "realtime.session", "id": self.id, "model": self.model, "output_modalities": ["audio"],
                    "instructions": "", "tools": [], "tool_choice": "auto",
                    "audio": {"input": {"format": {"type": "audio/pcm", "rate": 24000}, "transcription": None,
                                        "turn_detection": {"type": "server_vad", "threshold": 0.5, "prefix_padding_ms": 300, "silence_duration_ms": VAD_E_STOP_MS if VAD_KIND == "energy" else VAD_STOP_MS}},
                              "output": {"format": {"type": "audio/pcm", "rate": 24000}, "voice": "alloy", "speed": 1.0}}}
        self.in_fmt = ("pcm", 24000); self.out_fmt = ("pcm", 24000)
        self.engine: VllmOmniAdapter | None = None
        self.closed = False
        self.tasks: list = []
        self.lang = "en"
        self.resp: dict | None = None          # current response {id, item_id, text, done, calls:[...], audio_s}
        self._open: list = []                 # also owned before the first native done/tool event
        self._speech_enabled = os.environ.get("SOPHON_LIVE_NATIVE_SPEECH_CONTROL_V1", "0") == "1"
        self._speech_lock = asyncio.Lock() if self._speech_enabled else None
        self._speech_transition = False
        self._speech_floor = 0
        self._native_responses: dict = {}      # native rid -> local response id, None after finish; never evict
        self.pending_outputs: list = []        # (call_id, output) from conversation.item.create(function_call_output)
        self.heard: list = []                  # ASR text of each caller turn (always transcribed, for the grounding guard)
        self.seen: list = []                   # tool outputs (+ instructions / tool schema) the agent has seen
        self.asr_tasks: list = []
        self._asr_workers: set = set()          # executor futures retain the shared resource lock
        self._inputs: dict = {}                # input order, not ASR completion order; no semantic turn.commit
        self._turn = 0; self._generation = 0
        self._tool_queue = asyncio.Queue(maxsize=8)
        self._tool_ids: set = set()            # includes queued/rejected IDs, not just published calls
        self._tool_worker_task = None
        self._guard_task = None
        self._delegating = False
        self.guard_counts: dict = {}
        self.calls: dict = {}                  # retained published identity/result owner, never business permission
        self._call_lock = asyncio.Lock()
        self._result_lock = asyncio.Lock()
        self._result_requested = False
        self._fatal_started = False
        self._close_started = False
        self._close_lock = asyncio.Lock()
        self.in_ms = 0.0                       # input audio received (ms)
        self.vad_on = False; self.vad_voiced = 0; self.vad_silence = 0.0; self.speech_t0 = 0.0
        self.user_audio: list = []; self.user_item: str | None = None
        self.last_client_audio = 0.0
        self.bo = backend.BackOffice(self.id) if backend.MODEL else None   # front + back-office mode (backend.py)
        self.bk_wait: dict = {}                # call_id -> future for back-office tool calls
        self.hold: dict | None = None           # non-interruptible say in progress
        self.held: list = []                   # caller audio held back meanwhile
        self._direct_audio_lock = asyncio.Lock()
        self._direct_audio_rem = np.zeros(0, np.float32)
        self._direct_candidate: list = []      # onset not yet accepted by the existing gateway VAD
        self._direct_candidate_samples = 0
        self._direct_evicted_samples = 0        # session counts, NOT playback/source positions
        self._direct_eviction_events = 0
        self._direct_eviction_pending_samples = 0
        self._direct_eviction_rms_min = None
        self._direct_eviction_rms_max = None
        self._direct_eviction_logged_at_ns = None
        self._direct_frame_samples = None
        self._direct_sent_owner = None
        self._direct_audio_failed = False
        self._input_cancel_fence = False       # post-cancel input lifecycle remains strict
        self._input_cancel_seq = 0            # invalidates an ingress batch already holding the lock
        self._input_output_fenced = False
        self._input_output_generation = None  # adapter-local queue snapshot, NOT native ownership

    def _timing_emit(self, event, *, observed_at=None, **fields):
        if self._timing is not None:
            self._timing.emit(event, observed_at=observed_at, **fields)

    def _last_voice(self, observed_at):
        record = self._inputs.get(self.user_item)
        if self._timing is not None and record is not None and self.vad_on:
            record['last_voice_at'] = observed_at

    async def send(self, ev: dict) -> None:
        ev.setdefault("event_id", _id("event"))
        try:
            await self.ws.send(json.dumps(ev, ensure_ascii=False))
        except websockets.ConnectionClosed:
            self._diag.once("send", reason="send_failure", playback="unknown")
            for r in self._open:
                if r.get("_log") is not None: r["_log"].finish("disconnected")
            self.closed = True

    async def error(self, message: str, code: str = "invalid_request_error", event_id=None, param=None) -> None:
        await self.send({"type": "error", "error": {"type": "invalid_request_error", "code": code, "message": message, "param": param,
                                                      "event_id": event_id}})

    def _public_session(self):
        session = presentation(self.cfg, self.ui_mode)
        if self.tool_execution_policy is not None:
            session['tool_execution_policy'] = self.tool_execution_policy
        return session

    async def open(self) -> None:
        try:
            await self.send({"type": "session.created", "session": self._public_session()})
        except Exception:
            await self._fail_session()

    async def _fail_session(self) -> None:
        """One safe fatal notice, then owned cleanup and client transport close.

        The synchronous fence prevents another ingress/pump from publishing while
        the notice is awaited. Cancellation is never translated into an error.
        The gateway's final close remains idempotent; background failures must
        also close the client transport to wake its otherwise blocked iterator.
        """
        if self._fatal_started or self._close_started:
            return
        self._fatal_started = True
        self.closed = True
        self._direct_audio_failed = True
        self._input_cancel_seq += 1
        self._diag.timed_event("session_processing", "terminal", "failed", reason="server_error")
        try:
            try:
                async with asyncio.timeout(1):
                    await self.error("Realtime session processing failed.", "server_error")
            except Exception:
                pass  # disconnected/blocked client cannot receive a terminal notice
        finally:
            try:
                try:
                    await self.close()
                except Exception:
                    self._diag.once("cleanup", reason="cleanup_incomplete")
            finally:
                try:
                    async with asyncio.timeout(1):
                        await self.ws.close()
                except Exception:
                    pass  # best-effort transport cleanup; never disclose a raw error

    async def _run_session_task(self, operation) -> None:
        # Accept a callable, not a pre-created coroutine: cancellation before the
        # first task step must not strand an unawaited child coroutine.
        try:
            await operation()
        except Exception:
            await self._fail_session()

    # ------------------------------------------------------------ session
    async def on_update(self, ev: dict) -> None:
        s = ev.get("session") or {}
        if not isinstance(s, dict):
            return await self.error("Session object required.", "invalid_value", ev.get("event_id"), "session")
        policy = s.get('tool_execution_policy', self.tool_execution_policy)
        if (policy is not None and (policy != DIRECT_POLICY
                or getattr(self.args, 's1b_direct_readonly', False) is not True
                or self.bo is not None or s.get('tool_choice', self.cfg['tool_choice']) != 'auto'
                or not is_direct_contract(s.get('tools', self.cfg['tools'])))
                or self.tool_execution_policy is not None and policy != self.tool_execution_policy):
            return await self.error('Closed S1B execution policy unavailable or contract rejected.',
                                    'invalid_value', ev.get('event_id'), 'session.tool_execution_policy')
        try:
            mode = select_mode(s, self.ui_mode, initial=not self._ui_mode_selected)
        except ValueError as error:
            return await self.error(error.args[0], "invalid_value", ev.get("event_id"), "session.ui_mode")
        # The first valid control owns presentation, never the native cfg.
        self.ui_mode = mode
        self._ui_mode_selected = True
        before = (copy.deepcopy(self.cfg), self.lang, self.in_fmt, self.out_fmt)
        for k in ("instructions", "tool_choice", "output_modalities"):
            if k in s and s[k] is not None:
                self.cfg[k] = s[k]
        if "modalities" in s:                                  # beta name
            self.cfg["output_modalities"] = [m for m in s["modalities"] if m in ("audio", "text")] or ["audio"]
        if isinstance(s.get("tools"), list):
            self.cfg["tools"] = s["tools"]
        a = s.get("audio") or {}
        ain, aout = a.get("input") or {}, a.get("output") or {}
        if "format" in ain: self.cfg["audio"]["input"]["format"] = ain["format"]
        if "input_audio_format" in s: self.cfg["audio"]["input"]["format"] = s["input_audio_format"]
        if "format" in aout: self.cfg["audio"]["output"]["format"] = aout["format"]
        if "output_audio_format" in s: self.cfg["audio"]["output"]["format"] = s["output_audio_format"]
        for k in ("transcription", "turn_detection", "noise_reduction"):
            if k in ain: self.cfg["audio"]["input"][k] = ain[k]
        if "input_audio_transcription" in s: self.cfg["audio"]["input"]["transcription"] = s["input_audio_transcription"]
        if "turn_detection" in s: self.cfg["audio"]["input"]["turn_detection"] = s["turn_detection"]
        if aout.get("voice") or s.get("voice"): self.cfg["audio"]["output"]["voice"] = aout.get("voice") or s.get("voice")
        self.in_fmt = _fmt(self.cfg["audio"]["input"]["format"]); self.out_fmt = _fmt(self.cfg["audio"]["output"]["format"])
        ins = self.cfg.get("instructions") or ""
        cjk = sum(1 for ch in ins if "一" <= ch <= "鿿")
        self.lang = os.environ.get("SOPHON_LIVE_LANG") or ("zh" if cjk >= max(CJK_MIN, 0.05 * max(1, len(ins))) else "en")
        tools = [t for t in self.cfg.get("tools") or [] if isinstance(t, dict) and t.get("type", "function") == "function"]
        if self.cfg.get("tool_choice") == "none":
            tools = []
        if self.bo is not None and (tools or backend.ALL):
            tools = [backend.DELEGATE_TOOL]                     # the front only delegates; the back office holds the real tools
        if self.engine is None:
            self.engine = VllmOmniAdapter(self.args.engine, self.args.bridge)
            try:
                await self.engine.start(instructions=self._sys(direct_policy=policy == DIRECT_POLICY), voice=DEFAULT_VOICE, lang=self.lang, tools=tools, history=[])
            except Exception:  # startup failures use the same payload-free fatal boundary
                await self._fail_session(); return
            self.tasks = [asyncio.create_task(self._run_session_task(self._engine_events)),
                          asyncio.create_task(self._run_session_task(self._idle_feed))]
            self._diag.bind(native_session=getattr(self.engine, "_native_session_id", None)); self._diag.event("session_open", "terminal", "confirmed", has_tools=bool(tools), detector=VAD_KIND, control_mode="opt_in" if self._speech_enabled else "local_only", mapping="exact" if getattr(self.engine, "_native_session_id", None) else "unbound")
        else:
            old_tools = self.engine.cfg["extra_body"].get("tools")
            self.engine.cfg["extra_body"]["tools"] = tools
            ok, err = await self.engine.set_instructions(self._sys(direct_policy=policy == DIRECT_POLICY))
            if not ok:                                         # the engine kept the previous session: say so instead of session.updated
                self.engine.cfg["extra_body"]["tools"] = old_tools
                self.cfg, self.lang, self.in_fmt, self.out_fmt = before
                err = err or {}
                self._diag.event("session_update", "terminal", "rejected", reason="refusal")
                await self.error(f"session.update was not applied: {err.get('message') or 'refused by the engine'}",
                                 err.get("code") or "session_update_failed", ev.get("event_id"))
                return
        self.tool_execution_policy = policy
        await self.send({"type": "session.updated", "session": self._public_session()})

    def _sys(self, *, direct_policy=False) -> str:
        rule = ("\n\n你的回复会被直接合成为语音说出来：用自然的口语；只写要说出口的话，不要写括号说明、表情或格式符号。" if self.lang == "zh" else
                "\n\nYour reply is spoken aloud: use natural spoken language; write only the words to be spoken, no parenthetical notes, emoji or markdown.")
        tools = [t for t in self.cfg.get("tools") or [] if isinstance(t, dict)]
        if tools and self.cfg.get("tool_choice") != "none" and self.bo is not None:
            rule += backend.FRONT_RULES_EN
        elif not tools and self.bo is not None and backend.ALL:
            rule += backend.FRONT_RULES_ALL_EN
        elif direct_policy or self.tool_execution_policy == DIRECT_POLICY:
            pass  # closed server-owned fixture policy supplies its compact acknowledgment rules
        elif tools and self.cfg.get("tool_choice") != "none" and os.environ.get("SOPHON_LIVE_TOOL_RULES", "1") != "0":
            rule += TOOL_RULES_ZH if self.lang == "zh" else TOOL_RULES_EN
        return (self.cfg.get("instructions") or "") + rule

    # ------------------------------------------------------------ client events
    async def on_event(self, ev: dict) -> None:
        if self._fatal_started:
            return
        try:
            await self._dispatch_event(ev)
        except Exception:
            await self._fail_session()

    async def _dispatch_event(self, ev: dict) -> None:
        t = ev.get("type", ""); eid = ev.get("event_id")
        if self.closed:
            return await self.error("Session is closed", "invalid_value", eid)
        if t == "session.update":
            return await self.on_update(ev)
        if self._speech_enabled and t in ("response.cancel", "conversation.item.truncate"):
            return await self._speech_control_event(ev)
        item = ev.get("item")
        if t == "conversation.item.create" and isinstance(item, dict) and item.get("type") == "function_call_output":
            self._result_requested = True
            return await self._receive_output(item, ev.get("previous_item_id"), eid)
        if (t == "response.create" and not isinstance((ev.get("response") or {}).get("say"), str)
                and (self.pending_outputs or self._result_requested)):
            self._result_requested = False
            return await self._flush_outputs((ev.get("response") or {}).get("metadata"), eid)
        if self.engine is None and t not in ("session.update",):
            await self.on_update({"session": {}})             # clients may start streaming without an update
        if t == "input_audio_buffer.append":
            x, rate = decode_audio(ev.get("audio") or "", self.in_fmt)
            a = self.resample(x, rate, 16000)
            self.last_client_audio = time.monotonic()
            if self.hold is not None:                          # a non-interruptible say is playing: keep the caller's audio for later
                h = self.hold
                if h["done"] and time.monotonic() >= h.get("t_first", 0) + h.get("audio_s", 0) + 0.3:   # played to the end
                    await self._release_hold()
                else:
                    self._diag.once("input_hold", reason="non_interruptible_say", response_id=h["id"], count=len(self.held))
                    self.held.append(a); await self._ingest_audio(np.zeros_like(a), idle=True); return
            await self._ingest_audio(a)
        elif t == "input_audio_buffer.commit":
            await self.send({"type": "input_audio_buffer.committed", "previous_item_id": None, "item_id": self.user_item or _id("item")})
        elif t == "input_audio_buffer.clear":
            self.user_audio = []
            await self.send({"type": "input_audio_buffer.cleared"})
        elif t == "conversation.item.create":
            item = ev.get("item") or {}
            item = dict(item, id=item.get("id") or _id("item"), object="realtime.item", status="completed")
            await self.send({"type": "conversation.item.created", "previous_item_id": ev.get("previous_item_id"), "item": item})
            self._diag.once("input_item", reason="ignored")
        elif t == "response.create" and isinstance((ev.get("response") or {}).get("say"), str):
            await self._say(ev)
        elif t == "response.create":
            meta = (ev.get("response") or {}).get("metadata")
            if self.resp is not None and not self.resp["done"] and self.resp["audio"]:
                self.resp["closing"] = True                   # the lead-in still playing: its remaining audio stays with it
            r = await self._begin(meta)
            if r is None: return
            r["forced"] = True; self._track(r)
            r["empty_timer"] = asyncio.get_running_loop().call_later(12.0, lambda: asyncio.ensure_future(self._finish_if_empty(r)))
            # otherwise the engine answers on its own turn detection; nothing to force
        elif t == "response.cancel":
            self._diag.event("speech_control", "decision", "local_only", operation="cancel",
                             response_id=self.resp["id"] if self.resp else None, native_stop="unsupported", playback="unknown")
            if self.tool_execution_policy == DIRECT_POLICY or self._input_cancel_fence:
                try:
                    await self._cancel_input()
                finally:
                    for response in list(self._open):
                        if not response["done"]: await self._finish(response, "cancelled")
            else:
                self._invalidate_input()         # legacy local-only path
        elif t == "conversation.item.truncate":
            self._diag.event("speech_control", "decision", "local_only", operation="truncate",
                             position_source="client_claimed", position_ms=ev.get("audio_end_ms"), history="unsupported", playback="unknown")
            await self.send({"type": "conversation.item.truncated", "item_id": ev.get("item_id"), "content_index": ev.get("content_index", 0),
                             "audio_end_ms": ev.get("audio_end_ms", 0)})
        elif t in ("conversation.item.delete", "conversation.item.retrieve", "output_audio_buffer.clear"):
            pass
        else:
            await self.error(f"Unsupported event type: {t}", "unsupported_event", eid)

    def _fence_speech(self, r):
        r["speech_fenced"] = True
        erid = r.get("erid")
        if erid is not None and self._native_responses.get(erid) == r["id"]:
            self._native_responses[erid] = None
        for key in ("empty_timer", "no_audio_wait"):
            if r.get(key) is not None: r[key].cancel()

    async def _cancel_input(self):
        """Close A, discard its tail, cancel Native lifecycle, then ACK clear.

        The local fence is synchronous and precedes the input lock/transport.
        Audio, idle ticks, input.cancel and clear share ingress/write locks.
        No timeout expansion, synthetic silence, native stop or drain claim.
        """
        self._input_cancel_fence = True
        self._input_cancel_seq += 1
        self._input_output_fenced = True
        self._input_output_generation = None
        for response in self._open:
            if not response["done"]: self._fence_speech(response)
        self._invalidate_input()
        try:
            async with self._direct_audio_lock:
                if self.vad_on: await self._vad_end()
                self._invalidate_input()         # also settle/cancel ASR started by the explicit endpoint
                self.user_item = None; self.user_audio = []
                self.vad_voiced = 0; self.vad_silence = 0.0
                self._direct_candidate.clear(); self._direct_candidate_samples = 0
                self._direct_audio_rem = np.zeros(0, np.float32)
                if hasattr(self, "pre_audio"): self.pre_audio.clear()
                if hasattr(self, "sv_buf"): self.sv_buf.clear()
                if hasattr(self, "svad"): self.svad = None  # discard the detector's partial old frame too
                if self.engine is None: raise RuntimeError("native input connection is unavailable")
                await self.engine.cancel_input()
                self._direct_sent_owner = None
        except BaseException:
            self._direct_audio_failed = True
            self.user_item = None; self.user_audio = []
            self._direct_candidate.clear(); self._direct_candidate_samples = 0
            self._direct_audio_rem = np.zeros(0, np.float32)
            raise

    async def _speech_control_event(self, ev):
        """Local projection fence is not a native stop or authoritative history ACK."""
        async with self._speech_lock:
            op = "cancel" if ev["type"] == "response.cancel" else "truncate"
            r = self.resp if op == "cancel" else next((x for x in self._open if x["item_id"] == ev.get("item_id") and not x["done"]), None)
            if (r is None or r["done"] or op == "cancel" and ev.get("response_id", r["id"]) != r["id"]
                    or op == "truncate" and (type(ev.get("audio_end_ms")) is not int
                        or not 0 <= ev["audio_end_ms"] <= 3600000
                        or type(ev.get("content_index", 0)) is not int or ev.get("content_index", 0) != 0)):
                return await self.error("Speech control target/position is invalid", "invalid_value", ev.get("event_id"))
            self._fence_speech(r)                       # before any network/transport await
            if op != "cancel": self._invalidate_input()
            receipt = {"status": "unsupported"}
            try:
                if op == "cancel": await self._cancel_input()
                if self.engine is not None:
                    receipt = await self.engine.speech_control(op, r["id"], target_rid=r.get("erid"),
                        audio_end_ms=ev.get("audio_end_ms"), content_index=ev.get("content_index", 0))
            finally:
                r["native_control"] = receipt
                self._diag.event("speech_control", "receipt", receipt["status"] if receipt.get("status") in ("accepted", "fenced") else "unsupported",
                                 operation=op, response_id=r["id"], native_request=r.get("erid"), native_stop="unsupported",
                                 native_drain="unsupported", history="unsupported", playback="unknown",
                                 position_source="client_claimed" if op == "truncate" else "unknown")
                await self._finish(r, "cancelled")
            await self.send({"type": "sophon.speech_control", "response_id": r["id"], "version": 1,
                             "receipt": receipt, "local_projection": "fenced",
                             "position_source": "client_claimed" if op == "truncate" else "unknown"})
            await self.error("Local/plugin fencing is not verified native stop, drain, device playback or history truncation",
                             "unsupported", ev.get("event_id"))

    async def _say_controlled(self, ev):
        rq = ev.get("response") or {}
        text = rq.get("say")
        if (type(text) is not str or not text.strip() or len(text) > 2048
                or any(0xD800 <= ord(c) <= 0xDFFF for c in text) or len(text.encode("utf-8")) > 2048
                or rq.get("interruptible") is False):
            self._diag.once("say_control", reason="not_allowed")
            return await self.error("v1 say requires bounded text and live barge-in", "unsupported", ev.get("event_id"))
        async with self._speech_lock:
            if self.closed: return
            self._speech_transition = True
            r = None
            try:
                for previous in list(self._open):
                    if not previous["done"]:
                        self._fence_speech(previous)
                        await self._finish(previous, "cancelled")
                r = await self._begin(rq.get("metadata"))
                if r is None: return
                r.update(forced=True, say=text.strip())
                receipt = await self.engine.speech_say(text.strip(), r["id"])
                if type(receipt.get("generation")) is int:
                    self._speech_floor = max(self._speech_floor, receipt["generation"])
                if self.closed or r["done"]: return
                r["native_control"] = receipt
                self._diag.event("say_control", "receipt", "accepted" if receipt["status"] == "accepted" else "unsupported",
                                 response_id=r["id"], generation=receipt.get("generation"), native_stop="unsupported", playback="unknown")
                if receipt["status"] != "accepted":
                    self._fence_speech(r)
                    await self._finish(r, "failed")
                    return await self.error("Native speech control v1 is unnegotiated, unavailable or unsupported", "unsupported", ev.get("event_id"))
                r["speech_generation"] = receipt["generation"]
                await self.send({"type": "sophon.speech_control", "version": 1, "response_id": r["id"], "receipt": receipt})
                r["empty_timer"] = asyncio.get_running_loop().call_later(30.0, lambda: asyncio.ensure_future(self._finish_if_empty(r)))
            except asyncio.CancelledError:
                if r is not None: self._fence_speech(r)
                raise
            finally:
                self._speech_transition = False

    # ------------------------------------------------------------ say: speak given text verbatim (extension)
    async def _say(self, ev: dict) -> None:
        """response.create {"response": {"say": "...", "interruptible": true}}: the session voice speaks exactly this text, and it
        becomes part of the conversation history. interruptible=false: until it has been spoken, the caller's audio is held back
        (not heard by the model, so no barge-in) and delivered right after."""
        if self._speech_enabled:
            return await self._say_controlled(ev)
        rq = ev.get("response") or {}
        text = rq["say"].strip()
        if not text:
            return await self.error("response.say is empty", "invalid_value", ev.get("event_id"), "response.say")
        if self.resp is not None and not self.resp["done"] and self.resp["audio"]:
            self.resp["closing"] = True
        r = await self._begin(rq.get("metadata"))
        if r is None: return
        r["forced"] = True; r["say"] = text; self._track(r)
        if rq.get("interruptible") is False:
            self.hold = r
        if not await self.engine.say(text):
            self.hold = None
            await self._finish(r, "failed")
            return await self.error("this engine does not support response.say (needs the Flash / Tag / E2E plugin 1.6.0+)", "unsupported", ev.get("event_id"))
        r["empty_timer"] = asyncio.get_running_loop().call_later(60.0, lambda: asyncio.ensure_future(self._finish_if_empty(r)))
        self._diag.event("say", "receipt", "accepted", response_id=r["id"], text_chars=len(text), interruptible=rq.get("interruptible", True))

    async def _release_hold(self) -> None:
        held, self.held, self.hold = self.held, [], None
        self._diag.event("input_hold", "terminal", "released", count=len(held))
        if self.tool_execution_policy == DIRECT_POLICY:
            if held: await self._ingest_audio(np.concatenate(held))
        else:
            for a in held:
                await self._vad(a); await self.engine.send_audio(a)

    def _roll_direct_candidate(self) -> None:
        """Evict oldest unresolved source samples; never send them to Native.

        Trim samples rather than whole frames: 32000 is not divisible by the
        Silero frame size. The accepted-onset frame is included in this bound.
        """
        excess = self._direct_candidate_samples - _DIRECT_PREROLL_SAMPLES
        if excess <= 0:
            return
        remaining = excess
        rms_min, rms_max = float("inf"), 0.0
        while remaining:
            oldest = self._direct_candidate[0]
            count = min(remaining, oldest.size)
            rms = float(np.sqrt(np.mean(oldest[:count] ** 2)))
            rms_min, rms_max = min(rms_min, rms), max(rms_max, rms)
            if count == oldest.size:
                self._direct_candidate.pop(0)
            else:
                self._direct_candidate[0] = oldest[count:].copy()
            remaining -= count
        self._direct_candidate_samples -= excess
        self._direct_evicted_samples += excess
        self._direct_eviction_events += 1
        self._direct_eviction_pending_samples += excess
        self._direct_eviction_rms_min = min(self._direct_eviction_rms_min, rms_min) if self._direct_eviction_rms_min is not None else rms_min
        self._direct_eviction_rms_max = max(self._direct_eviction_rms_max, rms_max) if self._direct_eviction_rms_max is not None else rms_max
        now_ns = time.monotonic_ns()
        previous = self._direct_eviction_logged_at_ns
        if previous is not None and now_ns - previous < _PREROLL_LOG_INTERVAL_NS:
            return
        # Private, fixed-key v1 record through the EXISTING logger. sophon.log.v1
        # intentionally cannot carry RMS/eviction names; do not fake probability
        # fields or silently omit them. No payload, new sink or public wire field.
        # mono_ms observes AFTER eviction on this process clock, not audio time.
        # RMS extrema summarize evicted slices since the previous record; the
        # adaptive energy threshold is a snapshot at this observation. Neither
        # establishes actual ambient noise versus quiet speech. Counters are not
        # sample coordinates or evidence of playback/Native consumption.
        detector = getattr(self, "_vad_detector", "unknown")
        record = dict(schema="sophon.realtime.preroll_eviction.v1", event="preroll_evicted",
            ts_utc=datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            mono_ms=round(now_ns / 1_000_000, 3), clock_domain="backend_monotonic",
            clock_origin=_PREROLL_CLOCK_ORIGIN, gateway_session=self.id, session_id="unbound",
            turn_id="unbound", generation_id="unbound", delivery_id="unbound",
            input_item_id="unbound", trace_complete=False,
            sample_domain="gateway_input_source", sample_rate_hz=16000,
            capacity_samples=_DIRECT_PREROLL_SAMPLES, buffered_samples=self._direct_candidate_samples,
            evicted_samples=self._direct_eviction_pending_samples,
            evicted_samples_total=self._direct_evicted_samples,
            eviction_events_total=self._direct_eviction_events,
            evicted_rms_min=self._direct_eviction_rms_min, evicted_rms_max=self._direct_eviction_rms_max,
            detector=detector,
            gateway_energy_threshold_rms=getattr(self, "_thr", None) if detector == "energy" else None,
            gateway_silero_on_probability=VAD_ON_P if detector == "silero" else None,
            signal_interpretation="rms_not_speech_classification")
        try:
            log.info(json.dumps(record, ensure_ascii=True, allow_nan=False, separators=(",", ":")))
        except Exception:
            pass  # diagnostic sinks must never disconnect an otherwise usable session
        self._direct_eviction_logged_at_ns = now_ns
        self._direct_eviction_pending_samples = 0
        self._direct_eviction_rms_min = self._direct_eviction_rms_max = None

    async def _ingest_audio(self, a: np.ndarray, *, idle=False) -> None:
        """Direct-only ordered VAD/native ingress. Hold candidate onset until _user
        allocates its real ID, never forwarding B's first frames under A's owner.
        Sub-frame remainders survive client chunks and idle ticks. No DSP/VAD
        thresholds change; unresolved onset retains only the newest 32000 samples.
        """
        if self.tool_execution_policy != DIRECT_POLICY and not self._input_cancel_fence:
            if not idle: await self._vad(a)
            await self.engine.send_audio(a)
            return
        cancel_seq = self._input_cancel_seq
        async with self._direct_audio_lock:
            if cancel_seq != self._input_cancel_seq: return
            if self._direct_audio_failed or self.closed:
                raise RuntimeError("direct input ingress is closed or unconfirmed")
            try:
                if self._direct_frame_samples is None:
                    self._direct_frame_samples = 512 if VAD_KIND == "silero" and _silero() is not None else 320
                n = self._direct_frame_samples
                x = np.concatenate([self._direct_audio_rem, a]) if self._direct_audio_rem.size else a
                end = x.size // n * n
                self._direct_audio_rem = x[end:].copy()
                for offset in range(0, end, n):
                    if cancel_seq != self._input_cancel_seq: return
                    if self._direct_audio_failed or self.closed:
                        raise RuntimeError("direct input ingress is closed or unconfirmed")
                    frame = x[offset:offset + n]
                    was_on = self.vad_on
                    await self._vad(frame)
                    if cancel_seq != self._input_cancel_seq: return
                    # Tag's energy VAD has a fixed lower floor of 0.012,
                    # below the gateway's speech-start classifier. A soft onset
                    # can otherwise leave here under A/None and poison Tag's
                    # voiced preroll before B's real metadata latch. Hold such
                    # source samples at THIS pre-send boundary too. Peak is a
                    # conservative test across both 320/512-sample framing; it
                    # does not change either VAD or allocate an input identity.
                    potential_native_voice = np.any(np.abs(frame) > 0.012)
                    if not was_on:
                        if self.vad_on or self.vad_voiced > 0 or potential_native_voice:
                            self._direct_candidate.append(frame.copy())
                            self._direct_candidate_samples += n
                            self._roll_direct_candidate()
                            if not self.vad_on:
                                continue
                            # Only accepted Gateway onset allocates the NEW owner.
                            # Include this frame in the cap before its existing
                            # adapter send_audio ownership/ACK barrier is awaited.
                            frame = np.concatenate(self._direct_candidate)
                        # A rejected candidate is discarded, NEVER forwarded
                        # under None/A. Only this non-candidate quiet frame may
                        # continue under the unchanged prior owner.
                        self._direct_candidate.clear(); self._direct_candidate_samples = 0
                    if self.closed: raise RuntimeError("direct input ingress is closed")
                    if idle and self.user_item == self._direct_sent_owner:
                        # Default means no owner change, not clear. The adapter's
                        # write lock also orders idle silence behind active latches.
                        await self.engine.send_audio(frame)
                    else:
                        if self._input_cancel_fence and self.user_item != self._direct_sent_owner:
                            self._input_output_fenced = True
                            self._input_output_generation = None
                        await self.engine.send_audio(frame, input_item_id=self.user_item)
                        self._direct_sent_owner = self.user_item
                        if self._input_cancel_fence and self.user_item is not None:
                            self._input_output_generation = self.engine.input_generation
                            self._input_output_fenced = False
            except BaseException:
                self._direct_audio_failed = True
                if self._input_cancel_fence: self._input_output_fenced = True
                self._direct_candidate.clear(); self._direct_candidate_samples = 0
                self._direct_audio_rem = np.zeros(0, np.float32)
                self._invalidate_input()
                raise

    # ------------------------------------------------------------ input VAD + transcription
    async def _vad(self, a: np.ndarray) -> None:
        if VAD_KIND == "silero":
            sess = _silero()
            if sess is not None:
                return await self._vad_silero(a, sess)
        return await self._vad_energy(a)

    async def _vad_silero(self, a: np.ndarray, sess) -> None:
        self._vad_detector = "silero"
        if getattr(self, "svad", None) is None:
            self.svad = SileroVAD(sess); self.sv_buf = []
        self.sv_buf.append(a)
        if self.vad_on:
            self.user_audio.append(a)
        for p in self.svad.feed(a):
            self.in_ms += 32
            if p >= VAD_ON_P:
                voice_at = self._timing.sample() if self._timing is not None else None
                self.vad_voiced += 32; self.vad_silence = 0.0
                if not self.vad_on and self.vad_voiced >= VAD_START_MS:
                    self.vad_on = True; self._user(); self.speech_t0 = self.in_ms - self.vad_voiced
                    self.user_audio = [np.concatenate(self.sv_buf[-20:])]
                    self._diag.event("vad_start", detector="silero", threshold=VAD_ON_P, speech_ms=self.vad_voiced,
                                     input_item=self.user_item, response_id=self.resp["id"] if self.resp else None)
                    await self.send({"type": "input_audio_buffer.speech_started", "audio_start_ms": int(self.speech_t0), "item_id": self.user_item})
                self._last_voice(voice_at)
            elif p < VAD_OFF_P or not self.vad_on:
                self.vad_voiced = 0
                if self.vad_on:
                    self.vad_silence += 32
                    if self.vad_silence >= VAD_STOP_MS:
                        await self._vad_end()
        self.sv_buf = self.sv_buf[-20:]

    async def _vad_end(self) -> None:
        endpoint_at = self._timing.sample() if self._timing is not None else None
        self._diag.event("vad_stop", detector=getattr(self, "_vad_detector", "energy"),
                         silence_ms=self.vad_silence, input_item=self.user_item)
        self.vad_on = False
        item = self.user_item
        self._cut_user(endpoint_kind=getattr(self, '_vad_detector', 'energy'), observed_at=endpoint_at)  # before transport awaits
        await self.send({"type": "input_audio_buffer.speech_stopped", "audio_end_ms": int(self.in_ms - self.vad_silence), "item_id": item})
        await self.send({"type": "input_audio_buffer.committed", "previous_item_id": None, "item_id": item})
        await self.send({"type": "conversation.item.created", "previous_item_id": None, "item": {
            "id": item, "object": "realtime.item", "type": "message", "role": "user", "status": "completed",
            "content": [{"type": "input_audio", "transcript": None}]}})

    async def _vad_energy(self, a: np.ndarray) -> None:
        self._vad_detector = "energy"
        n = 320
        if a.size:
            st = getattr(self, "_lvl", None)
            if st is None: st = self._lvl = []
            st.append(float(np.sqrt((a ** 2).mean())))
            if len(st) >= 500:
                q = np.percentile(st, [10, 50, 90]); self._lvl = []
                self._diag.event("input_level", debug=True, detector="energy", audio_samples=a.size)
        for i in range(0, a.size - n + 1, n):
            fr = a[i:i + n]; rms = float(np.sqrt((fr ** 2).mean()))
            self.in_ms += 20
            h = getattr(self, "_rms5", None)
            if h is None:
                from collections import deque
                h = self._rms5 = deque(maxlen=250)
            h.append(rms)
            if len(h) % 10 == 0 or not hasattr(self, "_thr"):
                self._thr = max(VAD_RMS, float(np.percentile(h, 20)) * VAD_K)
            if self.vad_on:
                self.user_audio.append(fr)
            else:
                pa = getattr(self, "pre_audio", None)
                if pa is None: pa = self.pre_audio = []
                pa.append(fr); del pa[:-25]
            if rms > self._thr:
                voice_at = self._timing.sample() if self._timing is not None else None
                self.vad_voiced += 1; self.vad_silence = 0.0
                if not self.vad_on and self.vad_voiced * 20 >= VAD_E_START_MS:
                    self.vad_on = True; self._user(); self.speech_t0 = self.in_ms - self.vad_voiced * 20
                    self.user_audio = list(getattr(self, "pre_audio", [])) + [fr]
                    await self.send({"type": "input_audio_buffer.speech_started", "audio_start_ms": int(self.speech_t0), "item_id": self.user_item})
                    self._diag.event("vad_start", detector="energy", threshold=self._thr, speech_ms=self.vad_voiced * 20, input_item=self.user_item, response_id=self.resp["id"] if self.resp else None)
                self._last_voice(voice_at)
            else:
                self.vad_voiced = max(0, self.vad_voiced - 2)          # tolerate short dips inside a word
                if self.vad_on:
                    self.vad_silence += 20
                    if self.vad_silence >= VAD_E_STOP_MS:
                        self._diag.event("vad_buffer", debug=True, count=len(self.user_audio))
                        await self._vad_end()

    def _invalidate_input(self, *, retain_asr: bool = False) -> None:
        self._generation += 1                  # invalidate tool ownership even when prior ASR finishes
        if self.tool_execution_policy == DIRECT_POLICY:
            # Retire delivery only, not execution tombstones/unknown outcomes.
            # A failed older result must not poison later input's flush queue.
            self.pending_outputs.clear()

        while not self._tool_queue.empty():
            self._tool_queue.get_nowait(); self._tool_queue.task_done()
        if self._guard_task is not None and not self._delegating:
            self._guard_task.cancel()
        if not retain_asr:
            for task in self.asr_tasks:
                if not task.done(): task.cancel()
        for record in self._inputs.values():
            task = record.get("task")
            if retain_asr and task is not None and not task.done():
                continue  # its original input remains pending until ASR/publication settles
            if record.get("ready") is not None and not record["ready"].is_set():
                self._settle_input(record)

    def _user(self, item=None) -> str:
        """Own an input at VAD start, not at transcript completion or VAD stop."""
        # Natural continuation must not cancel a read-only ASR already owned
        # by an earlier segment. Its input ID stays distinct; stale tool work
        # is still fenced by the new generation. Cancel/close keep hard cleanup.
        self._invalidate_input(retain_asr=True)
        self._turn += 1
        self.user_item = item or _id("item")
        self._inputs[self.user_item] = {"turn": self._turn, "generation": self._generation,
                                       "status": "pending", "text": None, "task": None,
                                       "endpoint": asyncio.Event(), "ready": asyncio.Event()}
        self._timing_emit('input_speech_started', input_item_id=self.user_item)
        while len(self._inputs) > 256:
            self._settle_input(self._inputs.pop(next(iter(self._inputs))))
        return self.user_item

    def _settle_input(self, record: dict) -> None:
        # Readiness includes successful transcript delivery when enabled, not
        # just recognition. Pending inputs settle unavailable on every exit.
        if record["status"] == "pending": record["status"] = "unavailable"
        if record.get("endpoint") is not None: record["endpoint"].set()
        if record.get("ready") is not None: record["ready"].set()

    def _cut_user(self, a=None, *, endpoint_kind='explicit_cut', observed_at=None):
        item = self.user_item
        record = self._inputs.get(item)
        if record is None or record["task"] is not None or record["status"] != "pending":
            return None
        # Detection/cut timestamp, NOT linguistic speech end. Preserve raw ns
        # before publication/ASR scheduling, including signed early-audio overlap.
        if self._timing is not None:
            endpoint_at = record['endpoint_at'] = observed_at if observed_at is not None else self._timing.sample()
            first = record.get('first_public_audio_at')
            if record.get('last_voice_at') is not None:
                self._timing_emit('input_last_voice_observed', input_item_id=item,
                    observed_at=record['last_voice_at'], detector=endpoint_kind)
            self._timing_emit('input_endpoint_detected', observed_at=endpoint_at, input_item_id=item,
                detector=endpoint_kind, gateway_endpoint_to_first_public_audio_send_ms=(
                    round((first[1] - endpoint_at[1]) / 1_000_000, 3) if first is not None else None))
        # Endpoint belongs to this input, including every no-ASR/capacity exit.
        record["endpoint"].set()
        a = a if a is not None else (np.concatenate(self.user_audio) if self.user_audio else np.zeros(0, np.float32))
        self.user_audio = []
        self.asr_tasks = [t for t in self.asr_tasks if not t.done()]
        if self.closed or self.asr is None or len(self.asr_tasks) >= 2 or len(self._asr_workers) >= 2:
            self._settle_input(record)
            self._timing_emit('asr_unavailable', input_item_id=item)
            return None
        if self._timing is not None:
            record['asr_enqueued_at'] = self._timing.sample()
            self._timing_emit('asr_enqueued', observed_at=record['asr_enqueued_at'], input_item_id=item)
        task = asyncio.create_task(self._asr(a, item))
        record["task"] = task
        # A task cancelled before its first step never enters _asr's finally.
        task.add_done_callback(lambda _: self._settle_input(record))
        self.asr_tasks.append(task)
        return task

    def _asr_done(self, future) -> None:
        # Cancelling an await cannot stop a Python worker thread. Keep the lock
        # until that exact worker returns, including after session cancellation.
        self.asr_lock.release()
        self._asr_workers.discard(future)
        if not future.cancelled(): future.exception()          # consume failure, never log its payload

    def _timed_asr(self, a, item, record, loop):
        # The EXISTING worker owns these raw samples; event-loop callbacks own
        # journal publication. No payload, extra worker or resource lock owner.
        from functools import partial
        started = self._timing.sample()
        queued = record.get('asr_enqueued_at')
        loop.call_soon_threadsafe(partial(self._timing_emit, 'asr_worker_started', observed_at=started,
            input_item_id=item, asr_queue_delay_ms=(round((started[1] - queued[1]) / 1_000_000, 3)
                if queued is not None else None)))
        status = 'failed'
        try:
            value = self.asr(a)
            status = 'completed'
            return value
        finally:
            returned = self._timing.sample()
            loop.call_soon_threadsafe(partial(self._timing_emit, 'asr_worker_returned', observed_at=returned,
                input_item_id=item, asr_status=status,
                asr_worker_duration_ms=round((returned[1] - started[1]) / 1_000_000, 3)))

    async def _asr(self, a: np.ndarray, item: str) -> None:
        record = self._inputs.get(item)
        if record is None:
            return
        try:
            if self.closed or record["status"] != "pending" or a.size < 3200:
                return
            await self.asr_lock.acquire()
            if (self.closed or asyncio.current_task().cancelling() or
                    self._inputs.get(item) is not record or record["status"] != "pending"):
                self.asr_lock.release()
                return
            try:
                self._diag.event("asr_request", "start", "attempt", debug=True, input_item=item, model_role="asr", audio_samples=a.size, rate=16000)
                loop = asyncio.get_running_loop()
                if self._timing is None:
                    future = loop.run_in_executor(None, self.asr, a)
                else:
                    future = loop.run_in_executor(None, self._timed_asr, a, item, record, loop)
            except BaseException:
                self.asr_lock.release()
                raise
            self._asr_workers.add(future)
            future.add_done_callback(self._asr_done)
            text = await asyncio.shield(future)
            result_at = self._timing.sample() if self._timing is not None else None
            self._timing_emit('asr_result_observed', observed_at=result_at, input_item_id=item)
            if self.closed or asyncio.current_task().cancelling() or self._inputs.get(item) is not record:
                self._diag.event("asr_request", "terminal", "ignored", input_item=item, model_role="asr", reason="not_current")
                return
            text = text.strip() if isinstance(text, str) else ""
            self._diag.event("asr_request", "terminal", "completed", input_item=item, text_chars=len(text), model_role="asr")
            if self.cfg["audio"]["input"].get("transcription"):
                await self.send({"type": "conversation.item.input_audio_transcription.completed", "item_id": item,
                                 "content_index": 0, "transcript": text})
                if not self.closed and self._timing is not None:
                    published = self._timing.sample()
                    self._timing_emit('asr_transcript_published', observed_at=published, input_item_id=item,
                        asr_result_to_publication_ms=round((published[1] - result_at[1]) / 1_000_000, 3))
            if self.closed or asyncio.current_task().cancelling() or self._inputs.get(item) is not record:
                return
            record["text"] = text or None
            record["status"] = "available" if text else "unavailable"
            self.heard = [r["text"] for r in self._inputs.values() if r["text"]]
            if text and self.bo is not None and item == self.user_item:
                self.bo.add("caller", text)
        except asyncio.CancelledError:
            self._timing_emit('asr_cancelled', input_item_id=item)
            self._diag.event("asr_request", "terminal", "cancelled", input_item=item, model_role="asr", native_stop="unverified")
            raise
        except Exception:  # resource errors carry neither query evidence nor raw diagnostics
            self._timing_emit('asr_failed', input_item_id=item)
            self._diag.event("asr_request", "terminal", "failed", model_role="asr", input_item=item, reason="unavailable")
        finally:
            self._settle_input(record)

    async def _idle_feed(self) -> None:
        z = np.zeros(1600, np.float32)
        while not self.closed:
            await asyncio.sleep(0.1)
            if time.monotonic() - self.last_client_audio > 0.3:
                await self._ingest_audio(z, idle=True)

    # ------------------------------------------------------------ responses
    async def _begin(self, metadata=None, erid=None) -> dict | None:
        if self.closed or self._input_output_fenced:
            return None
        r = {"id": _id("resp"), "item_id": _id("item"), "text": "", "calls": [], "audio": False, "done": False, "t0": time.monotonic(),
             "metadata": metadata, "erid": erid, "_owner": (self._generation, self._turn, self.user_item)}
        if erid is not None and not self._bind_native(r, erid):
            return None
        r["_log"] = Output(self._diag, operation="gateway_send", response_id=r["id"], native_request=erid, mapping="exact" if erid else "local_owner")
        self.resp = r
        self._track(r)                        # own the response before transport can yield
        await self.send({"type": "response.created", "response": {"id": r["id"], "object": "realtime.response", "status": "in_progress",
                                                                  "status_details": None, "output": [], "conversation_id": "conv_" + self.id[5:],
                                                                  "output_modalities": self.cfg.get("output_modalities", ["audio"]),
                                                                  "metadata": metadata}})
        return r

    async def _begin_message(self, r: dict) -> None:
        if self.closed or r["done"] or r["audio"]:
            return
        r["audio"] = True
        item = {"id": r["item_id"], "object": "realtime.item", "type": "message", "role": "assistant", "status": "in_progress", "content": []}
        if self.closed or r["done"]:
            return
        await self.send({"type": "response.output_item.added", "response_id": r["id"], "output_index": 0, "item": item})
        if self.closed or r["done"]:
            return
        await self.send({"type": "conversation.item.added", "previous_item_id": None, "item": item})
        if self.closed or r["done"]:
            return
        await self.send({"type": "conversation.item.created", "previous_item_id": None, "item": item})
        if self.closed or r["done"]:
            return
        await self.send({"type": "response.content_part.added", "response_id": r["id"], "item_id": r["item_id"], "output_index": 0,
                         "content_index": 0, "part": {"type": "audio", "transcript": ""}})

    async def _finish(self, r: dict, status: str = "completed") -> None:
        if r["done"]:
            return
        r["done"] = True
        erid = r.get("erid")
        if erid is not None and self._native_responses.get(erid) == r["id"]:
            self._native_responses[erid] = None  # retire before any terminal transport await
        self._open = [x for x in self._open if not x["done"]]
        for key in ("empty_timer", "no_audio_wait"):
            if r.get(key) is not None: r[key].cancel()
        if self.bo is not None and r.get("text"): self.bo.add("front", r["text"])
        output = []
        if r["audio"]:
            base = {"response_id": r["id"], "item_id": r["item_id"], "output_index": 0, "content_index": 0}
            await self.send({"type": "response.output_audio.done", **base})
            await self.send({"type": "response.output_audio_transcript.done", **base, "transcript": r["text"]})
            await self.send({"type": "response.content_part.done", **base, "part": {"type": "audio", "transcript": r["text"]}})
            item = {"id": r["item_id"], "object": "realtime.item", "type": "message", "role": "assistant", "status": status if status != "cancelled" else "incomplete",
                    "content": [{"type": "output_audio", "transcript": r["text"]}]}
            await self.send({"type": "response.output_item.done", "response_id": r["id"], "output_index": 0, "item": item})
            await self.send({"type": "conversation.item.done", "previous_item_id": None, "item": item})
            output.append(item)
        output += r["calls"]
        await self.send({"type": "response.done", "response": {
            "id": r["id"], "object": "realtime.response", "status": status, "status_details": ({"type": status, "native_control": r["native_control"]} if r.get("native_control") is not None
                               else {"type": status} if status != "completed" else None),
            "output": output, "conversation_id": "conv_" + self.id[5:], "output_modalities": self.cfg.get("output_modalities", ["audio"]),
            "metadata": r.get("metadata"), "usage": {"total_tokens": 0, "input_tokens": 0, "output_tokens": 0, "input_token_details": {"text_tokens": 0, "audio_tokens": 0, "cached_tokens": 0},
                      "output_token_details": {"text_tokens": 0, "audio_tokens": 0}}}})
        if r.get("_log") is not None: r["_log"].finish("disconnected" if self.closed else status)
        if self.resp is r:
            self.resp = None

    async def _finish_if_empty(self, r: dict) -> None:
        if not self.closed and not r["done"] and not r["audio"] and not r["calls"]:
            await self._finish(r, "failed" if r.get("tool_results") else "completed")

    def _validate_tool_call(self, e: dict) -> tuple[dict | None, str | None]:
        """Validate effective name binding and a bounded subset of JSON Schema.

        Types/properties/required/items/enum/additionalProperties are checked;
        advanced schema keywords are not a full JSON Schema/business authority.
        The loaded adapter advertisement wins over a pending cfg update.
        """
        cfg = getattr(self.engine, "cfg", None)
        extra = cfg.get("extra_body") if isinstance(cfg, dict) else None
        if isinstance(extra, dict) and "tools" in extra:
            tools = extra["tools"]
        else:
            tools = [t for t in self.cfg.get("tools") or []
                     if isinstance(t, dict) and t.get("type", "function") == "function"]
            if self.cfg.get("tool_choice") == "none":
                tools = []
            if self.bo is not None and (tools or backend.ALL):
                tools = [backend.DELEGATE_TOOL]                 # same selection as on_update
        name = e.get("name")
        if not isinstance(name, str) or not name or name != name.strip():
            return None, "name"
        matches = []
        for t in tools if isinstance(tools, list) else []:
            if not isinstance(t, dict) or t.get("type", "function") != "function":
                continue
            f = t["function"] if isinstance(t.get("function"), dict) else t
            if f.get("name") == name:
                matches.append(f)
        if len(matches) != 1:                                  # empty/ambiguous binding is not permission
            return None, "name"

        def unique(pairs):
            obj = {}
            for key, value in pairs:
                if key in obj:
                    raise ValueError("duplicate JSON key")
                obj[key] = value
            return obj

        def invalid_constant(value):
            raise ValueError("nonfinite JSON number")

        args = e.get("arguments")
        try:
            if isinstance(args, str):
                if len(args.encode("utf-8")) > 65536:
                    return None, "arguments"
                args = json.loads(args, object_pairs_hook=unique, parse_constant=invalid_constant)
            if not isinstance(args, dict):
                return None, "arguments"
            nodes = 0

            def json_value(value, depth=0):
                nonlocal nodes
                nodes += 1
                if nodes > 256 or depth > 16:
                    return False
                if isinstance(value, dict):
                    return all(type(k) is str and json_value(v, depth+1) for k, v in value.items())
                if isinstance(value, list):
                    return all(json_value(v, depth+1) for v in value)
                return (value is None or type(value) in (str, bool, int)
                        or type(value) is float and -float("inf") < value < float("inf"))

            if not json_value(args) or len(json.dumps(args, ensure_ascii=False, allow_nan=False).encode("utf-8")) > 65536:
                return None, "arguments"
            schema_nodes = 0

            def json_equal(left, right):
                # JSON numbers compare numerically, but true is never the number 1.
                if type(left) in (int, float) and type(right) in (int, float):
                    return left == right
                if type(left) is not type(right):
                    return False
                if isinstance(left, dict):
                    return left.keys() == right.keys() and all(json_equal(v, right[k]) for k, v in left.items())
                if isinstance(left, list):
                    return len(left) == len(right) and all(json_equal(a, b) for a, b in zip(left, right))
                return left == right

            def conforms(value, schema, depth=0):
                nonlocal schema_nodes
                schema_nodes += 1
                if schema_nodes > 256 or depth > 16 or not isinstance(schema, dict):
                    return False
                types = schema.get("type", [])
                types = [types] if isinstance(types, str) else types
                predicates = {"object": isinstance(value, dict), "array": isinstance(value, list),
                              "string": type(value) is str, "boolean": type(value) is bool,
                              "null": value is None, "number": type(value) in (int, float),
                              "integer": type(value) is int or type(value) is float and value.is_integer()}
                if (not isinstance(types, list) or any(type(t) is not str or t not in predicates for t in types)
                        or "type" in schema and not types or types and not any(predicates[t] for t in types)):
                    return False
                if "enum" in schema:
                    enum = schema["enum"]
                    if not isinstance(enum, list) or not enum or len(enum) > 256:
                        return False
                    json.dumps(enum, allow_nan=False)          # enum members must themselves be JSON values
                    if not any(json_equal(value, v) for v in enum):
                        return False
                props, required = schema.get("properties", {}), schema.get("required", [])
                additional = schema.get("additionalProperties", True)
                if (not isinstance(props, dict) or not isinstance(required, list)
                        or any(type(k) is not str for k in required)
                        or not (type(additional) is bool or isinstance(additional, dict))):
                    return False
                if isinstance(value, dict):
                    if any(k not in value for k in required):
                        return False
                    for key, item in value.items():
                        if key in props:
                            if not conforms(item, props[key], depth+1):
                                return False
                        elif additional is False or isinstance(additional, dict) and not conforms(item, additional, depth+1):
                            return False
                if "items" in schema:
                    if not isinstance(schema["items"], dict):
                        return False
                    if isinstance(value, list) and not all(conforms(v, schema["items"], depth+1) for v in value):
                        return False
                return True

            if not conforms(args, matches[0].get("parameters", {"type": "object"})):
                return None, "schema"
        except (TypeError, ValueError, RecursionError, OverflowError):
            return None, "arguments"
        return args, None

    def _tool_current(self, e: dict) -> bool:
        return (not self.closed and not asyncio.current_task().cancelling()
                and e.get("_owner", (self._generation, self._turn, self.user_item))
                == (self._generation, self._turn, self.user_item))

    def _queue_tool(self, e: dict) -> None:
        cid = e.get("call_id")
        if (self.closed or type(cid) is not str or not cid or cid != cid.strip()
                or cid in self.calls or cid in self._tool_ids):
            self._diag.once("tool_proposal", reason="duplicate" if type(cid) is str and (cid in self.calls or cid in self._tool_ids) else "malformed", call_id=cid)
            return
        if len(self._tool_ids) >= 256:
            self._diag.once("tool_proposal", reason="capacity")
            return                              # no unbounded identity/task/feedback flood
        self._tool_ids.add(cid)                  # dedup while guard pending or queue full
        if self._tool_queue.full():
            self._diag.once("tool_proposal", reason="queue_full", call_id=cid, queue_size=self._tool_queue.qsize())
            return
        try:
            event = copy.deepcopy({k: e[k] for k in ("name", "arguments", "call_id", "rid", "input_item_id") if k in e})
        except (TypeError, ValueError, RecursionError):
            self._diag.once("tool_proposal", reason="snapshot_unavailable", call_id=cid)
            return
        event["_queued"] = True
        owner = (self._generation, self._turn, self.user_item)
        if self.tool_execution_policy == DIRECT_POLICY:
            # A bridge proposal's source must be explicit. Arrival during the
            # current input is not proof it originated there; rid may also be
            # unknown until output arrives. The installed unscoped bridge is
            # deliberately ineligible until its producer contract is extended.
            item = event.get('input_item_id')
            record = self._inputs.get(item) if isinstance(item, str) else None
            if record is None:
                self._diag.once('tool_proposal', reason='unbound', call_id=cid)
                return
            owner = (record['generation'], record['turn'], item)
        event["_owner"] = owner
        self._tool_queue.put_nowait(event)
        if self._tool_worker_task is None or self._tool_worker_task.done():
            self.tasks = [t for t in self.tasks if not t.done()]
            self._tool_worker_task = asyncio.create_task(self._tool_worker())
            self.tasks.append(self._tool_worker_task)

    async def _tool_worker(self) -> None:
        while not self.closed:
            event = await self._tool_queue.get()
            try:
                if not self._tool_current(event):
                    self._diag.once("tool_proposal", reason="superseded", call_id=event.get("call_id"))
                    continue
                self._guard_task = asyncio.create_task(self._process_tool(event))
                try:
                    await self._guard_task
                except asyncio.CancelledError:
                    if self.closed or asyncio.current_task().cancelling():
                        raise
                    # Drain the superseded child before the next job. No two
                    # concurrent business publication owners.
                except Exception:
                    self._diag.once("tool_proposal", reason="unavailable", call_id=event.get("call_id"))
            finally:
                self._guard_task = None
                self._tool_queue.task_done()

    async def _process_tool(self, e: dict) -> None:
        if self.bo is not None and e.get("name") == "delegate":
            # Preserve optional legacy delegate-before-guard behavior, not a
            # claim of complete BackOffice/business argument validation.
            self._delegating = True
            try:
                await self._delegate(e)
            finally:
                self._delegating = False
            return
        try:
            # Total proposal cap includes a stuck endpoint, readiness and transport.
            async with asyncio.timeout(15):
                if await self._guard(e) or not self._tool_current(e):
                    return
                await self._call(e)
        except TimeoutError:
            if self._tool_current(e):
                await self._query_timeout(e.get("_wait_stage", "tool_proposal_timeout"))

    async def _query_timeout(self, code):
        # Fixed wire codes let the application record the actual recognition
        # boundary with its own dual clock; no logger allowlist migration.
        # A deadline notice is best-effort cleanup, not a new work budget. Never
        # leave the single proposal worker stuck on a disconnected/blocked peer.
        try:
            async with asyncio.timeout(1):
                await self.error("Tool proposal deadline expired; no automatic retry.", code)
        except TimeoutError:
            pass

    async def _guard(self, e: dict) -> bool:
        """True always rejects; the finite correction budget is never permission.

        This is a proposal filter, not customer consent or business authority.
        UNKNOWN_TOOL=0 suppresses name feedback only; GROUND=0 disables only
        semantic grounding. Neither switch bypasses binding/JSON/type checks.
        """
        e.setdefault("_owner", (self._generation, self._turn, self.user_item))
        if not self._tool_current(e):
            self._diag.once("guard", reason="superseded", call_id=e.get("call_id"))
            return True
        args, reason = self._validate_tool_call(e)
        msg = None
        if reason is not None:
            if reason != "name" or os.environ.get("SOPHON_LIVE_UNKNOWN_TOOL", "1") != "0":
                msg = ("NOT EXECUTED. The tool name, object arguments or declared parameter types are invalid. "
                       "Use only the advertised tools and their parameter contract; do not guess a tool or missing values.")
        else:
            e["arguments"] = args                              # strict single object-string decode, never a fallback {}
            if self.tool_execution_policy == DIRECT_POLICY:
                # No endpoint/ASR/grounding awaits for this exact closed fixture.
                # Loaded advertisement and captured input owner are still mandatory.
                engine_cfg = getattr(self.engine, 'cfg', None)
                extra = engine_cfg.get('extra_body') if isinstance(engine_cfg, dict) else None
                loaded = extra.get('tools') if isinstance(extra, dict) else None
                record = self._inputs.get(e['_owner'][2])
                return not (is_direct_contract(loaded) and is_direct_action(e['name'], args)
                    and record is not None and record['generation'] == self._generation
                    and e['_owner'][2] == self.user_item and self._tool_current(e))
            record = self._inputs.get(e["_owner"][2])
            ready = record.get("ready") if record else None
            pend = ([record["task"]] if record and record["task"] is not None and not record["task"].done()
                    else [t for t in self.asr_tasks if not t.done()] if not record else [])
            endpoint = record.get("endpoint") if record else None
            if endpoint is not None:
                e["_wait_stage"] = "input_endpoint_timeout"
                try:
                    # Bounded even for direct guard callers; _process_tool's
                    # existing total cap is authoritative on the worker path.
                    await asyncio.wait_for(endpoint.wait(), timeout=15)
                except TimeoutError:
                    if self._tool_current(e): await self._query_timeout("input_endpoint_timeout")
                    return True
                if not self._tool_current(e) or self._inputs.get(e["_owner"][2]) is not record:
                    return True
            timed_out = False
            e["_wait_stage"] = "asr_readiness_timeout"
            if ready is not None:
                try:
                    # Start the 2500ms budget only AFTER the original endpoint.
                    # Readiness includes transcript publication, not recognition.
                    await asyncio.wait_for(ready.wait(), timeout=2.5)
                except TimeoutError:
                    timed_out = True
            elif pend:                                       # legacy handmade records
                _, pending = await asyncio.wait(pend, timeout=2.5)
                timed_out = bool(pending)
            if not self._tool_current(e) or (record is not None and self._inputs.get(e["_owner"][2]) is not record):
                return True
            e.pop("_wait_stage", None)
            if timed_out:
                await self._query_timeout("asr_readiness_timeout")
                if not self._tool_current(e): return True
            self.asr_tasks = [t for t in self.asr_tasks if not t.done()]
            # Revalidate the loaded advertisement after the barrier: an update
            # during ASR cannot preserve a withdrawn binding.
            args, reason = self._validate_tool_call(e)
            heard = [record["text"]] if record and record["text"] else [] if record or e.get("_queued") else list(self.heard)
            if reason is not None:
                reason = "contract_changed"
                msg = "NOT EXECUTED. The advertised tool contract changed. Use only the current tool contract."
            elif ((record and (record["generation"] != self._generation or record["status"] != "available"
                               or timed_out or ready is not None and not ready.is_set()))
                  or ready is None and any(not t.done() for t in pend) or (e.get("_queued") and not record)):
                reason = "query_unavailable"
                msg = "NOT EXECUTED. The current caller query is unavailable. Ask the caller to repeat or clarify and wait for their answer."
            elif not GROUND:
                self._diag.event("guard", "decision", "accepted", debug=True, call_id=e.get("call_id"), reason="disabled")
                return False                    # disables semantic matching, never missing-input readiness
            else:
                ctx = [self.cfg.get("instructions") or "", json.dumps(self.cfg.get("tools") or [])] + self.seen
                bad = grounding.check(e["name"], args, heard, ctx)
                if not bad:
                    self._diag.event("guard", "decision", "accepted", debug=True, call_id=e.get("call_id"))
                    return False
                reason = "grounding"
                msg = grounding.guard_message(bad, heard)
        if not self._tool_current(e):
            return True
        # One session-wide bound, not one fresh budget per invented name/value.
        # Once exhausted, suppress feedback but continue rejecting every proposal.
        count = self.guard_counts.get("_feedback", 0)
        if msg is not None and count < 3:
            self.guard_counts["_feedback"] = count + 1          # reserve before the model/transport await
            await self.engine.tool_result(e.get("call_id"), msg, speak=True)
            if not self._tool_current(e): return True
        self._diag.event("guard", "decision", "rejected", call_id=e.get("call_id"), input_item=self.user_item, generation=self._generation, reason=reason if reason in ("name", "arguments", "schema", "contract_changed", "query_unavailable", "grounding") else "binding", count=min(count, 3))
        return True

    async def _receive_output(self, item: dict, previous, eid) -> None:
        """Queue a published native result, or resolve its exact internal future."""
        async with self._result_lock:
            cid, out = item.get("call_id"), item.get("output")
            if (self.closed or type(cid) is not str or not cid or cid != cid.strip() or type(out) is not str):
                return await self.error("Invalid tool result identity or output", "invalid_value", eid)
            state = self.calls.get(cid)
            if state is None or not state["published"]:
                self._diag.once("tool_result", reason="not_published", call_id=cid)
                return await self.error("Tool result has no published session call", "invalid_value", eid)
            if self.tool_execution_policy == DIRECT_POLICY and state.get('_owner') != (self._generation, self._turn, self.user_item):
                return await self.error('Tool result input owner expired; no automatic retry.', 'invalid_value', eid)
            try:
                valid_size = len(out.encode("utf-8")) <= 65536
            except UnicodeEncodeError:
                valid_size = False
            if not valid_size:
                self._diag.once("tool_result", reason="result_size", call_id=cid)
                return await self.error("Tool result exceeds session limits", "invalid_value", eid)
            if "output" in state:
                self._diag.once("tool_result", reason="conflict" if out != state["output"] else "duplicate", call_id=cid)
                if out != state["output"]:
                    await self.error("Conflicting tool result rejected", "invalid_value", eid)
                return                                      # identical intake is not another delivery/ACK
            future = state["future"]
            if future is not None and (self.bk_wait.get(cid) is not future or future.done()):
                self._diag.once("tool_result", reason="retired", call_id=cid)
                return await self.error("Tool result owner is no longer waiting", "invalid_value", eid)
            self._diag.event("tool_result", "receipt", "received", call_id=cid, response_id=state.get("response_id"),
                             text_chars=len(out), operation="receipt", reason="response_finished" if state.get("response_id")
                             and not any(r["id"] == state["response_id"] and not r["done"] for r in self._open) else "receipt")
            state["output"] = out
            state["result_item"] = dict(item, id=item.get("id") or _id("item"), object="realtime.item", status="completed")
            state["previous"] = previous
            if future is not None:
                self.bk_wait.pop(cid, None)
                future.set_result(out)
                state["accepted"] = True                    # internal owner, NOT native registration/acceptance
                await self._ack_output(state)
                return
            state["wire_output"] = (out + grounding.failure_hint(out, self.heard)
                                    if GROUND and self.tool_execution_policy != DIRECT_POLICY else out)
            self.pending_outputs.append((cid, out))

    async def _ack_output(self, state: dict) -> None:
        if self.closed or state.get("ack_started"):
            return
        state["ack_started"] = True                          # loss of client ACK cannot reapply a result
        for kind in ("conversation.item.added", "conversation.item.done", "conversation.item.created"):
            await self.send({"type": kind, "previous_item_id": state["previous"], "item": state["result_item"]})
            if self.closed:
                return

    async def _flush_outputs(self, metadata, eid) -> None:
        """Explicit result-only readiness trigger; initial attempt plus one replay.

        False/transport uncertainty says nothing about execution. Never invoke a
        business operation here. Stop at the first unaccepted output so a later
        result cannot speak around a missing earlier one.
        """
        async with self._result_lock:
            if self.closed or not self.pending_outputs:
                return
            queued = dict(self.pending_outputs)
            outs = [(cid, state) for cid, state in self.calls.items() if cid in queued]
            if (len(outs) != len(queued) or any(not st["published"] or st["future"] is not None
                    or st.get("output") != queued[cid] or st["accepted"] for cid, st in outs)):
                return await self.error("Tool result has no published session call", "invalid_value", eid)
            if self.tool_execution_policy == DIRECT_POLICY and any(st.get('_owner') !=
                    (self._generation, self._turn, self.user_item) for _, st in outs):
                return await self.error('Tool result input owner expired; no automatic retry.', 'invalid_value', eid)
            if outs[0][1]["attempts"] >= 2:
                self._diag.once("tool_result", reason="replay_limit", call_id=outs[0][0])
                return await self.error("Tool result remains unaccepted; replay limit reached", "server_error", eid)
            if self.resp is not None and not self.resp["done"] and self.resp["audio"]:
                self.resp["closing"] = True
            r = await self._begin(metadata)
            if r is None: return
            r["forced"] = True; r["tool_results"] = True; self._track(r)
            try:
                for i, (cid, state) in enumerate(outs):
                    if self.closed:
                        return
                    if state["attempts"] >= 2:
                        await self._finish(r, "failed")
                        return await self.error("Tool result remains unaccepted; replay limit reached", "server_error", eid)
                    state["attempts"] += 1
                    try:
                        accepted = await self.engine.tool_result(cid, state["wire_output"], speak=(i == len(outs) - 1))
                    except Exception:  # transport outcome is unknown, never permission to restart execution
                        accepted = False
                    if self.closed:
                        return
                    if self.tool_execution_policy == DIRECT_POLICY and state.get('_owner') != (self._generation, self._turn, self.user_item):
                        await self._finish(r, 'cancelled')
                        return await self.error('Tool result input owner expired; native outcome unknown.', 'invalid_value', eid)
                    self._diag.event("tool_result_delivery", "receipt", "accepted" if accepted is True else "not_accepted",
                                     call_id=cid, response_id=r["id"], attempt=state["attempts"], operation="tool_result")
                    if accepted is not True:
                        await self._finish(r, "failed")
                        return await self.error("Tool result was not accepted; execution outcome is unchanged or unknown", "server_error", eid)
                    state["accepted"] = True
                    r['accepted_tool_results'] = r.get('accepted_tool_results', 0) + 1
                    self.pending_outputs.remove((cid, state["output"]))
                    self.seen.append(state["output"])
                    await self._ack_output(state)
                if not self.closed:
                    r["empty_timer"] = asyncio.get_running_loop().call_later(12.0, lambda: asyncio.ensure_future(self._finish_if_empty(r)))
            except asyncio.CancelledError:
                if not self.closed: await self._finish(r, "failed")
                raise

    async def _call(self, e: dict) -> None:
        """Publish one immutable session-owned identity, not business authorization."""
        e = dict(e, _owner=e.get("_owner", (self._generation, self._turn, self.user_item)))
        async with self._call_lock:
            if not self._tool_current(e):
                return
            cid = e.get("call_id")
            if type(cid) is not str or not cid or cid != cid.strip():
                return await self.error("Invalid tool call identity", "invalid_value")
            if cid in self.calls:
                self._diag.once("tool_call", reason="duplicate", call_id=cid)
                return                                      # also after response completion; never republish/re-execute
            if len(self.calls) >= 256:
                return await self.error("Session tool call capacity reached", "server_error")
            args = json.dumps(e.get("arguments") or {}, ensure_ascii=False)
            state = {"name": e["name"], "arguments": args, "published": False,
                     "future": self.bk_wait.get(cid), "attempts": 0, "accepted": False}
            owner = e.get("_owner", (self._generation, self._turn, self.user_item))
            state['_owner'] = owner
            self.calls[cid] = state                          # reserve before any transport await
            r = (self.resp if (self.resp is not None and not self.resp["done"] and self.resp.get("_owner") == owner)
                 else await self._begin())
            if r is None or not self._tool_current(e):
                return
            idx = (1 if r["audio"] else 0) + len(r["calls"])
            item = {"id": _id("item"), "object": "realtime.item", "type": "function_call", "status": "in_progress",
                    "name": state["name"], "call_id": cid, "arguments": ""}
            final = dict(item, status="completed", arguments=args)
            self._track(r)
            state.update(response_id=r["id"], item=final)
            events = [
                {"type": "response.output_item.added", "response_id": r["id"], "output_index": idx, "item": item},
                {"type": "conversation.item.added", "previous_item_id": None, "item": item},
                {"type": "response.function_call_arguments.delta", "response_id": r["id"], "item_id": item["id"], "output_index": idx,
                 "call_id": cid, "delta": args},
                {"type": "response.function_call_arguments.done", "response_id": r["id"], "item_id": item["id"], "output_index": idx,
                 "call_id": cid, "name": state["name"], "arguments": args, "input_item_id": owner[2]},
                {"type": "response.output_item.done", "response_id": r["id"], "output_index": idx, "item": final},
                {"type": "conversation.item.done", "previous_item_id": None, "item": final},
            ]
            for event in events:
                if not self._tool_current(e):
                    return
                await self.send(event)
                if not self._tool_current(e):
                    return
                if event["type"] == "response.function_call_arguments.done":
                    state["published"] = True               # first dispatchable identity/arguments reached transport
            r["calls"].append(final)
            self._diag.event("tool_call", "output", "published", response_id=r["id"], call_id=cid, native_request=e.get("rid"), mapping="exact" if e.get("rid") else "local_owner")
            if not r["audio"]:
                if r.get("no_audio_wait") is not None: r["no_audio_wait"].cancel()
                r["no_audio_wait"] = asyncio.get_running_loop().call_later(1.5, lambda: asyncio.ensure_future(self._finish(r)))

    async def _delegate(self, e: dict) -> None:
        args = e.get("arguments") or {}
        if isinstance(args, str):
            try: args = json.loads(args)
            except Exception: args = {"task": args}  # noqa: E722
        task = str(args.get("task") or "")
        self._diag.event("delegation", "start", "attempt", call_id=e.get("call_id"), text_chars=len(task))
        pend = [t for t in self.asr_tasks if not t.done()]      # the caller's last words must be in the transcript
        if pend:
            await asyncio.wait(pend, timeout=3.0)
        loop = asyncio.get_running_loop()

        async def call_tool(name: str, a: dict) -> str:
            if not self._tool_current(e):
                return "Error: caller query superseded; no new operation was dispatched"
            cid = _id("call"); fut = loop.create_future(); self.bk_wait[cid] = fut
            await self._call({"name": name, "call_id": cid, "arguments": a, "_owner": e["_owner"]})
            try:
                out = await asyncio.wait_for(fut, 90)
            except asyncio.TimeoutError:
                self.bk_wait.pop(cid, None); out = "Error: no result from the system"
            self.seen.append(out)
            return out
        delegation_outcome = "completed"
        try:
            tools = [t for t in self.cfg.get("tools") or [] if isinstance(t, dict)]
            ans = await self.bo.run(self.cfg.get("instructions") or "", tools, task, call_tool)
        except asyncio.CancelledError:
            self._diag.event("delegation", "terminal", "cancelled", call_id=e.get("call_id"))
            raise
        except Exception as ex:  # noqa: BLE001
            delegation_outcome = "fallback"
            self._diag.event("delegation_error", "decision", "fallback", call_id=e.get("call_id"), exception_type=type(ex).__name__); ans = "Sorry, something went wrong on my side. Could you say that again?"
        self._diag.event("delegation", "terminal", delegation_outcome, call_id=e.get("call_id"), text_chars=len(ans))
        if self._tool_current(e):
            await self.engine.tool_result(e.get("call_id"), ans, speak=True)

    def _track(self, r: dict) -> None:
        self._open = [x for x in self._open if not x["done"] and x is not r]
        if not r["done"]:
            self._open.append(r)

    def _bind_native(self, r, erid) -> bool:
        """Session-lifetime ownership, not native generation metadata or engine cancellation.

        Keep tombstones, never evict them into apparently fresh IDs. Once full,
        fail closed for new IDs; admitted active streams can still finish. Bound
        both cardinality and key size; close releases the entire owner.
        """
        if self.closed or self._input_output_fenced:
            return False
        if erid is None:
            return True                       # anonymous legacy stream has no proven native identity
        if type(erid) is not str or not erid or len(erid) > 4096:
            return False
        owner = r["id"] if r is not None else None
        if erid in self._native_responses:
            matched = owner is not None and not r["done"] and self._native_responses[erid] == owner
            if not matched: self._diag.once("stale_output", reason="retired", native_request=erid)
            return matched
        if len(self._native_responses) >= 256:
            return False
        self._native_responses[erid] = owner
        if r is not None:
            r["erid"] = erid
            if r.get("_log") is not None: r["_log"].fields.update(native_request=erid, mapping="exact")
            self._diag.event("response_binding", "decision", "bound", debug=True, response_id=r["id"], native_request=erid, mapping="exact")
        return True

    def _route(self, erid):
        if erid is not None:
            if type(erid) is not str or not erid or len(erid) > 4096:
                return None
            if erid in self._native_responses:
                owner = self._native_responses[erid]
                return next((x for x in self._open if x["id"] == owner and not x["done"]), None)
            if len(self._native_responses) >= 256:
                return None
        # Only an unseen ID may bind an unbound forced/call response. Admission
        # follows the bare-call split in the pump, before any speech is emitted.
        r = self.resp
        if r is not None and not r["done"] and (r.get("erid") is None or erid is None):
            return r
        return None

    async def _engine_events(self) -> None:
        q = self.engine.q
        while not self.closed:
            e = await q.get()
            if self.closed:
                return
            t = e["t"]
            if self._input_cancel_fence and t in ("audio", "text", "done", "cancel"):
                if (self._input_output_fenced or self._direct_audio_failed
                        or e.get("_input_generation") != self._input_output_generation
                        or e.get("_input_generation") != self.engine.input_generation):
                    continue                  # before _route/_begin: no response/alias side effects
            controlled_response = None
            if self._speech_enabled and t in ("audio", "text", "done"):
                generation = e.get("speech_generation")
                owner = e.get("speech_owner")
                if (self._speech_transition or type(generation) is not int or generation < self._speech_floor
                        or "speech_owner" not in e):
                    self._diag.once("stale_output", reason="owner_changed", native_request=e.get("rid"), generation=generation)
                    continue
                if owner is not None:
                    controlled_response = next((x for x in self._open if x["id"] == owner and not x["done"]
                        and not x.get("speech_fenced") and x.get("speech_generation") == generation), None)
                    if controlled_response is None or not self._bind_native(controlled_response, e.get("rid")):
                        self._diag.once("stale_output", reason="retired", native_request=e.get("rid"))
                        continue
                elif self.resp is not None and self.resp.get("speech_generation") is not None:
                    self._fence_speech(self.resp)
                    await self._finish(self.resp, "cancelled")
                self._speech_floor = max(self._speech_floor, generation)
            if t in ("audio", "text"):
                erid = e.get("rid")
                r = controlled_response or self._route(erid)
                if r is None:
                    r = await self._begin(erid=erid)
                if r is None or self.closed or r["done"] or r.get("speech_fenced"):
                    continue
                if r.get("no_audio_wait") is not None:
                    r["no_audio_wait"].cancel(); r["no_audio_wait"] = None
                    if not r["audio"] and r["calls"] and r.get("erid") is None:
                        # An unbound bare call ends before this NEW native speech owner is admitted.
                        await self._finish(r); r = await self._begin(erid=erid)
                if r is None or r["done"] or not self._bind_native(r, erid):
                    continue
                await self._begin_message(r)
                if self.closed or r["done"] or r.get("speech_fenced"):
                    continue
                base = {"response_id": r["id"], "item_id": r["item_id"], "output_index": 0, "content_index": 0}
                if t == "audio":
                    if r.get("say") is not None:                # playback clock of a say (non-interruptible hold ends when it has been played)
                        r.setdefault("t_first", time.monotonic()); r["audio_s"] = r.get("audio_s", 0.0) + e["pcm"].size / e["sr"]
                    x = self.resample(e["pcm"], e["sr"], self.out_fmt[1])
                    step = self.out_fmt[1] // 10                # 100 ms deltas
                    for i in range(0, x.size, step):
                        if self.closed or r["done"] or r.get("speech_fenced"):
                            break
                        await self.send({"type": "response.output_audio.delta", **base, "delta": encode_audio(x[i:i + step], self.out_fmt)})
                        sent_at = (self._timing.sample() if self._timing is not None and not self.closed
                                   and not r.get('first_public_audio_sent') else None)
                        if not self.closed:
                            sent_samples = min(step, x.size - i)
                            start_sample = r.get('public_samples', 0)
                            r['public_samples'] = start_sample + sent_samples
                            if sent_at is not None:  # AFTER successful send, never construction
                                r['first_public_audio_sent'] = True
                                owner = r['_owner'][2]
                                record = self._inputs.get(owner)
                                endpoint = record.get('endpoint_at') if record is not None else None
                                if record is not None: record.setdefault('first_public_audio_at', sent_at)
                                phase = ('after_tool_result' if r.get('accepted_tool_results') else
                                    'tool_result_acceptance_pending' if r.get('tool_results') else 'before_or_without_tool_result')
                                self._timing_emit('first_public_audio_send', observed_at=sent_at,
                                    input_item_id=owner, response_id=r['id'], audio_phase=phase,
                                    sample_start=start_sample, sample_end=start_sample + sent_samples,
                                    consumed_samples=sent_samples, sample_rate_hz=self.out_fmt[1],
                                    source_sample_rate_hz=e['sr'], sample_domain='gateway_output_delivery',
                                    position_observation='successful_public_send',
                                    gateway_endpoint_to_first_public_audio_send_ms=(
                                        round((sent_at[1] - endpoint[1]) / 1_000_000, 3) if endpoint else None))
                            r["_log"].chunk("audio", samples=min(step, x.size - i), rate=self.out_fmt[1],
                                            byte_count=min(step, x.size - i) * (2 if self.out_fmt[0] == "pcm" else 1))
                else:
                    d = e["delta"]; r["text"] += d
                    await self.send({"type": "response.output_audio_transcript.delta", **base, "delta": d})
                    if not self.closed: r["_log"].chunk("text", count=len(d))
            elif t == "tool_call":
                self._queue_tool(e)            # never await ASR/guard/feedback in the audio pump
            elif t == "done":
                erid = e.get("rid")
                if erid is not None:
                    # A named done never falls back to a different active response.
                    r = next((x for x in self._open if x.get("erid") == erid and not x["done"]), None)
                    if r is None:
                        self._bind_native(None, erid)  # terminal even if done preceded the first speech chunk
                        continue
                else:
                    r = next((x for x in self._open if not x["done"] and x["audio"]), None)
                if r is not None:
                    status = e.get("status", "completed")
                    if not isinstance(status, str) or status not in ("completed", "failed", "cancelled", "incomplete"):
                        status = "incomplete"  # Explicit unknown is not successful generation.
                    await self._finish(r, status)
            elif t == "cancel":
                self._invalidate_input()
                if self.resp is not None and not self.resp["done"]:
                    await self._finish(self.resp, "cancelled")
            elif t == "error":
                self._diag.once("engine_error", reason="native_error")
                if "closed" in (e.get("message") or ""):
                    await self._fail_session(); return

    async def close(self) -> None:
        async with self._close_lock:
            if self._close_started:
                return
            self._close_started = True
            self.closed = True                              # also clean up when send already detected disconnect
            self._invalidate_input()
            for r in self._open + ([self.resp] if self.resp is not None else []):
                if r.get("_log") is not None: r["_log"].finish("disconnected")
                r["done"] = True                         # local publication fence, not a native-stop receipt
                for key in ("empty_timer", "no_audio_wait"):
                    if r.get(key) is not None: r[key].cancel()
            self._open.clear(); self._native_responses.clear(); self.resp = None
            self.hold = None; self.held.clear()
            self._direct_audio_failed = True
            self._direct_candidate.clear(); self._direct_candidate_samples = 0
            self._direct_audio_rem = np.zeros(0, np.float32)
            for future in self.bk_wait.values():
                if not future.done(): future.cancel()
            self.bk_wait.clear()
            self.pending_outputs.clear(); self.calls.clear(); self._result_requested = False
            current = asyncio.current_task()
            guards = [self._guard_task] if self._guard_task is not None else []
            tasks = {t for t in self.tasks + self.asr_tasks + guards if t is not current}
            for task in tasks:
                task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
            if self._asr_workers:
                _, pending = await asyncio.wait(self._asr_workers, timeout=2.5)
                if pending:
                    if self._timing is not None: self._timing.fail('cleanup_failed')
                    self._diag.once("cleanup", reason="cleanup_incomplete", count=len(pending))
            try:
                if self.engine is not None: await self.engine.close()
            finally:
                if self._timing is not None: await self._timing.close()
            self._diag.event("session_close", "terminal", "closed"); self._diag.close()
