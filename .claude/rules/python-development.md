---
paths:
  - "**/*.py"
---

# Python product development

Use this rule for Python that implements Sophon product behavior, including model code, clients, protocol parsers, configuration consumers and their tests. Standalone diagnostics and benchmark scripts follow the [Python tooling rules](python-tooling.md). Follow the [common coding style](ecc/common/coding-style.md) and `.claude/workflows/sophon-workflow.md`.

## Interfaces and data

- Trace the change from a real caller to the value, event, state change or exception it observes. Use `snake_case` for new functions and variables and `CapWords` for classes, preserving established public names. Reuse the module's types. Annotate parameters and return values where the caller needs to distinguish accepted inputs, optional values or different outcomes.
- Check the minimum Python version of each package that ships the code before choosing syntax or standard-library APIs. The Tag, Flash and E2E plugin packages declare a 3.10 minimum. Their installers create 3.12 environments.
- Validate decoded fields before applying the state change that relies on them. When zero or `False` is a valid field value, apply defaults using the contract for a missing key or an explicit `None`. Preserve public field names and IDs, audio formats and sample rates, and the order of chunks and events.

## Errors and resource lifetime

- Keep a `try` block around the operation whose failure you can handle. Catch its expected exception types and preserve the public error or fallback the caller relies on. A public error can retain the decoder's input through `__context__` even when its own message is safe. Keep private audio, histories and credentials out of routine logs. [Python exception context](https://docs.python.org/3.12/library/exceptions.html#exception-context)
- Use `with`, `async with` or `finally` for resources acquired by this code. Leave borrowed clients and streams with their owner. A session that starts a background task retains it and awaits its cleanup through the existing close path. Propagate `asyncio.CancelledError` after cleanup when the caller owns cancellation.
- Keep blocking I/O off the event loop. Reuse the module's executor, queue, timeout and backpressure policy when the operation needs them.

## Regression tests

Exercise the changed behavior through its caller-facing entry point with the nearest fixtures. Assert the result or public error and any state affected by rejection. For changes to cancellation or ordering, coordinate the test with an event or a controlled fake so it can assert what happens before and after cleanup. Run focused offline checks before authorized model or service checks.

## Environment and integration

Select the interpreter and dependencies from `.claude/workflows/sophon-serving-profiles.md`. Required Tag/Live product regressions use the configured `linux-test` interpreter. The configured `windows-test` venv provides supplementary local checks, `windows-control` retains Python 3.14 for control tools, and `ubuntu-test` identifies historical results. Verify the actual executable and required imports separately. Record the role, OS, Python version, executable and relevant dependencies once per validation session, keeping machine paths in private evidence.

For live/model integration, resolve the selected `sophon-deployment` target from
the private deployment-session binding in the profile map after reconciling
its URLs with the selected Linux model-port contract, separately from the
Linux development/test interpreter. Choose Live versus Realtime events/paths
from the actual caller. Use the selected-development TLS policy from the profile map for nonsensitive,
credential-free requests without repeated CA confirmation; keep other contexts
strict. TLS bypass or a new URL is not model-readiness proof, budget renewal,
source activation or service authority.
