# S1 multi-turn browser test and recording — v1 history / approved v2

Status: v1 offline acceptance COMPLETE; v1 live acceptance BLOCKED (category7, single attempt consumed). V2 APPROVED with the explicit user amendment applying immutable policy/tool-result state delivery to BOTH S1B and S1A; offline acceptance COMPLETE; R9 live acceptance BLOCKED (category7, one assistant attempt consumed before tools); requested bounded input/playback diagnosis findings recorded without new native resources; exact remaining runtime causes/live acceptance remain unverified. This is not approval or completion of the preserved v21 product/runtime plan.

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
