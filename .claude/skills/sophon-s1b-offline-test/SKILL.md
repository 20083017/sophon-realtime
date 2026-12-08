---
name: sophon-s1b-offline-test
description: Run focused S1B offline regressions and isolated browser-fixture checks without a live or native model connection.
argument-hint: "[focused|browser|all] [windows-test|linux-test]"
disable-model-invocation: true
---

# S1B offline test

Follow the [workflow](../../workflows/sophon-workflow.md) and
[serving profiles](../../workflows/sophon-serving-profiles.md). This is a
**development skill**, not an application tool. Interpret `$ARGUMENTS` as the
mode/profile selection, never shell code; reject unknown selections.

## Select scope and owner

- Default `focused windows-test`: product checks below plus ordinary browser-CLI
  unit/scenario/collected-evidence tests. Report the optional actual-Chrome case as skipped, not passed.
- `browser`: browser-CLI suite with `S1_BROWSER_OFFLINE_CHROME=1`, using installed
  Windows Chrome and NEW ephemeral fixture servers, never a live receipt/URL.
  Include the ordered three-turn fixture and real page WebM/nonzero audio check;
  generated responses/backend JSONL here are controlled fixtures, not native proof.
- `all`: focused product checks plus the actual-Chrome fixture suite.
- `linux-test`: bound Linux interpreter for product checks via the existing
  planner/server operator and `sophon-server-session`. Verify source identity;
  no automatic upload/install. Windows browser tooling stays local.
  `browser linux-test` is invalid.

Use the existing owner directly when sufficient; no mandatory test-runner chain.
Children run only assigned checks, without delegation or canonical-record edits.
Inspect imports/fixtures first. No source edits, ASR/model loading, live endpoint
probing, native WebSocket, service operation or Mario model call is authorized.

## UI presentation selection

Ordinary tests explicitly use `debug` presentation, not an inherited server
release default; manual test links use `?route=s1_b&mode=debug` and recorder
commands use `--ui-mode debug`. Deliberate isolated Chrome `release` cases must
explicitly select release and prove INPUT-ASR DOM/history suppression while
keeping assistant text/audio, interruption and genuine wire-ASR evidence.
These are controlled fixtures, not a live release/demo window. UI mode is
separate from this skill's focused/browser/all selection and does not change
allowances, claims, the development override or source/socket guards.

## Existing checks

Run from the repository root. Resolve the exact product executable from the
selected private profile binding, not plain `python` or assumed `py -3.12`.
Verify executable/version and required imports separately against
`live/requirements-test.txt`. Follow canonical private artifact containment;
keep the external Linux venv read-only. Missing prerequisites are reported, not
silently installed. Bound each subprocess and preserve its real exit status.

```text
<product-python> -B -m unittest live.tests.test_ui_mode live.tests.test_s1_core live.tests.test_s1_routes live.tests.test_s1_application live.tests.test_s1_diagnostics live.tests.test_s1_adapter_acceptance live.tests.test_s1b_direct_readonly live.tests.test_realtime_timing live.tests.test_realtime_query_readiness live.tests.test_realtime_vad_segmentation live.tests.test_realtime_terminal_status -v
```

Shared route/application tests include mocked A/B boundaries, not planner-model
requests. Windows product results are supplementary; they do not replace required
selected-Linux regressions after product changes.

For local `windows-test`, also run `live.tests.test_s1_recording_integration`
with that exact product executable. It joins the real application diagnostics
producer/RouteSession to the recording verifier using synthetic transport.
The fake upstream supplies a matching accepted function-output echo, rejects
mid-result instruction changes, and retains a genuine initial configuration
ACK. The historical application-v2 consumer requires correct result delivery/revision (switch1, skill2)
and both response-create/accepted-receipt boundaries before execution of the next call; its proposal may race ahead and their
relative order may race. Tests retain strict historical v1 context-ACK checks,
reject mixed schemas/missing or duplicate receipts, and reject incorrect spoken
facts. Both S1B and S1A product policies/tool schemas are immutable; mocked A
product coverage does not authorize Mario or live A requests. This local consumer
test needs the Windows tooling sources; do not assume those were uploaded for `linux-test`.

For `browser`/`all`, also run `<product-python> -B -m unittest
live.tests.test_live_playback_browser -v` using bound `windows-test`: its existing
page/worklet harness imports product fixtures. Select installed Google Chrome
through `DIAGNOSTIC_VIEWER_BROWSER` if default discovery selects Edge; do not
install a browser. It checks bounded startup reserve, staggered chunks,
interpolation and source-neutral fade, not physical sound or native inference.
The VAD test above uses the original pinned synthetic WAVs/manifest, including
history/pause cases, without constructing ASR or a model.

For the browser CLI use registered `windows-control`, separately:

```text
py -3.14 -B -m unittest live.tests.test_s1_browser_smoke live.tests.test_s1_browser_scenario live.tests.test_s1_browser_direct live.tests.test_s1_browser_latency live.tests.test_live_startup_mode -v
```

The startup-mode suite copies the launcher into owned temporary storage and
mocks health/stop/spawn utilities; it never launches a gateway. Route its temp
files/logs outside the checkout; Bash is required for those cases.

Set `S1_BROWSER_OFFLINE_CHROME=1` only in this subprocess's environment for
`browser`/`all`; remove an inherited value for `focused`. Reuse
[live/S1_BROWSER_TEST.md](../../../live/S1_BROWSER_TEST.md) for fixture/cleanup
contracts. Do not attach an existing Chrome profile, use a physical microphone,
or download a browser. Missing Chrome leaves the requested browser check unrun.

## Optimized S1B contract

The real application-producer integration also joins direct application-v4 to
sequence-v2 in both modes without ASR, including failed ASR as an observation,
one Script_1 skill/revision1 and exact accepted result. Gateway regressions
reject missing/stale input ownership, preserve supplied adapter tokens and
retire stale pending delivery without losing execution tombstones. Their scoped
memory-engine events are not native qualification: the checked-in native bridge
has no input token and direct proposals there fail closed. Native activation
remains blocked pending a revised approved correlation scope decision.

New direct-tool tests exercise one read-only skill without mandatory switch or
ASR readiness, explicit current-input identity and genuine execution/result/receipt
proof. Keep old two-tool evidence tests intact. Both Chrome modes verify actual
first-render/source markers; ASR can arrive after audio. Separate functional,
ASR, measurement-completeness and budget outcomes. No measured native1000.000 ms
claim follows these controlled fixtures.

## Handoff

Report mode, actual role/OS/Python, source identity, commands/exit statuses,
pass/fail/skip counts, private log, owned-fixture cleanup and required unrun
checks. Rerun the original failing check after a fix; return failures to the
existing owner, without weakening assertions or expanding to a full suite.
Offline success proves exercised contracts/mechanics only, not model/tool-flow
success, activation, semantics, audibility, latency or full trace correlation.
This skill never spends or renews a live-test allowance.
