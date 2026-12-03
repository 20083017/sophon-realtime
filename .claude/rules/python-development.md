---
paths:
  - "**/*.py"
---

# Python product development

Select the profile in `.claude/workflows/sophon-serving-profiles.md` and inherit canonical workflow routing. Read callers, inputs, configuration consumers and nearest tests. Preserve the supported interpreter and existing style; avoid unsolicited packaging or dependency changes.

For live/model integration, resolve the selected `sophon-deployment` target from
the private deployment-session binding in the profile map after reconciling
its URLs with the selected Linux model-port contract, separately from the
Linux development/test interpreter. Choose Live versus Realtime events/paths
from the actual caller. Use the selected-development TLS policy from the profile map for nonsensitive,
credential-free requests without repeated CA confirmation; keep other contexts
strict. TLS bypass or a new URL is not model-readiness proof, budget renewal,
source activation or service authority.

For the selected Tag/Live work, required product regressions default to the
selected `linux-test` environment, resolved from user-local configuration and
verified against the Tag Python3.12 contract as described in the profile map. Windows checks are
supplementary, not substitute server acceptance. Do not repair/reinstall an
environment merely because its local Windows counterpart lacks dependencies;
verify the intended environment first. This adds no server/GPU requirement for
independent local tooling changes and does not override other serving profiles.

Use `linux-test` for the selected server; preserve `windows-control`,
`windows-test` and historical `ubuntu-test` labels from the profile map.
Preserve installed Windows3.14 for control tools; it is not the
separate3.12 product-test environment. Record role/OS/actual Python/executable and
relevant dependencies once per validation session, with machine paths in private
evidence. Windows3.12.16 test venv is verified and resolved via the user-local test-session
record; never substitute
plain PATH Python or relabel a control check as selected-profile acceptance.

For local Windows checks, consult the recorded control/development interpreter
in the serving-profile map before asking for or installing another Python.
Verify the executable and required imports separately; an installed interpreter
with missing packages is not a missing Python installation. The recorded local
version never overrides the selected product profile's interpreter contract.

Use clear typed boundaries where consistent with the module, explicit exception/fallback behavior, and one owner for mutable state/resources. Scope sessions, streams, GPU/model resources and asynchronous tasks to their real lifetime. Await cancellation/cleanup when the owning contract requires it; do not swallow cancellation or block the event loop with synchronous I/O. Use existing executors/queues, bounded timeouts and backpressure rather than adding a second scheduler. Review only behavior affected by the change.

Treat audio formats, rates, chunk ordering, IDs, config defaults and public events as explicit contracts. Inspect their actual consumers; do not infer a runtime state machine from the agent workflow or copy another project's internals by resemblance. Keep secrets/audio/history out of routine logs.

For logic changes, prefer focused regression tests with existing fixtures and test framework. Separate offline validation from model loading and live-service checks. Syntax checks do not establish runtime behavior. Do not weaken assertions, silently skip required checks or add tools solely to satisfy generic guidance.
