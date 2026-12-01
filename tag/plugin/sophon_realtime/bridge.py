"""Client tool bridge: lets a gateway outside the serving process see the model's tool calls and hand back results.

Engine-agnostic contract (the same two calls are implemented by every engine adapter):
  GET  /bridge/<key>/events?wait=<s>   -> {"events": [{"type": "tool_call", "call_id", "name", "arguments"}]}  (long poll)
  POST /bridge/<key>/result            <- {"call_id": str|null, "output": str, "speak": bool}
  POST /bridge/<key>/say               <- {"text": str}   speak this text verbatim in the session voice (kept in history)
Opt-in v1 (server flag on native plugin): GET/POST /bridge/<key>/speech-control.
GET is explicit capabilities, not a legacy200 inference; POST schema is validated by
its exact session owner. accepted != fenced != native drained != device played.
<key> is the session's extra_body.bridge_key. Enabled when SOPHON_BRIDGE_PORT is set; binds 127.0.0.1 only."""
from __future__ import annotations

import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
from vllm.logger import init_logger

from .logging_utils import Context, configure

logger = init_logger("vllm_omni.sophon_realtime.bridge")
configure(logger)

PORT = int(os.environ.get("SOPHON_BRIDGE_PORT", "0") or 0)


class Bridge:
    def __init__(self, on_result, on_say=None, *, on_control=None):
        self._diag = Context(logger, "tag_bridge", mapping="unbound")
        self.on_result = on_result                 # (key, call_id, output, speak) -> bool
        self.on_control = on_control             # server-only opt-in; never a global anonymous control
        self.on_say = on_say                       # (key, text) -> bool
        self.q: dict[str, list] = {}
        self.cv = threading.Condition()
        self.seen: dict[str, float] = {}
        self._srv = None

    def _control_http(self, handler):
        """Only the new route gets strict bounded parsing; legacy contracts stay intact."""
        u = urlparse(handler.path)
        p = u.path.split("/")
        if len(p) != 4 or p[1] != "bridge" or p[3] != "speech-control":
            return False
        handler.close_connection = True          # unread/rejected bodies cannot frame another request
        if (self.on_control is None or u.query or not p[2] or len(p[2]) > 96
                or not p[2].isascii() or not all(c.isalnum() or c in "_.:-" for c in p[2])):
            handler._send(404, {"status": "unsupported"}); return True
        if handler.command == "GET":
            code, result = self.on_control(p[2])
            handler._send(code, result); return True
        if handler.command != "POST":
            handler._send(405, {"status": "rejected"}); return True
        length = handler.headers.get("Content-Length", "")
        lengths = handler.headers.get_all("Content-Length", [])
        if (len(lengths) != 1 or handler.headers.get("Transfer-Encoding") is not None or not length.isascii()
                or not length.isdecimal() or len(length) > 4
                or handler.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json"):
            handler._send(400, {"status": "rejected", "reason": "framing"}); return True
        n = int(length)
        if not 1 <= n <= 4096:
            handler._send(413, {"status": "rejected", "reason": "size"}); return True
        def unique(pairs):
            obj = {}
            for key, value in pairs:
                if key in obj: raise ValueError("duplicate field")
                obj[key] = value
            return obj
        def finite(value):
            raise ValueError("nonfinite value")
        previous = handler.connection.gettimeout()
        try:
            deadline = time.monotonic() + 2.0
            raw = bytearray()
            while len(raw) < n:                   # <=4096 bytes, whole-body deadline, not per-byte timeout
                remaining = deadline - time.monotonic()
                if remaining <= 0: raise TimeoutError("control body deadline")
                handler.connection.settimeout(remaining)
                chunk = handler.rfile.read1(n - len(raw))
                if not chunk: raise ValueError("short body")
                raw.extend(chunk)
            command = json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=finite)
            if type(command) is not dict: raise ValueError("object required")
        except TimeoutError:
            handler._send(408, {"status": "rejected", "reason": "timeout"}); return True
        except (ValueError, UnicodeError, RecursionError):
            handler._send(400, {"status": "rejected", "reason": "json"}); return True
        finally:
            handler.connection.settimeout(previous)
        code, result = self.on_control(p[2], command)
        self._diag.once("control_http", reason="accepted" if code == 200 else "rejected", status_code=code)
        handler._send(code, result)
        return True

    def start(self):
        if not PORT or self._srv is not None:
            return
        br = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, obj):
                b = json.dumps(obj, ensure_ascii=False).encode()
                try:
                    self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
                except (BrokenPipeError, ConnectionResetError):
                    pass                                  # the gateway closed the long poll (session ended)

            def do_GET(self):
                if br._control_http(self): return
                u = urlparse(self.path); p = u.path.strip("/").split("/")
                if len(p) == 3 and p[0] == "bridge" and p[2] == "events":
                    wait = min(float(parse_qs(u.query).get("wait", ["20"])[0]), 60.0)
                    return self._send(200, {"events": br.pop(p[1], wait)})
                self._send(404, {"error": "not found"})

            def do_POST(self):
                if br._control_http(self): return
                p = urlparse(self.path).path.strip("/").split("/")
                n = int(self.headers.get("Content-Length") or 0)
                try:
                    j = json.loads(self.rfile.read(n) or b"{}")
                except Exception:  # noqa: BLE001
                    return self._send(400, {"error": "bad json"})
                if len(p) == 3 and p[0] == "bridge" and p[2] == "result":
                    ok = br.on_result(p[1], j.get("call_id"), str(j.get("output", "")), bool(j.get("speak", True)))
                    return self._send(200 if ok else 404, {"ok": ok})
                if len(p) == 3 and p[0] == "bridge" and p[2] == "say" and br.on_say is not None:
                    ok = br.on_say(p[1], str(j.get("text", "")))
                    return self._send(200 if ok else 404, {"ok": ok})
                self._send(404, {"error": "not found"})

        self._diag.event("bridge_start", "start", "attempt")
        self._srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
        self._diag.event("bridge_start", "terminal", "ready")
        threading.Thread(target=self._srv.serve_forever, daemon=True, name="sophon-bridge").start()

    def push(self, key, ev):
        with self.cv:
            self.q.setdefault(key, []).append(ev); self.cv.notify_all()

    def pop(self, key, wait):
        end = time.monotonic() + wait
        with self.cv:
            self.seen[key] = time.monotonic()
            while not self.q.get(key):
                left = end - time.monotonic()
                if left <= 0:
                    return []
                self.cv.wait(left)
            out, self.q[key] = self.q[key], []
            return out
