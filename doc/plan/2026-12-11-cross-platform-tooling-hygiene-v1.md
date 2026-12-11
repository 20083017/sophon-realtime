# Cross-platform Windows/Linux tooling hygiene — v1

- ID: `2026-12-11-cross-platform-tooling-hygiene-v1`
- Owner: primary assistant acting as `sophon-plan`; implementation route: Python tooling.
- State: DONE. Actual user approval and completed P1/P2 acceptance are recorded in the canonical CHECK; no approval is inferred from this state.
- Design A: preserve tool contracts, ownership, subprocess arguments and runtime behavior except explicit text encoding/decoding.
- Canonical handoff: [CHECK](../check/2026-12-11-cross-platform-tooling-hygiene-v1-CHECK.md).
- Existing CURRENT belongs to other active work and is pre-existing evidence. Do not replace/edit it for this task. This task-specific CHECK preserves the user's explicit evidence exclusion.

## Objective and hard boundaries

Fix implicit UTF-8 I/O in repository tooling and test drivers; enforce LF attributes; distinguish local Windows and remote Linux paths; add lightweight prevention and Windows code-page regression coverage.

LOCAL ONLY: no SSH invocation (including real ssh -G), network, source preview/upload/remote verification, GPU/model/service operations, environment/dependency installation, or Git mutation. Never operate GPU 3/4, resident Tag 1.5.0, third-party vllm-omni, or Mario runtime/reference. Mock external transports. Do not modify runtime model/gateway logic, ownership rules, protected contracts, sealed source-identity drivers, prior evidence, private session records or unrelated work.

## Discovery and interpretation

- Read-only AST scan covered 197 tracked Python files without importing them. Distinguish true text I/O from binary APIs and application methods named open.
- No persistent_ops.py exists in this checkout. Do not search external/private roots for a substitute.
- No checked-in Ruff configuration found; do not install/introduce Ruff. Add a small standard-library regression check.
- Source sync has three implicit subprocess text decoders: Git-root discovery, SSH alias output, SSH worker response. Its config/manifest files already explicitly use UTF-8.
- Source sync already validates remote paths with PurePosixPath. Local filesystem paths and code actually running on Linux legitimately retain Path. Do not blindly replace Linux worker filesystem APIs with pure paths.
- Runtime-only encoding findings are report-only. Exclude live/tests/native_lifecycle_support.py, which contains source-identity/evidence gates.
- Source-sync implementation and test already contain substantial user changes: initial diff totals 465 insertions and 18 deletions. Preserve and distinguish those from this task.

## Initial file scopes / one writer

The primary assistant is sole writer of records, policy/configuration and implementation. No overlapping child ownership. This map does not authorize excluded files.

1. Root .gitattributes (new if absent): text eol=lf for .py, .sh, .json, .jsonl, .yml, .yaml, .toml, .md, .html. No git add --renormalize or historical evidence rewrites.
2. Existing AGENTS.md: concise **Cross-Platform Windows/Linux Hygiene** section requiring explicit UTF-8 text I/O/streams, LF, local Path versus remote PurePosixPath, and PYTHONUTF8=1 for local Windows tooling. Existing python-tooling rule/source-sync launch guidance may receive corresponding concise guidance if needed; preserve safety/approval/ownership rules.
3. .claude/tools/sophon-source-sync.py and its three existing test files: test_source_sync.py, test_check_format.py, test_compact_log.py. Add explicit encoding and focused UTF-8 coverage. Preserve structured protocol/path bytes; errors=replace only for genuinely non-UTF-8 external diagnostics, never silently corrupt structured output or paths.
4. Tooling text I/O only: live/live_test.py and mac/convert.py. Do not import/run their operational/model-facing entry points.
5. Mechanical explicit-encoding corrections only in these affected fixture/test-driver files:
   - flash/tests/test_benchmark_http.py
   - live/tests/test_live_playback_browser.py
   - live/tests/test_live_replay.py
   - live/tests/test_mario_closed.py
   - live/tests/test_mario_diagnostic_transport.py
   - live/tests/test_mario_gateway.py
   - live/tests/test_mario_live_client.py
   - live/tests/test_mario_model_process.py
   - live/tests/test_mario_s2_process.py
   - live/tests/test_mario_vehicle_workflow.py
   - live/tests/test_prepare_multiturn_audio.py
   - live/tests/test_realtime_probe.py
   - live/tests/test_realtime_timing.py
   - live/tests/test_s1_application.py
   - live/tests/test_s1_browser_scenario.py
   - live/tests/test_s1_browser_smoke.py
   - live/tests/test_s1_diagnostics.py
   - live/tests/test_tag_tool_diagnostics.py
   No assertion weakening, behavioral redesign, Mario runtime analysis, browser/network operations, or execution of these unrelated suites.
6. New .claude/tools/tests/test_cross_platform_hygiene.py: small standard-library prevention and behavioral regression tests. Scope static checks to tooling/test files, not a product-wide migration. Respect legitimate binary/source-decoding exceptions.

## Profile and execution phases

Selected profile: windows-control, Windows, registered py -3.14 (observed 3.14.7; required standard-library imports available). Local Python launches use PYTHONUTF8=1; isolated regression children may intentionally disable it to expose code-page defects. No product dependency installation or Linux/GPU validation.

### P1 — Develop

Read exact affected calls before editing. Preserve initial dirty work and excluded-file bytes. Add explicit UTF-8 to true text I/O, respecting positional encodings and binary APIs. Check relevant control/sync callers for remote-path construction. Add LF attributes without normalizing the checkout or prior evidence; normalize only newly edited script files. Add the four rules to existing guidance. Add focused prevention and UTF-8 tests covering CJK and —, →, ↔, including non-ASCII local/remote paths. Use RED/GREEN where a focused regression exposes the defect.

### P2 — Targeted offline verification and completion

- Run PYTHONUTF8=1 py -3.14 -m py_compile on every Python file modified by this task.
- Run only new hygiene tests and affected source-sync/check-format/compact-log helper tests; select individual cases where practical. Use isolated fixtures/mocks, never real SSH/upload/services. Do not execute the unrelated product/browser/model suites above or the 300+ matrix.
- Exercise actual Git-root handling in a temporary CJK/symbol-named local repository; test transport decoding and remote-path handling with mocks or isolated local workers. Verify malformed/non-UTF-8 structured output rejection where relevant.
- Test an explicitly non-UTF-8 child default (UTF-8 mode disabled and default verified), while preserving explicit UTF-8 file/stream I/O. Describe the actual simulation, not native Linux proof.
- Inspect git check-attr for required extensions and touched-script bytes for LF. Attributes govern future normalization; no checkout-wide renormalization.
- Review task delta and verify unrelated initial work/evidence unchanged. Update only this CHECK; report exact files, fixed call sites, commands/results and remaining/excluded findings.

## Acceptance and corrections

All in-scope true implicit text I/O declares UTF-8; binary/application APIs unchanged. Focused tests demonstrate CJK/symbol file/stream handling independent of Windows default code page. Required extensions have LF attributes; newly touched scripts have LF bytes. Remote path construction is host-independent without changing sync exclusions or worker contracts. Rules contain all four requirements. Every modified Python file compiles and focused helper tests pass. No remote/model/service effects, unrelated matrix, prior evidence changes or lost partial work.

Inherit the canonical six correction boundaries and seven material categories; no extra lifecycle/retry quota. Ordinary in-scope corrections continue. Explicit exclusions, safety/resource changes or changed acceptance stop affected work for user direction. Generated records are not approval. After actual v1 approval, execute unchanged P1/P2 continuously, recording actual commands/exit status. Unavailable required checks remain pending.
