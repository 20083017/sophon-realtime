"""Tool calling for Sophon-Realtime (pure Python, no vLLM imports so it can be unit-tested on its own).

The thinker writes tool calls in the Qwen/Hermes format: <tool_call>{"name": ..., "arguments": {...}}</tool_call>.
- cut_tool(): what may be spoken / shown -- everything before the first <tool_call> (a partial "<too" at the end is held back).
- parse_tool_calls(): the calls themselves, parsed from the full thinker text when the reply finishes.
- run_mock(): server-side mock executor (session extra_body.tool_mocks), so a full call -> result -> spoken answer loop can be tested
  without a client that executes tools.
- flatten(): fallback for chat templates that do not know `tools=` (tools go into the system text, calls/results become plain text)."""
from __future__ import annotations

import json
import re
import uuid
from collections.abc import Mapping

TC_OPEN, TC_CLOSE = "<tool_call>", "</tool_call>"
_RE_CALL = re.compile(r"<tool_call>\s*(.*?)\s*(?:</tool_call>|$)", re.S)
MAX_STEPS = 3                      # at most this many call -> result -> reply rounds per user turn

SYS_TOOL = {
    "zh": "你可以调用上面列出的工具。需要用工具时：先用一句很短的口语告诉用户你要做什么（比如“我帮你查一下”），然后立刻按格式输出工具调用；"
          "工具名、参数和格式都不会被念出来，也不要在口语里复述它们。拿到工具结果后，用一两句自然的口语把结果告诉用户。"
          "闲聊或你自己就能回答的问题，不要调用工具。",
    "en": "You can call the tools listed above. When you need one: first say one very short spoken phrase about what you're doing "
          "(e.g. \"Let me check that\"), then immediately output the tool call in the required format; the tool name, arguments and format "
          "are never spoken, so don't repeat them out loud. When the tool result comes back, tell the user the result in one or two natural "
          "spoken sentences. For chit-chat or anything you can answer yourself, don't call a tool.",
}


WAIT = "<wait>"                    # the model's "nothing to say right now" (e.g. a backend update with nothing new): reply stays silent


def cut_tool(text: str, final: bool = False) -> str:
    """The part of the thinker text that may be spoken: up to the first <tool_call>. While streaming, a trailing prefix
    of "<tool_call>" (e.g. "<to") is held back until the next characters show whether it is a call.
    A reply that starts with <wait> is silent (nothing is spoken or shown); while streaming, a prefix of it is held back."""
    head = text.lstrip()
    if head.startswith(WAIT) or (not final and head and WAIT.startswith(head)):
        return ""
    text = text.replace(WAIT, "")
    i = text.find(TC_OPEN)
    if i >= 0:
        return text[:i]
    if not final:
        for k in range(len(TC_OPEN) - 1, 0, -1):
            if text.endswith(TC_OPEN[:k]):
                return text[:-k]
    return text


def has_tool(text: str) -> bool:
    return TC_OPEN in text


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj


def _invalid_constant(value):
    raise ValueError("nonfinite JSON number")


def _finite_float(value):
    number = float(value)
    if not -float("inf") < number < float("inf"):
        raise ValueError("nonfinite JSON number")
    return number


def _loads(s: str):
    """Decode the entire authoritative JSON payload, never a salvaged substring."""
    try:
        return json.loads(s, object_pairs_hook=_unique_object,
                          parse_constant=_invalid_constant, parse_float=_finite_float)
    except (TypeError, ValueError, RecursionError, OverflowError):
        return None


def parse_tool_calls(text: str, *, observer=None) -> list[dict]:
    """Well-formed Hermes calls with explicit object arguments (or parameters alias).

    A single JSON-object string is also accepted: flatten() forwards Chat
    Completions function.arguments in either string or object form. Invalid or
    missing arguments are not zero-argument calls; only an explicit {} is one.
    Optional observer receives bounded-position/reason metadata from this same
    parse, never payload text or an additional UUID. Callback failures are inert.
    _loads returns None for both JSON null and decode rejection; that reason is
    deliberately ambiguous rather than reparsing to distinguish them. Candidate
    char_start/char_end are half-open Python character offsets of the regex
    match (including the tool delimiters), not UTF-8 byte or audio positions.
    """
    out = []
    for index, m in enumerate(_RE_CALL.finditer(text or "")):
        j = _loads(m.group(1))
        reason = None
        if j is None:
            reason = "json_decode_rejected_or_null"
        elif not isinstance(j, Mapping):
            reason = "not_object"
        elif not isinstance(j.get("name"), str):
            reason = "invalid_name_type"
        elif not j["name"] or j["name"] != j["name"].strip():
            reason = "invalid_name"
        elif "arguments" in j and "parameters" in j:
            reason = "ambiguous_arguments"
        if reason is None:
            args = j.get("arguments", j.get("parameters"))
            if isinstance(args, str):
                args = _loads(args)
            if not isinstance(args, Mapping):
                reason = "invalid_arguments"
            else:
                out.append({"id": "call_" + uuid.uuid4().hex[:12], "name": j["name"], "arguments": args})
        if observer is not None:
            try:
                observer({"candidate_index": index, "char_start": m.start(), "char_end": m.end(),
                          "reason": reason or "accepted",
                          "call_id": out[-1]["id"] if reason is None else None})
            except Exception:  # diagnostics never change parser acceptance or UUID allocation
                pass
    return out


def normalize_tools(tools) -> list[dict]:
    """Accept OpenAI Realtime style ({"type": "function", "name", "description", "parameters"}) or Chat Completions style
    ({"type": "function", "function": {...}}); return Chat Completions style (what HF chat templates expect)."""
    out = []
    for t in tools or []:
        if not isinstance(t, Mapping):
            continue
        f = t.get("function") if isinstance(t.get("function"), Mapping) else t
        if not isinstance(f.get("name"), str):
            continue
        fn = {"name": f["name"]}
        if f.get("description"):
            fn["description"] = f["description"]
        fn["parameters"] = f.get("parameters") or {"type": "object", "properties": {}}
        out.append({"type": "function", "function": fn})
    return out


def run_mock(name: str, args: Mapping, mocks: Mapping | None) -> str:
    """Mock result for a tool call. mocks = {tool name or "*": result}; a string result may use {arg} placeholders,
    any other value is returned as JSON. Unknown tools get a generic {"ok": true} result."""
    m = None
    if isinstance(mocks, Mapping):
        m = mocks.get(name, mocks.get("*"))
    if m is None:
        return json.dumps({"ok": True, "tool": name, "arguments": dict(args), "note": "mock result"}, ensure_ascii=False)
    if isinstance(m, str):
        try:
            return m.format(**{k: v for k, v in args.items()})
        except Exception:  # noqa: BLE001
            return m
    return json.dumps(m, ensure_ascii=False)


def tool_block(tools: list[dict]) -> str:
    lines = ["# Tools", "", "You may call one or more functions to assist with the user query.", "",
             "You are provided with function signatures within <tools></tools> XML tags:", "<tools>"]
    lines += [json.dumps(t, ensure_ascii=False) for t in tools]
    lines += ["</tools>", "", "For each function call, return a json object with function name and arguments within <tool_call></tool_call> XML tags:",
              "<tool_call>", '{"name": <function-name>, "arguments": <args-json-object>}', "</tool_call>"]
    return "\n".join(lines)


def flatten(messages: list[dict], tools: list[dict]) -> list[dict]:
    """For templates without tool support: same text the Qwen template would produce, built by hand."""
    out = []
    for m in messages:
        m = dict(m)
        if m["role"] == "system":
            m["content"] = f'{m["content"]}\n\n{tool_block(tools)}'
        elif m["role"] == "assistant" and m.get("tool_calls"):
            calls = "\n".join(f'{TC_OPEN}\n{json.dumps({"name": c["function"]["name"], "arguments": c["function"]["arguments"]}, ensure_ascii=False)}\n{TC_CLOSE}'
                              for c in m.pop("tool_calls"))
            m["content"] = (m.get("content") or "") + ("\n" if m.get("content") else "") + calls
        elif m["role"] == "tool":
            m = {"role": "user", "content": f'<tool_response>\n{m["content"]}\n</tool_response>'}
        out.append(m)
    return out
