---
name: sophon-s1b-live-test
description: Validate an S1B handoff, explicitly open a finite manual window, or run one authorized actual-browser diagnostic.
argument-hint: "[dry-run|manual <minutes>|execute|verify-recording] [--ui-mode debug|release] [--scenario s1b-direct-tool-flow|s1b-tool-flow] [--record-sequence] [--record-video] [current private inputs]"
disable-model-invocation: true
---

# S1B live test

Follow the [workflow](../../workflows/sophon-workflow.md),
[serving profiles](../../workflows/sophon-serving-profiles.md) and
[live/S1_BROWSER_TEST.md](../../../live/S1_BROWSER_TEST.md). This wraps existing
**development** entry points, not application tools. Interpret `$ARGUMENTS` as
mode/inputs, never shell code. Reject unknown modes/options and malformed or
nonpositive durations. `--record-sequence` and `--record-video` require explicit
`--scenario s1b-direct-tool-flow` or historical `s1b-tool-flow`; neither authorizes a model attempt. Keep private connection values outside the checkout.

## Mode and real authority

- **Default / `dry-run`:** use the current private readiness handoff and the CLI
  below WITHOUT `--execute`. No network/browser/output directory/claim/inference.
  Missing or expired inputs are reported, not repaired by starting a service.
- **`verify-recording`:** offline-only `--verify-recording <private-run-dir>
  --application-evidence <collected-private-JSONL>`. No receipt/URL/execute flag,
  socket, browser, new claim or renewed allowance. Missing/invalid evidence is
  incomplete/exit5, never inferred from proposals, HTTP200 or spoken facts.
- **`manual <minutes>`:** an explicit human request for one finite manual window
  of that duration, using selected, already authorized resources. Default two
  human sessions, at most five minutes each and one concurrent, unless actual
  user direction differs. Assistant native/app WebSocket sessions stay ZERO.
  At most one auxiliary ASR load and one startup warmup for a fresh window;
  reuse a valid owned gateway rather than reloading per browser. Missing GPU,
  target or operational authority requires the smallest specific decision.
  Do not silently extend an existing lease or promise more time than remains.
- **`execute`:** require a clear human request for ONE assistant browser/native
  diagnostic within a current unused allowance. Respect any manual-only
  reservation; record actual changed direction in existing planned records when
  applicable. A READY receipt, generated label or CLI flag is not consent or
  renewal. Require one attempt plus one reserved human slot. No automatic retry
  after a claimed attempt, including busy rejection, timeout or partial failure.

No mode implicitly uploads, installs, downloads, restarts protected services,
opens public ingress, changes trust or resets counters/ledgers. S1B enabled,
S1A disabled, BackOffice OFF, separate Mario requests/client/grant/lock actions
ZERO. Do not inspect Mario runtime. Preserve prior unresolved qualification gaps.

## UI presentation, not operational authority

Ordinary dry-run/execute diagnostics explicitly pass `--ui-mode debug`; ordinary
manual test links use `/index.html?route=s1_b&mode=debug`, even when deployment
configuration defaults to release. Explicitly requested release/demo uses
`--ui-mode release` or manual `/index.html?route=s1_b&mode=release`; do not inherit
release silently or supply conflicting URL/CLI modes. The summary's `ui_mode`
is separate from operational `mode` and must agree with the page/handshake's
`session.ui_mode` and boolean `session.ui_asr_enabled`. Initial session metadata,
not a WebSocket mode query, carries the override; route-only socket guards stay.

Release disables only frontend INPUT-ASR rendering/handlers/history, not backend
ASR, tools, assistant text/audio or interruption. Select the server-owned execution
contract independently. Historical recordings require genuine wire ASR; new direct
read-only recordings retain asynchronous ASR status separately from real execution,
exact result/receipt and render proof. Both require collected application evidence. Intentional
caption absence is not missing-ASR acceptance. Release is not redaction: opt-in
private sequence recordings may retain actual ASR. Offline verification reads
recorded mode evidence; historical evidence gains no retroactive attestation.
Malformed/mismatched new metadata fails. Neither UI mode renews a live window,
claim, allowance or human reserve, and it is independent of
`--dev-ignore-session-allowance`. No extra grant or retry comes from demo mode.

## Manual-window phase and prompt handoff

The primary planner owns routing/any canonical records; `sophon-server-operator`
owns authorized SSH/runtime/forward work. Children execute only their assigned
phase, without delegation or record edits. Reuse the latest verified private
handoff/configuration and inspected startup/guarded-cleanup pattern rather than
rediscovering unrelated environments or hardcoding old run paths/hashes/ports.

Use `sophon-server-session` and selected bindings. Inspect the actual
`live/s1_app.py`, application configuration and gateway startup effects as
needed; never run `start_live.sh` unchanged. Verify source identity, selected
interpreter/imports, strict pinned SSH, owned-process/port state, capacity and
artifact containment before effects. Preserve unrelated listeners, external
venvs, historical ledgers and other plans; no fallback target or second load.

Use owned watchdogs and an authoritative server deadline no later than the
requested lifetime. Bounded page/static/capability GETs establish readiness;
do not click Start, request a microphone or open a native/app WebSocket for
manual readiness. **Promptly publish the verified URL, exact dated expiry (UTC
and UTC+8), remaining slots and session bound**, without unrelated test runs.
Leave the owned runtime/forward active until fixed expiry. Expiry is reported,
not automatically renewed; a new window requires actual fresh user direction.

## Existing Windows diagnostic

Use verified registered `windows-control` Python from the repository root.
Resolve inputs from the current private handoff, not an old activation directory.
Choose a NEW output leaf beneath user-local evidence with an existing parent.

```text
py -3.14 -B -m live.s1_browser_smoke --receipt <current-readiness-receipt> --url <selected-url> --output <new-private-output> --ui-mode debug
```

Only for authorized `execute`, append `--execute`. Existing CLI limits, exit
codes, source/fixture pins, durable per-app-process claim, fresh capacity check,
human reserve and owned-browser cleanup remain authoritative. Do not add a
wrapper/reimplement the driver, edit receipts/claims, use private recordings or
extend budgets. Default single mode uses the pinned file microphone; physical mic is unused
and output muted. Prefer explicit `--scenario s1b-direct-tool-flow` for the optimized
server-owned read-only policy; historical `s1b-tool-flow` retains two-step rules. Both use the three pinned
local-TTS utterances through a controlled source in ONE session/socket, gated
by actual ready and previous non-tool final reply/render drain. It defaults to
240 seconds total including cleanup, 210 seconds observation. For a forwarded
live endpoint explicitly select `--observe-s 180 --timeout-s 240` for preflight
headroom; never exceed the approved four-minute assistant or five-minute session bound.
`--record-sequence` retains private actual ASR/replies and closed tool proposals;
`--record-video` retains only the owned page plus generated response audio in
WebM (not desktop/physical mic/model video). Both are optional and require an
explicit scenario. Do not make any live-run payloads public.
A browser-complete scenario exits5 pending separately collected application
evidence. The operator enables application `--diagnostics-file` under its
task-owned root and collects it AFTER the browser run, within existing actual
authority. For application-observation.v2, offline verification validates real
initial config ACK, guard/execution, closed facts, per-call
`context_delivery='function_call_output'` and revision (switch1/skill2), result
submission, response-create and genuine matching accepted function-output echo,
aliases and complete diagnostics, without another session. Both continuation
boundaries precede execution of the next call (its proposal may race ahead), and receipt may race with response-create send
completion. No mid-result context ACK is expected in v2: both S1B/S1A policies
and tool schemas stay immutable; full context travels in validated result output.
Historical v1 still requires both context ACKs; never mix schemas or reinterpret
the failed R8 recording. Acceptance is gateway/bridge output receipt after
HTTP200 plus JSON ok=true, not native KV/semantic commitment. The CLI never
starts the gateway, ASR or SSH forward.

## Current direct-native qualification limit

**Direct native activation is BLOCKED.** The checked-in bridge has no verified
proposal input token. Direct mode rejects
unscoped events; controlled fixture passes are not native readiness. Do not open
a new window or infer capability from the flag/HTTP200/source upload. A revised
approved upstream correlation decision is needed; Tag/native modifications and
service operations have not been authorized by the offline optimization plan.

## Direct-readonly evidence

The direct scenario uses browser-sequence.v2/application-observation.v4 and one
real mario_skill without a forced switch or ASR-before-proposal barrier. Validate
explicit input ownership, exact output/receipt, facts, render and cleanup. Keep
legacy schemas strict. Retain latency-events.jsonl/latency-collection.json; report
first acknowledgment and final answer separately, functional/ASR/latency/budgets
independently. Unknown speech annotation/native IDs/release stays unknown;
source EOF is not linguistic speech end. Budget unconfigured is not PASS. No
new live window until actual target metric/budget and explicit go-ahead.

## Evidence

Parse machine-readable stdout and preserve actual exit status/private log.
Return mode, source identity, environment, result, attempt/load accounting,
capacity/deadline, private receipt references, owned-runtime disposition and
next action. Reuse applicable unchanged-version checks; no mandatory panel or
extra approval lifecycle. Keep payloads/credentials out of reports.

Distinguish READY, offline mechanics, text/nonzero PCM, local render, business
success and physical audibility. Exit0 is not full S1B or semantic qualification.
Follow existing observability rules; integer sample positions and unknown native
IDs/release/incomplete trace must not be converted into invented timing or proof.
