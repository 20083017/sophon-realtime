"""GPT-Live compatible server (wss://<host>/v1/live/sessions) in front of a Sophon-Realtime engine.

Client protocol (same as OpenAI GPT-Live with client delegation):
  in : session.start, session.input_audio.append, session.commentary.append, session.thinking.append, session.instructions.append, session.close
  out: session.started, session.output_audio.delta (continuous ~100 ms frames, silence when idle), session.output_transcript.delta,
       session.input_transcript.delta, session.delegation.created, session.commentary.appended, session.closed, error
Delegation: the model gets one tool, `delegate`. When it calls it, the gateway emits session.delegation.created; commentary (to be
said, in the model's own words) and thinking (background only) appended for that delegation go back to the model as the tool
result and it answers aloud."""
from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import json
import logging
import os
import re
import time
import uuid
from collections import OrderedDict, deque

import numpy as np
import websockets
from websockets.http11 import Response
from websockets.datastructures import Headers

from .adapters import VllmOmniAdapter
from .realtime import RealtimeSession
from .ui_mode import MODES, mode_object, presentation, select_mode, validate_mode
from .playback import PlaybackEvidence, PlaybackError, VERSION as PLAYBACK_VERSION
from .logging_utils import Context, Output, configure, emit

log = logging.getLogger("sophon_live")
configure(log)

QUERY_VERSION = "query_evidence_v1"
QUERY_SOURCES = 8
QUERY_WAIT_S = 3
QUERY_BYTES = 16384
QUERY_EVENT_BYTES = 4096

FRAME_MS = 100
TRANSCRIPT_LEAD_MS = 200            # GPT-Live's output transcript runs ~200 ms ahead of the audio
DELEG_QUIET_S = float(os.environ.get("SOPHON_LIVE_DELEG_QUIET", "0.6"))   # commentary chunks arriving this close together are merged
DEFAULT_VOICE = os.environ.get("SOPHON_LIVE_VOICE", "chelsie")
API_KEYS = {k.strip() for k in os.environ.get("SOPHON_LIVE_API_KEYS", "").split(",") if k.strip()}
CJK = re.compile(r"[㐀-鿿]")
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍～~*#`_>]+")


def clean_text(t: str, lang: str) -> str:
    """Transcript as spoken: no emoji / markdown symbols, no line breaks."""
    t = EMOJI.sub("", t).replace("\r", "")
    t = re.sub(r"\s*\n\s*", "" if lang == "zh" else " ", t)
    return re.sub(r" {2,}", " ", t)

DELEGATE = {
    "zh": {"type": "function", "name": "delegate",
           "description": "把需要后端完成的事交给后端助手：查实时或外部信息（时间、日期、天气、新闻、搜索）、查用户的记忆和资料、控制设备或调用任何功能、"
                          "看图。调用前先用一句很短的口语告诉用户你去处理一下。闲聊、常识和你自己就知道的知识直接回答，不要调用。",
           "parameters": {"type": "object", "properties": {"task": {"type": "string", "description": "一句话写清楚用户要什么"}}, "required": ["task"]}},
    "en": {"type": "function", "name": "delegate",
           "description": "Hand work that needs the backend to the backend assistant: live or external information (time, date, weather, news, search), "
                          "the user's memories and profile, controlling devices or calling any function, looking at images. Before calling, say one very short spoken phrase that you're on it. Answer chit-chat, general "
                          "knowledge and anything you already know yourself without calling it.",
           "parameters": {"type": "object", "properties": {"task": {"type": "string", "description": "What the user wants, in one sentence"}}, "required": ["task"]}},
}
SPOKEN_RULE = {"zh": "\n\n你的回复会被直接合成为语音说出来：用自然的口语，一般一两句；只写要说出口的话，不要写括号说明、表情或格式符号。",
               "en": "\n\nYour reply is spoken aloud: use natural spoken language, usually one or two sentences; write only the words to be "
                     "spoken, no parenthetical notes, emoji or markdown."}
RESULT_FMT = {"zh": ("后端结果（只能根据这段内容回答，用你自己的口语自然地告诉用户，不要提到后端或工具；内容里没有的信息绝对不要自己编。"
                     "如果它说没查到、想不起来或请用户再说一遍，就照这个意思告诉用户）：\n{c}",
                     "背景信息（不要照读，只在需要时用自己的话简短回应；不要编造其中没有的事实）：\n{c}"),
              "en": ("Backend result (answer only from this text, in your own natural spoken words; don't mention the backend or tools; never "
                     "invent anything that is not in it. If it says nothing was found or asks the user to repeat, tell the user exactly that):\n{c}",
                     "Background information (don't read it out; use it only if needed, in your own words; don't invent facts not in it):\n{c}")}
PROGRESS_FMT = {"zh": "后端还在处理（这是进度，不是结果）。用一句很短的口语让用户稍等，不要重复你刚说过的话，不要编结果：\n{c}",
                "en": "The backend is still working (progress, not the result). Say one very short phrase asking the user to hold on; don't repeat "
                      "what you just said and don't invent a result:\n{c}"}
DELEG_MODE = os.environ.get("SOPHON_LIVE_DELEG_MODE", "model")   # model: every backend update goes to the model, which decides to speak or <wait>; rules: gateway heuristics
IDLE_UPDATE_S = float(os.environ.get("SOPHON_LIVE_IDLE_UPDATE", "7.0"))   # model mode: no backend news by then -> tell the model once, it may say a short "hold on"
UPDATE_FMT = {
    "zh": ("【后端更新｜委派开始后 {t:.0f} 秒｜距你上次开口 {gap} 】\n{body}\n你最近说过：「{last}」\n\n"
           "怎么回应：\n- 如果上面有用户要的新结果（答案、查到的内容、已经办好、或者没查到）：用你自己的口语自然地告诉用户，只依据上面的内容，"
           "绝对不要编造，不要提后端或工具。\n- 如果只是进度、后台背景，或者和你已经说过的意思重复：你上次开口不到 6 秒的话，只输出 <wait>，"
           "不要说任何话；已经等了比较久的话，可以说一句很短、自然、和之前不重复的话让用户稍等。"),
    "en": ("[Backend update | {t:.0f} s since the delegation | {gap} since you last spoke]\n{body}\nYou last said: \"{last}\"\n\n"
           "How to respond:\n- If there is a new result the user wants (an answer, what was found, done, or nothing found): tell the user in your "
           "own natural spoken words, based only on the text above; never invent anything; don't mention the backend or tools.\n- If it is only "
           "progress, background, or repeats what you already said: if you spoke less than 6 s ago, output only <wait> and say nothing; if the "
           "user has been waiting a while, you may say one very short, natural line (not a repeat) asking them to hold on."),
}
UPDATE_PARTS = {"zh": ("要转达给用户的内容：", "后端的进度 / 思考（不用照读）：", "（还没有新内容）"),
                "en": ("Content to pass on to the user: ", "Backend progress / thinking (don't read it out): ", "(nothing new yet)")}
RESULT_MIN_CHARS = int(os.environ.get("SOPHON_LIVE_RESULT_MIN_CHARS", "15"))    # shorter commentary = a progress line
PROGRESS_AFTER_S = float(os.environ.get("SOPHON_LIVE_PROGRESS_AFTER", "5.0"))  # speak held progress once if no result by then
RESULT_MERGE_S = float(os.environ.get("SOPHON_LIVE_RESULT_MERGE", "1.6"))     # multi-stage backends: merge result pieces arriving this close together
SHORT_WAIT_S = float(os.environ.get("SOPHON_LIVE_SHORT_WAIT", "1.8"))          # how long a short commentary waits to see if the backend keeps working
INPUT_CONTENT_TYPES = {"developer": {"input_text"}, "user": {"input_text"}, "assistant": {"output_text", "text"}}


def resample(x: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    if sr_in == sr_out or x.size == 0:
        return x.astype(np.float32)
    try:
        from scipy.signal import resample_poly
        g = np.gcd(sr_in, sr_out)
        return resample_poly(x, sr_out // g, sr_in // g).astype(np.float32)
    except Exception:  # noqa: BLE001
        n = int(round(x.size * sr_out / sr_in))
        return np.interp(np.linspace(0, x.size - 1, n), np.arange(x.size), x).astype(np.float32)


def split_pieces(text: str) -> list[str]:
    """1-2 character pieces, punctuation on its own (GPT-Live transcript granularity)."""
    out, i = [], 0
    while i < len(text):
        if text[i] in "。，,、！!？?;；.":
            out.append(text[i]); i += 1; continue
        if CJK.match(text[i]):
            out.append(text[i:i + 2]); i += 2; continue
        j = i
        while j < len(text) and not CJK.match(text[j]) and text[j] not in "。，,、！!？?;；":
            j += 1
            if text[j - 1] == " " and j - i > 1:
                break
        out.append(text[i:j]); i = j
    return [p for p in out if p]


class ASR:
    """Input transcript (GPT-Live sends session.input_transcript.delta; duplex clients build the delegated task from it)."""

    def __init__(self, path: str, device: str = "cuda"):
        import torch
        import transformers
        self.torch = torch
        self.proc = transformers.AutoProcessor.from_pretrained(path)
        self.model = transformers.AutoModelForMultimodalLM.from_pretrained(path, torch_dtype=torch.bfloat16).to(device).eval()
        self.device = device

    def __call__(self, a16k: np.ndarray) -> str:
        with self.torch.inference_mode():
            inp = self.proc.apply_transcription_request(audio=a16k).to(self.device, self.torch.bfloat16)
            o = self.model.generate(**inp, max_new_tokens=200)
            return self.proc.decode(o[:, inp["input_ids"].shape[1]:], return_format="transcription_only")[0].strip()


BARGE_MS = int(os.environ.get("SOPHON_LIVE_BARGE_MS", "200"))          # user voiced this long while Sophon is talking -> stop playback
BARGE_MIN_RMS = float(os.environ.get("SOPHON_LIVE_BARGE_RMS", "0.015"))

class LiveSession:
    def __init__(self, ws, args, asr, asr_lock):
        self.ws, self.args, self.asr, self.asr_lock = ws, args, asr, asr_lock
        self.id = "sess_" + uuid.uuid4().hex[:24]
        self._diag = Context(log, "gateway", gateway_session=self.id)
        self.rate = 16000
        self.lang = "zh"
        self.instructions = ""
        self.started = False
        self.closed = False
        self.ui_mode = validate_mode(getattr(args, "mode", "debug"))
        self._started_session = None
        self.engine: VllmOmniAdapter | None = None
        self.timeline_ms = 0
        self.play: deque = deque()                     # (np.int16 samples at client rate, rid)
        self.play_buf = np.zeros(0, np.int16)
        self.resp: dict = {}                           # rid -> {"text": str, "released": int, "audio_s": float, "played_s": float, "start_ms": int|None, "done": bool, "asr_wait": bool}
        self.cur_rid: str | None = None
        self.user_audio: list = []                     # f32 16 kHz chunks since the last cut
        self.user_t0: int | None = None
        self.asr_task: asyncio.Task | None = None
        self.deleg: dict = {}                          # delegation id -> {"call_id", "chunks": [(kind, text)], "timer"}
        self.last_client_audio = 0.0
        self.tasks: list = []
        self.bi_rem = np.zeros(0, np.float32)          # barge-in VAD: 20 ms frame remainder
        self.bi_noise = 0.003; self.bi_voiced = 0; self.bi_gap = 0
        self._bi_logging = False
        self._send_buf_owner = None
        self.model = "gpt-live-1"
        self.last_text = ""
        self.last_voice_t = 0.0                        # when the assistant's voice was last heard (model-mode updates)
        self.last_said = ""                            # the assistant's latest utterance
        self.mario = None                              # OFF imports/creates no Mario resources
        self._mario_turn = 0
        self._mario_calls: set[str] = set()
        self._owned: set[asyncio.Task] = set()
        self._close_task = None
        self.query_evidence = None
        self.playback_evidence = None
        self.playback = None
        self._playback_send_lock = asyncio.Lock()
        self.input_samples = self.input_frames = self.asr_samples = 0
        self._source_epoch = self._query_seq = 0
        self._source = None
        self._sources = OrderedDict()
        self._query_unbound = []
        self._query_response = ()
        self._query_calls = {}
        self._query_overflow = False
        self._asr_workers = set()
        self.observation = getattr(args, "live_observation", None)
        if self.observation is not None:
            from .observation import Journal
            if not isinstance(self.observation, Journal) or self.observation.fd is None:
                raise ValueError("An open task-owned observation journal is required.")

    def _spawn(self, coro):
        task = asyncio.create_task(coro)
        self._owned.add(task)
        task.add_done_callback(self._owned_done)
        return task

    def _owned_done(self, task):
        self._owned.discard(task)
        if not task.cancelled():
            task.exception()

    async def _open_mario(self):
        if not getattr(self.args, "mario_enabled", False):
            return
        from .mario_bridge import DevBindings, MarioFactory
        factory = getattr(self.args, "mario_factory", None)
        bindings = getattr(self.args, "mario_bindings", None)
        if not isinstance(factory, MarioFactory) or not isinstance(bindings, DevBindings) or factory.bindings != bindings:
            raise ValueError("Enabled Mario requires safe isolated bindings and the real library factory.")
        if self.mario is None:
            self.mario = await factory.create(self.id, self._mario_emit)

    def _invalidate_mario(self):
        self._mario_turn += 1
        if self.mario is not None:
            self.mario.invalidate()
        for d in self.deleg.values():
            if d.get("internal"):
                self._retire_deleg(d)
                d["chunks"].clear()
                d["mario_epoch"] = None

    @staticmethod
    def _retire_deleg(d):
        for key in ("timer", "idle_timer", "progress_timer", "short_timer", "merge_timer"):
            timer = d.get(key)
            if timer is not None:
                timer.cancel()
                d[key] = None

    def _mario_current(self, d):
        if not d.get("internal"):
            return not self.closed
        return (not self.closed and self.mario is not None
                and self.mario.valid(d.get("mario_epoch"), d.get("mario_revision")))

    async def _mario_emit(self, event, epoch, revision, did):
        d = self.deleg.get(did)
        if (d is None or self.closed or self.mario is None
                or not self.mario.valid(epoch, revision) or d.get("mario_epoch") != epoch):
            return
        if event["type"] == "error":
            await self.send(event)
            return
        # Existing commentary event/consumer, with INTERNAL identity retained in
        # the delegation until queued consumption. No new public protocol field.
        d["mario_revision"] = revision
        await self.send({"type": "session.commentary.appended", "start_ms": self.timeline_ms, "end_ms": self.timeline_ms, "client_event_id": None})
        if not self._mario_current(d):
            return
        d["chunks"].append(("commentary", event["content"]))
        if d.get("timer"):
            d["timer"].cancel()
        d["timer"] = asyncio.get_running_loop().call_later(DELEG_QUIET_S, lambda: self._spawn(self._flush_deleg(did)))

    # ------------------------------------------------------------- out
    async def send(self, ev: dict, *, _observation=None) -> None:
        ev.setdefault("event_id", "ev_" + uuid.uuid4().hex[:12])
        if self.query_evidence:
            evidence = ev.get("query_evidence") or (ev.get("delegation") or {}).get("query_evidence")
            if evidence is not None:
                self._query_seq += 1
                evidence.update(event_seq=self._query_seq, emitted_ns=time.monotonic_ns())
        try:
            await self.ws.send(json.dumps(ev, ensure_ascii=False))
            if self.observation is not None and self.query_evidence:
                if _observation is not None:
                    await self.observation.record("public_text", self.id, event_id=ev["event_id"], **_observation)
                elif ev["type"] == "session.commentary.appended":
                    await self.observation.record("public_ack", self.id, event_id=ev["event_id"],
                                                  client_event_id=ev.get("client_event_id"))
        except websockets.ConnectionClosed:
            self._diag.once("send", reason="send_failure", playback="unknown")
            self.closed = True

    async def error(self, code: str, message: str, **kw) -> None:
        await self.send({"type": "error", "error": {"code": code, "message": message, **kw}})

    # ------------------------------------------------------------- session start
    async def on_start(self, ev: dict) -> bool:
        sess = ev.get("session") or {}
        if not isinstance(sess, dict):
            await self.error("invalid_value", "Session object required.")
            return False
        try:
            mode = select_mode(sess, self.ui_mode, initial=not self.started)
        except ValueError as error:
            await self.error("invalid_value", error.args[0])
            return False
        requested = sess.get("query_evidence")
        if (requested is not None and requested != QUERY_VERSION
                or requested is not None and getattr(self.args, "mario_enabled", False)):
            await self.error("invalid_value", "Unsupported query evidence capability or internal Mario combination.")
            return False
        playback = sess.get("playback_evidence")
        if playback is not None and playback != PLAYBACK_VERSION:
            await self.error("invalid_value", "Unsupported playback evidence capability.")
            return False
        self.playback_evidence = playback
        self.query_evidence = requested
        fmt = (sess.get("audio") or {}).get("format") or {}
        rate = int(fmt.get("rate") or 16000)
        if fmt.get("type", "audio/pcm") != "audio/pcm" or rate not in (16000, 24000):
            await self.error("invalid_value", f"Invalid value: audio.format {fmt}. Supported: audio/pcm at 16000 or 24000 Hz."); return False
        items = sess.get("input") or []
        hist = []
        for it in items:
            role = (it or {}).get("role", "")
            allowed = INPUT_CONTENT_TYPES.get(role)
            if allowed is None:
                await self.error("invalid_value", f"Invalid value: {role!r}. Unsupported role."); return False
            texts = []
            for part in (it or {}).get("content") or []:
                if (part or {}).get("type") not in allowed:
                    await self.error("invalid_value", f"Invalid value: {(part or {}).get('type')!r}."); return False
                texts.append(str(part.get("text", "")))
            if role in ("user", "assistant"):
                hist.append({"role": role, "text": "".join(texts)})
            else:                                            # developer messages join the instructions
                sess["instructions"] = (sess.get("instructions") or "") + "\n" + "".join(texts)
        self.rate = rate
        if self.playback_evidence:
            self.playback = PlaybackEvidence(self.id, rate)
        self.model = sess.get("model") or "gpt-live-1"
        self.instructions = sess.get("instructions") or ""
        probe = self.instructions + "".join(h["text"] for h in hist)
        self.lang = "zh" if (not probe or len(CJK.findall(probe)) >= max(4, 0.05 * len(probe))) else "en"
        if os.environ.get("SOPHON_LIVE_LANG"):
            self.lang = os.environ["SOPHON_LIVE_LANG"]
        voice = (sess.get("audio") or {}).get("output", {}).get("voice") or "marin"
        delegation = sess.get("delegation") or {}
        tools = [DELEGATE[self.lang]] if delegation.get("type") == "client" else []
        try:
            await self._open_mario()
        except (ValueError, RuntimeError):
            await self.error("server_error", "Isolated Mario configuration unavailable.")
            return False
        self.engine = VllmOmniAdapter(self.args.engine, self.args.bridge)
        try:
            await self.engine.start(instructions=self._sys(), voice=os.environ.get(f"SOPHON_LIVE_VOICE_{voice.upper()}", DEFAULT_VOICE),
                                    lang=self.lang, tools=tools, history=hist)
        except Exception as e:  # noqa: BLE001
            self._diag.event("session_open", "terminal", "failed", reason="transport", exception_type=type(e).__name__)
            await self.error("server_error", f"engine unavailable: {e}"); return False
        self._diag.bind(native_session=getattr(self.engine, "_native_session_id", None))
        self.started = True
        started_event = {"type": "session.started", "session": {
            "id": self.id, "object": "live.session", "model": self.model, "status": "active", "expires_at": int(time.time()) + 7200,
            "audio": sess.get("audio") or {"format": {"type": "audio/pcm", "rate": rate}}, "delegation": delegation, "store": bool(sess.get("store", False))}}
        if self.query_evidence:
            started_event["session"]["query_evidence"] = self.query_evidence
        if self.playback_evidence:
            started_event["session"]["playback_evidence"] = self.playback_evidence
        self.ui_mode = mode
        self._started_session = presentation(started_event["session"], mode)
        await self.send(dict(started_event, session=self._started_session))
        self._diag.event("session_open", "terminal", "confirmed", rate=rate, has_instructions=bool(self.instructions), has_history=bool(hist), has_tools=bool(tools), mapping="exact" if getattr(self.engine, "_native_session_id", None) else "unbound")
        self.tasks = [asyncio.create_task(self._pump()), asyncio.create_task(self._engine_events()), asyncio.create_task(self._idle_feed())]
        return True

    def _sys(self) -> str:
        return (self.instructions or "") + SPOKEN_RULE[self.lang]

    # ------------------------------------------------------------- client events
    async def on_event(self, ev: dict) -> None:
        t = ev.get("type", "")
        if not self.started:
            if t == "session.start":
                if not await self.on_start(ev):
                    await self.close("start_failed")
            else:
                await self.error("invalid_request_error", "first event must be session.start")
            return
        if t in ("session.start", "session.update"):
            sess = ev.get("session")
            if isinstance(sess, dict) and "ui_mode" in sess:
                try:
                    select_mode(sess, self.ui_mode, initial=False)
                except ValueError as error:
                    await self.error("invalid_value", error.args[0])
                    return
                if set(sess) == {"ui_mode"}:
                    # Idempotent presentation acknowledgement, not a native restart/update.
                    await self.send({"type": "session.started", "session": dict(self._started_session)})
                    return
        if t in ("session.playback.report", "session.playback.control_ack", "session.playback.stop", "session.playback.discard", "session.playback.replay"):
            if self.playback is None:
                await self.error("invalid_request_error", "Playback evidence not negotiated.")
                return
            try:
                p = ev.get("playback")
                if t == "session.playback.report":
                    ack = self.playback.report(p)
                    if p.get("status") not in ("rendering", "complete"):
                        rid, _ = self.playback.find(p)
                        self.play = deque((x, owner) for x, owner in self.play if owner != rid)
                        if rid in self.resp:
                            self.resp[rid].update(done=True, dropped=True)
                    await self.send(ack)
                elif t == "session.playback.control_ack":
                    await self.send(self.playback.control_ack(p))
                elif t == "session.playback.replay":
                    if any(r["terminal"] is None for r in self.playback.owners.values()):
                        raise PlaybackError("Replay requires idle output.")
                    self.playback.replay(p)
                else:
                    rid = self.playback.request_control(p, t.rsplit(".", 1)[-1])
                    self.play = deque((x, owner) for x, owner in self.play if owner != rid)
                    if rid in self.resp:
                        self.resp[rid].update(done=True, dropped=True)
                await self._send_playback_events()
            except PlaybackError:
                await self.error("invalid_value", "Playback evidence rejected.")
            return
        if t == "session.input_audio.append":
            if self.query_evidence:
                raw = ev.get("audio") or ""
                try:
                    if not isinstance(raw, str) or len(raw) > 128000:
                        raise ValueError
                    raw = base64.b64decode(raw, validate=True)
                    if len(raw) % 2:
                        raise ValueError
                except (ValueError, TypeError):
                    await self.error("invalid_value", "Invalid bounded PCM input.")
                    return
            else:
                raw = base64.b64decode(ev.get("audio") or "")
            pcm = np.frombuffer(raw, "<i2").astype(np.float32) / 32768.0
            a = resample(pcm, self.rate, 16000)
            self.last_client_audio = time.monotonic()
            self._user(a, client_samples=pcm.size)
            self._barge_check(a)
            await self.engine.send_audio(a)
        elif t in ("session.commentary.append", "session.thinking.append"):
            did = ev.get("delegation_id"); content = str(ev.get("content") or "")
            d = self.deleg.get(did) if did else None
            if d is not None and d.get("internal"):
                await self.error("invalid_request_error", "Delegation is internally owned.")
                return
            kind = "commentary" if t == "session.commentary.append" else "thinking"
            if kind == "commentary":
                await self.send({"type": "session.commentary.appended", "start_ms": self.timeline_ms, "end_ms": self.timeline_ms, "client_event_id": ev.get("event_id")})
            d = self.deleg.get(did) if did else None
            if d is None:
                self._diag.once("delegation_result", reason="not_registered", delegation_id=did); return
            d["chunks"].append((kind, content))
            if d.get("timer"):
                d["timer"].cancel()
            d["timer"] = asyncio.get_running_loop().call_later(DELEG_QUIET_S, lambda: self._spawn(self._flush_deleg(did)))
        elif t == "session.instructions.append":
            await self.send({"type": "session.commentary.appended", "start_ms": self.timeline_ms, "end_ms": self.timeline_ms, "client_event_id": ev.get("event_id")})
            self.instructions = (self.instructions + "\n" + str(ev.get("content") or "")).strip()
            await self.engine.set_instructions(self._sys())
        elif t == "session.update":
            await self.error("unknown_parameter", "Unknown parameter: session.update is not supported after session.start.")
        elif t == "session.close":
            await self.close("close_requested")
        else:
            await self.error("invalid_request_error", f"Unknown event type: {t!r}")

    async def _flush_deleg(self, did: str) -> None:
        d = self.deleg.get(did)
        if d is None or not self._mario_current(d):
            return
        if DELEG_MODE == "model":
            return await self._flush_model(did)
        return await self._flush_rules(did)

    async def _flush_model(self, did: str) -> None:
        """Model mode: every backend update (merged over DELEG_QUIET_S) goes to the model with timing and what it said last;
        the model answers, says a short natural "hold on", or outputs <wait> (silent)."""
        d = self.deleg.get(did)
        if d is None or not d["chunks"]:
            return
        chunks, d["chunks"] = d["chunks"], []
        sent = d.setdefault("sent", set())
        chunks = [(k, c) for k, c in chunks if c.strip() and c.strip() not in sent]
        sent.update(c.strip() for _, c in chunks)
        if not chunks:
            return
        await self._post_update(did, chunks)

    async def _post_update(self, did: str, chunks: list) -> None:
        d = self.deleg[did]
        if not self._mario_current(d):
            return
        if d.get("idle_timer") is not None:
            d["idle_timer"].cancel(); d["idle_timer"] = None
        pc, pt, pn = UPDATE_PARTS[self.lang]
        com = "".join(c for k, c in chunks if k == "commentary").strip()
        thk = "\n".join(c for k, c in chunks if k == "thinking").strip()
        body = "\n".join(x for x in ((pc + com) if com else "", (pt + thk) if thk else "") if x) or pn
        gap = time.monotonic() - self.last_voice_t if self.last_voice_t else None
        gap_s = ("还没开过口" if self.lang == "zh" else "never") if gap is None else (f"{gap:.0f} 秒" if self.lang == "zh" else f"{gap:.0f} s")
        out = UPDATE_FMT[self.lang].format(t=time.monotonic() - d["t0"], gap=gap_s, body=body, last=(self.last_said or "")[-80:])
        d["posted_any"] = True
        ok = await self.engine.tool_result(d["call_id"], out, speak=True)
        self._diag.event("delegation_update", "terminal", "accepted" if ok else "not_accepted", delegation_id=did, text_chars=len(com) + len(thk))

    async def _idle_update(self, did: str) -> None:
        d = self.deleg.get(did)
        if d is None or d.get("internal") or d.get("posted_any"):
            return
        await self._post_update(did, [])

    async def _flush_rules(self, did: str) -> None:
        """Waiting-phase logic (rules mode). Backends stream a delegation in stages, e.g. a short progress line ("我查一下"), then background
        thinking ("准备查一下…") while a tool runs, then the real result. Only the real result triggers a spoken follow-up:
          - thinking never triggers speech by itself; it marks the backend as "still working" and joins the result as context;
          - a short commentary (< RESULT_MIN_CHARS) is held for SHORT_WAIT_S: if thinking follows, it was a progress line
            (dropped, our own lead-in already covered it); if nothing follows, it was a short result and is spoken;
          - commentary that is long, or that comes after thinking, is the result;
          - if nothing real has arrived PROGRESS_AFTER_S after the delegation, one short "still working" line is spoken."""
        d = self.deleg.get(did)
        if d is None or not d["chunks"]:
            return
        chunks, d["chunks"] = d["chunks"], []
        sent = d.setdefault("sent", set())                       # backends often repeat the same line: use it once
        chunks = [(k, c) for k, c in chunks if c.strip() and c.strip() not in sent]
        sent.update(c.strip() for _, c in chunks)
        if not chunks:
            return
        held = d.setdefault("held", [])
        was_working = d.get("working", False)
        if any(k == "thinking" for k, _ in chunks):
            d["working"] = True
            if d.get("progress_timer") is None and not d.get("progress_spoken"):
                wait = max(0.0, d["t0"] + PROGRESS_AFTER_S - time.monotonic())
                d["progress_timer"] = asyncio.get_running_loop().call_later(wait, lambda: self._spawn(self._progress(did)))
        com = "".join(c for k, c in chunks if k == "commentary").strip()
        if com and (len(com) >= RESULT_MIN_CHARS or was_working):
            if not d.get("working"):
                await self._result(did, chunks)
            else:                                                # multi-stage backend: it may still add to / correct this
                d.setdefault("res", []).extend(chunks)           # ("让我重新查一下…" then the real answer) -> merge into one reply
                if d.get("merge_timer") is not None:
                    d["merge_timer"].cancel()
                d["merge_timer"] = asyncio.get_running_loop().call_later(RESULT_MERGE_S, lambda: self._spawn(self._merged(did)))
        elif com:                                                # short and the backend hasn't shown it is still working
            held.extend(chunks)
            if d.get("short_timer") is not None:
                d["short_timer"].cancel()
            d["short_timer"] = asyncio.get_running_loop().call_later(SHORT_WAIT_S, lambda: self._spawn(self._short_done(did)))
            self._diag.once("delegation_update", reason="held", delegation_id=did, text_chars=len(com))
        else:
            held.extend(chunks)
            self._diag.once("delegation_update", reason="not_ready", delegation_id=did)

    async def _merged(self, did: str) -> None:
        d = self.deleg.get(did)
        if d is None:
            return
        d["merge_timer"] = None
        res, d["res"] = d.get("res", []), []
        if res:
            await self._result(did, res)

    async def _short_done(self, did: str) -> None:
        d = self.deleg.get(did)
        if d is None:
            return
        d["short_timer"] = None
        if not d.get("working") and any(k == "commentary" for k, _ in d.get("held", [])):
            await self._result(did, [])                         # nothing followed: it was the (short) result

    async def _result(self, did: str, chunks: list) -> None:
        d = self.deleg[did]
        for key in ("progress_timer", "short_timer"):
            if d.get(key) is not None:
                d[key].cancel(); d[key] = None
        held = d.get("held", [])
        # held thinking joins as context; a held short commentary is a progress line if the backend kept working, else part of the result
        keep = [x for x in held if x[0] == "thinking" or not d.get("working")]
        d["held"] = []
        await self._post(did, keep + chunks, progress=False)

    async def _progress(self, did: str) -> None:
        d = self.deleg.get(did)
        if d is None or d.get("progress_spoken") or not d.get("held") or d.get("res"):
            return                                               # a result is already on its way: no progress line
        d["progress_timer"] = None; d["progress_spoken"] = True
        await self._post(did, d["held"], progress=True)
        d["held"] = [x for x in d["held"] if x[0] == "thinking"]

    async def _post(self, did: str, chunks: list, progress: bool) -> None:
        d = self.deleg[did]
        if not self._mario_current(d):
            return
        com = "".join(c for k, c in chunks if k == "commentary").strip()
        thk = "\n".join(c for k, c in chunks if k == "thinking").strip()
        fmt_c, fmt_t = RESULT_FMT[self.lang]
        if progress:
            out = PROGRESS_FMT[self.lang].format(c="\n".join(x for x in (com, thk) if x))
        else:
            out = "\n\n".join(x for x in (fmt_c.format(c=com) if com else "", fmt_t.format(c=thk) if thk else "") if x)
        ok = await self.engine.tool_result(d["call_id"], out, speak=True)
        self._diag.event("delegation_result", "terminal", "accepted" if ok else "not_accepted", delegation_id=did, call_id=d.get("call_id"), text_chars=len(com) + len(thk))

    # ------------------------------------------------------------- input transcript
    def _user(self, a: np.ndarray, *, client_samples=None) -> None:
        if self.query_evidence:
            return self._accept_query_audio(a, client_samples)
        if self.user_t0 is None:
            self.user_t0 = self.timeline_ms
        self.user_audio.append(a)
        tot = sum(x.size for x in self.user_audio)
        while tot > 16000 * 30 and len(self.user_audio) > 1:      # keep at most the last 30 s
            tot -= self.user_audio.pop(0).size

    def _query_clock(self):
        return {"input_domain": self.id + ":accepted_pcm", "input_rate": self.rate,
                "asr_domain": self.id + ":asr_16k", "asr_rate": 16000, "unit": "sample", "origin": 0}

    def _query_envelope(self, **fields):
        return dict(version=QUERY_VERSION, session_id=self.id, clock=self._query_clock(), **fields)

    def _accept_query_audio(self, a, client_samples):
        # Actual accepted samples, NOT playback/wall time.
        if not a.size and not client_samples:
            return
        if self._source is None:
            self._source_epoch += 1
            self._source = {"source_id": self.id + ":src:" + str(self._source_epoch),
                            "input_epoch": self._source_epoch, "revision": 1,
                            "input_range": [self.input_samples, self.input_samples],
                            "frame_range": [self.input_frames, self.input_frames],
                            "asr_range": [self.asr_samples, self.asr_samples],
                            "idle_samples": 0, "rounding_error_num": 0,
                            "accepted_ns": time.monotonic_ns()}
        source = self._source
        if client_samples is None:
            source["idle_samples"] += int(a.size)
        else:
            self.input_samples += int(client_samples)
            self.input_frames += 1
        self.asr_samples += int(a.size)
        source["input_range"][1] = self.input_samples
        source["frame_range"][1] = self.input_frames
        source["asr_range"][1] = self.asr_samples
        n = source["asr_range"][1] - source["asr_range"][0] - source["idle_samples"]
        source["rounding_error_num"] = n * self.rate - (source["input_range"][1] - source["input_range"][0]) * 16000
        if self.asr_samples - source["asr_range"][0] <= 16000 * 30:
            if len(self.user_audio) >= 32:
                self.user_audio = [np.concatenate(self.user_audio)]
            self.user_audio.append(a)
        else:
            self._query_overflow = True

    def _cut_query_source(self):
        source, self._source = self._source, None
        if source is None:
            return None
        a = np.concatenate(self.user_audio) if self.user_audio else np.zeros(0, np.float32)
        self.user_audio, self.user_t0 = [], None
        if len(self._sources) >= QUERY_SOURCES:
            oldest = next(iter(self._sources))
            if not self._sources[oldest]["task"].done():
                self._query_overflow = True
            else:
                self._sources.pop(oldest)
        if len(self._sources) >= QUERY_SOURCES:
            self._query_overflow = True
            return None
        source["recognized_range"] = list(source["asr_range"])
        source["voiced_range"] = list(source["asr_range"])
        fr = a[:a.size // 320 * 320].reshape(-1, 320)
        voiced = np.flatnonzero(np.sqrt((fr ** 2).mean(1)) > 0.01) if fr.size else np.zeros(0, int)
        status = "pending"
        if self._query_overflow:
            status = "unavailable"
        elif voiced.size < 12:
            status = "empty"
        elif self.asr is None:
            status = "unavailable"
        else:
            lo, hi = max(0, int(voiced[0]) * 320 - 3200), min(a.size, (int(voiced[-1]) + 1) * 320 + 3200)
            origin = source["asr_range"][0]
            source["recognized_range"] = [origin + lo, origin + hi]
            source["voiced_range"] = [origin + int(voiced[0]) * 320, origin + (int(voiced[-1]) + 1) * 320]
            a = a[lo:hi]
        if sum(not r["task"].done() for r in self._sources.values()) >= 2:
            status = "unavailable"
        record = {"source": source, "status": status, "piece_count": 0,
                  "text_sha256": hashlib.sha256(b"").hexdigest(), "text": ""}
        sid = source["source_id"]
        self._sources[sid] = record
        if len(self._query_unbound) >= QUERY_SOURCES:
            self._query_unbound.pop(0)
            self._query_overflow = True
        self._query_unbound.append(sid)
        record["task"] = self._spawn(self._asr_source(record, a))
        self.asr_task = record["task"]
        return self.asr_task

    @staticmethod
    def _source_result(record):
        return {key: record[key] for key in ("source", "status", "piece_count", "text_sha256")}

    async def _asr_source(self, record, a):
        try:
            if record["status"] == "pending":
                async with self.asr_lock:
                    self._diag.event("asr_request", "start", "attempt", debug=True, input_item=record["source"]["source_id"], model_role="asr", audio_samples=a.size, rate=16000)
                    work = self._spawn(asyncio.to_thread(self.asr, a))
                    self._asr_workers.add(work)
                    work.add_done_callback(self._asr_workers.discard)
                    text = await asyncio.shield(work)
                if not isinstance(text, str):
                    raise ValueError("Invalid ASR result")
                raw = text.encode("utf-8")
                if len(raw) > QUERY_BYTES:
                    record["status"] = "unavailable"
                else:
                    record.update(text=text, text_sha256=hashlib.sha256(raw).hexdigest(),
                                  status="complete" if text.strip() else "empty")
                    if not text.strip():
                        record.update(text="", text_sha256=hashlib.sha256(b"").hexdigest())
            if record["status"] == "complete":
                text = record["text"]
                pieces = [text[i:i + 384] for i in range(0, len(text), 384)]
                if len(pieces) > 16:
                    record.update(status="unavailable", text="", text_sha256=hashlib.sha256(b"").hexdigest())
                else:
                    record["piece_count"] = len(pieces)
                    start, end = record["source"]["voiced_range"]
                    for i, piece in enumerate(pieces):
                        if self.closed:
                            return
                        await self.send({"type": "session.input_transcript.delta", "delta": piece,
                                         "start_ms": start * 1000 // 16000, "end_ms": (end * 1000 + 15999) // 16000,
                                         "query_evidence": self._query_envelope(source=record["source"], piece_index=i,
                                         piece_count=len(pieces), text_sha256=record["text_sha256"])})
        except asyncio.CancelledError:
            record.update(status="cancelled", text="", piece_count=0, text_sha256=hashlib.sha256(b"").hexdigest())
            raise
        except Exception:
            # No provider detail/customer text in ordinary logs.
            record.update(status="failed", text="", piece_count=0, text_sha256=hashlib.sha256(b"").hexdigest())
        finally:
            self._diag.event("asr_request", "terminal", record["status"], input_item=record["source"]["source_id"],
                             model_role="asr", text_chars=len(record["text"]), native_stop="unverified" if record["status"] == "cancelled" else None)
            if not self.closed:
                await self.send({"type": "session.input_transcript.completed",
                                 "query_evidence": self._query_envelope(**self._source_result(record))})

    def _capture_query(self):
        self._cut_user()
        ids = tuple(dict.fromkeys((*self._query_response, *self._query_unbound)))
        self._query_response, self._query_unbound = (), []
        return ids, {"input_samples": self.input_samples, "input_frames": self.input_frames,
                     "asr_samples": self.asr_samples}

    async def _delegate_query(self, e):
        call = e.get("call_id")
        task_text = (e.get("arguments") or {}).get("task")
        try:
            valid_task = isinstance(task_text, str) and len(task_text.encode("utf-8")) <= 4096
        except UnicodeError:
            valid_task = False
        if (not isinstance(call, str) or not 0 < len(call) <= 128
                or not all(33 <= ord(c) <= 126 for c in call) or not valid_task):
            await self.error("invalid_value", "Invalid bounded delegation.")
            return
        signature = hashlib.sha256(task_text.encode("utf-8")).hexdigest()
        if call in self._query_calls:
            if self._query_calls[call][0] != signature:
                await self.error("invalid_value", "Conflicting engine call identity.")
            return
        if len(self._query_calls) >= 32:
            await self.error("invalid_value", "Query delegation capacity exhausted.")
            return
        did = "item_" + uuid.uuid4().hex[:16]
        self._query_calls[call] = (signature, did)
        ids, horizon = e.get("_query_boundary") or self._capture_query()
        records = [self._sources[sid] for sid in ids if sid in self._sources]
        status = "unavailable"
        if records and len(records) == len(ids) and not self._query_overflow:
            tasks = [r["task"] for r in records]
            _, pending = await asyncio.wait(tasks, timeout=QUERY_WAIT_S)
            status = "timeout" if pending else next((r["status"] for r in records
                         if r["status"] not in ("complete", "empty")), "complete-through-input-horizon")
        if self.closed:
            return
        if any(sid not in self._sources for sid in ids):
            status = "unavailable"
        text = "".join(r["text"] for r in records) if status == "complete-through-input-horizon" else ""
        if status == "complete-through-input-horizon" and not text.strip():
            status = "empty"
        snapshot = self._query_envelope(delegation_id=did, status=status,
                    authority="asr-only; not semantic-commit", input_horizon=horizon,
                    sources=[self._source_result(r) for r in records],
                    query={"text": text, "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()} if text else None)
        if len(json.dumps(snapshot, ensure_ascii=False).encode("utf-8")) > QUERY_BYTES - 256:
            snapshot.update(status="unavailable", query=None, sources=[])
        self.deleg[did] = {"call_id": call, "chunks": [], "timer": None, "task": task_text, "t0": time.monotonic()}
        event = {"type": "session.delegation.created", "offset_ms": self.timeline_ms,
                 "delegation": {"id": did, "type": "delegation", "target": "client", "task": task_text,
                                "query_evidence": snapshot}}
        if len(json.dumps(event, ensure_ascii=False).encode("utf-8")) > QUERY_BYTES - 128:
            snapshot.update(status="unavailable", query=None, sources=[])
        await self.send(event)
        self._diag.event("delegation", "output", "created", delegation_id=did, call_id=call, count=len(ids), reason="no_query" if not text else "binding")

    def _playing(self) -> bool:
        browser_tail = self.playback is not None and any(
            r["terminal"] in (None, "done") and r["final_report"] is None and r["end"] > r["consumed"]
            for r in self.playback.owners.values())
        return bool(self.play) or self.play_buf.size > 0 or browser_tail

    def _barge_check(self, a) -> None:
        """User talks over Sophon -> stop playback now. The engine only cuts its history on barge-in
        (the testbench client stops its own player); GPT-Live clients expect the server to go silent."""
        x = np.concatenate([self.bi_rem, a]) if self.bi_rem.size else a
        n = x.size // 320; self.bi_rem = x[n * 320:].copy()
        for i in range(n):
            f = x[i * 320:(i + 1) * 320]; r = float(np.sqrt(np.mean(f * f)))
            thr = max(BARGE_MIN_RMS, self.bi_noise * 3.5)
            if r > thr:
                self.bi_voiced += 20; self.bi_gap = 0
            else:
                self.bi_noise = 0.95 * self.bi_noise + 0.05 * r if r < self.bi_noise * 3 else self.bi_noise
                self.bi_gap += 20
                if self.bi_gap >= 120:
                    if self._bi_logging:
                        self._diag.event("vad_stop", detector="energy", silence_ms=self.bi_gap)
                        self._bi_logging = False
                    self.bi_voiced = 0
            if self.bi_voiced >= BARGE_MS and not self._bi_logging:
                self._bi_logging = True
                self._diag.event("vad_start", detector="energy", threshold=thr, speech_ms=self.bi_voiced,
                                 owner_id=self.cur_rid, reason="gateway_vad", native_stop="unverified", playback="unknown")
            if self.bi_voiced >= BARGE_MS and (self._playing() or (self.mario is not None and self.mario.busy)):
                self.bi_voiced = 0
                self._drop_playback("barge-in (gateway VAD)")

    def _drop_playback(self, why: str) -> None:
        if self.playback is None:
            self._invalidate_mario()
        if self.playback is not None:
            for rid, owner in self.playback.owners.items():
                if owner["terminal"] is None or owner["terminal"] == "done" and owner["final_report"] is None:
                    self.playback.stop(rid)
            self._spawn(self._send_playback_events())
        for r in self.resp.values():
            if r.get("_send_log") is not None: r["_send_log"].finish("cancelled")
        self.play.clear(); self.play_buf = np.zeros(0, np.int16)
        self._send_buf_owner = None
        for r in self.resp.values():
            r["text"] = r["text"][: r["released"]]; r["done"] = True; r["dropped"] = True
        self._diag.event("playback_discard", "terminal", "local_only", owner_id=self.cur_rid, native_stop="unverified", native_drain="unsupported", playback="unknown")

    def _cut_user(self) -> asyncio.Task | None:
        """Close the user's segment (a reply or a delegation just started) and transcribe it."""
        if self.query_evidence:
            return self._cut_query_source()
        if self.asr_task is not None and not self.asr_task.done():
            return self.asr_task
        if not self.user_audio:
            return None
        a = np.concatenate(self.user_audio); t0 = self.user_t0 if self.user_t0 is not None else self.timeline_ms
        self.user_audio, self.user_t0 = [], None
        fr = a[: a.size // 320 * 320].reshape(-1, 320)
        voiced = np.flatnonzero(np.sqrt((fr ** 2).mean(1)) > 0.01) if fr.size else np.zeros(0, int)
        if voiced.size < 12 or self.asr is None:                  # < 0.24 s of speech: nothing to transcribe
            return None
        a = a[max(0, voiced[0] * 320 - 3200): min(a.size, (voiced[-1] + 1) * 320 + 3200)]
        start = t0 + int(voiced[0] * 20); end = t0 + int((voiced[-1] + 1) * 20)
        self.asr_task = asyncio.create_task(self._asr(a, start, end))
        return self.asr_task

    async def _asr(self, a, start, end) -> None:
        try:
            async with self.asr_lock:
                self._diag.event("asr_request", "start", "attempt", debug=True, model_role="asr", audio_samples=a.size, rate=16000)
                text = await asyncio.to_thread(self.asr, a)
        except asyncio.CancelledError:
            self._diag.event("asr_request", "terminal", "cancelled", model_role="asr", native_stop="unverified")
            raise
        except Exception:  # noqa: BLE001
            self._diag.event("asr_request", "terminal", "failed", model_role="asr", reason="unavailable"); return
        self._diag.event("asr_request", "terminal", "completed", model_role="asr", text_chars=len(text))
        pieces = split_pieces(text)
        if not pieces:
            return
        step = max(1, (end - start) // len(pieces))
        for i, p in enumerate(pieces):
            await self.send({"type": "session.input_transcript.delta", "delta": p, "start_ms": start + i * step, "end_ms": start + (i + 1) * step})
        self._diag.event("asr_transcript", "output", "disconnected" if self.closed else "published", model_role="asr", text_chars=len(text), count=len(pieces))

    # ------------------------------------------------------------- engine events
    async def _engine_events(self) -> None:
        q = self.engine.q
        while not self.closed:
            e = await q.get(); t = e["t"]
            if t in ("audio", "text"):
                if self.playback is not None:
                    native_rid = e.get("rid")
                    if (not native_rid or native_rid in self.playback.native_tombstones
                            or native_rid in self.playback.owners and not self.playback.accepts(native_rid)):
                        continue
                rid = e.get("rid") or self.cur_rid or ("r_" + uuid.uuid4().hex[:10])
                if self.playback is not None and rid not in self.playback.owners:
                    try:
                        self.playback.open(rid)
                    except PlaybackError:
                        await self.error("output_capacity", "Playback session capacity reached; reconnect required.")
                        continue
                    await self._send_playback_events()
                if rid not in self.resp or self.playback is None and rid != self.cur_rid:
                    self.cur_rid = rid
                    task = self._cut_user()
                    if self.query_evidence:
                        self._query_response = tuple(self._query_unbound)
                        self._query_unbound.clear()
                    if self.observation is not None and self.query_evidence:
                        # Immutable real-cut snapshot; ASR completion remains separate.
                        import copy
                        await self.observation.record("response_open", self.id, response_id=rid,
                            sources=[copy.deepcopy(self._sources[sid]["source"]) for sid in self._query_response],
                            input_horizon={"input_samples": self.input_samples, "input_frames": self.input_frames,
                                           "asr_samples": self.asr_samples})
                    prev = self.last_text.rstrip()
                    lead = ("。" if self.lang == "zh" else ". ") if prev and prev[-1] not in "。！？.!?，,～…" else ""
                    self.resp[rid] = {"text": lead, "released": 0, "audio_s": 0.0, "played_s": 0.0, "start_ms": None, "done": False, "asr": task, "_native_rid": e.get("rid")}
                r = self.resp[rid]
                if r.get("dropped"):
                    self._diag.once("stale_output", reason="retired", native_request=rid)
                    continue
                if t == "audio":
                    if self.playback is not None and (len(self.play) >= 4096 or
                            e["pcm"].size / e["sr"] + sum(x.size for x, _ in self.play) / self.rate > 30):
                        self.playback.stop(rid, "discard")
                        self.play = deque((x, owner) for x, owner in self.play if owner != rid)
                        await self._send_playback_events()
                        await self.error("output_capacity", "Playback queue capacity reached.")
                        continue
                    x = resample(e["pcm"], e["sr"], self.rate)
                    r["audio_s"] += x.size / self.rate
                    self.play.append((np.clip(x * 32768, -32768, 32767).astype(np.int16), rid))
                else:
                    d = clean_text(e["delta"], self.lang); r["text"] += d
                    if d.strip(): self.last_text = d
            elif t == "done":
                rid = e.get("rid") or self.cur_rid
                if self.playback is not None:
                    if not e.get("rid"):
                        continue
                    try:
                        # Retire the native ID even before its first output.
                        # Natural completion retains already-queued owner tails.
                        self.playback.done(rid)
                    except PlaybackError:
                        await self.error("output_capacity", "Playback session capacity reached; reconnect required.")
                    if e.get("status", "completed") != "completed" and rid in self.playback.owners:
                        self.playback.stop(rid, "discard")
                        self.play = deque((x, owner) for x, owner in self.play if owner != rid)
                        await self._send_playback_events()
                if rid in self.resp:
                    self.resp[rid]["done"] = True
                    if self.observation is not None and self.query_evidence:
                        await self.observation.record("native_done", self.id, response_id=rid,
                            native_status=e.get("status") if e.get("status") in ("completed","cancelled","failed","incomplete") else "unknown")
                if rid == self.cur_rid:
                    self.cur_rid = None
                if self.query_evidence:
                    self._query_response = ()
            elif t == "cancel":
                if self.playback is not None:
                    rid = e.get("rid")
                    if type(rid) is not str or not 0 < len(rid) <= 128 or not rid.strip():
                        # A missing target is not permission to cancel current B.
                        await self.error("unscoped_native_cancel", "Native cancel target unavailable; scoped playback controls remain available.")
                        continue
                    try:
                        self.playback.done(rid)
                    except PlaybackError:
                        await self.error("output_capacity", "Playback session capacity reached; reconnect required.")
                        continue
                    owner = self.playback.owners.get(rid)
                    if owner is not None and owner["final_report"] is None:
                        self.playback.stop(rid)
                        self.play = deque((x, target) for x, target in self.play if target != rid)
                        if rid in self.resp:
                            self.resp[rid].update(done=True, dropped=True)
                        await self._send_playback_events()
                    # Local output fencing only, not native drain, history
                    # repair or authoritative business cancellation.
                    continue
                if self.observation is not None and self.query_evidence:
                    await self.observation.record("cancel", self.id)
                self._drop_playback("barge-in (engine)")
            elif t == "tool_call":
                if e.get("name") != "delegate":
                    self._diag.once("tool_proposal", reason="binding", call_id=e.get("call_id")); continue
                if self.query_evidence and e.get("call_id") not in self._query_calls:
                    e = dict(e, _query_boundary=self._capture_query())
                self._spawn(self._delegate(e))           # never block the audio path while the transcript finishes
            elif t == "error":
                self._diag.once("engine_error", reason="native_error")
                if "closed" in (e.get("message") or ""):
                    await self.error("server_error", "engine connection lost"); await self.close("server_error"); return

    async def _delegate(self, e: dict) -> None:
        if self.closed:
            return
        if self.query_evidence:
            return await self._delegate_query(e)
        if self.mario is not None:
            if e["call_id"] in self._mario_calls:
                return  # internally owned engine-call replay: never recommit
            self._mario_calls.add(e["call_id"])
            self._invalidate_mario()
        turn = self._mario_turn
        task = self._cut_user()
        if task is not None:                                     # the client builds the task from the user's transcript: send it first
            try:
                await asyncio.wait_for(asyncio.shield(task), 3)
            except Exception:  # noqa: BLE001
                pass
        if self.closed or (self.mario is not None and turn != self._mario_turn):
            return
        did = "item_" + uuid.uuid4().hex[:16]
        what = (e.get("arguments") or {}).get("task")
        self.deleg[did] = {"call_id": e["call_id"], "chunks": [], "timer": None, "task": what, "t0": time.monotonic()}
        if DELEG_MODE == "model" and self.mario is None:
            self.deleg[did]["idle_timer"] = asyncio.get_running_loop().call_later(IDLE_UPDATE_S, lambda: self._spawn(self._idle_update(did)))
        event = {"type": "session.delegation.created", "offset_ms": self.timeline_ms,
                 "delegation": {"id": did, "type": "delegation", "target": "client", "task": what}}
        if self.mario is not None:
            self.deleg[did]["internal"] = True
        await self.send(event)
        if self.closed or (self.mario is not None and turn != self._mario_turn):
            return
        if self.mario is not None:
            epoch = self.mario.submit(event, turn_id="turn_" + str(turn))
            self.deleg[did]["mario_epoch"] = epoch
            self._diag.event("delegation", "start", "scheduled", delegation_id=did, call_id=e.get("call_id"), epoch=epoch)
        else:
            self._diag.event("delegation", "output", "created", delegation_id=did, call_id=e.get("call_id"))

    # ------------------------------------------------------------- output pump (continuous, real time)
    async def _send_playback_events(self):
        async with self._playback_send_lock:
            while self.playback is not None and self.playback.events and not self.closed:
                await self.send(self.playback.events.popleft())

    async def _playback_tick(self, n):
        """Split owner runs, with no padding/idle PCM in the negotiated domain."""
        remaining = n
        while remaining and self.play and not self.closed:
            x, rid = self.play.popleft()
            owner = self.playback.owners.get(rid)
            if owner is None or owner["terminal"] is not None:
                continue
            frame, tail = x[:remaining], x[remaining:]
            if tail.size:
                self.play.appendleft((tail, rid))
            try:
                self.playback.chunk(rid, frame.astype("<i2", copy=False).tobytes())
            except PlaybackError:
                self.playback.stop(rid, "discard")
                await self.error("output_capacity", "Playback PCM capacity reached.")
                continue
            r = self.resp.get(rid)
            if r is not None:
                if r["start_ms"] is None:
                    r["start_ms"] = self.timeline_ms
                r["played_s"] += frame.size / self.rate  # transmitted, NOT render consumption
                self.last_said = r["text"][:r["released"]] or self.last_said
            self.last_voice_t = time.monotonic()  # preserve the existing send-side update heuristic
            remaining -= frame.size
            await self._send_playback_events()
        self.playback.finish_ready({rid for _, rid in self.play})
        await self._send_playback_events()
        await self._release_text()

    async def _pump(self) -> None:
        n = self.rate * FRAME_MS // 1000
        t_next = time.monotonic()
        idle = True
        while not self.closed:
            t_next += FRAME_MS / 1000
            while time.monotonic() < t_next:                   # when the first audio of a reply arrives while idle, send it at once
                if idle and self.play:                          # instead of waiting for the next 100 ms tick
                    t_next = time.monotonic(); break
                await asyncio.sleep(min(0.01, max(0.0, t_next - time.monotonic())))
            if self.playback is not None:
                await self._playback_tick(n)
                idle = not self.play
                self.timeline_ms += FRAME_MS
                continue
            # Diagnostic contribution counts only; leave the legacy playback clock/ordering untouched.
            send_counts = {self._send_buf_owner: min(n, self.play_buf.size)} if self.play_buf.size else {}
            while self.play_buf.size < n and self.play:
                x, rid = self.play.popleft()
                contribution = min(x.size, n - self.play_buf.size)
                if rid in send_counts or len(send_counts) < 256:
                    send_counts[rid] = send_counts.get(rid, 0) + contribution
                else:
                    self._diag.once("send_binding", reason="capacity", mapping="unbound")
                self._send_buf_owner = rid
                r = self.resp.get(rid)
                if r is not None and r["start_ms"] is None:
                    r["start_ms"] = self.timeline_ms
                self.play_buf = np.concatenate([self.play_buf, x]) if self.play_buf.size else x
                self._play_rid = rid
            frame = self.play_buf[:n]; self.play_buf = self.play_buf[n:]
            if not self.play_buf.size: self._send_buf_owner = None
            voiced = frame.size
            idle = voiced == 0 and not self.play
            if frame.size < n:
                frame = np.concatenate([frame, np.zeros(n - frame.size, np.int16)])
            await self.send({"type": "session.output_audio.delta", "delta": base64.b64encode(frame.tobytes()).decode()})
            if voiced and not self.closed:
                for sent_rid, count in send_counts.items():
                    r = self.resp.get(sent_rid)
                    if r is not None and count:
                        if r.get("_send_log") is None:
                            r["_send_log"] = Output(self._diag, operation="gateway_send", native_request=r.get("_native_rid"),
                                                    owner_id=sent_rid, mapping="exact" if r.get("_native_rid") else "local_owner")
                        r["_send_log"].chunk("audio", samples=count, rate=self.rate, byte_count=count * 2)
            if voiced:
                self.last_voice_t = time.monotonic()
                r = self.resp.get(getattr(self, "_play_rid", None))
                if r is not None:
                    r["played_s"] += voiced / self.rate
                    self.last_said = r["text"][: r["released"]] or self.last_said
            await self._release_text()
            self.timeline_ms += FRAME_MS

    async def _release_text(self) -> None:
        for rid, r in list(self.resp.items()):
            if r["start_ms"] is None or r["released"] >= len(r["text"]):
                if r["done"] and r["start_ms"] is not None and r["released"] >= len(r["text"]) and not self.play and self.play_buf.size == 0:
                    if r.get("_send_log") is not None: r["_send_log"].finish("completed")
                    if self.observation is not None and self.query_evidence and not r.get("dropped"):
                        await self.observation.record("local_drained", self.id, response_id=rid)
                    self.resp.pop(rid, None)
                continue
            if r.get("asr") is not None and not r["asr"].done():
                continue                                          # the user's words go out before the reply's
            total = len(r["text"])
            finished_audio = r["done"] and not any(p[1] == rid for p in self.play) and self.play_buf.size == 0
            if finished_audio:
                upto = total
            else:
                rate = (total / r["audio_s"]) if (r["done"] and r["audio_s"] > 0) else (4.5 if CJK.search(r["text"]) else 14.0)
                upto = min(total, int((r["played_s"] + TRANSCRIPT_LEAD_MS / 1000) * rate))
            if upto > r["released"]:
                chunk = r["text"][r["released"]:upto]; r["released"] = upto
                for p in split_pieces(chunk):
                    await self.send({"type": "session.output_transcript.delta", "delta": p, "start_ms": self.timeline_ms, "end_ms": self.timeline_ms + FRAME_MS},
                                    _observation={"response_id": rid, "text_chars": len(p)})
                    if not self.closed and r.get("_send_log") is not None: r["_send_log"].chunk("text", count=len(p))

    async def _idle_feed(self) -> None:
        """The engine needs a steady input stream to notice silence (turn end, tool follow-ups): pad with silence when the client goes quiet."""
        z = np.zeros(1600, np.float32)
        while not self.closed:
            await asyncio.sleep(0.1)
            if time.monotonic() - self.last_client_audio > 0.3:
                self._user(z)
                await self.engine.send_audio(z)

    async def _finish_close(self, reason, caller):
        self.play.clear()
        self.play_buf = np.zeros(0, np.int16)
        if self.playback is not None:
            self.playback.close()
        for r in self.resp.values():
            if r.get("_send_log") is not None: r["_send_log"].finish("disconnected")
        for d in self.deleg.values():
            self._retire_deleg(d)
        tasks = set(self.tasks) | self._owned
        if self.asr_task is not None:
            tasks.add(self.asr_task)
        tasks.discard(caller)
        for task in tasks:
            if task not in self._asr_workers:
                task.cancel()
        try:
            try:
                if self.mario is not None:
                    await self.mario.close()
            finally:
                if tasks:
                    if self.query_evidence:
                        _, pending = await asyncio.wait(tasks, timeout=QUERY_WAIT_S)
                        if pending:
                            raise TimeoutError("Owned ASR/Live work remains pending after close budget.")
                    else:
                        await asyncio.gather(*tasks, return_exceptions=True)
        finally:
            try:
                await self.ws.send(json.dumps({"type": "session.closed", "reason": reason, "event_id": "ev_" + uuid.uuid4().hex[:12],
                                               "session": {"id": self.id, "status": "closed", "model": self.model, "expires_at": 0}}))
                await self.ws.close()
            except Exception:  # noqa: BLE001
                pass
            if self.engine is not None:
                await self.engine.close()
        self._diag.event("session_close", "terminal", "closed", reason="cleanup_complete"); self._diag.close()

    async def close(self, reason: str) -> None:
        if self._close_task is None:
            self.closed = True
            self._invalidate_mario()
            self._close_task = asyncio.create_task(self._finish_close(reason, asyncio.current_task()), name="live-session-close")
        interrupted = False
        while not self._close_task.done():
            try:
                await asyncio.shield(self._close_task)
            except asyncio.CancelledError:
                interrupted = True
            except Exception:
                self._diag.once("cleanup", reason="cleanup_incomplete")
                raise
        try:
            self._close_task.result()
        except BaseException:
            self._diag.once("cleanup", reason="cleanup_incomplete")
            raise
        if interrupted:
            raise asyncio.CancelledError


def static_response(path):
    """Serve only the page and its two owned assets; never resolve client paths."""
    assets = {"/": ("index.html", "text/html"), "/index.html": ("index.html", "text/html"),
              "/playback.js": ("playback.js", "text/javascript"),
              "/s1.js": ("s1.js", "text/javascript"),
              "/output-worklet.js": ("output-worklet.js", "text/javascript")}
    if path not in assets:
        return None
    name, mime = assets[path]
    try:
        with open(os.path.join(os.path.dirname(__file__), "static", name), "rb") as asset:
            body = asset.read()
    except OSError:
        return Response(404, "Not Found", Headers(), b"Not Found\n")
    return Response(200, "OK", Headers([("Content-Type", mime + "; charset=utf-8"),
                    ("Content-Length", str(len(body))), ("Cache-Control", "no-cache")]), body)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="0.0.0.0"); ap.add_argument("--port", type=int, default=8780)
    ap.add_argument("--engine", default="ws://127.0.0.1:8000/v1/realtime")
    ap.add_argument("--bridge", default="http://127.0.0.1:8700")
    ap.add_argument("--asr", default=os.environ.get("SOPHON_LIVE_ASR", "Qwen/Qwen3-ASR-0.6B-hf"))
    ap.add_argument("--path", default="/v1/live/sessions")
    ap.add_argument("--mode", choices=MODES, action="append", help="browser presentation only (default debug); ASR remains enabled")
    ap.add_argument('--s1b-direct-readonly', action='store_true',
                    help='enable the exact closed synthetic S1B session policy (default strict)')
    ap.add_argument('--timing-artifact-root', help='existing private artifact root for opt-in Realtime timing')
    ap.add_argument('--timing-file', help='new private bounded Realtime timing JSONL (default OFF)')
    ap.add_argument("--observation-config", help="Private task-owned metadata journal config (default OFF)")
    args = ap.parse_args()
    if bool(args.timing_artifact_root) != bool(args.timing_file):
        ap.error('--timing-artifact-root and --timing-file are required together')
    if args.timing_file:
        from .s1_diagnostics import DiagnosticsError, validate_target
        try: validate_target(args.timing_artifact_root, args.timing_file)
        except DiagnosticsError: ap.error('timing target rejected')
    if args.mode is not None and len(args.mode) != 1:
        ap.error("--mode must be supplied at most once")
    args.mode = args.mode[0] if args.mode else "debug"
    from contextlib import ExitStack
    with ExitStack() as stack:
        args.live_observation = None
        if args.observation_config:
            from .observation import Config, Journal
            args.live_observation = stack.enter_context(Journal(Config.from_file(args.observation_config)))
        _main(args)


def _main(args):
    mario_flag = os.environ.get("SOPHON_LIVE_MARIO", "0")
    if mario_flag not in ("0", "1"):
        raise ValueError("SOPHON_LIVE_MARIO must be 0 or 1.")
    args.mario_enabled = mario_flag == "1"
    args.mario_factory = None
    args.mario_bindings = None
    if args.mario_enabled:
        from .mario_bridge import DevBindings
        config_path = os.environ.get("SOPHON_LIVE_MARIO_CONFIG")
        if not config_path or not os.path.isabs(config_path):
            raise ValueError("Enabled Mario requires an explicit external configuration path.")
        with open(config_path, encoding="utf-8") as stream:
            args.mario_bindings = DevBindings.from_config(json.load(stream))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    configure(log)
    emit(log, "gateway", "configuration", "start", "observed", level=os.environ.get("SOPHON_LOG_LEVEL", "INFO"),
         detector="energy", model_role="asr", model_source="configured", configured_model=args.asr)
    asr = ASR(args.asr) if args.asr else None
    if asr is not None:
        asr(np.zeros(16000, np.float32))                         # warm up
    asr_lock = asyncio.Lock()

    kf = os.environ.get("SOPHON_LIVE_REALTIME_KEYS_FILE", "")
    realtime_keys = {l.split("#")[0].strip() for l in open(kf)} - {""} if kf and os.path.exists(kf) else set()
    allow_origins = {o.strip().rstrip("/") for o in os.environ.get("SOPHON_LIVE_ALLOW_ORIGINS", "").split(",") if o.strip()}

    def process_request(conn, req):
        path = req.path.split("?")[0]
        if req.headers.get("Upgrade", "").lower() != "websocket":
            asset = static_response(path)
            if asset is not None:
                return asset
        if path == "/health":
            return conn.respond(200, "ok\n")
        if path not in (args.path, "/v1/realtime"):
            return conn.respond(404, "Not Found\n")
        if path == "/v1/realtime" and realtime_keys:              # keyed access for external evaluators (e.g. Artificial Analysis)
            auth = req.headers.get("Authorization", "")
            proto = req.headers.get("Sec-WebSocket-Protocol", "")
            key = auth[7:].strip() if auth.startswith("Bearer ") else next(
                (p.strip()[len("openai-insecure-api-key."):] for p in proto.split(",") if p.strip().startswith("openai-insecure-api-key.")), "")
            if key not in realtime_keys:
                return conn.respond(401, "Unauthorized: invalid API key\n")
        origin = req.headers.get("Origin")
        if origin and origin.rstrip("/") not in allow_origins:   # like GPT-Live: no browser connections, except our own test page
            return conn.respond(403, "Forbidden: Origin header not allowed\n")
        if API_KEYS:
            auth = req.headers.get("Authorization", "")
            if not auth.startswith("Bearer ") or auth[7:].strip() not in API_KEYS:
                return conn.respond(401, "Unauthorized\n")
        return None

    async def handler(ws):
        from urllib.parse import parse_qs, urlparse
        u = urlparse(ws.request.path)
        if u.path == "/v1/realtime":                             # OpenAI Realtime face
            s = RealtimeSession(ws, args, asr, asr_lock, resample, (parse_qs(u.query).get("model") or ["sophon-realtime"])[0])
            await s.open()
            try:
                async for raw in ws:
                    if isinstance(raw, bytes):
                        continue
                    try:
                        ev = json.loads(raw, object_pairs_hook=mode_object)
                    except ValueError:
                        await s.error("Event is not valid JSON.", "invalid_json"); continue
                    await s.on_event(ev)
                    if s.closed:
                        break
            except websockets.ConnectionClosed:
                pass
            finally:
                await s.close()
            return
        s = LiveSession(ws, args, asr, asr_lock)
        try:
            async for raw in ws:
                if isinstance(raw, bytes):
                    continue
                try:
                    ev = json.loads(raw, object_pairs_hook=mode_object)
                except ValueError:
                    await s.error("invalid_json", "Event is not valid JSON."); continue
                await s.on_event(ev)
                if s.closed:
                    break
        except websockets.ConnectionClosed:
            pass
        finally:
            await s.close("client_disconnected")

    async def run():
        args.realtime_timing = None
        if args.timing_file:
            from .s1_diagnostics import GatewayTimingDiagnostics
            args.realtime_timing = await GatewayTimingDiagnostics.open(args.timing_artifact_root, args.timing_file)
        try:
            if args.mario_enabled:
                from .mario_bridge import MarioFactory
                args.mario_factory = await MarioFactory.open(args.mario_bindings)
            async with websockets.serve(handler, args.host, args.port, max_size=None, compression=None, process_request=process_request):
                emit(log, "gateway", "gateway_ready", "start", "ready", notice="Sophon Live gateway on")
                await asyncio.Future()
        finally:
            try:
                if args.mario_factory is not None: await args.mario_factory.close()
            finally:
                if args.realtime_timing is not None: await args.realtime_timing.close()
    asyncio.run(run())


if __name__ == "__main__":
    main()
