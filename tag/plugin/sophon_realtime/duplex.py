"""Sophon-Realtime full-duplex plugin (vLLM-Omni /v1/realtime): the framework handles sessions, audio intake, VAD and barge-in; turn-taking is decided by DuplexJev (the stage-0 model itself).

Flow (per session):
  - The client streams microphone audio continuously (session.update: turn_detection=server_vad, extra_body.auto_response=true).
  - After the user pauses, at checkpoints (default 0.2/0.35/0.5/0.8/1.3/2.0 s) a "turn question" request is sent to stage 0 (same wording as livekit-plugins-duplexjev:
    user finished / not finished / backchannel / thinking); P(finished) is read and a reply is triggered if it exceeds that checkpoint's threshold; fallback reply at 2 s.
  - Once the turn is judged finished, the next audio append sends a "reply" request: system + multi-turn history (user speech; assistant speech as spoken, or text for interrupted turns) + this turn's user speech.
  - If the user starts talking while the assistant speaks, the framework VAD barges in (server_vad's barge_in_on_speech).
Turn-question requests only emit one letter at stage 0 and never reach the talker (proc.py sees sophon_kind=check and forwards nothing; the talker finishes immediately with no text)."""
from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import os
import random
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass, field

import numpy as np
import pybase64 as base64
from vllm.logger import init_logger
from vllm.sampling_params import RequestOutputKind

from vllm_omni.engine.duplex.config import DuplexCapabilities
from vllm_omni.engine.duplex.contracts import DuplexAppendPlan, DuplexOutputAction, DuplexOutputDecision
from vllm.sampling_params import StructuredOutputsParams
from vllm_omni.engine.duplex.plugin import (DefaultDuplexModelSessionState, DuplexDataPlane, DuplexModelPlugin,
                                            DuplexRuntimeConfigError, PcmAppendBuffer, PcmAppendReservation)

from .logging_utils import Context, Output, configure, emit

logger = init_logger("vllm_omni.sophon_realtime.duplex")
configure(logger)
_diag = Context(logger, "tag")
emit(logger, "tag", "configuration", "start", "observed", level=os.environ.get("SOPHON_LOG_LEVEL", "INFO"))
if os.environ.get("SOPHON_DEBUG_DIR") or os.environ.get("SOPHON_DEBUG_WAV") == "1":
    emit(logger, "tag", "private_capture", "configuration", "enabled", reason="capture_enabled",
         capture_dir=bool(os.environ.get("SOPHON_DEBUG_DIR")), capture_wav=os.environ.get("SOPHON_DEBUG_WAV") == "1")


def _request_diag(info):
    return info.get("_diag", _diag) if info is not None else _diag

NATIVE_SPEECH_CONTROL_V1 = os.environ.get("SOPHON_NATIVE_SPEECH_CONTROL_V1", "0") == "1"
SR = 16000
CHECKS = [float(x) for x in os.environ.get("SOPHON_TURN_CHECKS", "0.2,0.35,0.5,0.8,1.3,2.0").split(",")]
THRS = [float(x) for x in os.environ.get("SOPHON_TURN_THRESHOLDS", "0.95,0.85,0.7,0.5,0.35,0.25").split(",")]
SPEECH_PROB = float(os.environ.get("SOPHON_SPEECH_PROB", "0.5"))
SPEC_AT = float(os.environ.get("SOPHON_SPEC_AT", "0.05"))       # after this much silence, speculatively start writing a reply (held silent until DuplexJev judges the turn finished); <=0 disables
RES_TIMEOUT = float(os.environ.get("SOPHON_RES_TIMEOUT", "15"))  # an append not confirmed by the framework within this time is rolled back (and a reply resent)
SPEC_MIN_SPEECH = float(os.environ.get("SOPHON_SPEC_MIN_SPEECH", "0.3"))   # only draft speculatively once the user has spoken this long (s)
MERGE_WINDOW = float(os.environ.get("SOPHON_MERGE_WINDOW", "2.0"))
FALLBACK_S = float(os.environ.get("SOPHON_TURN_FALLBACK", "2.0"))
RETRY_MAX = int(os.environ.get("SOPHON_RETRY_MAX", "3"))     # resends of a refused reply append
IGNORE_SHORT = os.environ.get("SOPHON_IGNORE_SHORT", "0") == "1"     # on fallback, ignore short backchannels (default off: leave it to the model; fallback replies as usual)
from .env import port as _port, vision as _vision
from . import tools as _tools
_tool_diagnostics = None
if os.environ.get("SOPHON_TOOL_DIAGNOSTICS_DIR"):
    # Startup-only opt-in: no diagnostic imports, clocks, writers or artifacts
    # on the default path. Capture initialization failures remain nonfunctional.
    try:
        from . import tool_diagnostics as _tool_diagnostics
    except Exception:
        pass
from .proc import strip_tags as _strip_tags, tag_clean as _tag_clean


def _display(s, final):
    return _strip_tags(_tag_clean(s, final))


def _fence_floor_patch() -> None:
    """vLLM-Omni builds an input append's fence from the *active response's* turn. When the user talks over a
    reply that never formally ends (overlapping turns, e.g. phone-style callers), the session's accepted fence has
    already moved to a newer turn, so every later append is rejected ("duplex fence mismatch") and the session
    goes deaf for good. Floor the append fence at the accepted turn of the same epoch. SOPHON_FENCE_FLOOR=0 disables."""
    if os.environ.get("SOPHON_FENCE_FLOOR", "1") == "0":
        return
    try:
        from vllm_omni.engine.duplex.session import helpers as _h
        from vllm_omni.engine.duplex.contracts import DuplexFence as _F
    except Exception:  # noqa: BLE001
        return
    if getattr(_h.append_fence, "_sophon_floor", False):
        return
    _orig = _h.append_fence

    def append_fence(session, payload, *a, **kw):
        f = _orig(session, payload, *a, **kw)
        acc = getattr(session, "accepted_fence", None)
        if acc is not None and acc.session_id == f.session_id and acc.epoch == f.epoch and acc.turn_id > f.turn_id:
            emit(logger, "tag", "fence_floor", "decision", "accepted", native_session=f.session_id, epoch=f.epoch, turn=acc.turn_id, mapping="exact")
            return _F(f.session_id, epoch=f.epoch, turn_id=acc.turn_id)
        return f
    append_fence._sophon_floor = True
    _h.append_fence = append_fence
from . import bridge as _bridge
VISION = _vision()                                                   # thinker has a vision tower (DuplexJevVision): accept camera frames
FRAME_TTL = float(os.environ.get("SOPHON_FRAME_TTL", "3.0"))        # camera frames older than this are no longer attached (seconds)
IMG_MAX = int(os.environ.get("SOPHON_IMG_MAX", "448"))               # frames are downscaled to fit within this side length before going to the model (~200 vision tokens)
SYS_CAM = {"zh": "用户开着摄像头，每轮会附上你此刻看到的画面。需要时自然地提到你看到的东西，不要每次都描述画面。",
           "en": "The user's camera is on; each turn includes what you currently see. Mention what you see naturally when relevant; don't describe the scene every time."}
REP_GUARD = os.environ.get("SOPHON_REP_GUARD", "0") == "1"           # repetition cut-off safeguard (default off)
MIN_RELEASE = float(os.environ.get("SOPHON_MIN_RELEASE", "0"))           # minimum pause before speaking once the model says "finished" ...
VAD_MINSTAT = os.environ.get("SOPHON_VAD_MINSTAT", "0") == "1"
# Noise-robust turn end: with steady background noise the energy VAD may never see "silence", so the turn model is never asked.
# While a user segment keeps going, ask DuplexJev every PERIODIC_S seconds; P(finished) >= PERIODIC_THR replies without waiting for silence.
PERIODIC_S = float(os.environ.get("SOPHON_PERIODIC_CHECK", "0"))            # 0 = off
PERIODIC_MIN = float(os.environ.get("SOPHON_PERIODIC_MIN", "1.0"))          # only after this much "speech"
PERIODIC_THR = float(os.environ.get("SOPHON_PERIODIC_THR", "0.9"))
PERIODIC_DYN = float(os.environ.get("SOPHON_PERIODIC_DYN", "4.0"))          # segment needs peak/median frame RMS >= this (~12 dB): real speech, not steady noise    # robust noise floor for noisy callers (street / phone); off by default
BC_RESUME = os.environ.get("SOPHON_BC_RESUME", "1") == "1"         # user only back-channels ("mm-hmm") over a reply that got cut off: continue that reply instead of answering the "mm-hmm"
BC_THR = float(os.environ.get("SOPHON_BC_THR", "0.5"))               # ... when the model's P(back-channel) is at least this (and above P(finished))
BC_WINDOW = float(os.environ.get("SOPHON_BC_WINDOW", "4.0"))         # ... and the cut happened within this many seconds
LEAD_TRIM = float(os.environ.get("SOPHON_LEAD_TRIM", "1.0"))           # drop up to this much leading silence from each spoken reply (s); 0 disables
MIN_RELEASE_AFTER = float(os.environ.get("SOPHON_MIN_RELEASE_AFTER", "1.0"))  # ... applied only after this much user speech (long turns breathe mid-sentence; short ones answer at once)
HIST_TURNS = int(os.environ.get("SOPHON_HIST_TURNS", "8"))
HIST_SEC = float(os.environ.get("SOPHON_HIST_SEC", "120"))
LET = "ABCDEFGHIJ"
TURN_Q = {"zh": ("用户现在处于什么话轮状态？", ["话说完了，可以接话", "句子没说完，还在继续", "简短附和，不是要接话", "还在组织语言，或要求先等一下"]),
          "en": ("Has the user finished speaking?", ["finished, the assistant can reply", "not finished, still talking",
                                                      "just a backchannel, not taking the turn", "hesitating or asking to wait"])}
TPL = {"en": ("Question: {q}", "Options:", "Answer with only the letter of the correct option.", "The user said: <|audio|>", 'The assistant had just said: "{c}"'),
       "zh": ("问题：{q}", "选项：", "请只回答正确选项的字母。", "用户说：<|audio|>", "助手刚才说的是：“{c}”")}
# Tag build: the system prompt the tag-writing LoRA (tl2) was trained with -- without it the model writes far fewer tags.
SYS = {'zh': '你是智子（Sophon），AI降临派（Adventists AI）训练的 Sophon 系列模型，能听、能看，也能说。你会直接听到用户的语音，你的回复会被直接合成为语音说出来。请像真人对话一样，用自然的口语一两句话回应用户，注意用户的情绪。只写要说出口的话，不要写括号说明、表情或格式符号；数字、日期、金额、符号和英文缩写都直接写成口语念法。需要时可以用声音标签表现笑声、咳嗽和重读。', 'en': "You are Sophon, a model of the Sophon series trained by Adventists AI (AI降临派); you can hear, see and speak. You hear the user's speech directly, and your reply will be spoken aloud. Respond the way a person would in conversation, in one or two natural spoken sentences, paying attention to the user's emotion. Write only the words to be spoken: no parenthetical notes, emoji or formatting; write numbers and symbols the way they are read aloud. When it fits, you may use sound tags for laughter, coughs and emphasis."}


def perm_of(qid, opts, seed=0):
    key = "\x1f".join([qid, "\x1e".join(opts), str(seed)]).encode()
    rng = random.Random(int.from_bytes(hashlib.blake2b(key, digest_size=8).digest(), "big"))
    p = list(range(len(opts))); rng.shuffle(p); return p


def turn_question(lang: str, said: str) -> tuple[str, list[int]]:
    q, opts = TURN_Q[lang]; tq, to, ti, head, sd = TPL[lang]; p = perm_of("turn", opts)
    s = " ".join((said or "").split())[-300:]
    text = (sd.format(c=s) + "\n\n" if s else "") + head + "\n\n" + "\n".join([tq.format(q=q), "", to] + [f"{LET[i]}. {opts[j]}" for i, j in enumerate(p)] + ["", ti])
    return text, p


_MODEL_ID = None


def _self_url():
    return os.environ.get("SOPHON_SELF_URL", "http://127.0.0.1:" + _port())


_WARM_STARTED = False
_WARM_CLOCK_ORIGIN = f"module-{time.monotonic_ns()}"


def _warmup_id(value):
    """A wire identity, never a payload-derived or timing-inferred join."""
    import re
    return value if type(value) is str and re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", value) and not value.startswith("bk_") else "unbound"


def _warmup_event(event, phase, outcome, *, started_ns=None, duration_field=None, **fields):
    """Backend process-clock observation; UTC is correlation only, not an operand."""
    now_ns = time.monotonic_ns()
    if started_ns is not None:
        fields[duration_field] = round((now_ns - started_ns) / 1_000_000, 3)
    if "exception_type" in fields and fields["exception_type"] not in (
            "TimeoutError", "URLError", "HTTPError", "ValueError", "TypeError", "RuntimeError",
            "OSError", "ConnectionError", "ConnectionClosed", "ConnectionClosedError",
            "ConnectionClosedOK", "JSONDecodeError", "CancelledError"):
        fields["exception_type"] = "OtherError"
    if "planned_request" in fields:
        fields["planned_request_id"] = fields["planned_request"]  # consumer alias, NOT a native request ID
    emit(logger, "tag", event, phase, outcome, mono_ms=round(now_ns / 1_000_000, 3),
         clock_domain="backend_monotonic", clock_origin=f"process-{os.getpid()}-{_WARM_CLOCK_ORIGIN}",
         session_id="unbound", turn_id="unbound", generation_id="unbound", delivery_id="unbound",
         native_request="unbound", mapping="unbound", native_mapping_verified=False, trace_complete=False, **fields)


def _warm_turn_check():
    """Three required cold turn checks, then bounded status/audio-qualified realtime warmup."""
    import math
    import urllib.request
    import uuid
    started_ns = time.monotonic_ns()
    completed_checks = initial_attempts = realtime_attempts = realtime_completed = 0
    _warmup_event("warmup_ready", "start", "attempt", completed_checks=0)

    def ready(outcome, **fields):
        _warmup_event("warmup_ready", "terminal", outcome, started_ns=started_ns,
                      duration_field="warmup_ready_ms", completed_checks=completed_checks,
                      initial_attempts=initial_attempts, initial_completed=completed_checks,
                      realtime_attempts=realtime_attempts, realtime_completed=realtime_completed, **fields)

    try:
        timeout_s = float(os.environ.get("SOPHON_WARMUP_HTTP_TIMEOUT_S", "10"))
        if not math.isfinite(timeout_s) or not 0 < timeout_s <= 60:
            raise ValueError("warmup HTTP socket budget must be in (0, 60]")
    except ValueError:
        ready("failed", reason="invalid_target", exception_type="ValueError")
        return
    for _ in range(3600):
        try:
            with urllib.request.urlopen(_self_url() + "/v1/models", timeout=5) as r:
                if r.status == 200: break
        except Exception:  # noqa: BLE001 -- existing bounded readiness poll
            pass
        time.sleep(1)
    else:
        ready("failed", reason="not_ready")
        return
    for i in range(3):
        initial_attempts += 1
        planned_request = "warmup-" + uuid.uuid4().hex
        check_ns = time.monotonic_ns()
        _warmup_event("warmup_turn_check", "start", "attempt", step=i, planned_request=planned_request, http_timeout_ms=round(timeout_s * 1000, 3))
        try:
            turn_prob_http(np.zeros(SR, np.float32), "en", "", timeout_s=timeout_s, warmup_step=i, planned_request=planned_request)
        except Exception as exc:  # noqa: BLE001 -- terminal startup failure, never retry
            _warmup_event("warmup_turn_check", "terminal", "failed", step=i, started_ns=check_ns,
                          duration_field="warmup_turn_check_ms", planned_request=planned_request, exception_type=type(exc).__name__)
            ready("failed", reason="not_ready")
            return
        completed_checks += 1
        _warmup_event("warmup_turn_check", "terminal", "completed", step=i, started_ns=check_ns,
                      duration_field="warmup_turn_check_ms", planned_request=planned_request)
    for i in range(2):  # retain only the existing remaining attempt for normal unavailability
        realtime_attempts += 1
        evidence = {"planned_request": "warmup-" + uuid.uuid4().hex}
        realtime_ns = time.monotonic_ns()
        _warmup_event("warmup_realtime", "start", "attempt", step=i, **evidence)
        try:
            ok = _warm_realtime(step=i, evidence=evidence)
        except Exception as exc:  # noqa: BLE001 -- unexpected/explicit failure is fatal
            _warmup_event("warmup_realtime", "terminal", "failed", step=i, started_ns=realtime_ns,
                          duration_field="warmup_realtime_ms", exception_type=type(exc).__name__, **evidence)
            ready("failed", reason="not_ready")
            return
        _warmup_event("warmup_realtime", "terminal", "completed" if ok else "unavailable", step=i,
                      started_ns=realtime_ns, duration_field="warmup_realtime_ms", **evidence)
        if ok:
            realtime_completed += 1
            ready("completed")
            return
    ready("failed", reason="not_ready")


def _warm_realtime(*, step=0, evidence: dict | None = None) -> bool:
    """A completed native response AND nonempty PCM16 for that same wire response ID."""
    import asyncio, base64 as _base64, binascii, contextlib, json as _json, wave
    import websockets
    # Caller owns this per-attempt snapshot; no global or cross-attempt success state.
    evidence = evidence if evidence is not None else {}
    evidence.update(response_id="unbound", response_status="unknown", strict_status=False, audio_chunks=0, audio_bytes=0)
    path = os.path.join(os.path.dirname(__file__), "deploy", "warmup.wav")
    with wave.open(path, "rb") as w:
        pcm = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768.0
    pcm = np.concatenate([np.zeros(SR // 2, np.float32), pcm, np.zeros(SR * 25, np.float32)]).astype("<f4")
    url = _self_url().replace("http://", "ws://").replace("https://", "wss://") + "/v1/realtime"

    async def run():
        try:
            async with websockets.connect(url, max_size=None) as ws:
                await ws.send(_json.dumps({"type": "session.update", "session": {
                    "modalities": ["audio", "text"], "input_audio_format": "pcm_f32le", "output_audio_format": "pcm16",
                    "turn_detection": {"type": "server_vad"}, "extra_body": {"auto_response": True, "language": "zh"}}}))

                async def rd():
                    audio_responses = {}
                    async for raw in ws:
                        e = _json.loads(raw)
                        if not isinstance(e, dict):
                            raise ValueError("invalid warmup event")
                        kind = e.get("type")
                        if kind in ("error", "response.failed", "response.cancelled", "audio.cancelled"):
                            raise RuntimeError("native warmup response failed")
                        if kind == "session.updated":
                            session = e.get("session")
                            if not isinstance(session, dict) or session.get("output_audio_format", "pcm16") != "pcm16":
                                raise ValueError("invalid negotiated warmup audio format")
                        elif kind in ("response.audio.delta", "response.output_audio.delta"):
                            rid = _warmup_id(e.get("response_id"))
                            if e.get("format", "pcm16") != "pcm16":
                                raise ValueError("invalid warmup audio format")
                            delta = e.get("delta")
                            if type(delta) is not str:
                                raise ValueError("invalid warmup audio delta")
                            try:
                                audio = _base64.b64decode(delta, validate=True)
                            except (ValueError, binascii.Error):
                                raise ValueError("invalid warmup audio encoding") from None
                            if len(audio) % 2:
                                raise ValueError("invalid warmup PCM16 alignment")
                            if audio and rid != "unbound":
                                if len(audio_responses) >= 16 and rid not in audio_responses:
                                    raise RuntimeError("warmup response capacity exceeded")
                                chunks, byte_count = audio_responses.get(rid, (0, 0))
                                audio_responses[rid] = (chunks + 1, byte_count + len(audio))
                        elif kind == "response.done":
                            response = e.get("response")
                            if not isinstance(response, dict):
                                raise ValueError("invalid warmup response")
                            rid = _warmup_id(response.get("id"))
                            status = response.get("status")
                            chunks, byte_count = audio_responses.get(rid, (0, 0))
                            has_audio = rid != "unbound" and byte_count > 0
                            ok = status == "completed" and has_audio
                            evidence.update(response_id=rid, response_status=status if status in ("completed", "failed", "cancelled", "incomplete") else "unknown",
                                            strict_status=status == "completed", audio_chunks=chunks, audio_bytes=byte_count)
                            _warmup_event("warmup_realtime_response", "terminal", "failed" if status in ("failed", "cancelled") else "completed" if ok else "unavailable",
                                          step=step, has_audio=has_audio, **evidence)
                            if status in ("failed", "cancelled"):
                                raise RuntimeError("native warmup response failed")
                            return ok
                    return False  # clean disconnect is not a completion receipt

                task = asyncio.create_task(rd())
                try:
                    n = SR * 80 // 1000
                    for k in range(0, pcm.size, n):
                        if task.done():
                            return await task  # observe reader failures, never just a done flag
                        await ws.send(_json.dumps({"type": "input_audio_buffer.append", "audio": base64.b64encode(pcm[k:k + n].tobytes()).decode(),
                                                   "format": "pcm_f32le", "sample_rate_hz": SR}))
                        await asyncio.sleep(0.08)
                    return await task if task.done() else False
                finally:
                    task.cancel()
                    try:
                        with contextlib.suppress(asyncio.CancelledError):
                            await task
                    finally:
                        with contextlib.suppress(websockets.ConnectionClosed):
                            await ws.send(_json.dumps({"type": "session.close"}))
        except websockets.ConnectionClosed:
            return False
    return asyncio.run(run())


def _warmup_http_json(req, timeout_s, step, operation, planned_request=None):
    """Trace urllib open-to-headers versus body-read/JSON; not a total request deadline."""
    import json as _json, urllib.request, uuid
    if step is None:  # preserve the ordinary live helper's timeout, body and diagnostics
        with urllib.request.urlopen(req, timeout=timeout_s) as r:
            return _json.load(r)
    fields = dict(step=step, operation=operation, planned_request=_warmup_id(planned_request) if planned_request is not None else "warmup-" + uuid.uuid4().hex,
                  http_timeout_ms=round(timeout_s * 1000, 3))
    if operation == "turn_check":
        # The selected server reads this header before adding its chatcmpl- prefix.
        # Keep the observed native response ID separate; a sent alias is not a receipt.
        req.add_header("X-Request-Id", fields["planned_request"])
        fields["client_request_id"] = fields["planned_request"]
    phase = "open_headers"
    phase_ns = time.monotonic_ns()
    _warmup_event("warmup_http", "start", "attempt", http_phase=phase, **fields)
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as r:
            _warmup_event("warmup_http", "terminal", "completed", http_phase=phase, started_ns=phase_ns,
                          duration_field="http_open_headers_ms", status_code=r.status, **fields)
            phase = "body_read"
            phase_ns = time.monotonic_ns()
            _warmup_event("warmup_http", "start", "attempt", http_phase=phase, **fields)
            result = _json.load(r)
    except Exception as exc:  # noqa: BLE001 -- annotate the observed boundary, leave failure with caller
        _warmup_event("warmup_http", "terminal", "failed", http_phase=phase, started_ns=phase_ns,
                      duration_field="http_open_headers_ms" if phase == "open_headers" else "http_body_read_ms",
                      exception_type=type(exc).__name__, **fields)
        raise
    _warmup_event("warmup_http", "terminal", "completed", http_phase=phase, started_ns=phase_ns,
                  duration_field="http_body_read_ms", response_id=_warmup_id(result.get("id")) if isinstance(result, dict) else "unbound", **fields)
    return result


def turn_prob_http(audio: np.ndarray, lang: str, said: str, *, timeout_s: float = 10, warmup_step: int | None = None, planned_request: str | None = None) -> tuple[float, float]:
    """Turn question: ask this server's stage 0 directly (/v1/chat/completions, text only, one token, with logprobs). Returns P(finished)."""
    import io, json as _json, urllib.request, wave
    global _MODEL_ID
    if _MODEL_ID is None:
        _MODEL_ID = _warmup_http_json(_self_url() + "/v1/models", 5, warmup_step, "models", planned_request)["data"][0]["id"]
    bio = io.BytesIO()
    with wave.open(bio, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
    text, perm = turn_question(lang, said)
    body = {"model": _MODEL_ID, "modalities": ["text"], "max_tokens": 1, "temperature": 0, "logprobs": True, "top_logprobs": 20,
            "sampling_params_list": [{"temperature": 0.0, "max_tokens": 1, "logprobs": 20}],
            "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": "user", "content": [{"type": "text", "text": text}, {"type": "input_audio", "input_audio": {"data": base64.b64encode(bio.getvalue()).decode(), "format": "wav"}}]}]}
    req = urllib.request.Request(_self_url() + "/v1/chat/completions", data=_json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    j = _warmup_http_json(req, timeout_s, warmup_step, "turn_check", planned_request)
    top = {}
    for tk in j["choices"][0]["logprobs"]["content"][0]["top_logprobs"]:
        k = tk["token"].strip()
        if k not in top or tk["logprob"] > top[k]: top[k] = tk["logprob"]
    z = np.array([top.get(LET[i], -1e9) for i in range(len(perm))]); z = np.exp(z - z.max()); z /= z.sum()
    return float(z[perm.index(0)]), float(z[perm.index(2)])       # P(finished), P(backchannel)


# ---------------------------------------------------------------- input buffer / session state
@dataclass
class _Res(PcmAppendReservation):
    owner: "SophonBuffer"
    operation_id: str
    payload: dict | None
    _active: bool = True
    t0: float = 0.0

    @property
    def active(self): return self._active

    @property
    def byte_count(self): return 0

    def commit(self):
        if self._active:
            self._active = False
            if self in self.owner.reservations:
                self.owner.reservations.remove(self)

    def rollback(self):
        if self._active and self.payload:
            self.owner._diag.event("append_reservation", "terminal", "rollback", operation="rollback")
            self.owner._not_sent(self.payload)
        self.commit()


@dataclass
class SophonBuffer(PcmAppendBuffer):
    """All plugin state for one session: this turn's user speech, silence timing, turn-check progress, multi-turn history."""
    _diag: object = field(default_factory=lambda: Context(logger, "tag_buffer", mapping="unbound"), init=False, repr=False, compare=False)
    utt: bytearray = field(default_factory=bytearray)       # this turn's user speech (float32 16k)
    fb_s: float | None = None                                # per-session overrides (runtime_config): fallback seconds
    minrel_s: float | None = None                            # minimum pause before speaking
    minrel_after_s: float | None = None                      # ... applied only after this much user speech
    last_play: dict | None = None                            # last completed reply: playback start / duration / history entry (used to truncate on barge-in)
    frame: str | None = None                                 # latest camera frame (base64 JPEG/PNG)
    frame_t: float = 0.0
    pre: bytearray = field(default_factory=bytearray)       # 0.6 s before speech onset (restores the start of the utterance)
    rem: np.ndarray = field(default_factory=lambda: np.zeros(0, np.float32))
    # Opt-in latch set only by the ordered session.metadata handler, never by a
    # request planner. Audio ownership follows voiced source, not idle silence.
    input_correlation: bool = False
    input_item_id: str | None = None
    input_retired: set = field(default_factory=set)
    rem_input_item_id: str | None = None
    rem_input_owners: list = field(default_factory=list)       # at most 319 per-sample origins
    pre_input_owners: list = field(default_factory=list)       # (voiced, owner), one per 20 ms preroll frame
    utt_input_item_id: str | None = None
    utt_input_seen: bool = False                             # None after voiced input means mixed/unbound
    prev_user_input_item_id: str | None = None
    # Metadata only: <=3 source witnesses per utterance; <=256 routine records
    # per buffer lifetime. Payloads freeze these BEFORE _accept_reply resets.
    _input_witnesses: list = field(default_factory=list, repr=False)
    _owner_observation_seq: int = 0
    _owner_utterance_seq: int = 0                       # buffer-local, NOT native turn
    _owner_witness_overflow: bool = False
    noise: float = 0.003
    pc_last: float = 0.0
    pc_hit: bool = False
    seg_rms: object = field(default_factory=list)
    _rms_hist: object = field(default_factory=lambda: __import__('collections').deque(maxlen=100))
    voiced_ms: float = 0.0
    speech_ms: float = 0.0
    silence_ms: float = 0.0
    next_check: int = 0
    pending_reply: bool = False
    check_inflight: bool = False
    decision: tuple | None = None                            # (should reply?, decision time): takes effect after the framework has handled the turn question's listen event
    decision_ready: bool = False
    t_sil: float = 0.0
    t_reply: float = 0.0                                     # time the previous reply was emitted
    prev_user: object = None                                 # user speech behind the previous reply (merged back in when recovering from a premature reply)
    prev_rid: str | None = None
    merge_pending: bool = False
    last_turn: int | None = None                             # turn_id when the framework accepted the last append (the plugin keeps its own monotonic turn so a reply's stale turn can't cause fence conflicts)
    inflight_t: float = 0.0                                  # time the last append was sent; no new append until it actually runs (produces output)
    gen: int = 0                                             # +1 whenever the user resumes speaking / a reply is emitted; invalidates in-flight turn checks
    fallback: bool = False
    mute_rid: str | None = None                              # premature-reply recovery: stop sending audio for this reply
    spec_id: str | None = None                               # current speculative reply (not yet released)
    spec_gen: int = -1
    max_pf: float = 0.0                                      # max P(finished) across this turn's turn questions
    last_pb: float = 0.0                                     # latest P(backchannel)
    lang: str = "zh"
    history: list = field(default_factory=list)              # [{"user": np, "a_audio": np|None, "a_text": str}]
    last_said: str = ""
    tool_mocks: dict = field(default_factory=dict)            # session extra_body.tool_mocks (server-side mock executor)
    retry: dict | None = None                                # a reply append the framework did not accept: send it again as soon as appends are allowed
    tool_followup: bool = False                              # a tool result is in history: speak the answer as soon as the user is silent
    say_q: list = field(default_factory=list)                # texts to speak verbatim (bridge /say), each as its own reply once the user is silent
    need_bind: bool = False                                  # a say arrived for a key no session has registered yet: announce ours
    tool_mode: str = "mock"                                   # "mock": run tool_mocks here; "client": hand calls to the gateway over the bridge
    bridge_key: str | None = None
    call_entry: dict = field(default_factory=dict)           # client mode: call_id -> history entry the call belongs to
    client_followup: dict | None = None                      # pending client receipt owner; never move its result onto a newer turn
    call_state: dict = field(default_factory=dict)           # retained registered call identity/generation and first factual receipt
    speech_control: dict | None = None                       # independently negotiated, server-only v1; no state when OFF
    early_calls: list = field(default_factory=list)          # client mode: calls already announced when the thinker finished (before the audio did)
    cut: dict | None = None                                  # last reply cut off by the user speaking: {"t", "said" (text actually heard), "rid"}
    resume_pending: bool = False                             # the model judged this as a back-channel: continue the cut reply
    owner_active: object = None                              # injected by the plugin: the reply now playing (rid, text, seconds generated, start time, prefix)
    reservations: list = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)
    owner_release: object = None                             # injected by the plugin: release a speculative reply (returns False if it already finished generating and can't be released)
    owner_drop: object = None

    @staticmethod
    def _valid_input_item_id(value):
        return (type(value) is str and 1 <= len(value) <= 128 and value.isascii()
                and all(c.isalnum() or c in "_-" for c in value))

    def latch_input_item_id(self, input_item_id: str | None) -> None:
        """Ordered metadata ingress before associated audio; None clears, never opts out.

        At most 256 identities per buffer, including the active owner. This is
        not an evicting cache: None can always clear at capacity, but no old
        identity may become reusable after its tombstone disappears.
        """
        if input_item_id is not None and not self._valid_input_item_id(input_item_id):
            raise DuplexRuntimeConfigError("Sophon input correlation: invalid input_item_id")
        with self.lock:
            if input_item_id != self.input_item_id:
                if input_item_id in self.input_retired:
                    raise DuplexRuntimeConfigError("Sophon input correlation: retired input_item_id")
                if input_item_id is not None and len(self.input_retired) + int(self.input_item_id is not None) >= 256:
                    raise DuplexRuntimeConfigError("Sophon input correlation: identity capacity")
                if self.input_item_id is not None: self.input_retired.add(self.input_item_id)
                self.input_item_id = input_item_id
            self.input_correlation = True
            if input_item_id is None:
                # Explicit owner-clear is cancellation, not a new source owner.
                # Close the old utterance with the existing reset primitive;
                # neither its partial frame nor voiced preroll may enter B.
                if self.spec_id is not None and self.owner_drop is not None:
                    self.owner_drop(self.spec_id)
                self.clear()
                self._undo_merge(); self._reset_turn()
                self.pre.clear(); self.pre_input_owners.clear()
                self.rem = np.zeros(0, np.float32)
                self.rem_input_item_id = None; self.rem_input_owners.clear()
                self.retry = None; self.inflight_t = 0.0

    def _input_voiced(self, owner):
        """Caller holds lock. Mixed or unknown voiced input stays unbound."""
        if not self.utt_input_seen:
            self.utt_input_item_id = owner; self.utt_input_seen = True
        elif self.utt_input_item_id != owner:
            self.utt_input_item_id = None

    def _owner_witness(self, boundary, *, source, retain=False, context=None, **fields):
        """Caller holds buf.lock. No spec lock, writer, audio or text access.

        Observation follows the state operation. Early request/turn mappings are
        explicitly unbound, not inherited from the previous planner's fence.
        """
        if self._owner_observation_seq >= 256:
            self._owner_witness_overflow = True
            return None
        self._owner_observation_seq += 1
        diagnostic = context if context is not None else self._diag
        values = dict(owner_buffer=f'buffer-{id(self)}', owner_utterance_seq=self._owner_utterance_seq,
            owner_observation_seq=self._owner_observation_seq, owner_boundary=boundary, owner_source=source,
            planned_request='unbound', native_request='unbound', turn=None, epoch=None, mapping='unbound',
            current_input_item_id=self.input_item_id, owner_witness_complete=True)
        values.update(fields)
        if self._owner_observation_seq == 256:
            # Reserve the last routine record for explicit loss of coverage.
            self._owner_witness_overflow = True
            values.update(reason='witness_limit', owner_witness_complete=False)
        row = diagnostic.timed_event('input_owner_witness', 'decision', 'observed', **values)
        if self._owner_witness_overflow:
            return None
        if retain and row is not None:
            if len(self._input_witnesses) < 3: self._input_witnesses.append(row)
            else: self._owner_witness_overflow = True
        return row

    def _observe_input_voiced(self, owner, source):
        """Only witness first assignment/first loss; original sticky-null logic owns state."""
        seen, previous = self.utt_input_seen, self.utt_input_item_id
        self._input_voiced(owner)
        if not seen or previous is not None and self.utt_input_item_id is None:
            self._owner_witness('first_assignment' if not seen else 'null_transition', source=source, retain=True,
                utt_input_seen_before=seen, utt_input_seen_after=self.utt_input_seen,
                utt_input_item_id_before=previous, utt_input_item_id_after=self.utt_input_item_id,
                contributing_input_item_id=owner)

    def _input_snapshot(self, origin):
        owner = origin.get("input_item_id") if origin.get("input_correlation") is True else None
        return {"input_correlation": True, "input_item_id": owner if self._valid_input_item_id(owner) else None}

    @property
    def pending_byte_count(self): return len(self.utt)

    def clear(self):
        # The framework calls clear() at reply end, barge-in, etc.: drop only unconfirmed appends, keep this turn's user speech --
        # the user may already be talking (what they said while barging in is the start of the next utterance); clearing it would lose that and cause a false "finished"
        for r in self.reservations: r._active = False
        self.reservations.clear(); self.check_inflight = False; self.decision = None

    def _reset_turn(self):
        self.utt_input_item_id = None; self.utt_input_seen = False
        self._input_witnesses.clear(); self._owner_utterance_seq += 1
        self.pc_hit = False; self.seg_rms = []; self.tool_followup = False; self.client_followup = None; self.max_pf = 0.0; self.last_pb = 0.0; self.spec_id = None; self.gen += 1; self.utt.clear(); self.speech_ms = 0.0; self.silence_ms = 0.0; self.next_check = 0; self.voiced_ms = 0.0
        self.pending_reply = False; self.check_inflight = False; self.decision = None; self.decision_ready = False; self.resume_pending = False

    def _not_sent(self, payload):
        """An append never reached the engine (rolled back, or its reservation timed out)."""
        self.inflight_t = 0.0
        if payload.get("sophon_kind") != "reply":
            self.check_inflight = False; return
        sid = payload.get("spec_id")
        if sid and self.spec_id == sid:                        # speculative draft not released yet: forget it; the normal path emits a fresh reply
            self.spec_id = None
            if self.owner_drop is not None: self.owner_drop(sid)
            return
        if sid:                                                # already released as the answer: resend it as a normal reply
            payload = {k: v for k, v in payload.items() if k != "spec_id"}
        n = int(payload.get("sophon_retry", 0)) + 1
        if n > RETRY_MAX:                                      # the same append keeps being refused (e.g. a deterministic plugin error): give up instead of resending forever
            self._diag.event("append_retry", "terminal", "exhausted", attempt=n - 1); return
        self.retry = dict(payload, sophon_retry=n)             # committed reply (utterance already moved out of self.utt): resend it as is
        self._diag.event("append_retry", "decision", "retry", reason="not_accepted", attempt=n)

    def _undo_merge(self):
        """The turn is discarded (not real speech): a merge & abort of the previous reply it triggered no longer applies -- that reply stands."""
        if self.mute_rid is not None or self.merge_pending:
            self._diag.event("turn_merge", "decision", "rollback", reason="merge")
        self.mute_rid = None; self.merge_pending = False

    def _speech_expire(self, *, barge_in=False):
        """Caller holds buf.lock. Lease recovery never asserts engine/device stop."""
        sc = self.speech_control
        if sc is None or sc["owner"] is None:
            return False
        if barge_in or time.monotonic() >= sc["expires"]:
            self.pending_reply = False; self.resume_pending = False; self.decision = None
            self.decision_ready = False; self.check_inflight = False; self.pc_hit = False
            self.spec_id = None; self.retry = None; self.say_q.clear()
        if time.monotonic() >= sc["expires"]:
            sc.update(generation=sc["generation"] + 1, owner=None, pending=None,
                      request_id=None, expires=0.0, fenced=True)
            self.tool_followup = False; self.client_followup = None
            return False
        if barge_in:
            sc.update(generation=sc["generation"] + 1, pending=None, request_id=None, fenced=True)
            self.tool_followup = False; self.client_followup = None
        return True

    def _speech_append(self, operation_id, allow_emit):
        """Existing append owner, one queued utterance, no microphone holding."""
        sc = self.speech_control
        pending = sc["pending"]
        if (pending is None or self.speech_ms != 0 or not allow_emit
                or self.reservations or self.inflight_t or sc["fenced"]):
            return None
        sc["pending"] = None
        self.prev_user = None; self.t_reply = time.monotonic()
        p = {"audio": base64.b64encode(np.zeros(SR // 10, np.float32).tobytes()).decode(),
             "format": "pcm_f32le", "sample_rate_hz": SR, "is_speech": True,
             "sophon_kind": "reply", "sophon_buf": id(self), "lang": self.lang,
             "say": pending["text"], "speech_control": {"generation": sc["generation"], "owner": sc["owner"]}}
        return self._res(operation_id, p)

    def clear_force_listen(self): pass
    def has_pending(self): return bool(self.utt)
    def has_reserved(self): return bool(self.reservations)

    def _quiet_out(self):
        """No reply is being generated or still playing (a say waits for the current reply instead of cutting it)."""
        if self.owner_active is not None and self.owner_active(id(self)) is not None:
            return False
        lp = self.last_play
        return lp is None or time.monotonic() >= lp["t0"] + lp["dur"]

    def _res(self, op, payload):
        if payload is not None and self.speech_control is not None:
            sc = self.speech_control
            payload.setdefault("speech_control", {"generation": sc["generation"], "owner": sc["owner"]})
        if payload is not None and self.input_correlation:
            # Synthetic say/bind/speech-control output has no verified input.
            payload.setdefault("input_correlation", True); payload.setdefault("input_item_id", None)
        if payload is not None and self.input_correlation:
            row = self._owner_witness("reservation_creation", source="payload",
                owner_utterance_seq=payload.get("_sophon_owner_utterance_seq", self._owner_utterance_seq),
                payload_input_item_id=payload.get("input_item_id"))
            # A retry keeps the original source proof and the latest reservation,
            # not an ever-growing list of equivalent reservation observations.
            source_rows = [r for r in payload.get("_sophon_owner_witnesses", ())
                           if r.get("owner_boundary") != "reservation_creation"]
            payload["_sophon_owner_witnesses"] = [*source_rows[:3], *([row] if row else [])]
            payload["_sophon_owner_witness_complete"] = (payload.get("_sophon_owner_witness_complete", True)
                                                        and len(source_rows) <= 3 and not self._owner_witness_overflow)
        r = _Res(self, op, payload); r.t0 = time.monotonic(); self.reservations.append(r)
        if payload is not None: self.inflight_t = r.t0
        return r

    def prepare_append(self, payload, *, operation_id, chunk_period_ms, allow_emit):
        if payload.get("format") != "pcm_f32le" or payload.get("sample_rate_hz") != SR:
            raise ValueError("Sophon duplex requires normalized 16 kHz pcm_f32le")
        vf = [f for f in (payload.get("video_frames") or []) if isinstance(f, str) and f]
        if vf:
            with self.lock: self.frame = vf[0]; self.frame_t = time.monotonic()
        raw = base64.b64decode(payload.get("audio", ""), validate=True)
        dur = len(raw) / 4 / SR * 1000.0
        # silence timing uses a 20 ms energy VAD (adaptive noise floor, same rule as the testbench gateway); the framework's is_speech has a silence_duration tail and Silero probabilities also linger ~0.5 s
        x = np.frombuffer(raw, dtype="<f4")
        with self.lock:
            owner = self.input_item_id if self.input_correlation else None
            remainder = self.rem
            prefix_owners = (list(self.rem_input_owners) if len(self.rem_input_owners) == remainder.size
                             else [None] * remainder.size)
            incoming_samples = x.size
            if remainder.size:
                x = np.concatenate([remainder, x])
            n = x.size // 320; self.rem = x[n * 320:].copy()
            self.rem_input_owners = ([owner] * self.rem.size if n else
                                     prefix_owners + [owner] * incoming_samples)
            remaining = set(self.rem_input_owners)
            self.rem_input_item_id = next(iter(remaining)) if len(remaining) == 1 else None
            for i in range(n):
                f = x[i * 320:(i + 1) * 320]; r = float(np.sqrt(np.mean(f * f))); fb = f.tobytes()
                if VAD_MINSTAT:                                       # noise floor = min frame RMS over the last 2 s, tracked on every frame (speech has gaps; steady background noise does not)
                    self._rms_hist.append(r)
                    nm = min(self._rms_hist)
                    self.noise = nm if nm < self.noise else 0.97 * self.noise + 0.03 * nm
                thr = max(0.012, self.noise * 3.5)
                frame_owner = owner
                if i == 0 and remainder.size:
                    # Preserve each pending sample's origin: aggregate RMS can
                    # hide A's voice when later quiet B fragments dilute it.
                    # Quiet prefix samples contribute no voiced owner, just as
                    # quiet preroll does. This is independent of chunk splits.
                    voiced_owners = {prefix_owners[j] for j in range(remainder.size)
                                     if abs(float(f[j])) > thr}
                    if np.any(np.abs(f[remainder.size:]) > thr): voiced_owners.add(owner)
                    frame_owner = next(iter(voiced_owners)) if len(voiced_owners) == 1 else None
                if self.speech_ms == 0:
                    self.pre.extend(fb)
                    if len(self.pre) > int(0.6 * SR) * 4: del self.pre[: len(self.pre) - int(0.6 * SR) * 4]
                    self.pre_input_owners.append((r > thr, frame_owner))
                    self.pre_input_owners = self.pre_input_owners[-30:]
                    if r > thr:
                        self.voiced_ms += 20
                        if self.voiced_ms >= 100:
                            if self.speech_control is not None: self._speech_expire(barge_in=True)
                            lp = self.last_play; self.last_play = None
                            if lp is not None:
                                played = time.monotonic() - lp["t0"] - 0.25     # onset detection lags ~0.1 s + client buffering ~60 ms, etc.
                                if 0 <= played < lp["dur"] - 0.3:
                                    # user speaking while Sophon talks = barge-in: history keeps only what was actually spoken
                                    e = lp["entry"]; frac = max(0.0, played / lp["dur"]); n = int(len(lp["text"]) * frac)
                                    e["a_text"] = lp["text"][:n] + "……（被用户打断）"
                                    e["a_audio"] = e["a_audio"][: int(played * SR)] if e.get("a_audio") is not None and played > 0.5 else None
                                    self.last_said = lp["text"][:n]
                                    self.cut = {"t": time.monotonic(), "said": _trim_said(lp.get("prefix", "") + lp["text"][:n])}
                                    e["a_text"] = lp.get("prefix", "") + e["a_text"]
                                    self._diag.event("history_cut", "decision", "estimated", position_source="estimated", position_ms=max(0, played * 1000), audio_ms=lp["dur"] * 1000, text_chars=n, playback="unknown")
                            elif self.owner_active is not None:
                                act = self.owner_active(id(self))         # cut while the reply is still being generated: estimate what was heard from playback time
                                if act is not None:
                                    rid_a, text_a, gen_a, t_out_a, pre_a = act; played = time.monotonic() - t_out_a - 0.25
                                    if played > 0 and gen_a > 0 and text_a:
                                        n = int(len(text_a) * min(1.0, played / gen_a))
                                        self.cut = {"t": time.monotonic(), "said": _trim_said(pre_a + text_a[:n]), "rid": rid_a}
                                        self._diag.event("history_cut", "decision", "estimated", native_request=rid_a, position_source="estimated", position_ms=max(0, played * 1000), audio_ms=gen_a * 1000, playback="unknown")
                            if self.prev_user is not None:
                                # Current metadata is necessary, never sample proof.
                                # Inspect ALL voiced preroll contributors before any
                                # previous audio/owner can enter the new utterance.
                                origins = {o for voiced, o in self.pre_input_owners if voiced}
                                source_owner = next(iter(origins)) if len(origins) == 1 else None
                                verified = (self.input_correlation and self._valid_input_item_id(source_owner)
                                    and source_owner == self.input_item_id and source_owner not in self.input_retired
                                    and (not self.utt_input_seen or self.utt_input_item_id == source_owner))
                                previous_owner = self.prev_user_input_item_id
                                age = time.monotonic() - self.t_reply
                                reason = ('merge_expired' if age >= MERGE_WINDOW else
                                    'previous_unbound' if not self._valid_input_item_id(previous_owner) else
                                    'source_unbound' if not verified else
                                    'cross_owner' if previous_owner != source_owner or previous_owner in self.input_retired else
                                    'same_owner')
                                merge = reason == 'same_owner'
                                self._owner_witness('recovery_decision', source='recovery', retain=True,
                                    reason=reason, accepted=merge, previous_input_item_id=previous_owner,
                                    previous_owner_retired=previous_owner in self.input_retired,
                                    source_input_item_id=source_owner, source_owner_verified=verified,
                                    utt_input_seen_before=self.utt_input_seen, utt_input_seen_after=self.utt_input_seen,
                                    utt_input_item_id_before=self.utt_input_item_id, utt_input_item_id_after=self.utt_input_item_id)
                                if merge:
                                    self._observe_input_voiced(previous_owner, 'recovery')
                                    self.utt.extend(np.asarray(self.prev_user, np.float32).tobytes()); self.merge_pending = True; self.mute_rid = self.prev_rid
                                    self._diag.event("turn_merge", "decision", "merge", reason="merge", native_request=self.prev_rid, elapsed_ms=age * 1000)
                            self.prev_user = None
                            for voiced, pre_owner in self.pre_input_owners:
                                if voiced: self._observe_input_voiced(pre_owner, "preroll")
                            self.pre_input_owners.clear()
                            self.utt.extend(self.pre); self.pre.clear(); self.speech_ms = self.voiced_ms; self.silence_ms = 0.0; self.next_check = 0
                    else:
                        self.voiced_ms = 0; self.noise = 0.98 * self.noise + 0.02 * min(r, 0.05)
                else:
                    self.utt.extend(fb)
                    if PERIODIC_S > 0: self.seg_rms.append(r)
                    if r > thr:
                        self._observe_input_voiced(frame_owner, "frame")
                        if self.silence_ms > 0:
                            self.gen += 1; self.check_inflight = False; self.pending_reply = False
                            if self.spec_id is not None: self.owner_drop(self.spec_id); self.spec_id = None
                        self.speech_ms += 20; self.silence_ms = 0.0; self.next_check = 0
                    else:
                        if self.silence_ms == 0: self.t_sil = time.monotonic()
                        self.silence_ms += 20
            now = time.monotonic()
            for r in list(self.reservations):                 # on framework errors commit/rollback may never be called: give up after RES_TIMEOUT and roll back
                if now - r.t0 > RES_TIMEOUT:
                    self._diag.event("append_reservation", "terminal", "timeout", elapsed_ms=RES_TIMEOUT * 1000)
                    r.rollback()
            if self.inflight_t and now - self.inflight_t > 3.0:
                self.inflight_t = 0.0
            if self.speech_control is not None and self._speech_expire():
                return self._speech_append(operation_id, allow_emit)
            if self.need_bind and self.bridge_key is None and self.speech_ms == 0 and allow_emit and not self.reservations and not self.inflight_t:
                self.need_bind = False
                p = {"audio": base64.b64encode(np.zeros(SR // 10, np.float32).tobytes()).decode(), "format": "pcm_f32le", "sample_rate_hz": SR,
                     "is_speech": True, "sophon_kind": "bind", "sophon_buf": id(self), "lang": self.lang}
                return self._res(operation_id, p)
            if self.say_q and self.speech_ms == 0 and allow_emit and not self.reservations and not self.inflight_t and self._quiet_out():
                text = self.say_q.pop(0); self.prev_user = None; self.t_reply = time.monotonic()
                p = {"audio": base64.b64encode(np.zeros(SR // 10, np.float32).tobytes()).decode(), "format": "pcm_f32le", "sample_rate_hz": SR,
                     "is_speech": True, "sophon_kind": "reply", "sophon_buf": id(self), "lang": self.lang, "say": text}
                self._diag.event("say", "output", "emitted", text_chars=len(text))
                return self._res(operation_id, p)
            if self.tool_followup and self.speech_ms == 0 and allow_emit and not self.reservations and not self.inflight_t:
                self.tool_followup = False; self.prev_user = None; self.t_reply = time.monotonic()
                p = {"audio": base64.b64encode(np.zeros(SR // 10, np.float32).tobytes()).decode(), "format": "pcm_f32le", "sample_rate_hz": SR,
                     "is_speech": True, "sophon_kind": "reply", "sophon_buf": id(self), "lang": self.lang, "tool_followup": True}
                if self.input_correlation:
                    origin = (self.client_followup or {}).get("step")
                    if origin is None and self.history:
                        chain = self.history[-1].get("chain", ())
                        if chain: origin = chain[-1]
                    p.update(self._input_snapshot(origin or {}))
                    if origin is not None and origin.get('_tool_continuation') is not None:
                        p['_sophon_tool_continuation'] = copy.deepcopy(origin['_tool_continuation'])
                self._diag.event("tool_followup", "output", "emitted", operation="followup")
                return self._res(operation_id, p)
            if self.retry is not None:
                if self.speech_ms > 0:
                    self.retry = None                         # the user is already talking again: their new turn replaces the lost reply
                elif allow_emit and not self.reservations and not self.inflight_t:
                    p, self.retry = self.retry, None
                    self._diag.event("append_retry", "start", "attempt", reason="retry")
                    return self._res(operation_id, p)
            if self.speech_ms < 120:
                return None
            # turn questions don't go through framework appends (each append advances turn/fence and conflicts with a reply still playing); instead a background thread asks the same server's stage 0 directly
            if (PERIODIC_S > 0 and not self.check_inflight and not self.pending_reply and self.silence_ms < CHECKS[0] * 1000
                    and self.speech_ms >= PERIODIC_MIN * 1000 and time.monotonic() - self.pc_last >= PERIODIC_S and len(self.seg_rms) >= 25):
                sr_ = sorted(self.seg_rms[-150:]); med = sr_[len(sr_) // 10]; peak = sr_[int(len(sr_) * 0.97)]
                self.pc_last = time.monotonic()
                if self.pc_last and int(self.speech_ms) % 3000 < 700: self._diag.event("periodic_check", debug=True, speech_ms=self.speech_ms)
                if med > 0 and peak / med >= PERIODIC_DYN:
                    self.check_inflight = True
                    if self.silence_ms == 0: self.t_sil = time.monotonic()
                    self._start_check(PERIODIC_THR, 0)
            if not self.check_inflight and not self.pending_reply and self.next_check < len(CHECKS) and self.silence_ms >= CHECKS[self.next_check] * 1000:
                thr = THRS[min(self.next_check, len(THRS) - 1)]; self.next_check += 1; self.check_inflight = True
                self._start_check(thr, self.next_check)
            if self.silence_ms >= (self.fb_s if self.fb_s is not None else FALLBACK_S) * 1000 and not self.pending_reply:
                if IGNORE_SHORT and self.speech_ms < 1500 and (self.last_pb > 0.5 or self.max_pf < 0.05):
                    # just a backchannel / hesitation sound like "mm" or "uh" that the model kept judging unfinished: don't reply, treat it as unheard (otherwise we'd force an answer to a lone "mm", or even start repeating)
                    self._diag.event("turn_decision", "decision", "ignored", reason="short_sound", speech_ms=self.speech_ms, probability=self.max_pf, backchannel_probability=self.last_pb)
                    if self.spec_id is not None: self.owner_drop(self.spec_id)
                    self._undo_merge(); self._reset_turn(); return None
                if (BC_RESUME and self.cut is not None and time.monotonic() - self.cut["t"] < BC_WINDOW + FALLBACK_S
                        and self.speech_ms < 1500 and self.last_pb >= BC_THR and self.last_pb > self.max_pf):
                    self.resume_pending = True
                else:
                    self._diag.event("turn_decision", "decision", "reply", reason="fallback", speech_ms=self.speech_ms, silence_ms=self.silence_ms)
                    self.pending_reply = True; self.fallback = True
            if self.resume_pending and allow_emit and not self.reservations and not self.inflight_t:
                self.resume_pending = False; cut = self.cut; self.cut = None
                if self.spec_id is not None: self.owner_drop(self.spec_id); self.spec_id = None
                p = self._payload("reply"); p["resume"] = cut["said"] if cut else ""
                self._diag.event("turn_decision", "output", "resume", reason="resume", text_chars=len(p["resume"]), elapsed_ms=(time.monotonic() - self.t_sil) * 1000)
                self._reset_turn(); self.prev_user = None; self.t_reply = time.monotonic()
                return self._res(operation_id, p)
            mr = self.minrel_s if self.minrel_s is not None else MIN_RELEASE
            if self.pending_reply and not self.pc_hit and mr > 0 and self.speech_ms >= (self.minrel_after_s if self.minrel_after_s is not None else MIN_RELEASE_AFTER) * 1000 and self.silence_ms < mr * 1000:
                self._diag.once("turn_wait", reason="minimum_pause", silence_ms=self.silence_ms)
                return None                                  # judged finished but the pause is still too short: wait; void it if the user keeps talking
            if self.pending_reply and self.spec_id is not None and self.spec_gen == self.gen:
                if self.owner_release(self.spec_id):        # release the speculative reply: no new append needed
                    self.pending_reply = False; why = " (fallback)" if self.fallback else ""; self.fallback = False
                    self._diag.event("speculative_reply", "decision", "released", reason="fallback" if why else "turn_threshold", elapsed_ms=(time.monotonic() - self.t_sil) * 1000)
                    self.spec_id = None; self._accept_reply(bytes(self.utt))
                    return None
                self.owner_drop(self.spec_id); self.spec_id = None
            if not allow_emit or self.reservations or self.inflight_t:
                return None
            if self.pending_reply:
                self.pending_reply = False
                why = " (fallback)" if self.fallback else ""; self.fallback = False
                if self.spec_id is not None: self.owner_drop(self.spec_id); self.spec_id = None
                self._diag.event("turn_decision", "output", "reply", reason="fallback" if why else "turn_threshold", elapsed_ms=(time.monotonic() - self.t_sil) * 1000)
                p = self._payload("reply"); self._accept_reply(bytes(self.utt))
                return self._res(operation_id, p)
            if SPEC_AT > 0 and self.spec_id is None and self.silence_ms >= SPEC_AT * 1000 and self.speech_ms >= SPEC_MIN_SPEECH * 1000:
                import uuid
                self.spec_id = uuid.uuid4().hex; self.spec_gen = self.gen
                self._diag.event("speculative_reply", "start", "held", reason="speculative", generation=self.gen)
                p = self._payload("reply"); p["spec_id"] = self.spec_id
                return self._res(operation_id, p)
            return None

    def _start_check(self, thr, idx):
        audio = bytes(self.utt); said = self.last_said; lang = self.lang; gen = self.gen; t_emit = time.monotonic()
        speech_gen = self.speech_control["generation"] if self.speech_control is not None else None
        diagnostic = Context(logger, "tag_turn", **dict(self._diag.fields, generation=gen, mapping="local_owner"))
        def run():
            pb = 0.0
            try:
                diagnostic.event("model_request", "start", "attempt", debug=True, model_role="stage_0", step=idx)
                p, pb = turn_prob_http(np.frombuffer(audio, dtype="<f4"), lang, said)
                diagnostic.event("model_request", "terminal", "completed", model_role="stage_0", step=idx, elapsed_ms=(time.monotonic() - t_emit) * 1000)
            except Exception as exc:  # noqa: BLE001
                diagnostic.event("model_request", "terminal", "failed", exception_type=type(exc).__name__, model_role="stage_0", elapsed_ms=(time.monotonic() - t_emit) * 1000); p = None
            with self.lock:
                current_speech_gen = self.speech_control["generation"] if self.speech_control is not None else None
                if self.gen != gen or current_speech_gen != speech_gen:
                    diagnostic.event("turn_decision", "terminal", "discarded", reason="owner_changed")
                    return                                    # input or speech owner changed: discard this decision
                self.check_inflight = False
                if p is not None:
                    self.max_pf = max(self.max_pf, p); self.last_pb = pb
                if (BC_RESUME and p is not None and self.cut is not None and time.monotonic() - self.cut["t"] < BC_WINDOW
                        and self.speech_ms < 1500 and pb >= BC_THR and pb > p):
                    self.resume_pending = True                # just an "mm-hmm" / "yeah": continue what was being said
                    diagnostic.event("turn_decision", "decision", "resume", reason="resume", backchannel_probability=pb)
                elif p is not None and p >= thr:
                    self.pending_reply = True
                    if idx == 0: self.pc_hit = True               # periodic (noise-robust) check: reply without waiting for an energy pause
            diagnostic.event("turn_decision", "terminal", "reply" if p is not None and p >= thr else "wait", step=idx, probability=p, backchannel_probability=pb, threshold=thr, elapsed_ms=(time.monotonic() - t_emit) * 1000)
        threading.Thread(target=run, daemon=True).start()

    def _accept_reply(self, audio_bytes):
        """A reply is committed to be spoken: start a new turn and keep the user speech for premature-reply recovery."""
        self.prev_user_input_item_id = self.utt_input_item_id if self.utt_input_seen else None
        self._reset_turn(); self.prev_user = np.frombuffer(audio_bytes, dtype="<f4").copy(); self.t_reply = time.monotonic(); self.cut = None

    def _payload(self, kind, thr=None, same_turn=False):
        p = {"audio": base64.b64encode(bytes(self.utt)).decode(), "format": "pcm_f32le", "sample_rate_hz": SR, "is_speech": True,
             "sophon_kind": kind, "sophon_buf": id(self), "lang": self.lang}
        if self.input_correlation:
            p.update(input_correlation=True, input_item_id=self.utt_input_item_id if self.utt_input_seen else None)
            p["_sophon_owner_witnesses"] = list(self._input_witnesses)
            p["_sophon_owner_utterance_seq"] = self._owner_utterance_seq
            p["_sophon_owner_witness_complete"] = not self._owner_witness_overflow
        if thr is not None: p["thr"] = thr
        if VISION and kind == "reply" and self.frame and time.monotonic() - self.frame_t < FRAME_TTL:
            p["image"] = self.frame                            # camera is on: attach the current frame to this reply
        return p

    def prepare_commit(self, *, operation_id, chunk_period_ms):     # explicit client commit: reply directly
        with self.lock:
            if self.speech_control is not None and self._speech_expire():
                return self._res(operation_id, None)
            return self._res(operation_id, self._payload("reply") if self.utt else None)

    def flush(self, *, chunk_period_ms):
        r = self.prepare_commit(operation_id="flush", chunk_period_ms=chunk_period_ms); r.commit(); return r.payload


# ---------------------------------------------------------------- data plane
class SophonDataPlane(DuplexDataPlane):
    def __init__(self, plugin, encode_audio):
        self.plugin = plugin; self.encode_audio = encode_audio; self.terminal: set[str] = set()
        self._speech_terminal = set() if NATIVE_SPEECH_CONTROL_V1 else None  # <=256, never evict closed IDs

    def begin_request(self, request_id): self.terminal.discard(request_id)
    def is_terminal(self, request_id): return request_id in self.terminal
    def mark_terminal(self, request_id): self.terminal.add(request_id)
    def close_stream(self, request_id): pass
    def close_session(self, session_id, *, active_request_id=None):
        for buf in list(self.plugin._bufs.values()):
            if buf._diag.fields.get("native_session") == session_id: buf._diag.close()
        for info in list(self.plugin._reqs.values()):
            if _request_diag(info).fields.get("native_session") == session_id:
                if info.get("_log") is not None: info["_log"].finish("disconnected")
                self.plugin._tool_terminal(info, "disconnected")
                _request_diag(info).close()
        if _tool_diagnostics is not None:
            # Match the actual session owner, including requests popped at
            # completion; another session's latest run is never ours to close.
            _tool_diagnostics.close_session(self.plugin, session_id)
        if NATIVE_SPEECH_CONTROL_V1:
            self.plugin._speech_close(session_id)

    def _input_projection_allowed(self, info, *, exact):
        """A receive-time alias/latest latch is never request-source proof.

        plan_append froze the source owner. Unknown requests have no verified
        legacy contract either; only positively uncorrelated requests retain
        prefix compatibility. No synthetic listen/end event on rejection.
        """
        if info is None:
            return False
        buf = info.get("buf")
        if not (info.get("input_correlation") is True or getattr(buf, "input_correlation", False)):
            return True
        if not exact or buf is None:
            return False
        with buf.lock:
            owner = info.get("input_item_id")
            return (info.get("input_correlation") is True and buf.input_correlation
                    and buf._valid_input_item_id(owner) and owner == buf.input_item_id
                    and owner not in buf.input_retired
                    and not any(info.get(key) for key in
                        ("input_superseded", "input_suppressed", "dropped", "speech_fenced")))

    def project(self, result, *, context=None):
        if not isinstance(result, dict):
            return
        for output in result.get("data_plane_outputs", []):
            rid = output.request_id
            exact_info = self.plugin._reqs.get(rid)
            info = exact_info if exact_info is not None else self.plugin._match(rid)
            exact = exact_info is not None
            if not self._input_projection_allowed(info, exact=exact):
                continue
            buf = info.get("buf")
            if NATIVE_SPEECH_CONTROL_V1 and self._speech_terminal is not None and any(
                    rid == old or rid.startswith(old) and not rid[len(old):len(old) + 1].isdigit()
                    for old in self._speech_terminal):
                continue
            controlled = NATIVE_SPEECH_CONTROL_V1 and getattr(buf, "speech_control", None) is not None
            events = (self._project_speech(output, info, context or {}) if controlled else
                      self._project_legacy({"data_plane_outputs": [output]}, context=context))
            for event in events:
                # A generator can be suspended at every yield, including held
                # chunks. Recheck the same immutable request owner on resume.
                if not self._input_projection_allowed(info, exact=exact):
                    break
                if controlled:
                    with buf.lock:
                        sc = buf.speech_control
                        allowed = (sc is not None and not info.get("speech_fenced")
                                   and info.get("speech_generation") == sc["generation"])
                    if not allowed: break
                yield event

    def _project_speech(self, output, info, context):
        """Negotiated path only. Mutate under existing owners; never yield with locks held."""
        buf = info["buf"]; calls = []; entry = None
        _request_diag(info).once("output_mapping", reason="output_matched", native_request=output.request_id,
                                 mapping="exact" if output.request_id in self.plugin._reqs else "prefix_compat", scope=output.request_id)
        if info.get("_log") is not None:
            info["_log"].fields.update(native_request=output.request_id,
                                      mapping="exact" if output.request_id in self.plugin._reqs else "prefix_compat")
        with buf.lock:
            with self.plugin._spec_lock:
                sc = buf.speech_control
                if sc is None: return []
                buf._speech_expire()
                if (not self.plugin._speech_id(output.request_id, 256) or self.is_terminal(output.request_id) or info.get("speech_done") or info.get("speech_fenced")
                        or info.get("dropped") or info.get("speech_generation") != sc["generation"]
                        or sc["owner"] is not None and (sc["fenced"] or info.get("speech_owner") != sc["owner"]
                                                       or info.get("say") is None)):
                    _request_diag(info).once("stale_output", reason="owner_changed", native_request=output.request_id)
                    info["speech_fenced"] = True; info.get("held", []).clear()
                    return []
                stage = getattr(output, "stage_id", 0)
                completion = next(iter(getattr(output, "outputs", ()) or ()), None)
                delta = getattr(completion, "text", "") if stage == 0 else ""
                if delta:
                    raw = info.get("raw", "") + delta
                    if len(raw.encode("utf-8")) > 16384:
                        info["speech_fenced"] = True; info.get("held", []).clear()
                        return []
                    info["raw"] = raw
                    if info.get("_tool_capture") is not None:
                        info["_tool_capture"].stage0(info, delta, output.request_id, bool(output.finished))
                    info["a_text"] = raw if info.get("say") is not None else _tools.cut_tool(raw)
                finished = bool(output.finished)
                if stage == 0 and not delta and info.get("_tool_capture") is not None:
                    info["_tool_capture"].stage0(info, delta, output.request_id, finished)
                if stage == 0 and finished and info.get("say") is None:
                    self.plugin._announce(info, _locked=True)
                text = ""
                if stage == 0:
                    shown = _display(info.get("a_text", ""), finished)
                    previous = info.get("shown", "")
                    text = shown[len(previous):] if shown.startswith(previous) else ""
                    info["shown"] = shown
                    if info.get("_tool_capture") is not None:
                        route = "held" if info.get("spec") and not info.get("released") else "forwarded"
                        info["_tool_capture"].caption(info, output.request_id, previous, text, route)
                mm = getattr(output, "multimodal_output", None)
                if not isinstance(mm, Mapping) or "audio" not in mm:
                    mm = getattr(completion, "multimodal_output", {}) or {}
                rate = mm.get("sr", mm.get("sample_rate", 24000))
                if isinstance(rate, (list, tuple)): rate = next((r for r in rate if r is not None), 24000)
                rate = int(rate.item() if hasattr(rate, "item") else rate)
                encoded = ""; duration_ms = 0.0
                audio = mm.get("audio")
                if audio is not None and stage == 2:
                    chunks = audio if isinstance(audio, (list, tuple)) else [audio]
                    arrays = [np.asarray(c.detach().float().cpu().numpy() if hasattr(c, "detach") else c,
                                         dtype=np.float32).reshape(-1) for c in chunks]
                    samples = np.concatenate(arrays) if arrays else np.empty(0, np.float32)
                    duration_ms = samples.size * 1000 / rate
                    if samples.size and "audio" in context.get("modalities", ("audio",)):
                        encoded = self.encode_audio(samples, rate, context.get("response_format", "pcm16"), context.get("speed"))
                done = finished and stage == 2
                if info.get("_log") is not None:
                    if delta: info["_log"].chunk("text", count=len(delta))
                    if duration_ms: info["_log"].chunk("audio", samples=samples.size, rate=rate, byte_count=samples.size * 4)
                    if done: info["_log"].finish("completed")
                event = dict(supported=True, data_plane_request_id=output.request_id, text=text, audio_data=encoded,
                             audio_format=context.get("response_format", "pcm16"), audio_duration_ms=duration_ms,
                             audio_text_mark=False, text_requires_complete_audio="audio" in context.get("modalities", ()),
                             audio_complete=done, sample_rate_hz=rate, end_of_turn=done,
                             model_turn_id=context.get("active_response_turn_id", context.get("turn_id", 0)),
                             runtime_impl="sophon_turn", uses_model_runner_scheduler=True, runner_kv_backed=True)
                if info.get("spec") and not info.get("released"):
                    if len(info["held"]) >= 32:
                        info["speech_fenced"] = True; info["held"].clear()
                        return []
                    info["held"].append(event)
                    if done: info["gen_done"] = True
                    return []
                events, info["held"] = info.get("held", []) + [event], []
                sc["request_id"] = output.request_id
                buf.inflight_t = 0.0
                if done:
                    calls = info.get("calls") or []
                    info["_tool_selection_source"] = "announced_cache" if info.get("announced") else "not_evaluated"
                    info["_tool_pre_filter_count"] = len(calls); info["_tool_post_filter_count"] = len(calls)
                    if info.get("_tool_capture") is not None:
                        info["_tool_capture"].selection(info["_tool_selection_source"], len(calls), len(calls))
                    entry = info.get("step")
                    if entry is None:
                        entry = {"user": info.get("user"), "a_text": "", "a_audio": None}
                        buf.history.append(entry)
                    entry.update(a_text=info.get("a_text", ""), a_audio=None, speech_source="projected_not_heard")
                    if calls: entry["tool_calls"] = calls
                    buf.last_said = entry["a_text"]; buf.last_play = None
                    while len(buf.history) > HIST_TURNS: buf.history.pop(0)
                    info["speech_done"] = True
                    self.plugin._tool_terminal(info, "completed")
        if entry is not None and calls:
            self.plugin._run_tools(buf, info.get("entry", entry), calls,
                                   _gen=info.get("call_gen"), _key=info.get("call_key"), _capture=info.get("_tool_capture"))
        return events

    def _project_legacy(self, result, *, context=None):
        if not isinstance(result, dict):
            return
        context = context or {}
        for output in result.get("data_plane_outputs", []):
            rid = output.request_id
            if self.is_terminal(rid):
                continue
            info = self.plugin._reqs.get(rid) or self.plugin._match(rid)
            if info is not None:
                _request_diag(info).once("output_mapping", reason="output_matched", native_request=rid,
                                         mapping="exact" if rid in self.plugin._reqs else "prefix_compat", scope=rid)
                if info.get("_log") is not None:
                    info["_log"].fields.update(native_request=rid,
                                              mapping="exact" if rid in self.plugin._reqs else "prefix_compat")
            stage_id = getattr(output, "stage_id", 0)
            completion = next(iter(getattr(output, "outputs", ()) or ()), None)
            if info is not None and info["kind"] == "check":
                if stage_id == 0 and bool(output.finished):
                    yield {"supported": True, "data_plane_request_id": rid, "is_listen": True, "model_listen": True,
                           "listen_source": "model_listen", "end_of_turn": False, "text": "", "audio_data": "",
                           "model_turn_id": context.get("turn_id", 0)}
                    buf = info.get("buf")
                    if buf is not None:
                        with buf.lock: buf.decision_ready = True      # listen event handed to the framework: the reply may now be sent
                    if info.get("_log") is not None: info["_log"].finish("completed")
                    self.plugin._reqs.pop(rid, None)
                continue
            if info is not None and info.get("buf") is not None and info["buf"].mute_rid == rid and not info.get("calls"):
                continue                                      # premature-reply recovery: this reply is void, stop sending it
            text = getattr(completion, "text", "") if stage_id == 0 else ""
            mm = getattr(output, "multimodal_output", None)
            if not isinstance(mm, Mapping) or "audio" not in mm:
                mm = getattr(completion, "multimodal_output", {}) or {}
            audio = mm.get("audio"); encoded = None; duration_ms = 0.0
            rate = mm.get("sr", mm.get("sample_rate", 24000))
            if isinstance(rate, (list, tuple)):
                rate = next((v for v in rate if v is not None), 24000)
            rate = int(rate.item() if hasattr(rate, "item") else rate)
            if audio is not None and stage_id == 2:
                chunks = audio if isinstance(audio, (list, tuple)) else [audio]
                arr = [np.asarray(c.detach().float().cpu().numpy() if hasattr(c, "detach") else c, dtype=np.float32).reshape(-1) for c in chunks]
                audio = np.concatenate(arr) if arr else np.empty(0, np.float32)
                if LEAD_TRIM and info is not None and not info.get("lead_ok") and audio.size:
                    # the talker starts every reply with ~0.5 s of digital silence: drop it so the first word plays at once
                    nz = np.flatnonzero(np.abs(audio) > 1e-3); cut = info.get("lead_cut", 0)
                    if nz.size == 0 and cut + audio.size <= LEAD_TRIM * rate:
                        info["lead_cut"] = cut + audio.size; audio = audio[:0]
                    else:
                        k = max(0, int(nz[0]) - int(0.02 * rate)) if nz.size else 0
                        k = min(k, max(0, int(LEAD_TRIM * rate) - cut)); info["lead_cut"] = cut + k; audio = audio[k:]; info["lead_ok"] = True
                duration_ms = audio.size * 1000 / rate
                if info is not None and audio.size:
                    info["a_audio"].append(audio if rate == SR else _resample(audio, rate, SR))
                if audio.size and "audio" in context.get("modalities", ("audio",)):
                    encoded = self.encode_audio(audio, rate, context.get("response_format", "pcm16"), context.get("speed"))
            if info is not None and info.get("buf") is not None and info["buf"].inflight_t:
                info["buf"].inflight_t = 0.0
            if info is not None and text:              # tool calls are not spoken or shown: keep the full text in raw, pass on only the part before <tool_call>
                info["raw"] = info.get("raw", "") + text
                if info.get("_tool_capture") is not None:
                    info["_tool_capture"].stage0(info, text, rid, bool(output.finished))
                text = _tools.cut_tool(info["raw"])[len(info["a_text"]):] if not info.get("rep_cut") else ""
            if info is not None and stage_id == 0 and not getattr(completion, "text", "") and info.get("_tool_capture") is not None:
                info["_tool_capture"].stage0(info, "", rid, bool(output.finished))
            if info is not None and text and info.get("rep_cut"):
                text = ""
            if REP_GUARD and info is not None and text and _degenerate(info["a_text"] + text):
                info["rep_cut"] = True; text = ""
                _request_diag(info).once("output_drop", reason="invalid_proposal", native_request=rid)
            if info is not None and text:
                if not info["a_text"]: _request_diag(info).event("stage_first_text", "output", "observed", model_role="stage_0", elapsed_ms=(time.monotonic() - info["t_plan"]) * 1000)
                info["a_text"] += text
            if info is not None and stage_id == 2 and encoded and not info.get("t_aud"):
                info["t_aud"] = 1; _request_diag(info).event("stage_first_audio", "output", "observed", model_role="stage_2", elapsed_ms=(time.monotonic() - info["t_plan"]) * 1000, playback="unknown")
            if info is not None and stage_id == 0 and bool(output.finished) and info.get("kind") == "reply" and not info.get("announced"):
                self.plugin._announce(info)
            done = bool(output.finished) and stage_id == 2
            if info is not None and stage_id == 0:      # Tag build: captions never show sound tags (the talker still gets them)
                cap = info["a_text"]
                shown = _display(cap, bool(output.finished))
                prev = info.get("shown", "")
                text = shown[len(prev):] if shown.startswith(prev) else ""
                info["shown"] = shown
                if info.get("_tool_capture") is not None:
                    route = "dropped" if info.get("dropped") else "held" if info.get("spec") and not info.get("released") else "forwarded"
                    info["_tool_capture"].caption(info, rid, prev, text, route)
            ev = {"supported": True, "data_plane_request_id": rid, "text": text or "", "audio_data": encoded or "",
                   "audio_format": context.get("response_format", "pcm16"), "audio_duration_ms": duration_ms,
                   "audio_text_mark": False, "text_requires_complete_audio": "audio" in context.get("modalities", ()),
                   "audio_complete": done, "sample_rate_hz": rate, "end_of_turn": done,
                   "model_turn_id": context.get("active_response_turn_id") if context.get("active_response_turn_id") is not None else context.get("turn_id", 0),
                   "runtime_impl": "sophon_turn", "uses_model_runner_scheduler": True, "runner_kv_backed": True}
            if info is not None and info.get("_log") is not None:
                if text: info["_log"].chunk("text", count=len(text))
                if duration_ms: info["_log"].chunk("audio", samples=audio.size, rate=rate, byte_count=audio.size * 4)
                if done: info["_log"].finish("completed")
            if info is not None and info.get("dropped"):
                _request_diag(info).once("output_drop", reason="not_current", native_request=rid)
                if done:
                    self.plugin._tool_terminal(info, "dropped")
                    self.plugin._reqs.pop(rid, None)        # dropped speculative reply: no audio, no history
                continue
            if info is not None and info.get("spec") and not info.get("released"):
                _request_diag(info).once("speculative_reply", reason="held", native_request=rid)
                info["held"].append(ev)                          # speculative reply: hold it until the turn is judged finished
                if done: info["gen_done"] = True
                continue
            if info is not None and not info.get("t_out") and (encoded or info.get("held")):
                info["t_out"] = time.monotonic()                 # audio starts flowing to the client (played back in real time)
            if info is not None and info.get("held"):
                held, info["held"] = info["held"], []
                for h in held: yield h
            if info is not None and done:
                self.plugin._finish_reply(rid, completed=True)
            yield ev


def _trim_said(t: str) -> str:
    """Move the cut point back to a word boundary (never stop mid-word in English)."""
    if t and t[-1].isalnum() and t[-1].isascii():
        k = t.rfind(" ")
        if k > 0: t = t[:k + 1]
    return t


def _degenerate(t: str, run: int = 8) -> bool:
    """The same character (or character pair) repeated too many times in a row: the model is looping."""
    t = t.replace(" ", "")
    if len(t) < run: return False
    tail = t[-run:]
    return len(set(tail)) == 1 or (len(t) >= 2 * run and t[-2 * run:] == t[-2:] * run)


def _resample(a, sr_in, sr_out):
    n = int(round(len(a) * sr_out / sr_in))
    return np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32) if n > 1 else a


# ---------------------------------------------------------------- plugin
class SophonRealtimeDuplexPlugin(DuplexModelPlugin):
    plugin_id = "sophon-realtime"
    projects_intermediate_outputs = True

    def __init__(self, encode_audio):
        self.data_plane = SophonDataPlane(self, encode_audio)
        self.tok = None; self._tok_lock = asyncio.Lock()
        self._bufs: dict[int, SophonBuffer] = {}
        self._reqs: dict[str, dict] = {}
        self._spec_rid: dict[str, str] = {}                  # speculative id -> request id
        self._spec_pending: dict[str, str] = {}              # speculative replies released/dropped before being planned: spec_id -> "release"/"drop"
        self._spec_lock = threading.Lock()
        self._keys: dict[str, SophonBuffer] = {}
        self.bridge = _bridge.Bridge(self._bridge_result, self._bridge_say,
                                     on_control=self._speech_control if NATIVE_SPEECH_CONTROL_V1 else None)
        self._orphan_say: dict = {}                  # bridge key -> [first time, [texts]] for says that arrived before the session bound
        try:
            self.bridge.start()                      # listen from the start: a say may come before any reply
        except OSError as e:
            _diag.once("bridge_start", reason="transport", exception_type=type(e).__name__)
        global _WARM_STARTED
        if not _WARM_STARTED and os.environ.get("SOPHON_WARMUP", "1") != "0":
            _WARM_STARTED = True; threading.Thread(target=_warm_turn_check, daemon=True).start()

    def capabilities(self, *, max_sessions):
        return DuplexCapabilities(
            supports_model_native_turn_policy=True, supports_input_append=True, supports_barge_in=True,
            supports_core_resumable_request=False, supports_independent_io_streams=True, supports_realtime_endpoint=True,
            supports_multi_session=max_sessions > 1, supports_multi_session_same_replica=max_sessions > 1,
            supports_session_lease=True, supports_session_resume=True, session_admission_mode="engine_managed",
            supports_audio_truncate=True, supports_chat_completions=True, chunk_period_ms=100, supports_image_input=VISION, adapter_patterns=["model_turn_policy"],
            signal_sources=["model", "server_policy", "client_event"], stage_handoff_transport="scheduler_data_plane",
        )

    def create_session_state(self):
        buf = SophonBuffer(); self._bufs[id(buf)] = buf
        buf.owner_release = self._release; buf.owner_drop = self._drop; buf.owner_active = self._active_reply
        return _SophonSessionState(audio_buffer=buf)

    def validate_client_extra_body(self, extra_body):
        return None

    async def prepare_runtime_config(self, config, *, model_config):
        async with self._tok_lock:
            if self.tok is None:
                from transformers import AutoTokenizer
                path = model_config.tokenizer if model_config is not None and getattr(model_config, "tokenizer", None) else model_config.model
                self.tok = await asyncio.to_thread(AutoTokenizer.from_pretrained, path)
        return self.runtime_config_for_update(config, {})

    def runtime_config_for_update(self, config, current):
        eb = config.extra_body if isinstance(config.extra_body, Mapping) else {}
        tools = eb.get("tools") if eb.get("tools") is not None else getattr(config, "tools", None)
        return {"instructions": config.instructions, "temperature": config.temperature, "max_tokens": config.max_tokens,
                "tools": _tools.normalize_tools(tools), "tool_mocks": eb.get("tool_mocks") if isinstance(eb.get("tool_mocks"), Mapping) else {},
                "voice": config.voice or "chelsie", "lang": str(eb.get("language") or "zh")[:2],
                # per-session turn-taking knobs (optional): fallback after this much silence; minimum pause before speaking,
                # applied only once the user has spoken at least min_release_after_s
                "tool_mode": "client" if eb.get("tool_mode") == "client" else "mock", "bridge_key": eb.get("bridge_key") if isinstance(eb.get("bridge_key"), str) else None,
                "native_speech_control": eb.get("native_speech_control") if NATIVE_SPEECH_CONTROL_V1 else None,
                "history": eb.get("history") if isinstance(eb.get("history"), list) else [],
                "turn_fallback_s": eb.get("turn_fallback_s"), "min_release_s": eb.get("min_release_s"), "min_release_after_s": eb.get("min_release_after_s")}

    def configure_sampling_params(self, *, runtime_config, defaults):
        params = copy.deepcopy(defaults)
        for v in params:
            if v is not None:
                v.output_kind = RequestOutputKind.DELTA
        if params and params[0] is not None:
            p0 = params[0]
            if runtime_config.get("temperature") is not None:
                p0.temperature = float(runtime_config["temperature"])
            p0.max_tokens = runtime_config["max_tokens"] if isinstance(runtime_config.get("max_tokens"), int) else (240 if runtime_config.get("tools") else 120)
            p0.logprobs = 20                                     # turn questions need letter probabilities
            rp = float(os.environ.get("SOPHON_REP_PENALTY", "1.0"))
            if rp != 1.0: p0.repetition_penalty = rp
        return params

    def prepare_prompt_config(self, config, *, state, payload):
        return config

    async def prepare_append_plan(self, **kwargs):
        return await asyncio.to_thread(self.plan_append, **kwargs)

    # ---- prompt
    def _render(self, messages, tools=None):
        if tools:
            try:
                s = self.tok.apply_chat_template(messages, tools=tools, tokenize=False, add_generation_prompt=True, enable_thinking=False)
                if "<tools>" in s:
                    return s
            except Exception:  # noqa: BLE001
                _diag.once("tool_template", reason="fallback")
            messages = _tools.flatten(messages, tools)
        return self.tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)

    @staticmethod
    def _asst(h, msgs, audios):
        tc = h.get("tool_calls")
        if h.get("a_audio") is not None and not tc:
            msgs.append({"role": "assistant", "content": "<|audio|>"}); audios.append((h["a_audio"], SR))
        elif h.get("a_text") or tc:
            m = {"role": "assistant", "content": _display(h.get("a_text") or "", True).strip()}
            if tc: m["tool_calls"] = [{"type": "function", "function": {"name": c["name"], "arguments": c["arguments"]}} for c in tc]
            msgs.append(m)

    def _hist(self, h, msgs, audios):
        """One history entry: user speech, assistant reply (audio, or text + tool calls), then any tool results and follow-up replies."""
        if h.get("user") is not None:                             # said entries (bridge /say) have no user speech
            msgs.append({"role": "user", "content": "<|audio|>"}); audios.append((h["user"], SR))
        self._asst(h, msgs, audios)
        for st in h.get("chain", ()):
            for r in st["results"]: msgs.append({"role": "tool", "content": r})
            self._asst(st, msgs, audios)

    def _speech_id(self, value, limit=96, *, nullable=False):
        return ((nullable and value is None) or (type(value) is str and 1 <= len(value) <= limit
                and value.isascii() and all(c.isalnum() or c in "_.:-" for c in value)))

    def _speech_bind(self, buf, config, fence):
        opt = config.get("native_speech_control")
        if not NATIVE_SPEECH_CONTROL_V1 or opt is None:
            return
        if (not isinstance(opt, dict) or set(opt) != {"version", "session_id"}
                or type(opt.get("version")) is not int or opt["version"] != 1
                or not self._speech_id(opt.get("session_id")) or buf is None
                or config.get("tool_mode") != "client" or not self._speech_id(config.get("bridge_key"))
                or not self._speech_id(getattr(fence, "session_id", None))):
            raise DuplexRuntimeConfigError("Sophon speech control: unverified session binding")
        with buf.lock:
            with self._spec_lock:
                sc = buf.speech_control
                identity = (opt["session_id"], fence.session_id, config["bridge_key"])
                if sc is not None:
                    if identity != (sc["session_id"], sc["native_session_id"], sc["key"]):
                        raise DuplexRuntimeConfigError("Sophon speech control: session rebinding rejected")
                    return
                other = self._keys.get(config["bridge_key"])
                if other is not None and other is not buf:
                    raise DuplexRuntimeConfigError("Sophon speech control: foreign bridge key")
                buf.speech_control = dict(version=1, session_id=identity[0], native_session_id=identity[1],
                                          key=identity[2], generation=0, owner=None, expires=0.0,
                                          pending=None, request_id=None, fenced=False, said=False,
                                          receipts={}, requests=set())
                buf.bridge_key = identity[2]; self._keys[identity[2]] = buf

    def _speech_close(self, session_id):
        for buf in list(self._bufs.values()):
            sc = getattr(buf, "speech_control", None)
            if sc is None or sc["native_session_id"] != session_id:
                continue
            with buf.lock:
                with self._spec_lock:
                    sc.update(generation=sc["generation"] + 1, owner=None, pending=None, fenced=True)
                    owned = {rid for rid, info in self._reqs.items() if info.get("buf") is buf} | sc["requests"]
                    self.data_plane._speech_terminal.update(sc["requests"])
                    for rid in owned: self._reqs.pop(rid, None)
                    for sid, rid in list(self._spec_rid.items()):
                        if rid in owned:
                            self._spec_rid.pop(sid, None); self._spec_pending.pop(sid, None)
                    for r in buf.reservations: r._active = False
                    buf.reservations.clear(); buf.say_q.clear()
                    buf.tool_followup = False; buf.client_followup = None
                    if self._keys.get(sc["key"]) is buf: self._keys.pop(sc["key"])
                    self._bufs.pop(id(buf), None)
                    for key, value in list(self._bufs.items()):
                        if value is buf: self._bufs.pop(key)
                    sc["receipts"].clear(); sc["requests"].clear(); buf.speech_control = None

    def _speech_keep_calls(self, buf, info):
        """Both locks held. Retain published business identities, never execute a proposal."""
        calls = info.get("calls") if info.get("announced") else None
        if not calls or buf.tool_mode != "client": return
        entry = info.get("entry") or info.get("speech_entry")
        if entry is None:
            entry = {"user": info.get("user"), "a_text": info.get("a_text", ""), "a_audio": None,
                     "tool_calls": calls, "speech_source": "projected_not_heard"}
            buf.history.append(entry); info["speech_entry"] = entry
        step = info.get("step")
        if step is not None: step["tool_calls"] = calls
        self._run_tools(buf, entry, calls, _gen=info.get("call_gen"), _key=info.get("call_key"), _capture=info.get("_tool_capture"), _locked=True)

    def _speech_caps(self, buf):
        sc = buf.speech_control
        buf._speech_expire()
        return dict(version=1, enabled=True, session_id=sc["session_id"],
                    native_session_id=sc["native_session_id"], bridge_key=sc["key"],
                    generation=sc["generation"], current_owner=sc["owner"], request_id=sc["request_id"],
                    lease_active=sc["owner"] is not None, projection_fencing=True,
                    output_binding="capabilities_request_id_v1", native_stop="unverified",
                    native_drain="unsupported", history_truncate="unsupported", max_control_bytes=4096)

    def _speech_control(self, key, command=None):
        """Loopback bridge callback. No inferred framework stop/drain primitive."""
        buf = self._keys.get(key) if self._speech_id(key) else None
        if (not NATIVE_SPEECH_CONTROL_V1 or buf is None or getattr(buf, "speech_control", None) is None
                or buf.bridge_key != key or buf.speech_control["key"] != key or not any(b is buf for b in self._bufs.values())):
            return 404, {"status": "unsupported"}
        with buf.lock:
            sc = buf.speech_control
            if command is None:
                return 200, self._speech_caps(buf)
            base = {"version", "session_id", "native_session_id", "control_id", "generation", "current_owner", "op"}
            fields = {"claim": {"owner", "lease_ms"}, "say": {"text"}, "cancel": {"target_rid"},
                      "truncate": {"target_rid", "audio_end_ms", "content_index"}, "release": set()}
            if (type(command) is not dict or type(command.get("op")) is not str
                    or command["op"] not in fields or set(command) != base | fields[command["op"]]):
                return 400, {"status": "rejected", "reason": "schema"}
            op = command["op"]
            if (type(command["version"]) is not int or command["version"] != 1
                    or command["session_id"] != sc["session_id"] or command["native_session_id"] != sc["native_session_id"]
                    or not self._speech_id(command["control_id"]) or type(command["generation"]) is not int
                    or not 0 <= command["generation"] < 2147483647
                    or not self._speech_id(command["current_owner"], nullable=True)):
                return 400, {"status": "rejected", "reason": "identity"}
            if (op == "claim" and (not self._speech_id(command["owner"]) or type(command["lease_ms"]) is not int
                                    or not 1000 <= command["lease_ms"] <= 30000)
                    or op == "say" and (type(command["text"]) is not str or not command["text"].strip()
                                         or len(command["text"]) > 2048
                                         or any(0xD800 <= ord(c) <= 0xDFFF for c in command["text"])
                                         or len(command["text"].encode("utf-8")) > 2048)
                    or op in ("cancel", "truncate") and not self._speech_id(command["target_rid"], 256, nullable=True)
                    or op == "truncate" and (type(command["audio_end_ms"]) is not int
                        or not 0 <= command["audio_end_ms"] <= 3600000
                        or type(command["content_index"]) is not int or command["content_index"] != 0)):
                return 400, {"status": "rejected", "reason": "values"}
            prior = sc["receipts"].get(command["control_id"])
            if prior is not None:
                if command != prior[0]: return 409, {"status": "rejected", "reason": "conflicting_control_id"}
                return 200, dict(prior[1], replayed=True)
            buf._speech_expire()
            if (command["generation"] != sc["generation"] or command["current_owner"] != sc["owner"]
                    or op != "claim" and sc["owner"] is None
                    or op in ("cancel", "truncate") and command["target_rid"] != sc["request_id"]):
                return 409, {"status": "rejected", "reason": "stale_owner"}
            if len(sc["receipts"]) >= 128:
                return 429, {"status": "rejected", "reason": "capacity"}
            if op == "say" and (sc["said"] or sc["fenced"]):
                return 409, {"status": "rejected", "reason": "utterance_already_owned"}
            with self._spec_lock:
                total = len(self.data_plane._speech_terminal) + sum(len(b.speech_control["requests"])
                    for b in list(self._bufs.values()) if getattr(b, "speech_control", None) is not None)
                if op == "claim" and total >= 256:
                    return 429, {"status": "rejected", "reason": "request_capacity"}
                if op != "say":
                    sc.update(generation=sc["generation"] + 1, pending=None, request_id=None, fenced=True)
                    for info in self._reqs.values():
                        if info.get("buf") is buf:
                            self._speech_keep_calls(buf, info)
                            info["speech_fenced"] = True; info.get("held", []).clear()
                    buf.say_q.clear(); buf.retry = None; buf.tool_followup = False; buf.client_followup = None
                    buf.pending_reply = False; buf.resume_pending = False; buf.decision = None
                    buf.decision_ready = False; buf.check_inflight = False; buf.pc_hit = False; buf.spec_id = None
                    for r in list(buf.reservations):
                        if isinstance(r.payload, dict) and r.payload.get("sophon_kind") == "reply":
                            r._active = False; buf.reservations.remove(r)
                    buf.inflight_t = 0.0
                if op == "claim":
                    sc.update(owner=command["owner"], expires=time.monotonic() + command["lease_ms"] / 1000,
                              fenced=False, said=False)
                elif op == "say":
                    sc.update(pending={"text": command["text"].strip()}, said=True)
                elif op == "release":
                    sc.update(owner=None, expires=0.0)
                receipt = dict(version=1, session_id=sc["session_id"], native_session_id=sc["native_session_id"],
                               control_id=command["control_id"], generation=sc["generation"], current_owner=sc["owner"],
                               status="accepted" if op in ("claim", "say") else "fenced", replayed=False,
                               native_stop="unsupported", native_drain="unsupported", device_playback="unknown",
                               history="unsupported", position_source="client_claimed" if op == "truncate" else "unknown")
                buf._diag.event("speech_control", "receipt", "validated", control_id=command["control_id"],
                                generation=receipt["generation"], owner_id=receipt["current_owner"], control_status=receipt["status"], operation=op,
                                native_stop="unsupported", native_drain="unsupported", history="unsupported", playback="unknown")
                sc["receipts"][command["control_id"]] = (dict(command), dict(receipt))
                return 200, receipt

    def plan_append(self, *, request_id, fence, session_config, runtime_config, seq, turn_seq, payload, final, sampling_params):
        buf = self._bufs.get(payload.get("sophon_buf")) if isinstance(payload, dict) else None
        if buf is not None:
            buf._diag.bind(native_session=getattr(fence, "session_id", None), epoch=getattr(fence, "epoch", None),
                           turn=getattr(fence, "turn_id", None), mapping="exact" if fence is not None else "unbound")
        owner_witness = None
        owner_witness_complete = False
        if buf is not None and buf.input_correlation:
            with buf.lock:
                owner_witness = buf._owner_witness("planner_entry", source="payload",
                    owner_utterance_seq=payload.get("_sophon_owner_utterance_seq", buf._owner_utterance_seq),
                    planned_request=request_id, mapping="exact", turn=getattr(fence, "turn_id", None),
                    epoch=getattr(fence, "epoch", None), payload_input_item_id=payload.get("input_item_id"))
                owner_witness_complete = (payload.get("_sophon_owner_witness_complete", True)
                                          and not buf._owner_witness_overflow)
        self._speech_bind(buf, runtime_config, fence)
        sc = getattr(buf, "speech_control", None)
        generation = None
        if sc is not None:
            with buf.lock:
                buf._speech_expire()
                generation = sc["generation"]
                tag = payload.get("speech_control")
                if (not self._speech_id(request_id, 256) or len(sc["requests"]) >= 256
                        or request_id in sc["requests"]):
                    raise DuplexRuntimeConfigError("Sophon speech control: request capacity/identity")
                if sc["owner"] is not None and (sc["fenced"] or tag != {"generation": generation, "owner": sc["owner"]}
                                                or not isinstance(payload.get("say"), str)):
                    raise DuplexRuntimeConfigError("Sophon speech control: utterance owner required")
                if sc["owner"] is None and tag != {"generation": generation, "owner": None}:
                    if not (generation == 0 and not sc["requests"] and tag is None):
                        raise DuplexRuntimeConfigError("Sophon speech control: expired utterance")
                with self._spec_lock:
                    total = len(self.data_plane._speech_terminal) + sum(len(b.speech_control["requests"])
                        for b in list(self._bufs.values()) if getattr(b, "speech_control", None) is not None)
                    if total >= 256:
                        raise DuplexRuntimeConfigError("Sophon speech control: bounded retirement capacity")
                    sc["requests"].add(request_id)
        plan = self._plan_append(request_id=request_id, fence=fence, session_config=session_config,
                                 runtime_config=runtime_config, seq=seq, turn_seq=turn_seq, payload=payload,
                                 final=final, sampling_params=sampling_params)
        info = self._reqs.get(request_id)
        if info is not None:
            if buf is not None and buf.input_correlation:
                info.update(buf._input_snapshot(payload))
                # Only immutable pre-request observations cross into private
                # capture. Admission takes spec_lock, never reacquires buf.lock.
                info["_input_owner_witnesses"] = [*payload.get("_sophon_owner_witnesses", ()),
                                                  *([owner_witness] if owner_witness else [])]
                info["_input_owner_witness_complete"] = owner_witness_complete
                # Resume uses earlier user audio; follow-up uses the original
                # receipt step. Neither may acquire the current latch's identity.
                origin = info.get("resume_entry") or info.get("step")
                if origin is not None and buf._input_snapshot(origin) != buf._input_snapshot(payload):
                    info["input_item_id"] = None
            info["_diag"] = Context(logger, "tag_request", native_session=getattr(fence, "session_id", None),
                                    epoch=getattr(fence, "epoch", None), turn=getattr(fence, "turn_id", None),
                                    planned_request=request_id, mapping="exact")
            info["_log"] = Output(info["_diag"])
            info["_diag"].event("model_request", "start", "planned", debug=True,
                                model_role="stage_0", has_tools=bool(runtime_config.get("tools")),
                                has_history=bool(runtime_config.get("history")), has_instructions=bool(runtime_config.get("instructions")))
        if sc is not None:
            with buf.lock:
                info = self._reqs.get(request_id)
                if info is not None:
                    info.update(speech_generation=generation, speech_owner=(payload.get("speech_control") or {}).get("owner"))
                    if generation != sc["generation"]: info["speech_fenced"] = True
                    else: sc["request_id"] = request_id
        if info is not None and _tool_diagnostics is not None and os.environ.get("SOPHON_TOOL_DIAGNOSTICS_DIR"):
            _tool_diagnostics.start_capture(self, info, runtime_config, request_id, fence)
        if info is not None and info.get("kind") == "reply":
            self._observe_tools(info, "admission", "request_admitted")
        return plan

    def _plan_append(self, *, request_id, fence, session_config, runtime_config, seq, turn_seq, payload, final, sampling_params):
        if not isinstance(payload, dict) or not payload.get("audio"):
            raise DuplexRuntimeConfigError("Sophon duplex needs user audio")
        buf = self._bufs.get(payload.get("sophon_buf"))
        kind = payload.get("sophon_kind") or "reply"
        if buf is not None and fence is not None:
            with buf.lock: buf.last_turn = max(buf.last_turn or 0, int(getattr(fence, "turn_id", 0)))
        lang = runtime_config.get("lang") or "zh"
        if buf is not None:
            buf.lang = lang; buf.tool_mocks = runtime_config.get("tool_mocks") or {}
            buf.tool_mode = runtime_config.get("tool_mode") or "mock"
            key = runtime_config.get("bridge_key")
            if key and buf.bridge_key != key:
                buf.bridge_key = key; self._keys[key] = buf; self.bridge.start()
                orphan = self._orphan_say.pop(key, None)
                if orphan: buf.say_q.extend(orphan[1]); buf._diag.event("say_binding", "decision", "bound", count=len(orphan[1]))
            with buf.lock:
                if runtime_config.get("turn_fallback_s") is not None: buf.fb_s = float(runtime_config["turn_fallback_s"])
                if runtime_config.get("min_release_s") is not None: buf.minrel_s = float(runtime_config["min_release_s"])
                if runtime_config.get("min_release_after_s") is not None: buf.minrel_after_s = float(runtime_config["min_release_after_s"])
        audio = np.frombuffer(base64.b64decode(payload["audio"], validate=True), dtype="<f4").copy()
        if buf is not None and kind == "reply":
            with buf.lock:
                mute = buf.mute_rid; buf.mute_rid = None
            if mute is not None:      # premature-reply recovery: void the previous reply (no history; its user speech is already merged into this turn's buffer)
                if mute in self._reqs:
                    if buf.input_correlation: self._reqs[mute]["input_superseded"] = True
                    if not self._reqs[mute].get("calls"):
                        if self._reqs[mute].get("_log") is not None: self._reqs[mute]["_log"].finish("interrupted")
                        self._tool_terminal(self._reqs[mute], "superseded_muted")
                        self._reqs.pop(mute, None)
                elif buf.history and not (buf.history[-1].get("tool_calls") or buf.history[-1].get("chain")):
                    buf.history.pop(); buf.last_said = buf.history[-1]["a_text"] if buf.history else ""
            for rid0, info0 in list(self._reqs.items()):   # a previous reply still pending = interrupted: record the text spoken so far in history (unreleased speculative replies are simply dropped)
                if info0.get("kind") == "reply" and info0.get("buf") is buf:
                    if buf.input_correlation: info0["input_superseded"] = True
                    if getattr(buf, "speech_control", None) is not None:
                        with buf.lock:
                            info0["speech_fenced"] = True; info0.get("held", []).clear()
                        continue                  # retain bounded tombstone, never migrate stale history
                    if info0.get("released"): self._finish_reply(rid0, completed=False)
                    else:
                        if info0.get("_log") is not None: info0["_log"].finish("interrupted")
                        self._tool_terminal(info0, "superseded_unreleased")
                        self._reqs.pop(rid0, None)
        voice = str(runtime_config.get("voice") or "chelsie")
        addl = {"speaker": [voice], "language": [lang], "sophon_kind": [kind]}
        dbg = os.environ.get("SOPHON_DEBUG_DIR")
        if dbg and os.environ.get("SOPHON_DEBUG_WAV") == "1":
            try:
                import soundfile as sf; os.makedirs(dbg, exist_ok=True)
                sf.write(os.path.join(dbg, f"{request_id.rsplit('.', 1)[-1]}_{kind}.wav"), audio, SR)
            except Exception:
                _diag.once("private_capture", reason="unavailable")
        if kind == "bind":                  # only registers the bridge key (above); answered by a throwaway turn question
            text, perm = turn_question(lang, "")
            self._reqs[request_id] = {"kind": "check", "buf": None, "perm": perm, "thr": 1.0, "top": {}}
            return DuplexAppendPlan(prompt={"prompt": self._render([{"role": "user", "content": text}]), "multi_modal_data": {"audio": [(audio, SR)]}, "additional_information": addl})
        if kind == "check":
            text, perm = turn_question(lang, buf.last_said if buf else "")
            prompt = self._render([{"role": "user", "content": text}])
            self._reqs[request_id] = {"kind": "check", "buf": buf, "perm": perm, "thr": float(payload.get("thr", 0.5)), "top": {}}
            return DuplexAppendPlan(prompt={"prompt": prompt, "multi_modal_data": {"audio": [(audio, SR)]}, "additional_information": addl})
        tools = runtime_config.get("tools") or None
        sys_txt = runtime_config.get("instructions") or SYS.get(lang, SYS["zh"])
        if tools: sys_txt += "\n\n" + _tools.SYS_TOOL.get(lang, _tools.SYS_TOOL["en" if lang != "zh" else "zh"])
        msgs = [{"role": "system", "content": sys_txt}]
        for m in runtime_config.get("history") or ():            # text history given at session start (e.g. GPT-Live session.start input)
            if isinstance(m, Mapping) and m.get("role") in ("user", "assistant") and isinstance(m.get("text"), str) and m["text"].strip():
                msgs.append({"role": m["role"], "content": m["text"]})
        audios = []
        if payload.get("say") is not None:
            # say: the thinker is constrained to write exactly this text (one allowed choice), so the talker speaks it in the session voice
            text = str(payload["say"])
            for h in (buf.history if buf else []): self._hist(h, msgs, audios)
            p0 = sampling_params[0] if isinstance(sampling_params, (tuple, list)) else sampling_params   # stage-0 params of this request
            if p0 is not None:
                p0.structured_outputs = StructuredOutputsParams(choice=[text])
                # constrained decoding may spell the sentence with more (shorter) tokens than its normal tokenization; every token
                # spells at least one byte, so bytes + a few always fits
                p0.max_tokens = len(text.encode("utf-8")) + 8
            info = {"kind": "reply", "buf": buf, "user": None, "a_audio": [], "a_text": "", "t_plan": time.monotonic(),
                    "spec": False, "released": True, "dropped": False, "held": [], "say": text}
            self._reqs[request_id] = info
            if buf is not None: buf.prev_rid = request_id
            buf._diag.event("say_plan", "start", "planned", planned_request=request_id, history_count=len(buf.history), text_chars=len(text)) if buf is not None else emit(logger, "tag", "say_plan", "start", "planned", planned_request=request_id, mapping="unbound", text_chars=len(text))
            return DuplexAppendPlan(prompt={"prompt": self._render(msgs), "multi_modal_data": {"audio": audios}, "additional_information": addl})
        if payload.get("tool_followup"):
            # a tool result came back: the model answers from history (user speech, its call, the result) -- no new user speech
            if buf is not None and buf.tool_mode == "client":
                with buf.lock:
                    self._prune_client_calls(buf)
                    pending = buf.client_followup
                    if pending is None:
                        raise DuplexRuntimeConfigError("Sophon duplex: no current client tool follow-up")
                    # Snapshot the exact origin under its lock. Unlike the mock
                    # fallback below, a client receipt never migrates to a new turn.
                    for h in buf.history: self._hist(h, msgs, audios)
                    info = {"kind": "reply", "buf": buf, "user": None, "a_audio": [], "a_text": "", "t_plan": time.monotonic(),
                            "spec": False, "released": True, "dropped": False, "held": [],
                            "entry": pending["entry"], "step": pending["step"],
                            "_tool_followup_origin": True,
                            "_tool_continuation": (copy.deepcopy(pending["step"].get("_tool_continuation"))
                                if pending["step"].get("_tool_continuation") == payload.get("_sophon_tool_continuation") else None)}
                    self._reqs[request_id] = info; buf.prev_rid = request_id
                if dbg: info["ctx"] = (msgs, audios)
                return DuplexAppendPlan(prompt={"prompt": self._render(msgs, tools), "multi_modal_data": {"audio": audios}, "additional_information": addl})
            if buf is not None and buf.history and not (buf.history[-1].get("chain") and "a_text" not in buf.history[-1]["chain"][-1]):
                with buf.lock:                               # a newer turn finished after the result arrived: move the unanswered result onto it
                    for h in reversed(buf.history[:-1]):
                        ch = h.get("chain")
                        if ch and "a_text" not in ch[-1]:
                            buf.history[-1].setdefault("chain", []).append(ch.pop())
                            if not ch: h.pop("chain", None)
                            buf._diag.event("tool_followup", "decision", "moved", reason="merge"); break
            if buf is None or not buf.history or not buf.history[-1].get("chain"):
                raise DuplexRuntimeConfigError("Sophon duplex: tool follow-up without a pending tool result")
            for h in buf.history: self._hist(h, msgs, audios)
            entry = buf.history[-1]
            info = {"kind": "reply", "buf": buf, "user": None, "a_audio": [], "a_text": "", "t_plan": time.monotonic(),
                    "spec": False, "released": True, "dropped": False, "held": [], "entry": entry, "step": entry["chain"][-1]}
            self._reqs[request_id] = info; buf.prev_rid = request_id
            if dbg: info["ctx"] = (msgs, audios)
            buf._diag.event("tool_followup", "start", "planned", planned_request=request_id, count=len(entry["chain"])) if buf is not None else None
            return DuplexAppendPlan(prompt={"prompt": self._render(msgs, tools), "multi_modal_data": {"audio": audios}, "additional_information": addl})
        said = payload.get("resume")
        if said is not None and buf is not None and buf.history and buf.history[-1].get("user") is not None:
            # resume: the last reply was cut by a back-channel. Drop that entry and use the words already spoken as the start of the assistant turn, so the model simply continues
            entry = buf.history[-1]
            for h in buf.history[:-1]: self._hist(h, msgs, audios)
            msgs.append({"role": "user", "content": "<|audio|>"}); audios.append((entry["user"], SR))
            info = {"kind": "reply", "buf": buf, "user": entry["user"], "a_audio": [], "a_text": "", "t_plan": time.monotonic(),
                    "spec": False, "released": True, "dropped": False, "held": [], "resume_entry": entry, "said": said}
            self._reqs[request_id] = info; buf.prev_rid = request_id
            buf._diag.event("resume_plan", "start", "planned", planned_request=request_id, history_count=len(buf.history), text_chars=len(said))
            return DuplexAppendPlan(prompt={"prompt": self._render(msgs, tools) + said, "multi_modal_data": {"audio": audios}, "additional_information": addl})
        for h in (buf.history if buf else []): self._hist(h, msgs, audios)
        images = []
        if payload.get("image"):
            try:
                import io
                from PIL import Image
                im = Image.open(io.BytesIO(base64.b64decode(payload["image"]))).convert("RGB"); im.thumbnail((IMG_MAX, IMG_MAX))
                images.append(im)
            except Exception:  # noqa: BLE001
                _diag.once("camera_input", reason="malformed")
        if images:
            msgs[0]["content"] += "\n" + SYS_CAM.get(lang, SYS_CAM["zh"])
            msgs.append({"role": "user", "content": [{"type": "image"}, {"type": "text", "text": "<|audio|>"}]})
        else:
            msgs.append({"role": "user", "content": "<|audio|>"})
        audios.append((audio, SR))
        spec_id = payload.get("spec_id")
        info = {"kind": "reply", "buf": buf, "user": audio, "a_audio": [], "a_text": "", "t_plan": time.monotonic(),
                "spec": bool(spec_id), "released": not spec_id, "dropped": False, "held": []}
        with self._spec_lock:
            if spec_id:
                self._spec_rid[spec_id] = request_id
                st = self._spec_pending.pop(spec_id, None)
                if st == "release": info["released"] = True
                elif st == "drop": info["dropped"] = True
            self._reqs[request_id] = info
        if buf is not None and info["released"]:
            buf.prev_rid = request_id
        emit(logger, "tag", "reply_plan", "start", "planned", planned_request=request_id, audio_samples=audio.size, rate=SR, history_count=len(buf.history) if buf else 0)
        if dbg: info["ctx"] = (msgs, audios)
        mm = {"audio": audios}
        if images: mm["image"] = images
        return DuplexAppendPlan(prompt={"prompt": self._render(msgs, tools), "multi_modal_data": mm, "additional_information": addl})

    def _active_reply(self, bid):
        for rid, info in list(self._reqs.items()):
            if info.get("kind") == "reply" and info.get("released") and info.get("t_out") and info.get("buf") is not None and id(info["buf"]) == bid:
                return rid, info["a_text"], sum(x.size for x in info["a_audio"]) / SR, info["t_out"], info.get("said", "")
        return None

    def _release(self, spec_id) -> bool:
        with self._spec_lock:
            rid = self._spec_rid.get(spec_id)
            if rid is None:
                if self._spec_pending.get(spec_id) == "drop":
                    return False                              # a discarded reservation cannot be released later
                if not self._spec_alive(spec_id):
                    return False                              # its append never reached the engine: emit a fresh reply instead
                self._spec_pending[spec_id] = "release"; return True
            info = self._reqs.get(rid)
            if info is None or info.get("dropped") or info.get("gen_done"):
                _request_diag(info).once("speculative_release", reason="not_ready")
                return False                                  # already finished generating (all held back): can't release, send a new reply instead
            sc = getattr(info.get("buf"), "speech_control", None)
            if sc is not None and sc["owner"] is not None and time.monotonic() < sc["expires"]:
                return False                     # caller owns buf.lock; never reacquire it
            info["released"] = True
            self._observe_tools(info, "release", "released")
            if info.get("_tool_capture") is not None:
                info["_tool_capture"].decision(info, "release", "speculative_release_observed")
            if info.get("buf") is not None: info["buf"].prev_rid = rid
            if info.get("thinker_done"):
                self._announce(info, _locked=True)             # owner_release already holds buf.lock, then _spec_lock
            return True

    def _spec_alive(self, spec_id):
        """A speculative append for this id is still waiting to be accepted (reserved, not rolled back)."""
        for buf in list(self._bufs.values()):
            for r in list(buf.reservations):
                if r.active and isinstance(r.payload, dict) and r.payload.get("spec_id") == spec_id:
                    return True
        return False

    def _drop(self, spec_id):
        with self._spec_lock:
            rid = self._spec_rid.get(spec_id)
            if rid is None:
                self._spec_pending[spec_id] = "drop"; return
            info = self._reqs.get(rid)
            if info is not None:
                _request_diag(info).once("speculative_drop", reason="local_invalidation", native_stop="unverified", playback="unknown")
                info["dropped"] = True
                self._observe_tools(info, "drop", "dropped")
                if info.get("_tool_capture") is not None:
                    info["_tool_capture"].decision(info, "drop", "speculative_drop_observed")

    def _match(self, rid):
        if not isinstance(rid, str):
            return None
        for k, v in self._reqs.items():
            if rid.startswith(k) and not rid[len(k):len(k) + 1].isdigit():
                _request_diag(v).once("output_mapping", reason="output_matched", native_request=rid, planned_request=k, mapping="prefix_compat", scope=rid)
                return v
        return None

    def project_intermediate_output(self, *, stage_id, output, context) -> bool:
        # Native calls this AFTER decide_output(None), BEFORE projecting the
        # intermediate output with finished=False. Observe only: text still has
        # exactly one accumulator in the data plane; TTS routing is unchanged.
        if stage_id != 0 or _tool_diagnostics is None:
            return False
        capture = None
        try:
            # Same owner as release/drop: snapshot their state at this raw
            # boundary, without acquiring buf.lock in the opposite order.
            with self._spec_lock:
                rid = getattr(output, "request_id", None)
                info = self._reqs.get(rid) or self._match(rid)
                if info is not None and info.get("kind") == "reply":
                    capture = info.get("_tool_capture")
                    if capture is not None and getattr(output, "stage_id", 0) == 0:
                        capture.stage0_complete(info, rid, context,
                            "exact" if rid in self._reqs else "prefix_compat")
        except Exception:
            # The optional observer must never consume output or change the
            # public failure/forwarding path, including a broken callback.
            if capture is not None:
                capture.limitations.add("observer_failure")
        return False

    # ---- turn decision
    def decide_output(self, *, stage_id, final_stage_id, segment_finished, segment_token_ids, segment_output_metadata, output):
        rid = getattr(output, "request_id", None)
        info = self._reqs.get(rid) or self._match(rid)
        if info is None or info["kind"] != "check":
            return None
        completion = next(iter(getattr(output, "outputs", ()) or ()), None)
        for lp in (getattr(completion, "logprobs", None) or [])[:1]:
            if not info["top"] and isinstance(lp, Mapping):
                for tid, v in lp.items():
                    k = (getattr(v, "decoded_token", None) or "").strip()
                    if k and (k not in info["top"] or v.logprob > info["top"][k]):
                        info["top"][k] = v.logprob
        if bool(getattr(output, "finished", False)) or segment_finished:
            self._finish_check(rid, info)
        return DuplexOutputDecision(action=DuplexOutputAction.DIRECT_RESPONSE,
                                    metadata={"duplex_direct_response": True, "duplex_native_decision": "listen", "model_listen": True,
                                              "listen_source": "model_listen", "sophon_check": True})

    def _finish_check(self, rid, info):
        buf = info["buf"]
        if buf is not None:
            with buf.lock:
                sc = getattr(buf, "speech_control", None)
                if sc is not None and (info.get("speech_generation") != sc["generation"]
                        or sc["owner"] is not None and time.monotonic() < sc["expires"]):
                    info["done"] = True; return
        if info.get("done"):
            return
        info["done"] = True; buf = info["buf"]; perm = info["perm"]; top = info["top"]
        z = np.array([top.get(LET[i], -1e9) for i in range(len(perm))]); z = np.exp(z - z.max()); z /= z.sum()
        p = float(z[perm.index(0)])
        if buf is not None:
            with buf.lock:
                sc = getattr(buf, "speech_control", None)
                if sc is not None and (info.get("speech_generation") != sc["generation"]
                        or sc["owner"] is not None and time.monotonic() < sc["expires"]):
                    return
                buf.decision = (p >= info["thr"], time.monotonic()); buf.decision_ready = False; buf.inflight_t = 0.0
                buf._diag.event("turn_decision", debug=True, elapsed_ms=(time.monotonic() - buf.t_sil) * 1000)
        _request_diag(info).event("turn_decision", "terminal", "reply" if p >= info["thr"] else "wait", native_request=rid, probability=p, threshold=info["thr"], model_role="stage_0")

    def _finish_reply(self, rid, completed):
        info = self._reqs.pop(rid, None)
        if info is None or info.get("kind") != "reply" or info["buf"] is None:
            return
        buf = info["buf"]; a = np.concatenate(info["a_audio"]) if info["a_audio"] else None
        capture_status = "finish_failed"
        try:
            self._finish_reply_inner(rid, info, buf, a, completed)
            capture_status = "completed" if completed else "interrupted"
        finally:
            self._tool_terminal(info, capture_status)

    def _finish_reply_inner(self, rid, info, buf, a, completed):
        if info.get("_log") is not None: info["_log"].finish("completed" if completed else "interrupted")
        if completed and not info.get("announced"): self._announce(info)
        capture = info.get("_tool_capture")
        if info.get("announced"):
            calls = info.get("calls") or []
        elif completed:
            calls = (_tools.parse_tool_calls(info.get("raw", ""), observer=capture.parser_observer("finish"))
                     if capture else _tools.parse_tool_calls(info.get("raw", "")))
        else:
            calls = []
        pre_filter_count = len(calls)
        info["_tool_parser_ran"] = bool(info.get("_tool_parser_ran") or completed and not info.get("announced"))
        info["_tool_selection_source"] = ("announced_cache" if info.get("announced") else
                                           "parsed_at_finish" if completed else "interrupted_no_parse")
        if info.get("input_suppressed") or info.get("input_superseded"): calls = []
        info["_tool_pre_filter_count"] = pre_filter_count
        info["_tool_post_filter_count"] = len(calls)
        if capture:
            capture.selection("announced_cache" if info.get("announced") else "parsed_at_finish" if completed else "interrupted_no_parse",
                              pre_filter_count, len(calls))
        if _tools.has_tool(info.get("raw", "")):
            _request_diag(info).event("tool_parse", "terminal", "completed" if completed else "interrupted", native_request=rid, count=len(calls))
        if info.get("step") is not None:                         # tool follow-up: fill the chain step instead of adding a history entry
            st = info["step"]; st["a_text"] = info["a_text"].strip() + ("" if completed else "……（被用户打断）")
            st["a_audio"] = a if completed and a is not None and a.size > SR // 10 else None
            if calls: st["tool_calls"] = calls
            _request_diag(info).event("history_update", "history", "updated", completed=completed, text_chars=len(info["a_text"]), operation="followup", playback="unknown")
            with buf.lock:
                if completed and a is not None:
                    buf.last_play = {"t0": info.get("t_out") or time.monotonic(), "dur": a.size / SR, "entry": st, "text": info["a_text"]}
                buf.last_said = info["a_text"]
            self._run_tools(buf, info["entry"], calls, _gen=info.get("call_gen"), _key=info.get("call_key"), _capture=info.get("_tool_capture"))
            return
        if info.get("say") is not None:
            full, spoken = info["say"], info["a_text"]
            if completed and "".join(spoken.split()) == "".join(full.split()):
                info["a_text"] = full                                # the text as given, not the detokenized stream
            else:                                                    # keep what was actually spoken
                _request_diag(info).event("say_verification", "decision", "incomplete", text_chars=len(spoken), count=len(full), playback="unknown")
        entry = {"user": info["user"], "a_text": info["a_text"] + ("" if completed else "……（被用户打断）"),
                 "a_audio": a if completed and a is not None and a.size > SR // 10 else None}
        if buf.input_correlation: entry.update(buf._input_snapshot(info))
        cut = buf.cut
        if not completed and cut is not None and cut.get("rid") == rid:
            entry["a_text"] = cut["said"] + "……（被用户打断）"      # keep only what was actually spoken
        if info.get("resume_entry") is not None:                   # resume: merge into the original history entry instead of adding one
            res = info["resume_entry"]; res["a_text"] = info["said"] + entry["a_text"]; res["a_audio"] = None
            with buf.lock:
                if completed and a is not None:
                    buf.last_play = {"t0": info.get("t_out") or time.monotonic(), "dur": a.size / SR, "entry": res, "text": info["a_text"], "prefix": info["said"]}
                buf.last_said = info["said"] + info["a_text"]
            _request_diag(info).event("history_update", "history", "updated", completed=completed, text_chars=len(info["a_text"]), reason="resume", playback="unknown")
            return
        _request_diag(info).event("history_update", "history", "updated", completed=completed, text_chars=len(info["a_text"]), playback="unknown")
        dbg = os.environ.get("SOPHON_DEBUG_DIR")
        if dbg and info.get("ctx"):
            threading.Thread(target=self._dump, args=(dbg, rid, info["ctx"], completed, info["a_text"]), daemon=True).start()
        with buf.lock:
            if completed and a is not None:
                # the server generates much faster than real time: when generation "finishes" here the client is usually still playing. Record playback start and duration so history can be truncated at the actual playback position if the user cuts in
                buf.last_play = {"t0": info.get("t_out") or time.monotonic(), "dur": a.size / SR, "entry": entry, "text": info["a_text"]}
            if calls: entry["tool_calls"] = calls; entry["a_text"] = entry["a_text"].strip()
            buf.history.append(entry); buf.last_said = info["a_text"]
            while len(buf.history) > HIST_TURNS or (len(buf.history) > 1 and sum(h["user"].size for h in buf.history if h.get("user") is not None) / SR > HIST_SEC):
                buf.history.pop(0)
        self._run_tools(buf, entry, calls, _gen=info.get("call_gen"), _key=info.get("call_key"), _capture=info.get("_tool_capture"))

    def _prune_client_calls(self, buf):
        """Retire indexes with their history/call owners; caller holds buf.lock."""
        for call_id, entry in list(buf.call_entry.items()):
            state = buf.call_state.get(call_id)
            members = list(entry.get("tool_calls", ()))
            for step in entry.get("chain", ()):
                members.extend(step.get("tool_calls", ()))
            if (state is None or not any(h is entry for h in buf.history)
                    or not any(c is state["call"] for c in members)
                    or state["call"].get("id") != call_id):
                buf.call_entry.pop(call_id, None); buf.call_state.pop(call_id, None)
        for call_id in list(buf.call_state):
            if call_id not in buf.call_entry: buf.call_state.pop(call_id)
        pending = buf.client_followup
        if pending is not None and (buf.call_entry.get(pending["call_id"]) is not pending["entry"]
                or not buf.history or buf.history[-1] is not pending["entry"]
                or buf.tool_mode != "client" or pending["gen"] != buf.gen or pending["key"] != buf.bridge_key or buf.speech_ms > 0
                or "a_text" in pending["step"]
                or not any(st is pending["step"] for st in pending["entry"].get("chain", ()))):
            buf.client_followup = None; buf.tool_followup = False

    def _run_tools(self, buf, entry, calls, *, _gen=None, _key=None, _capture=None, _locked=False):
        """Register client calls at their origin, or execute the session mock."""
        if buf.tool_mode == "client":
            if not _locked: buf.lock.acquire()
            try:
                self._prune_client_calls(buf)
                if not any(h is entry for h in buf.history): return
                members = list(entry.get("tool_calls", ()))
                for step in entry.get("chain", ()):
                    members.extend(step.get("tool_calls", ()))
                for c in calls:
                    call_id = c.get("id")
                    if (type(call_id) is not str or not call_id or call_id != call_id.strip()
                            or not any(member is c for member in members)):
                        buf._diag.once("tool_registration", reason="malformed"); continue
                    if call_id in buf.call_entry:
                        # Re-registration must not replace an owner or reset its receipt.
                        if buf.call_entry[call_id] is not entry or buf.call_state[call_id]["call"] is not c:
                            buf._diag.once("tool_registration", reason="conflict", call_id=call_id)
                        continue
                    buf.call_entry[call_id] = entry
                    buf.call_state[call_id] = {"call": c, "gen": buf.gen if _gen is None else _gen,
                                               "key": buf.bridge_key if _key is None else _key}
                    if _capture is not None:
                        buf.call_state[call_id]["_tool_origin"] = _capture.call_origin(
                            c, buf.call_state[call_id]["gen"], entry.get("input_item_id"))
            finally:
                if not _locked: buf.lock.release()
            return
        if buf.call_entry or buf.client_followup is not None:
            with buf.lock: self._prune_client_calls(buf)
        if not calls:
            return
        chain = entry.setdefault("chain", [])
        if len(chain) >= _tools.MAX_STEPS:
            buf._diag.once("tool_round", reason="capacity", count=_tools.MAX_STEPS); return
        results = [_tools.run_mock(c["name"], c["arguments"], buf.tool_mocks) for c in calls]
        buf._diag.event("tool_result", "receipt", "received", count=len(results))
        with buf.lock:
            step = {"results": results}
            if buf.input_correlation: step.update(buf._input_snapshot(entry))
            chain.append(step); buf.tool_followup = True

    def _observe_tools(self, info, phase, reason):
        """Bounded metadata observations; no parse, ownership repair or payloads.

        Parser counts are actual pre/post ownership-filter counts. Published
        count observes bridge.push returning, NOT gateway send/client receipt.
        Native aliases remain distinct from the explicitly unbound four-hop IDs.
        """
        buf = info.get("buf")
        if buf is None or buf.tool_mode != "client": return
        owner = info.get("input_item_id")
        current = (info.get("input_correlation") is True and buf._valid_input_item_id(owner)
                   and owner == buf.input_item_id and owner not in buf.input_retired)
        fields = dict(reason=reason, request_owner_present=buf._valid_input_item_id(owner),
            current_owner_present=buf._valid_input_item_id(buf.input_item_id),
            input_correlated=info.get("input_correlation") is True, input_owner_current=bool(current),
            input_suppressed=bool(info.get("input_suppressed")), input_superseded=bool(info.get("input_superseded")),
            parser_ran=bool(info.get("_tool_parser_ran")), has_cached_calls="calls" in info,
            pre_filter_count=info.get("_tool_pre_filter_count", 0),
            post_filter_count=info.get("_tool_post_filter_count", 0),
            published_count=info.get("_tool_published_count", 0),
            speculative_release=("dropped" if info.get("dropped") else
                "released" if info.get("released") else "held") if info.get("spec") else "non_speculative")
        capture = info.get("_tool_capture")
        if capture is not None:
            fields["capture_id"] = capture.header["capture_id"]
        if info.get("_tool_selection_source") is not None:
            fields["selection_source"] = info["_tool_selection_source"]
        if phase != "terminal":
            signature = (phase, tuple(fields.items()))
            seen = info.setdefault("_tool_log_seen", set())
            if signature in seen or len(seen) >= 32: return
            seen.add(signature)
        _request_diag(info).timed_event("tool_ownership", phase, "observed", **fields)

    def _tool_terminal(self, info, status):
        if info.get("_tool_terminal_logged"): return
        info["_tool_terminal_logged"] = True
        reason = (status if status in ("disconnected", "dropped", "superseded_muted", "superseded_unreleased", "finish_failed")
                  else info.get("_tool_publish_reason", "not_evaluated"))
        self._observe_tools(info, "terminal", reason)
        if info.get("_tool_capture") is not None:
            info["_tool_capture"].finish(info, status)

    def _announce(self, info, *, _locked=False):
        """Publish once when both thinker completion and trusted release are ready.

        _locked is only for owner_release: its caller holds buf.lock and then
        _spec_lock. Other callers must acquire those non-reentrant locks in
        that same order, never the reverse.
        """
        buf = info.get("buf")
        if not _locked:
            if buf is not None: buf.lock.acquire()
            self._spec_lock.acquire()
        try:
            capture = info.get("_tool_capture")
            info["thinker_done"] = True
            correlated = buf is not None and buf.input_correlation
            if correlated and (info.get("input_correlation") is not True
                    or not buf._valid_input_item_id(info.get("input_item_id"))
                    or info["input_item_id"] != buf.input_item_id
                    or info["input_item_id"] in buf.input_retired
                    or info.get("input_superseded") or info.get("input_suppressed")):
                info["_tool_publish_reason"] = ("input_superseded" if info.get("input_superseded") else
                    "input_unbound" if info.get("input_correlation") is not True or not buf._valid_input_item_id(info.get("input_item_id")) else
                    "input_stale" if info["input_item_id"] != buf.input_item_id or info["input_item_id"] in buf.input_retired else "input_suppressed")
                info["input_suppressed"] = True
                self._observe_tools(info, "announce", info["_tool_publish_reason"])
                if capture: capture.decision(info, "announce", "input_owner_suppressed")
                return
            sc = getattr(buf, "speech_control", None)
            if sc is not None and (info.get("speech_fenced") or info.get("speech_generation") != sc["generation"]
                    or sc["owner"] is not None and time.monotonic() < sc["expires"]):
                info["_tool_publish_reason"] = "speech_fenced"
                self._observe_tools(info, "announce", "speech_fenced")
                if capture: capture.decision(info, "announce", "speech_control_fenced_or_owned")
                return
            if info.get("announced") or info.get("dropped") or (info.get("spec") and not info.get("released")):
                reason = "already_announced" if info.get("announced") else "dropped" if info.get("dropped") else "held"
                if not info.get("announced"): info["_tool_publish_reason"] = reason
                self._observe_tools(info, "announce", reason)
                if capture: capture.decision(info, "announce", "already_announced_or_dropped_or_held")
                return
            if "calls" not in info:
                info["_tool_parser_ran"] = True
                info["calls"] = (_tools.parse_tool_calls(info.get("raw", ""), observer=capture.parser_observer("announce")) if capture else _tools.parse_tool_calls(info.get("raw", "")))
            calls = info["calls"]; info["announced"] = True
            info["_tool_pre_filter_count"] = len(calls); info["_tool_post_filter_count"] = len(calls)
            if capture: capture.cache(info)
            if capture: capture.decision(info, "announce", "calls_selected", pre_filter_count=len(calls))
            if buf is not None and _tools.has_tool(info.get("raw", "")):
                buf.prev_user = None                          # a released tool call starts a new user turn, never a merge & abort
            if not calls or buf is None or buf.tool_mode != "client" or not buf.bridge_key:
                if calls and (buf is None or buf.tool_mode != "client"): info["announced"] = False   # mock mode still runs at reply completion
                info["_tool_publish_reason"] = ("no_calls" if not calls else "mock_mode" if buf is None or buf.tool_mode != "client" else "no_bridge")
                self._observe_tools(info, "announce", info["_tool_publish_reason"])
                if capture: capture.decision(info, "announce", "no_calls_or_client_bridge_unavailable")
                return
            info.setdefault("call_key", buf.bridge_key)
            info.setdefault("call_gen", buf.gen)             # native owner generation at publication, never a new wire field
            for c in calls:
                _request_diag(info).event("tool_call", "output", "published", call_id=c["id"], generation=info["call_gen"])
                event = {"type": "tool_call", "call_id": c["id"], "name": c["name"], "arguments": c["arguments"], "t": time.time()}
                if correlated: event["input_item_id"] = info["input_item_id"]
                info["_tool_publish_reason"] = "bridge_push_failed"
                self.bridge.push(buf.bridge_key, event)
                info["_tool_published_count"] = info.get("_tool_published_count", 0) + 1
                info["_tool_publish_reason"] = "bridge_queued"
                if capture: capture.decision(info, "announce", "bridge_push_returned", call_id=c["id"], call_generation=info["call_gen"])
            self._observe_tools(info, "announce", "bridge_queued")
        finally:
            if not _locked:
                self._spec_lock.release()
                if buf is not None: buf.lock.release()

    def _bridge_say(self, key, text):
        """A say from the gateway: speak this text verbatim as the next reply (after the user is silent) and keep it in history."""
        buf = self._keys.get(key)
        if not text.strip():
            return False
        if buf is None:                                          # no reply yet in that session: have unbound sessions announce their key
            now = time.monotonic()
            for k in [k for k, v in self._orphan_say.items() if now - v[0] > 30]: self._orphan_say.pop(k, None)
            self._orphan_say.setdefault(key, [now, []])[1].append(text.strip())
            for b in list(self._bufs.values()):
                if b.bridge_key is None: b.need_bind = True
            _diag.once("say_binding", reason="no_binding", mapping="unbound")
            return True
        with buf.lock: buf.say_q.append(text.strip())
        buf._diag.event("say", "receipt", "queued", text_chars=len(text))
        return True

    def _bridge_result(self, key, call_id, output, speak):
        """Accept a registered current call once; retain stale facts without speech.

        False is not business-operation failure or permission to execute again.
        An identical accepted receipt replay acknowledges delivery only. Stale
        receipts remain tied to their retained origin, outside prompt history.
        """
        if (type(key) is not str or not key or key != key.strip()
                or type(call_id) is not str or not call_id or call_id != call_id.strip()
                or type(output) is not str):
            _diag.once("tool_result", reason="malformed")
            return False
        buf = self._keys.get(key)
        if buf is None:
            _diag.once("tool_result", reason="no_binding", mapping="unbound")
            return False
        with buf.lock:
            if (buf.bridge_key != key or buf.tool_mode != "client"
                    or not any(b is buf for b in self._bufs.values())):
                _diag.once("tool_result", reason="no_binding", mapping="unbound")
                return False
            self._prune_client_calls(buf)
            entry = buf.call_entry.get(call_id)
            state = buf.call_state.get(call_id)
            if entry is None or state is None or state["key"] != key:
                buf._diag.once("tool_result", reason="not_registered", call_id=call_id)
                return False
            if "output" in state:
                if state["output"] != output:
                    buf._diag.once("tool_result", reason="conflict", call_id=call_id)
                    return False
                buf._diag.once("tool_result", reason="duplicate", call_id=call_id)
                return state["accepted"]
            current = (buf.history[-1] is entry and state["gen"] == buf.gen and buf.speech_ms == 0)
            if buf.input_correlation:
                current = (current and entry.get("input_correlation") is True
                           and buf._valid_input_item_id(entry.get("input_item_id"))
                           and entry["input_item_id"] == buf.input_item_id
                           and entry["input_item_id"] not in buf.input_retired)
            state["output"] = output; state["accepted"] = current
            if not current:
                buf._diag.once("tool_result", reason="stale", call_id=call_id, generation=state["gen"])
                return False
            step = {"results": [output]}
            if buf.input_correlation: step.update(buf._input_snapshot(entry))
            entry.setdefault("chain", []).append(step)
            if _tool_diagnostics is not None:
                _tool_diagnostics.accepted_result(state, step)
            if speak:
                buf.client_followup = {"entry": entry, "step": step, "gen": state["gen"], "key": key, "call_id": call_id}
                buf.tool_followup = True
        buf._diag.event("tool_result", "receipt", "accepted", call_id=call_id, generation=state["gen"], operation="receipt")
        return True

    @staticmethod
    def _dump(dbg, rid, ctx, completed, text):
        try:          # for reproduction: full context (system prompt + history + this turn, audio stored as fp16) and reply text
            os.makedirs(dbg, exist_ok=True)
            msgs, audios = ctx; tag = f"{int(time.time())}_{rid[-12:]}"
            np.savez_compressed(os.path.join(dbg, f"ctx_{tag}.npz"), msgs=np.array(json.dumps(msgs, ensure_ascii=False)),
                                **{f"a{i}": np.asarray(a, np.float16) for i, (a, _) in enumerate(audios)})
            with open(os.path.join(dbg, "replies.jsonl"), "a") as f:
                f.write(json.dumps({"ctx": tag, "t": time.time(), "completed": completed, "text": text}, ensure_ascii=False) + "\n")
        except Exception:
            _diag.once("private_capture", reason="unavailable")

    def data_plane_context(self, **kwargs):
        return kwargs


_fence_floor_patch()


class _SophonSessionState(DefaultDuplexModelSessionState):
    """Every reply's prompt is rebuilt from the session's current instructions, tools and history (plan_append), so instructions
    may change mid-call: the framework's context lock is never set."""
    @property
    def context_locked(self): return False

    @context_locked.setter
    def context_locked(self, value): pass


async def _input_metadata_update(control, payload, *, realtime_event_id):
    """Handle ONLY the ordered Tag input marker, without rebuilding native config.

    vLLM-Omni 0.30's ordinary update has no state-aware pre-audio hook and
    rebuilds runtime settings. Its generic metadata echo is not a latch receipt.
    This path uses the same actor/append-tail barrier and emits the request ID
    only after the exact buffer accepts the marker. No prompt/tools/context or
    config generation is replaced. Other metadata and legacy updates are owned
    by the original handler.
    """
    metadata = payload.get("metadata") if isinstance(payload, dict) else None
    if not isinstance(metadata, dict) or "input_item_id" not in metadata:
        return False
    state = getattr(control._ctx, "model_state", None)
    buf = getattr(state, "audio_buffer", None)
    if not isinstance(buf, SophonBuffer):
        return False
    session = control._ctx.session
    previous = session.config.extra_body.get("realtime_metadata")
    previous = previous if isinstance(previous, dict) else {}
    owner = metadata["input_item_id"]
    if (set(payload) != {"metadata"} or not buf._valid_input_item_id(realtime_event_id)
            or owner is not None and not buf._valid_input_item_id(owner)
            or any(k != "input_item_id" and (k not in previous or v != previous[k])
                   for k, v in metadata.items())):
        control._out.emit_error("invalid_input_binding", "Metadata-only input binding rejected.",
                                event_id=realtime_event_id)
        return True
    if not await control._wait_for_append_tail():
        control._out.emit_error("input_binding_aborted", "Preceding append failed; input not bound.",
                                event_id=realtime_event_id)
        return True
    try:
        buf.latch_input_item_id(owner)
    except DuplexRuntimeConfigError:
        control._out.emit_error("invalid_input_binding", "Input binding rejected.",
                                event_id=realtime_event_id)
        return True
    merged = dict(previous, input_item_id=owner)
    session.config.extra_body["realtime_metadata"] = merged
    public = dict(session.as_public_dict())
    public["metadata"] = dict(merged)
    emit_events = getattr(control._out, "emit_events", None)
    if callable(emit_events):
        # SessionEmitter.emit() projects internal session.updated dicts without
        # forwarding event_id (RealtimeEvent allocates a new event_... ID).
        # Emit a typed SessionUpdated directly so strict ownership waiters see
        # the exact initiating event_id after buffer latch.
        from vllm_omni.engine.duplex.realtime_events import realtime_session_payload
        from vllm_omni.protocol.duplex.events import SessionUpdated

        projected = realtime_session_payload(control._out.require_projector(), public)
        emit_events([SessionUpdated(event_id=realtime_event_id, session=projected)])
    else:
        control._out.emit({"type": "session.updated", "event_id": realtime_event_id, "session": public})
    return True


def _input_metadata_patch(control_module=None) -> None:
    """Scoped 0.30 control adapter; no framework files or wire schemas change."""
    if control_module is None:
        from vllm_omni.engine.duplex.session import control as control_module
    for cls in list(vars(control_module).values()):
        if not isinstance(cls, type) or "on_session_update" not in vars(cls):
            continue
        original = cls.on_session_update
        if getattr(original, "_sophon_input_metadata", False):
            continue

        async def on_session_update(self, payload, *, realtime_event_id, _original=original):
            if await _input_metadata_update(self, payload, realtime_event_id=realtime_event_id):
                return
            return await _original(self, payload, realtime_event_id=realtime_event_id)

        on_session_update._sophon_input_metadata = True
        cls.on_session_update = on_session_update


_input_metadata_patch()


def _same_voice_patch() -> None:
    """session.update after the first audio is refused whenever it carries a voice, even the current one (clients often resend
    their whole session). Drop a voice equal to the session's before the framework checks it; a real voice change is still refused."""
    from vllm_omni.engine.duplex import config as _c
    for cls in list(vars(_c).values()):
        if not (isinstance(cls, type) and "apply_realtime_update" in vars(cls)) or getattr(cls.apply_realtime_update, "_sophon", False):
            continue
        orig = cls.apply_realtime_update

        def apply_realtime_update(self, patch, *a, _orig=orig, **kw):
            p, cur = dict(patch), getattr(self, "voice", None)
            if cur is not None:
                if p.get("voice") == cur: p.pop("voice")
                au = p.get("audio")
                if isinstance(au, dict) and isinstance(au.get("output"), dict) and au["output"].get("voice") == cur:
                    out = dict(au["output"]); out.pop("voice"); p["audio"] = dict(au, output=out)
            return _orig(self, p, *a, **kw)
        apply_realtime_update._sophon = True
        cls.apply_realtime_update = apply_realtime_update


_same_voice_patch()
