# S1B multi-turn browser test and recording — v1

Status: v1 implementation/offline acceptance COMPLETE; live acceptance BLOCKED (category7, single attempt consumed). This is a new tooling extension, not approval
or completion of the preserved v21 product/runtime plan.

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
