---
name: python-development
description: Use when changing or reviewing Sophon Python product code, including clients, plugins, protocol parsers, configuration consumers, async sessions and their tests.
---

# Python Development

Use `sophon-python-dev` for code that defines product behavior, including a parser used by a request handler. A parser used only by a benchmark or reporting CLI belongs to `python-tooling`. Read the [product rules](../../rules/python-development.md), [serving profile](../../workflows/sophon-serving-profiles.md) and [workflow](../../workflows/sophon-workflow.md).

1. Follow one input through the caller. Identify the result or side effect the requested change affects and any existing callers that depend on it.
2. Change the function that owns that behavior. For a change to async work, identify who owns the task and observes its completion or cancellation.
3. Run the focused offline regression with the selected interpreter. Report the behavior it exercised and any remaining runtime checks.

For example, the Live bridge uses `parse_mario_reply` to validate a completed reply. For malformed JSON, the parser raises `MarioReplyError` after leaving the decoder's exception handler. The tests assert that `__cause__` and `__context__` are both `None` and that stdout and stderr stay empty. [Parser](../../../live/sophon_live/mario_reply.py) · [Caller](../../../live/sophon_live/mario_bridge.py) · [Tests](../../../live/tests/test_mario_reply.py)
