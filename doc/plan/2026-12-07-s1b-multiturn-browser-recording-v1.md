# S1 multi-turn browser test and recording — v1/v2 history / user-directed v3 offline correction

Status: v1 offline acceptance COMPLETE; v1 live acceptance BLOCKED (category7, single attempt consumed). V2 APPROVED with the explicit user amendment applying immutable policy/tool-result state delivery to BOTH S1B and S1A; offline acceptance COMPLETE; R9 live acceptance BLOCKED (category7, one assistant attempt consumed before tools); requested bounded input/playback diagnosis findings recorded without new native resources; exact remaining runtime causes/live acceptance remain unverified. This is not approval or completion of the preserved v21 product/runtime plan.

Current work: V4 user-requested OFFLINE coordination/recovery/diagnostics/dev-preflight amendment DONE with focused Windows/Linux/Chrome checks and compilation. Full earlier native/live qualification remains unverified; R10 expired/non-pass. No activation/new live resources or other-plan completion inferred. Latest V4 CHECK/completion owns current acceptance.

The following v1 baseline is historical. Its actual approval remains valid only for its unchanged contract/resources; it does not approve the proposed v2 change.

## Actual request and current evidence

The user asks what the existing automatic test sends/receives, requests 2–3 turns
including tool calls, a version that asynchronously renders Chrome responses and
outputs video, and retention of request/response sequence. They also ask how to
start a manual test. Existing manual skill remains usable independently.

Current `live.s1_browser_smoke` accepts only pinned `zh_chat1.wav`: catalog text
“哈哈，你还挺能聊的嘛。”, expect=none. One utterance is streamed through the real
page microphone/capture/WS path. Current success requires nonempty input/final
transcripts, completion, nonzero PCM and local render, not exact answer semantics
or any tool call. It retains lengths/counts, not raw conversational text/video.
The real application executes tool calls and submits results upstream; browser
proposal events alone cannot attest successful execution/continuation.

## Scope and decisions (B)

Extend the existing CLI rather than duplicate its driver. Preserve current
single-utterance defaults, exit-code meanings, dry-run/no-effects behavior,
durable one-attempt claim, human reserve and no-retry contract. Add an explicit
three-turn scenario and opt-in ordered sequence/video artifacts. Proposed flags
are `--scenario s1b-tool-flow`, `--record-sequence`, `--record-video`; these DO NOT
exist yet. Update skill arguments/docs consistently after implementation.

One scenario uses ONE session/socket, not three sessions. Feed each pinned,
nonsensitive utterance only after verified session readiness and the preceding
logical reply/render boundary. Do not concatenate WAVs with guessed pauses or
treat a tool-only response.done as completed speech. Use a controlled test-only
audio source for pacing while retaining real index capture/worklets/WS/ASR and
native tool choice; do not inject live transcripts, tool proposals or results.

Scenario:
1. “你好。” — conversational response; no business tool needed.
2. “请查询虚构车辆 DEMO_CAR 是否可用，有几个座位。” — native switch_script to
   Script_4, guarded mario_skill(vehicle_query, DEMO_CAR), synthetic available=true,
   seats=4 result, successful result submission/native continuation and reply
   consistent with those fictional facts. Tool names do not imply a Mario model.
3. “刚才我们查询的车辆标识是什么？” — same-session follow-up identifying DEMO_CAR;
   do not infer resident KV/history implementation from that answer alone.

Expected wording is semantic, not an exact canned sentence. Pin fixture bytes,
text/provenance and scenario version. Reuse suitable existing fixtures; otherwise
use an already installed local TTS voice for new nonsensitive fixtures. No cloud
TTS, model download or new dependency installation; absent suitable fixture or
encoder capability is a concrete missing prerequisite, not permission to invent
passed evidence. Inspect existing capabilities before choosing the mechanism.

Video means the owned Chrome TEST PAGE plus generated response audio, NOT model
video, desktop capture, other tabs/profiles or physical microphone recording.
Chrome rendering stays streaming/asynchronous; capture/encoding must not block
it. Prefer browser-native WebM to avoid an encoder/toolchain install. Check actual
codec support and playable video+audio with an isolated fixture. Do not label a
WAV/frame folder, silent video or incomplete recording as the requested result.
Automated live output may remain device-muted while its generated audio track is
recorded; recording does not prove physical audibility. Manual voice recording
is NOT included or silently enabled by this plan.

## Artifacts, observability and privacy

Keep opt-in recordings private beneath user-local Sophon/evidence, never commit,
upload or print raw payloads. Preserve the existing payload-free default report.
For sequence capture retain the known test requests, actual ASR/assistant text,
allowlisted closed-fixture tool arguments/results, statuses and artifact refs,
not arbitrary raw WS frames/errors/credentials. Bound text/event/media sizes.
Expected outputs: summary.json, ordered sequence.jsonl, readable conversation.md,
and session.webm for video mode. Treat generated replies/recordings as private,
not automatically synthetic merely because inputs are fixtures.

Sequence numbers represent recorder observation order and scenario turn mapping,
not calibrated global native order. Preserve verified input/call/response alias
mappings and each observer's clock origin; runner turn index is NOT native
turn_id. Timed records follow mandatory observability rules: UTC human correlation,
monotonic _ms with clock domain/instance, no cross-clock subtraction, integer
sample ranges/rates and honest unknown native IDs/release/incomplete full trace.

Verify application guard/execution/result-submission/context-ACK/continuation
separately from browser proposals. Inspect existing logging/schema/consumers;
add only bounded opt-in application evidence if necessary, preserving wire/public
schema compatibility. Do not infer guard acceptance from HTTP200 or spoken facts.
Unknown outcomes remain incomplete/non-pass. No guessed fix for historical R4
context refusals or short output, and no forced tool calls to make a run pass.

## Ownership and initial file scope

Parent sophon-plan: this plan/CHECK/CURRENT, decisions and final acceptance.
One tooling owner: live/s1_browser_smoke.py, focused test, S1_BROWSER_TEST.md,
scenario fixtures/manifest, and new skill arguments. Existing untracked helper,
test/docs and all pre-existing dirty product/record/user files are retained as
partial work from earlier tasks, not overwritten or claimed as new here.
A product owner is assigned only if scoped application evidence/hooks are needed;
one writer per file. Related files may be added only within these boundaries.
No broad workflow rewrite, Mario reference investigation or mandatory panel.

## Phases and resources covered only after actual approval

1. Develop the runner/scenario/recording and focused failure regressions using
   windows-control Python3.14 and installed Chrome. Preserve old CLI behavior.
   For any product evidence change, use windows-test3.12 plus required bounded
   selected linux-test3.12 offline regressions through server-session; reuse the
   external venv read-only with all remote artifacts contained. No GPU/models.
2. Verify actual Chrome against an isolated three-turn HTTP/WS fixture, including
   real page capture/render and playable recorded video/audio, sequence ordering,
   two tool actions, rejected/missing/duplicate results, context refusal,
   timeout/disconnect, bounded queues and owned cleanup. Fixture success is not
   live-model qualification. Compile changed Python, parse real JSON/JSONL outputs
   and verify captions/content/artifact correspondence without disclosing payloads.
3. One selected LIVE verification window, at most20minutes: one auxiliary GPU6
   ASR load+one startup warmup; one loopback gateway/app+selected Windows forward;
   one assistant three-turn session bounded to4minutes including cleanup, plus
   ONE RESERVED HUMAN session max5minutes/one concurrent. BackOfficeOFF/Afalse,
   Mario0; protected native/reference/planner untouched. Current bindings, strict
   SSH pin, source identity/capacity/cleanup checked first. If scoped product
   changes require source transfer, use preview/upload/verify only for those
   reviewed files with mandatory exclusions; do not transfer local control or
   private recordings. No install/download/public ingress/trust/Git changes.
   No retry/new load/window extension/counter reset after an actual attempt.
   Publish the remaining manual URL/deadline promptly; leave its owned stack
   active until expiry. Do not reuse expired R7 authority or run live work now.

## Acceptance and boundaries

Required: old smoke tests still pass; three ordered inputs/replies within one
session; live tools genuinely selected and guarded/resulted/continued or honestly
incomplete; fictional facts correct; requested video contains actual page frames
and nonzero generated response audio; retained sequence matches the run; failures
cannot yield a full pass; owned recording/browser/runtime cleanup is accounted
for; one human slot preserved. Report actual environments/checks and unrun limits.
No claim of physical playback, complete four-hop trace, resident checkpoint/KV
attestation or general model quality. Tooling completion is not full v21 P5/P6
completion. Use canonical correction/material categories only. Actual v1 approval is
recorded in CHECK; execute the approved phases continuously. Task notifications
and generated records do not grant any additional resources or renewal.


## Proposed v2 — locked-native compatibility correction (not approved)

### Evidence and decision (B)

R8 executed the guarded Script_1 -> Script_4 switch, then stopped at rejected
native instructions update, before submitting the result or requesting follow-up.
The selected installed framework rejects changed instructions after successful
append locks model context. Its selected editable Tag provider returns the default
locking state; local Tag source instead returns _SophonSessionState and rebuilds
reply prompts from current runtime configuration. The accepted 51-file Live
transfer contained no Tag files. These are source/install findings, not resident
native-process attestation or recovery of R8's missing original rejection code.

The reference sends an instructions-only patch without awaiting its ACK, then
posts its result to the native bridge. A controlled offline execution of the
selected native lock guard rejects both dynamic patch variants. Our gateway
already translates public function_call_output/response.create into the same
bridge continuation; a transport rewrite or ignoring errors is not justified.

Recommended correction: keep S1B native system policy/tool schemas stable for
one session. Deliver authoritative changed script logic/fields/revision in the
existing validated function-call result. The executor remains the state owner.
This explicitly replaces S1B's per-result native-instructions-ACK contract; it
must not be disguised as a successful no-op instructions update. S1A retains
its existing behavior. Initial configuration still requires successful ACK.

Alternative: attest the resident native provider, align/activate a compatible
Tag provider, and restart the selected native service. That preserves v1's
context-update contract but changes protected operational boundaries and may
involve a broader native source/version reconciliation. It is NOT included in
the recommended v2 scope. Do not patch the external test venv/source blindly.

### Scope, ownership and acceptance

Parent sophon-plan owns this plan/CHECK/CURRENT and all acceptance/handoffs.
One implementation owner (the current parent directly) owns related changes:
- live/sophon_live/s1_routes.py and s1_application.py: stable S1B policy,
  complete validated per-result context, explicit delivery mode and unchanged
  guard/deduplication/stale/unknown-outcome/no-business-retry boundaries.
- live/sophon_live/adapters.py: verify the existing bridge's accepted-result
  response contract, not HTTP status alone; no new transport/retry mechanism.
- live/sophon_live/s1_diagnostics.py and live/s1_browser_scenario.py: versioned,
  bounded evidence of actual result submission and the existing gateway's
  matching successful result receipt. A submission is not an acceptance receipt.
  No fabricated context ACK, native identity, release state or full-trace claim.
- Direct focused tests/fixtures, live/S1_BROWSER_TEST.md and the two existing
  S1B skill descriptions only where this behavior changes their contract.

The evidence verifier must distinguish historical v1 native-update evidence
from v2 tool-result context delivery; do not retroactively pass the failed R8
recording. Reject missing/mismatched result receipt, failed initial config,
failed execution, partial sequence and incorrect spoken fixture facts. Preserve
legacy CLI defaults, public wire fields, all existing unrelated edits and other
plans. Keep timing/sample/identity/privacy rules and owned cleanup unchanged.
No new dependency, native provider edit, install or protected-service restart.

### Proposed phases/resources (require actual v2 approval)

1. RED/GREEN focused local product regressions with bound windows-test, plus
   selected Windows-control tooling regressions. Exercise actual RouteSession,
   application, gateway/adapter result boundary and collected-evidence consumer,
   including a peer that rejects changed mid-session instructions. Compile each
   changed Python file. S1A remains covered with offline mocked planner only.
2. Actual Chrome against the isolated three-turn fixture; playable video/audio,
   ordered sequence, failure rejection and owned cleanup. Preview/upload/verify
   only reviewed product source/test changes into the existing dedicated source
   root using mandatory exclusions. Run required selected linux-test offline
   checks with the external venv read-only and all new artifacts contained.
   Reuse current package contracts; disclose dependency mismatches, no installs.
3. ONLY after those checks pass, one NEW selected 20-minute S1B live window:
   one auxiliary GPU6 ASR load and one startup warmup; one assistant three-turn
   session at most four minutes including cleanup; reserve one human session at
   most five minutes, one concurrent. BackOffice OFF, A false, Mario requests 0.
   Protected native/reference/planner services remain untouched. Verify current
   bindings, source, capacity, strict SSH and owned cleanup/watchdogs first.
   No retry, renewal, counter reset or reuse of the consumed R8 allowance. Publish
   the manual URL/deadline promptly; leave its owned stack until fixed expiry.

Required live acceptance remains three real turns, native-selected guarded
switch and read-only skill, accepted original-call results and native follow-up,
correct fictional facts, matching private sequence and actual native-run video
with nonzero response audio. Offline checks cannot prove this. Physical audibility,
full four-hop correlation, general quality and P6 comparison remain out of scope.
If the single new attempt fails, retain evidence and stop live work; no implicit
extra attempt. No approval, source change or fresh window follows from this text.


## Actual v2 approval and binding user amendment

The user explicitly states: "I explicitly approve Proposed v2 and authorize
transitioning to Develop -> Focused Retest -> Selected Linux/Chrome Verification
-> Finite Live Verification." Their same approval explicitly requires immutable
native instructions/tool schemas and validated function_call_output state delivery
for BOTH S1B and S1A, removing per-result instructions overwrites and ACK
expectations in both. This supersedes the proposal's S1A-preservation exception;
it is actual approval of the amended v2, not generated consent or a new v3.

Native initial configuration still requires real success. Tool outputs carry
full active script logic, required fields and state revision. The executor owns
state; standard response.create requests follow-up. Evidence must match the
submitted original call/output to the existing gateway's accepted output item.
No fake/no-op context ACK. Preserve guard/deduplication/fencing/no-retry behavior.

Canonical shared producer/consumer handoff: application-observation.v2 adds
context_delivery='function_call_output' and integer context_revision for actual
tool results, plus tool_result_accepted after a matching gateway
conversation.item.created(function_call_output) receipt. This is bridge/result
acceptance, not native KV/turn/generation/render proof. Initial configuration
retains its real ACK. tool_result_submitted precedes acceptance; receipt may race
with response_create_submitted, so verify partial order honestly. Unknown,
mismatched, duplicate or missing receipts cannot establish complete acceptance.
Retain strict v1 interpretation for historical evidence; never pass R8 retroactively.

One product owner: sophon-python-dev owns s1_routes.py, s1_application.py,
s1_diagnostics.py, adapters.py and their direct product tests. One tooling owner:
sophon-python-tooling owns s1_browser_scenario.py, test_s1_browser_scenario.py,
test_s1_recording_integration.py, S1_BROWSER_TEST.md and the two S1B skills; it
may adjust original browser fixture support only if necessary and reports it.
Parent alone owns plan/CHECK/CURRENT, cross-owner decisions and final acceptance.
A server operator later owns only reviewed source sync/contained Linux checks,
then the authorized live window, never canonical records or product source edits.

Actual finite resources approved after offline/Linux/Chrome PASS: ONE fresh
20-minute S1B live window, ONE three-turn assistant session max4minutes, ONE
reserved human session (existing proposed max5minutes/one concurrent), ONE
auxiliary GPU6 ASR load and startup warmup, Mario0. Both routes receive offline
product coverage with mocked A planner; do not infer live S1A/Mario authority.
No protected native service restart or Tag upload, install, model download,
retry/reset/renewal, private-data disclosure or unrelated cleanup. Execute
unchanged approved phases continuously; do not ask phase-by-phase confirmation.


## V3 — user-authored focused offline correction

Authority is the actual user's explicit implementation request beginning
"Please implement a focused, minimal patch for both diagnosed issues", with
900ms configurable energy VAD, prior-ASR retention,80–100ms startup reserve,
linear interpolation,5ms flush fade and offline fixture/starvation regressions.
The v3 label records this user-directed scope revision; it is NOT fabricated
"Approve v3" evidence and grants no live/service resource. V2's exhausted R9
live allowance and incomplete business qualification remain historical/blocked.
Develop -> focused Retest -> selected Linux/isolated Chrome checks only.

### B decisions and acceptance-preserving boundaries

- Energy VAD gets an existing-style environment option default900ms, scoped to
  energy detection; Silero's existing separate contract is not changed.
- Choose the user's finish-cleanly alternative, not timing-based audio merging.
  Natural _user speech restart retains bounded pending/in-flight ASR attached
  to original input IDs while still advancing ownership and fencing stale tool
  proposals. Records with no actual ASR task settle normally; finalization waits
  for retained tasks. Explicit cancel/native cancel/disconnect still invalidate,
  settle/cancel and join owned work; worker-lock release and caps stay unchanged.
  Old completed ASR must never authorize a new input or resurrect old tools.
- Startup reserve100ms source audio (2400samples at24k;1600at16k), bounded wait
  at most100ms plus one render/scheduling quantum. Natural done releases shorter
  buffered replies immediately. No indefinite startup stall, rebuffer-on-every-
  chunk, unbounded queue or new public capability/identity/schema.
- Linear interpolation preserves fractional phase and contiguous boundary
  samples, including split packets and44.1/48k render rates; no invented source
  consumption during starvation, prefill, fade or natural tail handling.
- Stop/discard immediately fences and discards unrendered source PCM. Only a
  synthetic linear fade from last rendered amplitude may remain for at most
  ceil(render_rate_hz*5/1000) render frames. It consumes no further old/new
  source samples, cannot mix stale queued speech with new owners, and shutdown
  clears owned fade state. Terminal/control receipts remain bounded/once-only.
- Preserve immutable native instructions/tools for BOTH S1A/S1B, validated
  result context/revision, exact result acceptance and continuation, all public
  wire fields, integer half-open source ranges, clock isolation and privacy.
  Linear interpolation is not a promise to remove every codec/native artifact.

### Ownership, initial scope and validation

Parent owns this plan/CHECK/CURRENT and acceptance/handoffs. One Python owner:
realtime.py, focused VAD/readiness/ASR tests, corresponding configuration docs.
One browser owner: playback.js/output-worklet.js/s1.js, existing browser harness
and focused playback tests/docs. Preserve all prior dirty edits and R9-frozen
sources as historical evidence; related files may be included with rationale.
No native/Tag/Mario/reference work, dependency installation or Git delivery.

Required RED/GREEN: pinned greeting+multi-turn WAV replay now gives one segment
per question at900ms, including prior-history cases; configurable old500ms
reproduces splitting. Event-gated ASR tests prove prior task finishes against
its own input while stale proposals stay fenced, plus hard cancel/close and
bounded worker/record ownership. Browser tests use staggered contiguous chunks,
short done, bounded startup timeout, cross-packet interpolation at24k->48k and
24k->44.1k, starvation/source counters,5ms flush envelope and stale/next-owner
races. No assertions removed to manufacture zero regressions.

Use bound Windows-test for product checks, registered Windows-control for
existing browser controllers, and required selected Linux-test offline product
regressions with contained artifacts/read-only external venv. Actual installed
Chrome fixture/harness checks exercise page/worklet integration, never live
receipts or a real microphone. Source transfer, if needed for Linux tests, uses
mandatory exclusions and only reviewed source/tests/required pinned synthetic
fixtures; no protected startup or runtime activation. Compile changed Python,
check references/JS through existing harness, preserve real failures/skips and
private logs. CPU checks do not prove physical smoothness or native tool flow.


### V3 completion evidence

Requested offline patch complete. Windows affected198run/197pass/1platformskip;
Chrome playback12tests/277assertions; original S1 browser42pass; selected Linux
195run/193pass/2platformskips. Changed Python compile4 and owned offline cleanup
passed. Reviewed12source/test/fixture sync, final57verified; no service activation.
See CHECK for actual RED/failures, corrections, optional unavailable Mario suite,
NumPy mismatch, source identity and limits. Prior R9 lease expiry now audited;
no new live attempt/window requested. This DONE applies only to v3 offline scope,
not v2 native business flow, subjective smoothness, device playback or full trace.


## R10 — actual user-approved post-patch finite live verification

Actual user approval: “Approved — Open Bounded S1B v2 Live Verification Window (Post-VAD & Audio Playback Patch)”. The user explicitly accepted the offline v2 protocol,900ms VAD/ASR-retention and AudioWorklet smoothing checks and requested execution, automatic first. This is fresh authority, not reuse of exhausted R9 or an agent-generated grant.

Scope: one fresh20-minute route=s1_b window; exactly one assistant three-turn session max4minutes with video and sequence capture enabled; reserve one human session max5minutes; one auxiliary GPU6 ASR load and startup warmup; Mario0. Protected native services untouched: no native restart or Tag provider upload. No install, extra attempt, lease extension or unrelated changes.

Use accepted57-file union SHAe53425182ec7ffc3a44905c5ce9275250eb2b57e6ad40ae7ab13b8c09d01d05b and fresh private R10 controllers/lease/claims/receipts. Historical R9 controllers are patterns only; do not reuse expired readiness or stale52-file/static-source pins. Verify current bindings, strict pinned SSH, source, interpreter/imports, ownership/ports, artifact containment and GPU6/ASR resources before startup. Prepare controllers before the finite clock starts; use owned watchdogs and no later than20-minute hard cap.

Ownership: primary planner owns canonical records/final acceptance and the single local assistant browser run; one sophon-server-operator owns R10 private runtime controllers, authorized SSH/startup/forward/readiness/collection and owned-expiry controls. No product/helper implementation change authorized or required by this live phase; no overlapping writer or child delegation.

Acceptance: promptly publish verified http://localhost:18782/index.html?route=s1_b and exact dated UTC/local expiry. Run existing browser CLI once with --scenario s1b-tool-flow --record-sequence --record-video --observe-s180 --timeout-s240. Verify three logical input segments without premature VAD split/ASR cancellation, genuine matching function-output acceptance, Script_1→Script_4→vehicle_query, spoken facts and third-turn continuation using separately collected bounded application evidence. Preserve any failed/incomplete outcome, consumed allowance and actual video availability without retry. Leave owned stack active to fixed expiry for reserved human audio/interruption/multiturn testing. Offline/source/render proof is not subjective audibility, resident native identity or full four-hop trace proof.


### R10 outcome and diagnosis-only follow-up

Latest CHECK owns actual non-pass: automatic preflight refused before any parent browser/claim; two other admissions exhausted capacity. Earlier session executed/accepted switch+skill and generated follow-up PCM; later session exposed early proposal/readiness and unauthorized skill-order recovery failures. Diagnostics incomplete; exact closure exception absent. Same-origin post-result audio-write timings are subsecond, not total response latency. Explicit user requests for nonworking/slow live diagnosis completed read-only; no fix/restart/retry/renewal. Full automatic recording and human/semantic/physical acceptance unverified; expiry unchanged, owned cleanup not yet audited.

R10 post-expiry read-only audit exit0: exact recorded remote gateway/app/supervisor instances absent, cleanup reason lease-expired/owned_children_remaining0, child exits-15/-15; Windows cleanup receipt11:11:58.447UTC/owned_tunnel_remaining0 (exit1 retained). No audit signals, restart or extension. Loopback health probe timed out: HTTP unavailable, NOT proof every listener is absent. Initial private probe boolean corrected with original classification retained. Historical URL is no longer an active owned window. Parent post-expiry-parent-result.json and post-expiry-owned-runtime-audit-receipt.json retain evidence. Canonical content/reference checks passed.

## V4 — actual user-directed offline coordination/diagnostics/dev-preflight patch

Actual user explicitly requests implementation of four specified changes and focused tests/compilation (latest request adds dev/auto-test allowance override). This is authorization for that correction, not a fabricated “Approve v4” quote, live window or remote-service authority. State IN_PROGRESS; preserve expired R10/non-pass and other plans/dirty files.

Decisions: original-input endpoint barrier before2500.000ms ASR/publication readiness countdown; keep existing15-second overall proposal cap, stale generation/turn/input fences, worker/queue/feedback bounds and natural-restart ASR retention. Stuck utterance bounded; no borrowing newer query. Unauthorized skill keeps error code/script guard/no-auto-switch, adds trusted detached current_script/required_script/next switch_script guidance in model-facing rejection. No untrusted text/exception in guidance.

Failure categories bounded and emitted immediately with proper process monotonic+UTC evidence; preserve clean normal disconnect semantics and honest unknown IDs. If adding private observation failure_category/event, explicitly version producer to v3 and update strict local consumers while retaining isolated historical v1/v2. Admission rejection must not fabricate a native ID or consume diagnostic session slots. No raw payloads. Defaults/public success/exact receipt and immutable-policy contracts BOTH routes unchanged.

Dev/test flag defaultOFF, explicitly bypasses advisory LOCAL preflight allowance checks with fixed warning on remaining0. Never changes server admission/counters, time/lease, per-process durable attempt claim, selected endpoint/source/auth policy, actual live consent or session authority. Preserve A-disabled/B-route validation except known exhausted-capacity Bfalse at0; malformed or genuinely disabled route remains rejected. Upstream429 stays authoritative, not fallback/retry. Test strict vs opted-in and remaining production guards.

Owners: one product writer for realtime/core/routes/application/diagnostics and product tests; parent for browser helper/verifier, tooling/integration tests, S1_BROWSER_TEST docs and canonical records/acceptance. Coordinate shared v3 contract before consumer edits. Product owner no delegation, no service/SSH/model/install. Parent selected offline checks use Windows-test3.12 product and Windows-control3.14 tooling; required Linux CPU regression via reviewed source-sync/exact bound interpreter/contained artifacts only if allowed, never native services/GPU. RED/GREEN four requested product behaviors plus timeout/cancel/normal-close/schema boundaries and dev-flag behavior; compile all modified Python. Report actual checks/skips/limits. No Git lifecycle or new live request.


### V4 requested offline amendment completed

All four user-specified changes implemented; latest CHECK owns exact behavior, scope, actual RED/GREEN/failures, private evidence and source identity. Windows product/integration222run1platformskip; tooling/actualChrome52pass0skip plus affectedpage1pass; required Linux219run2Windows-onlyskips/compile15/cleanup all0. Explicit dev override remains advisory/defaultOFF, never upstream/session-authority bypass. Source-only16-file CPU transfer/new62union verified; concurrent remoteREADME preserved. No protected-service/native/GPU/model/ASR activation or Git delivery. DONE applies to this offline patch only, not original full live/physical/semantic qualification.

## R11 — actual request for automatic S1B live test, then manual handoff

Actual user: “I think you should help me run auto live test too. and then I'll test myself, thank you”. This requests a fresh automatic-first S1B live phase after accepted V4, within the established finite bounds: one fresh20-minute window, one three-turn assistant session≤4minutes with sequence/video, reserve one human≤5minutes, one auxiliary GPU6 ASR load/warmup, Mario0. No native/reference/planner restart or Tag upload/install, no retries after claimed attempt, limit reset or lease extension. This is new user direction, not reuse of expired R10 or approval of the separate S1A v5 proposal.

State IN_PROGRESS. Parent owns canonical records/local Windows recorder/single browser attempt/final acceptance; one operator will own fresh R11 controls/runtime/forward/v3 privacy collection/watchdogs. Preserve other plans/parallel edits. Complete current source/SSH/interpreter/GPU6/resource/ownership preflight; establish current observable protected baselines rather than requiring stale historical unused planner PID. No Mario runtime inspection or calls. Leave owned stack until fixed expiry; hand over manual URL only after automatic closes as user requested, avoiding prior admission race.

Pre-live ordinary tooling correction: R10/source evidence demonstrates valid empty audio-transcript fragments and audio-bearing tool-associated responses. Existing recorder treats empty text as malformed and verifier assumes one transcript per turn/tool responses speechless. Correct only observation gating: empty fragments never count as meaningful replies; preserve nonempty interim/tool text; final turn2 reply must follow both proposals, not be tool-associated, satisfy existing factual/render/acceptance checks. Strictly bind retained final text to drained response and allow only causally pre-final/tool-associated interims. Missing/invalid facts, extra final candidates, failed statuses/cleanup/evidence remain non-pass. Add focused RED/GREEN and existing recording/Chrome checks before the finite clock/load/claim starts. No product or wire/schema change, no lowered success acceptance.

V4 serving/runtime code and its222Windows/219Linux checks remain unchanged. If local Windows-only recorder/verifier changes, distinguish their fresh local pins from previously uploaded unused copies; do not falsely claim the old62-entry manifest matches changed local tooling. Derive reviewed serving-only source identity excluding just those two unused Windows control modules, retain original provenance and verify remaining serving/test source. No new upload needed for local-only helper correction. Fresh v3 collector must accept legitimate failed/rejected evidence for diagnosis without declaring it success; strict joined qualification still requires null failures/complete diagnostics/real accepted outputs. No dev allowance override on this reserved real live run.

R11 outcome/handoff: automatic three-turn business/application/render evidence verified offline from the one completed attempt. Targeted local-only verifier correction also allows independent conversational ASR/speech ordering, retaining original-input tool grounding and all acceptance;21recorder/realChrome checks and compile2 passed. Original run pins preserved, corrected verifier pins separate. See CHECK R11 live outcome for exact exits and proof limits. Manual one-session handoff is open until2026-12-08T03:11:53.039Z; no extension/retry; scheduled cleanup audit remains pending, overall IN_PROGRESS. No S1A approval inferred.

R11 completion: DONE after genuine post-expiry audit exit0/check_pass true. Owned remote gateway/app/supervisor and Windows tunnel/supervisor absent; both authoritative cleanup receipts say lease-expired, remaining0. Manual opportunity expired without extension; human outcome unverified. See CHECK completion for exact evidence, retained nonzero tunnel exit and unverified limits. No additional live attempt/service action, no separate S1A approval.
