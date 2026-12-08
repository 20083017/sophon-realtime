# One-attempt S1B actual-browser diagnostic

This **repository development CLI** automates the existing `index.html` Start
button in an isolated installed Windows Chrome. It uses only Python's standard
library and reuses the repository's development-only DevTools driver. Invoke it
from the repository root with **`py -3.14 -B -m live.s1_browser_smoke`**, not as a
standalone file. Nothing is installed or uploaded.

## Safety and prerequisites

Default behavior is **dry-run: no network, browser, output writes or inference**.
`--execute` is a live-operation opt-in, not a grant of resources. A READY receipt
is metadata, **not user consent**. Execute only under a still-applicable explicit
user authorization for one assistant native attempt. A prior attempt by another
helper/operator is not renewed by using this command.

Supply the current private activation **readiness receipt**, not a final audit,
command log, old deployment binding or hand-written READY marker. It must live
beneath `%LOCALAPPDATA%/Sophon/evidence` and contain the existing envelope:

- `exit_status: 0`, `ambiguous: false`, `result.ready: true`;
- `result.ts_utc`, `result.expiry_utc` in UTC, with enough lease time for the
  entire requested budget;
- `result.app_effective.api_key_count: 0`, `backoffice_enabled: false`, and
  `effective_config` with zero `mario_request_limit`, at least two sessions and
  the selected origin in `allowed_origins`;
- `result.listeners.app` process identity and `result.capability` with schema
  `sophon.s1-application.capabilities.v1`, B true, A false, remaining at least two;
- `result.http.app` HTTP200/SHA256 metadata for the exact selected index,
  `s1.js`, `playback.js` and `output-worklet.js`, matching this checkout.

The URL must be exactly credential-free HTTP `localhost` or `127.0.0.1`, with an
explicit port and `/index.html?route=s1_b`, optionally with one
`&mode=debug|release` matching `--ui-mode`. The receipt must select that origin.
The recorder navigates to the same index with an explicit mode query; source
hashes still identify the exact same static file, not a second page.
There is no alternate-target fallback, proxy, TLS bypass, SSH, service startup,
extension, restart, install, model download, Mario request or capacity reset.
The existing service/tunnel must already be ready; this tool never creates one.

In the default `--scenario single` mode, only the checked-in
`live/cases/zh_chat1.wav` is admitted. The real replay RIFF
parser, file and PCM SHA256 pins and cases catalog are checked; arbitrary/private
recordings cannot be substituted. The WAV is mono PCM16 at 24 kHz, padded with
12 seconds startup and 20 seconds trailing silence, file-backed Chromium
input with `%noloop` and fake-device permission flags. **No physical microphone
is used. Output is muted.** The page's actual capture/resampling, AudioContext,
capture/output worklets, WebSocket, selected server path and local renderer run
in execute mode. Native acceptance is still unverified by browser evidence alone.

## Presentation mode: debug tests, explicit release/demo

`--ui-mode debug|release` defaults to `debug`, independently of operational
`mode` (`dry_run`/`execute`), route and the local development allowance override.
Ordinary diagnostic/manual tests explicitly select debug, even against a
release-default server. Without either explicit choice, the recorder adds
`&mode=debug` to navigation. An explicit URL mode is honored when `--ui-mode`
is omitted; two conflicting explicit URL/CLI choices, or an empty, repeated
or unsupported URL mode, are rejected.
Manual tests open the selected origin's `/index.html?route=s1_b&mode=debug`.

For an explicitly requested release/demo use `--ui-mode release`, or manual
`/index.html?route=s1_b&mode=release`. The initial `session.update` (S1) or
`session.start` (S2) carries UI metadata; the S1 WebSocket remains exactly
`/v1/realtime?route=s1_b`, with no mode query. The configured gateway/application
mode supplies the default only when the page has no URL override. Server
handshakes acknowledge `session.ui_mode` and boolean `session.ui_asr_enabled`.
The summary's `ui_mode` is distinct from its operational `mode`; a new recording
must verify requested/effective presentation agreement, not assume it from a URL.

Release intentionally has no visible INPUT-ASR captions or per-event ASR
slot/count/log DOM updates or retained caption history. Assistant text/audio,
errors and interruption remain active; presentation does not select tool policy.
Backend ASR stays enabled. Historical `s1b-tool-flow` qualification still requires
genuine wire ASR. The direct scenario below treats ASR as an asynchronous
observation, separate from real execution/result/render proof; never insert
fixture text as recognition or treat hidden captions as ASR evidence. Release is not redaction:
opt-in private sequence files may still retain actual ASR. Old evidence stays
readable without retroactive UI-mode attestation; malformed/mismatched new mode
evidence fails. UI selection neither grants a live attempt/window nor resets
claims, allowances or source/socket/reserve/cleanup guards.

## Optimized direct-tool scenario (v2)

**Native activation remains on hold:** v3 source implements ordered metadata
latching before associated audio, immutable native request ownership and bridge
publication. The native metadata-only adapter does not rebuild frozen prompts,
tools or policy. Live requires the exact request-correlated latch acknowledgement,
not an old generic metadata echo, and retains all unscoped/stale rejection guards.
Offline actual-producer memory roundtrips are not loaded native qualification;
current-source Linux verification, selected-plugin activation and fresh bounded
live authority remain separate. See the [v3 handoff](../doc/check/2026-12-08-conversation-latency-instrumentation-v1-CHECK.md).

Use `--scenario s1b-direct-tool-flow` for the optimized S1B read-only contract.
It reuses the same three pinned synthetic TTS WAVs, one session/socket, durable
attempt claim, human reserve, finite budgets, video and cleanup. No new driver,
model permission or retry comes from choosing a scenario.

The vehicle query uses one direct `mario_skill(vehicle_query, DEMO_CAR)` from
Script_1, not a compulsory `switch_script` plus second model decision. Optional
script selection remains server-owned and allowlisted. ASR still runs and feeds
debug captions when available, but late/failed/missing transcription does not
block valid closed read-only execution or audio. A gateway-owned input identity,
not the latest transcript or timing inference, binds the tool to its utterance.
Other contracts/S1A keep their existing safeguards.

```text
py -3.14 -B -m live.s1_browser_smoke --receipt <current-private-receipt> --url <selected-url> --output <new-private-output> --ui-mode debug --scenario s1b-direct-tool-flow --record-sequence --record-video
```

This is a dry run without `--execute`; adding it still requires a fresh explicit
live authorization. Deliberate release uses `--ui-mode release` with the same
backend contract. No new live window follows offline optimization automatically.

New sequence v2/application v4 evidence proves one real skill, exact result,
continuation and matching accepted receipt. Functional outcome, ASR observation,
latency completeness and latency budget are separate. Historical v1-v3 evidence
and the original `s1b-tool-flow` scenario retain strict two-tool/ASR ordering.

The injected source borrows the page AudioContext so source endpoint and actual
first worklet source-frame assignment share one origin. `latency-events.jsonl`
contains bounded payload-free markers; `latency-collection.json` records collector
completeness. Offline verification recomputes metrics, not trusting summary claims.
Browser receipt and render-report receipt use a separate performance clock;
backend endpoint/write intervals stay in the backend clock. No cross-clock or
UTC subtraction, native-ID/release fabrication or physical-audibility claim.

Report first acknowledgment/any audio separately from final-after-tool audio.
The pinned WAV manifest now carries user-approved energy-estimate endpoints:
turn1=14760, turn2=135840, turn3=78480 exclusive source samples at 24000 Hz.
Provenance is `user_approved_energy_estimate_v1`, not linguistic ground truth;
WAV bytes remain unchanged. New direct-source markers consume these annotations;
old unannotated recordings remain incomplete rather than gaining retroactive
speech-end evidence. EOF/last-nonzero/onended is never substituted for speech end.
Provisional diagnostic targets are 800.000 ms to first acknowledgement render and
1800.000 ms to first useful post-skill render in the verified source/render clock
origin. They do not gate the offline correlation fix; a measured miss retains it
and routes to bottleneck diagnosis, without a new attempt allowance. Runtime
budget output still defaults to unconfigured unless explicitly evaluated; no
native latency or physical-audibility result follows these offline checks.

## Commands

Set `$env:SOPHON_S1_RECEIPT` and `$env:SOPHON_S1_URL` from the current private
operator handoff. Do not put connection values or credentials in the checkout.
Choose a NEW output directory; its parent must already exist beneath the
user-local evidence root. Existing files/directories and linked paths/junctions
are rejected, not overwritten.

```powershell
$receipt = $env:SOPHON_S1_RECEIPT
$url = $env:SOPHON_S1_URL
$out = Join-Path $env:LOCALAPPDATA ("Sophon/evidence/s1-browser-" + (Get-Date -Format yyyyMMdd-HHmmss-fff))

# Validate receipt, selected URL, local source/fixture pins and prospective paths only.
py -3.14 -B -m live.s1_browser_smoke --receipt $receipt --url $url --output $out --ui-mode debug

# ONLY when the user-authorized one attempt is still unused and its lease is current.
py -3.14 -B -m live.s1_browser_smoke --receipt $receipt --url $url --output $out --ui-mode debug --execute
```

The dry run does not create `$out`, so the same prospective path can be used for
the explicit execution. Optional `--browser` selects an existing `chrome.exe`;
execute otherwise searches installed Chrome locations. No existing browser
profile or debugging session is attached. `--timeout-s` defaults to 55 (20..60);
`--observe-s` defaults to 35 (5..35, at least 15 seconds below the total budget).
Startup/network time can make a short budget fail before Start. A process
watchdog reserves cleanup time and kills only the newly owned Chrome tree.

## Accounting, restrictions and cleanup

Before launching any browser, the command performs a bounded fresh GET of the
selected app's capabilities, requiring **B true/A false/remaining >= 2**, then
checks the four served source hashes. It also checks capabilities in the actual
page before Start. One session is reserved for the human. These checks cannot
atomically reserve server capacity against an unrelated concurrent client; the
existing server remains the admission authority. Busy/429, expiry and exhausted
capacity cause refusal/failure, **never a native retry**.

An exclusive, flushed per-app-process claim is written under
`%LOCALAPPDATA%/Sophon/evidence/s1-browser-smoke-state` **before browser launch
and Start**. Copies/refreshed receipts, a different output directory or a changed
expiry cannot renew that process's claim. The page also rejects any second
WebSocket construction and all URLs except the exact single S1B WebSocket.
Allowed page GETs are the selected index, the three static scripts/worklet,
capabilities and favicon, plus same-origin UUID blob capture worklets. Other page
requests are denied. Background browser networking is disabled; this is a
trusted-source development diagnostic, not an OS-level network sandbox.

A claimed attempt is retained after browser startup failure, cancellation,
invalid data, timeout or busy rejection. It is conservative accounting, not proof
that a native slot was accepted/consumed. The summary separately reports the
claim, socket creation count, bounded handshake status, observed gateway `session.created`, and the fresh
post-cleanup capacity when available. Native acceptance remains `unverified`.
Do not delete a claim to retry, edit receipts to extend a lease, or reset server
counters. Use the existing owner/user process for any genuinely new grant.

Cleanup requests the page's existing Stop, closes/reaps the owned browser and
removes only its checked profile and padded capture file. It does not cancel
native GPU work with a proven receipt, stop a service, close another browser or
clean unrelated files. A failed cleanup is reported rather than hidden; linked
cleanup targets are left intact for owner inspection. A hard process termination
or machine shutdown can leave owned artifacts and the claim in place.

## Evidence and exit codes

Except for conventional `--help`, stdout is exactly one bounded JSON summary.
Failures add one fixed, payload-free diagnostic on stderr; parser errors do not
echo supplied values. Once the output directory is created, `summary.json`
contains the same report. Preflight refusals do not create that output directory.
Raw transcript/reply/tool text, server error strings, audio samples, URLs,
credentials, browser console dumps and raw DevTools frames are not persisted.

The report retains event-type counts, bounded technical gateway aliases (generic
`item_id`, not an invented input ID), final transcript lengths, PCM sample counts,
nonzero counts/peak and validated local render sample ranges. Ranges are half-open
`[sample_start, sample_end)` in transmitted source PCM, with integer
`consumed_samples`, source `sample_rate_hz` and separate `render_sample_rate_hz`.
Nonzero PCM alone does **not** prove speech or a meaningful reply.

| Exit | Meaning |
| --- | --- |
| 0 | Dry-run validated, or transport/nonzero PCM/local render and nonempty final transcript observed with completed status, nonempty input transcription and capture/session evidence. **Not semantic PASS.** |
| 2 | Invalid arguments, receipt, paths, source/fixture pins, time budget or missing installed Chrome. |
| 3 | Expired/insufficient lease, route/capacity refusal, existing claim, non-200 HTTP preflight, or observed loss of human reserve. |
| 4 | Browser/transport/data failure, timeout/watchdog, unexpected network, cleanup/evidence failure; never retried. |
| 5 | Inconclusive: no nonzero audio, no render, no final text/completion, missing input-transcription/capture/session evidence, or unavailable post-attempt capacity. |
| 130 | Cancellation observed during the run; owned cleanup is attempted, claim retained. |

A completed 320 ms output with zero PCM or no final transcript cannot qualify as
a meaningful reply here. Even exit 0 does not establish semantic correctness,
physical audibility, native history/KV attachment, business success, native
speculative release or a full four-hop trace. Native IDs/release are unknown and
`trace_complete` is false; gateway/local aliases do not establish native mapping.

Summary `ts_utc` is human correlation only; `mono_ms` is the backend monotonic
observation at summary completion (validation completion for dry-run) with a
per-invocation `clock_origin`. Local render `mono_ms` is page `performance.now()`
at **receipt of a worklet report**, not first render or device playback; its
`browser_perf_now` origin is the page UUID. No cross-origin/domain subtraction,
wall-clock latency calculation or global trace ordering is performed. Lease UTC
comparison is expiry validation, not a latency metric.

## Offline checks

Use registered Windows-control Python 3.14; no GPU/Linux/model requirement.
Route bytecode/log artifacts to a new private user-local tooling evidence directory.

```powershell
py -3.14 -m py_compile live/s1_browser_smoke.py live/tests/test_s1_browser_smoke.py
py -3.14 -B -m unittest live.tests.test_s1_browser_smoke live.tests.test_live_startup_mode -v
```

The suite uses real receipt/path/WAV/PCM/claim/cleanup logic and a new ephemeral
local HTTP fixture; external browser transport is injected for failure tests.
Set `S1_BROWSER_OFFLINE_CHROME=1` to also run the optional **actual installed
Chrome** test against a new, isolated, ephemeral local app/WebSocket fixture
serving this checkout's actual index/scripts/worklets. That test has fake
transport replies and no native/model connection, never uses the selected live
receipt/URL, and writes a payload-free fixture-only private summary. This proves
browser automation mechanics only. Public-helper real-native qualification must
be reported separately and is not granted or implied by offline success.

## Explicit three-turn tool scenario (v1)

The existing command also accepts `--scenario s1b-tool-flow`. It keeps **one
Start, one socket, one session and the same durable claim**, not three attempts.
The default remains the original single `zh_chat1` diagnostic. Scenario defaults
are `--timeout-s 240 --observe-s 210`: the entire invocation, including cleanup,
is bounded to four minutes, below the application's five-minute session maximum.
For a forwarded live endpoint, use `--timeout-s 240 --observe-s 180` to leave
more room for source/capacity HTTP checks and cleanup within the same four-minute
cap. Shorter explicit budgets are accepted (observation >=5 seconds, leaving >=15
seconds overhead); no extension/retry follows a failure. One human slot remains
reserved. Scenario mode does not expand any live authority or lease.

Pinned fixtures are in `live/cases/s1b-tool-flow-v1/manifest.json`, with byte/PCM
SHA256, exact text, integer sample counts and provenance. The existing catalog
has no suitable query/follow-up pair. These fixtures were synthesized offline
using the already installed Microsoft Huihui Desktop zh-CN Windows voice,
without downloads, cloud TTS or new dependencies:

1. “你好。” — conversational reply.
2. “请查询虚构车辆 DEMO_CAR 是否可用，有几个座位。” — expect native
   `switch_script` to Script_4 then guarded `mario_skill(vehicle_query, DEMO_CAR)`.
3. “刚才我们查询的车辆标识是什么？” — same-session follow-up.

A test-only `getUserMedia` source streams each selected PCM fixture through a
MediaStreamDestination. The real page's capture worklet, resampler, WebSocket,
ASR/native selection and output renderer remain in use. No physical microphone
is requested. No live transcript, tool proposal or result is injected. The first
source starts only after observed `session.updated` and page readiness. Each
subsequent source waits for the previous response's nonempty actual ASR, final
assistant transcript, completed **non-tool** response, nonzero PCM and matching
completed local source-sample render range with no active playback. A tool-only
`response.done` cannot advance the scenario. Fixtures are never concatenated
with guessed silence. Device output remains muted.

Empty transcript fragments are valid observations but cannot qualify as a reply.
Nonempty tool-associated and pre-final interim speech is retained; it cannot
advance turn two before both required tool proposals. The selected final reply
must be non-tool, completed, spoken after both proposals, and bound to its exact
render-drained response. Multiple post-tool final candidates still fail.
Auxiliary ASR may complete before or after native conversational speech; both
must follow the selected input and complete before advancing. Tool proposals
still require their original input transcription first. Recorder order is not
a cross-process latency measurement.

Reply checks are deliberately conservative rather than exact canned wording:
the fictional car identifier, availability and four seats must be identifiable
in turn two; turn three must identify DEMO_CAR. An unfamiliar paraphrase may be
unqualified, not silently assumed correct. Native IDs and speculative state
remain unknown; successful follow-up does not attest resident KV/history.

### Opt-in private artifacts

Append `--record-sequence` to retain `sequence.jsonl` and `conversation.md`.
Without it, ordinary summaries remain payload-free even in scenario mode. The
sequence contains exact fixture requests, actual ASR and final assistant text,
closed-fixture tool proposals/arguments, reply/renderer boundaries and aliases.
Only allowlisted closed tool data is retained, never raw WebSocket frames,
server errors, credentials or audio base64. Actual tool results belong to the
separately collected application observation file described below, joined by
session/input/call aliases rather than guessed from browser proposals.

Append `--record-video` for `session.webm`. This captures **only the newly owned
Chrome page** via bounded CDP JPEG page frames drawn asynchronously to a canvas,
encoded by Chrome's native MediaRecorder (VP8/Opus or supported VP9/Opus). The
page output AudioWorklet is additionally connected to a test-only audio stream,
so generated response audio is recorded while device output stays muted. No
desktop/other tab/profile, physical microphone or model video is captured. No
encoder installation or frame-folder/silent-video fallback exists. Completion
requires actual video playback/frame decoding and nonzero decoded audio from
the encoded WebM, not merely codec advertisement or PCM receipt.

Example additions to the existing command, only for an authorized unused attempt:

```text
--ui-mode debug --execute --scenario s1b-tool-flow --record-sequence --record-video
```

For an explicitly requested release/demo recording, replace `--ui-mode debug`
with `--ui-mode release` (do not supply both). For example, validate the private
handoff first, without execution:

```powershell
py -3.14 -B -m live.s1_browser_smoke --receipt $receipt --url $url --output $out --ui-mode release --scenario s1b-tool-flow --record-sequence --record-video --observe-s 180 --timeout-s 240
```

Here `$url` must be route-only or explicitly release, not `mode=debug`. Only add
`--execute` under the same current, unused actual authority. This is not a second
attempt after a debug run. Caption absence is intentional; real wire-ASR and
joined application evidence requirements remain strict. Offline
`--verify-recording` reads recorded UI-mode evidence, without a new session.

All artifacts stay under the NEW private output directory. Recordings/replies
are private even though inputs are fictional: do not commit, upload or print
them. Limits include 4096 characters per retained text, 1024 sequence records,
128 response aliases, 16M received output samples, 1200 page frames, 256 media
chunks and 32MiB WebM. Overflow, malformed events, refusals, disconnects, missing
or duplicate results and timeouts cannot qualify. Cleanup stops owned sources,
tracks and recorder, revokes object URLs, clears chunks, closes contexts, reaps
Chrome and removes its profile and padded WAV. Partial private artifacts may
remain after failure; they are not a passed recording.

`seq` is this recorder's observation order, not a calibrated global native order.
Each timed record has UTC for humans and monotonic milliseconds with its clock
origin/domain. Embedded browser render observations retain their separate page
clock. No cross-origin clock subtraction occurs. Runner turn indices are not
native turn IDs. Source positions stay integer half-open sample coordinates;
unknown native IDs/release and incomplete full traces are explicit.

### Collected application evidence: separate, offline-only qualification

A completed browser scenario intentionally exits **5**, with result
`scenario_browser_complete_application_evidence_required`. Browser proposal,
HTTP200, audio or spoken facts do not prove application guard/execution,
accepted function output or native continuation.

For the approved v2 contract, **both S1B and S1A** keep native instructions and
tool schemas immutable. Initial configuration still requires a real successful
ACK; changed script logic, required fields and state revision travel in the
validated `sophon.s1.result.v1` full-context `function_call_output`, not a
mid-result instructions overwrite or a no-op context ACK. The executor owns
state. The first switch carries revision **1**, and the first DEMO_CAR skill
result carries revision **2**. A local real-producer seam regression runs as
`live.tests.test_s1_recording_integration` with `windows-test`; the ordinary
tooling suite remains standard-library-only on `windows-control`. Offline A
coverage uses a mocked planner; the browser/live scenario remains S1B, Mario0.

The operator must enable the application's opt-in `--diagnostics-file` under
its task-owned artifact root, then collect the private JSONL **after the browser
run**. Collection is a separate authorized operation, not performed by this CLI.
The current schema is `sophon.s1.application-observation.v3`, an application
observation file, NOT a wire protocol. It retains closed fixture facts only.
Actual result events carry `context_delivery='function_call_output'` and an
integer `context_revision`; these fields are explicitly null on proposed,
configuration and terminal events. Keep the browser evidence and collected file within user-local `Sophon/evidence`.

```powershell
py -3.14 -B -m live.s1_browser_smoke --verify-recording $out --application-evidence $collectedApplicationJsonl
```

This mode is read-only and offline: it does not require a receipt/URL, launch
Chrome, open a socket, spend another session, overwrite summary/sequence or
reset a claim. It cannot be combined with live-run flags. The callable
`live.s1_browser_scenario.verify_recording(run_dir, application_evidence)` uses
the same validation. It joins gateway session/input/call aliases and checks the
ordered proposal -> execution -> result submission, followed by both
`response_create_submitted` and `tool_result_accepted` (either order), before
execution of the next call; its native proposal may race ahead of that receipt. Acceptance means the gateway emitted a matching
`conversation.item.created(function_call_output)` echo of the **exact original
call_id/output**, after bridge HTTP200 **and** JSON `ok: true`; sending alone is
not acceptance. Product acceptance is bounded, has no retry, and leaves the
call unsettled until the genuine receipt. If receipt arrives during the awaited
output write, its event is deferred until that write succeeds but retains its
actual receive timestamp. The verifier permits only this same-call sample
between execution and submission completion; other clock regressions remain
invalid and the clock high-water mark is not reset. Event sequence is emission
order, not a fabricated replacement for the sampled receipt time.
The consumer checks correct per-call
delivery/revision, completed operations, exact closed synthetic
available=true/seats=4 facts,
source=`synthetic_fixture`, Script_4, and complete zero-drop application cleanup.
Unknown fields, status/schema/order/alias mismatches or absent evidence exit5
with a bounded payload-free outcome; valid collected flow exits0. That proves
application/gateway accepted-result boundaries plus browser continuation/render,
not native semantic commitment, native KV attachment, full four-hop trace,
physical playback or general model quality. Collect the selected browser session
separately; a mixed multi-session file is intentionally non-passing.

Historical `sophon.s1.application-observation.v1` is interpreted strictly: both
actions still require their serialized real context-update ACK before result
submission/response-create. Versions cannot mix in one file; v1 evidence is
never reinterpreted as v2. The failed historical R8 recording remains failed.
Missing, unknown, mismatched or duplicate receipts, failed initial config,
mid-result context-update events in v2, wrong revisions and incomplete cleanup
remain non-passing. Closed diagnostics are evidence of the producer boundary,
not an independently reconstructed bridge response from browser proposals.

### Additional isolated checks

```text
py -3.14 -B -m unittest live.tests.test_s1_browser_smoke live.tests.test_s1_browser_scenario -v
```

For actual installed Chrome set `S1_BROWSER_OFFLINE_CHROME=1` only in that
subprocess. The debug/release real-Chrome cases bind NEW ephemeral loopback HTTP/WS fixtures,
never a live endpoint. The three-turn case asserts actual microphone-source
capture, output worklets, one socket, ordered replies, real page WebM with
nonzero decoded audio, sequence correspondence, bounded media rejection and
owned cleanup. Ordinary test fixtures explicitly select debug; release cases
are deliberate isolated presentation fixtures that still send wire ASR, not a
live demo or permission to suppress ASR evidence. Its generated response signal
and controlled application JSONL are explicitly synthetic transport fixtures,
not native tool-flow evidence.


### Focused offline playback regression (v3)

With the bound `windows-test` executable (CPython 3.12.16), run
`-B -m unittest live.tests.test_live_playback_browser -v`. Select installed Chrome
with the existing `DIAGNOSTIC_VIEWER_BROWSER` environment override if the shared
finder would otherwise select Edge. This controller imports the synthetic Python
producer/ledger and needs the existing product test dependencies; it is not the
stdlib-only Windows-control CLI above. No browser or package download is needed.

The isolated installed browser loads this checkout's actual index, player, S1
adapter and output-worklet class. Its existing fake clock, frame renderer,
AudioContext/capture and socket boundaries provide deterministic assertions;
this is not an actual device render, microphone, native/model or live-window
check. The owned browser exits and its ephemeral profile is removed, including
on an assertion failure. Test logs belong in private task storage.

The worklet retains one PCM queue/owner. Startup reserves 100.000 ms of SOURCE
samples (2400 at 24 kHz, 1600 at 16 kHz), or releases a partial queue after
100.000 ms from first chunk receipt on that AudioContext's render clock (plus
scheduling quantum). Idle open time does not use the allowance. Natural done
releases a shorter queue immediately at the next render. Startup runs once, not
per packet or underrun; it does not eliminate arbitrary delivery jitter.

Linear interpolation retains integer phase and the actual next sample across
packets at both 48 kHz and 44.1 kHz. A missing interpolation neighbour produces
silence without advancing phase or source coordinates. Natural done holds the
last value only through its remaining fractional source interval, rounding up
the number of render frames while consuming exactly the declared integer source
count. Partial reports retain the fully traversed integer source prefix; reading
a lookahead sample does not declare its interval consumed. Source ranges stay
half-open and do not establish physical audibility.

Stop/discard immediately fences and frees queued PCM and freezes the terminal
source prefix once. Only synthetic linear decay from the last rendered amplitude
may remain, for at most `ceil(render_rate_hz * 5 / 1000)` frames (5.000 ms rounded
up to a frame). That decay consumes no old or next-owner source samples, cannot
mix queued old speech with the next owner, and can delay the next owner's first
sample only by those frames. Duplicate/retired controls do not restart it;
shutdown clears it. S1 `speech_started` still fences ownership synchronously.
This fade is neither physical-stop evidence nor native cancellation proof.

Assertions cover source-rate thresholds, timeout/short done, prefill cancellation,
staggered two-packet startup and later starvation, split/unsplit interpolation,
fractional/one-sample tails, exact flush prefixes, next-owner/cancel/duplicate/
shutdown races, S1 barge-in and existing replay/identity/once-only invariants.
The synthetic 90-second/96-kHz report stream also runs through the unchanged
Python ledger capacity/range checks. V2 tool-result contracts are unchanged.


## Explicit local development allowance override

`--dev-ignore-session-allowance` is **default off**. It bypasses only the
recorder/page's advisory local remaining-session and human-reserve preflight,
including the S1B-disabled-at-zero capability of this application. Use it only
for a development/test scope that does not require the strict human reserve.
It does not reset counters, edit a receipt, create authority, extend a lease,
change the upstream service, retry a claimed attempt, or remove the durable
one-attempt-per-app-process claim. Upstream admission (including HTTP429),
security, route isolation, source pins, finite time bounds and cleanup remain
strict. A genuinely exhausted upstream can still reject the attempt.

Append the flag to the existing command, including a dry run when appropriate:

```text
py -3.14 -B -m live.s1_browser_smoke --receipt <current-private-receipt> --url <selected-loopback-url> --output <new-private-output> --ui-mode debug --dev-ignore-session-allowance
```

Only add `--execute` under actual applicable session authority. Warnings go to
stderr; stdout remains one JSON object. Bounded warning codes distinguish zero
reported allowance from unavailable human reserve. Override summaries explicitly
report the override, zero reserved human sessions, and unenforced local reserve;
they cannot qualify as the strict reserved live recording, even if transport
succeeds. No override flag is accepted in offline `--verify-recording` mode.
The harness opts its owned localhost page into the same advisory check; it never
forges a server capability or changes server admission. Normal page behavior is
unchanged without that explicit harness setting.

Private observation v3 adds a nullable `failure_category` field and immediate
bounded failure observations. Successful joined evidence requires that field to
be present and null throughout; failure observations/incomplete terminals never
become a success. Historical v1 and v2 remain separately strict, never mixed or
retrospectively relabelled. Existing exact output-acceptance, immutable-policy,
clock-origin and deferred-receipt ordering requirements remain in force.
