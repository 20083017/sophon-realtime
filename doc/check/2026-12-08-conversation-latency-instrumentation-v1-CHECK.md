# S1B minimal orchestration / async ASR / latency evidence — v3 CHECK

Plan: [canonical v3](../plan/2026-12-08-conversation-latency-instrumentation-v1.md).
State: BLOCKED/category7 (R5 PARTIAL: client full8 PASS, strict acceptance FAIL; one allowance consumed; P5 reconciliation complete). Latest scoped Gateway correction/deploy/readiness DONE; manual window ACTIVE until fixed expiry.
Phase: R5 P5 records/report complete; strict acceptance FAIL/BLOCKED; full8 used1/allowed1; no retry; persistent GPU4 stack postrun verified.
Owner: primary sophon-plan. V3 approval below governs; following v2 approval is historical. Actual v2 approval: user said "approve and please continue help me optimze the s1_b process" after v2 presentation. Historical offline P1-P4/resources approval and live HOLD below are superseded only by the explicit continuation directions documented here.

## GATEWAY-ROLLING-PREROLL-R1 — DONE scoped; manual window ACTIVE

Actual approval: user pasted3ac5 explicitly approved minimal Gateway rolling-eviction
fix, focused offline checks, refresh Test Gateway and fresh3-human-session manual
allowance. This supersedes only prior no-source-edit/TestGateway-restart/manual
allowance boundaries for this scope; R5strict qualification/full8=1/1 unchanged.
Production writer scope ONLY live/sophon_live/realtime.py; relevant focused test
changes permitted. Native/Bridge/duplex/vllm-omni/ownership/turn_merge unchanged.
Preserve concurrent cross-platform hygiene edits (including other live tests,
AGENTS/tooling/.gitattributes and existing plan/check changes); no Git lifecycle.

B-level decision: keep existing32000sample candidate capacity, evict oldest unresolved
pre-onset samples rather than fail. Never forward unresolved/evicted samples under
None or an old owner; accepted Gateway VAD onset must allocate new owner and cross
the existing native Ownership ACK barrier before bounded recent preroll is sent.
Do not change VAD thresholds or Native semantics. Add bounded/rate-limited private
metadata-only eviction counters and RMS/threshold summary. Existing log allowlist
must not silently drop RMS or mislabel it; within the one-file production boundary
use an explicit bounded compatible metadata emission if needed. Include UTC and
same-process monotonic millisecond clock metadata for timed records; incomplete
four-hop identity remains explicitly unbound. Fatal Realtime session processing
must emit safe structured client error before transport close; preserve cancellation
and existing cleanup. Do not expose raw errors/audio/history/credentials.

Continuous phases and owners:
P1 one product owner realtime.py + focused tests: RED/GREEN cases(a) sustained
unresolved input rolls/no disconnect/no unbound leak,(b) late onset with gated ACK
and exact bounded flush,(c) fatal error event precedes close; verify emitted metrics.
P2 focused py_compile/only affected test cases on selected Windows3.12 product
interpreter plus selected isolated Linux3.12 regression; NO300+matrix, model test,
automated full8, installs or broad refactor. UTF8 explicit text I/O; edited files LF.
P3 one server operator mandatory-exclusion preview/reconcile/upload/verify only
changed product/tests, fresh exact ownership/source check, restart ONLY task Test
Gateway8782 using inspected prior command and whitelist. Keep GPU4Native9101 and
Bridge9801 warm. If a full GPU4 restart is technically required, first report direct
reason; user authorizes only that task stack, never GPU3/resident1.5/MPS/weights.
P4 fresh loaded Gateway source identity/health/listener readiness, then fresh distinct
20-minute manual window,3human sessions max5min/concurrent1/debug/S1Bonly/MOCKtools/
BackOfficeOFF/ASRload0/assistantWS0. Separate new allowance; preserve old spent2/2
and automated1/1 ledgers. Reuse guarded browser/forward patterns with exact owned
expiry cleanup, persistent model untouched. Promptly hand off local URL/UTC+8
expiry/slots. Static GETs only, no automated inference/browser session.
Acceptance: three requested focused regressions and affected minimal checks pass;
rolling memory/order/ACK/privacy/error-before-close contracts verified; refreshed
Gateway resident source proven and manual access ready. Human behavior/physical
playback/R5full strict acceptance remain unverified until applicable actual evidence.
Canonical handoff/plan/CHECK/CURRENT remain primary-owned; product owner owns only
production+tests; operator owns remote transfer/validation/lifecycle/window evidence.

### P1 local acceptance; release P2/P3/P4

Product owner released realtime.py plus two directly affected test files. Windows
product3.12.16:7RED failures expected,21unique GREEN targeted methods/22executions,
compile3PASS; unrelated matrix NOTRUN. Primary scoped review found unverified
session_id alias in new metadata; ownership transferred after child release and
primary corrected gateway_session/localalias vs session_id=unbound, then focused
metadata case1PASS/compile3PASS/diffcheckPASS. Final UTF8/LF pins in private
primary local-acceptance.json supersede pre-correction product pins for2files.
Additional test_s1_input_ingress.py is a directly affected regression file, not
production-scope expansion; obsolete crash/old-owner-flush assertions updated.
No Native/Bridge/adapters/logging_utils/gateway.py or other product file changed.
Release one operator for exact3file mandatory-exclusion sync, focused Linux cases
from product selected-cases.json, then verified Gateway-only refresh and fresh
manual3slots under existing approval; no further confirmation or model pretest.
Actual remote results/loaded-source identity/manual deadline still PENDING.

### Final scoped acceptance — correction, Gateway refresh and manual readiness PASS

P2 exact3files preview/reconcile/upload/verify completed, exit0; uploaded3/verified3.
Mandatory source exclusions preserved; no unrelated hygiene files uploaded. Selected
Linux-test CPython3.12.16 regressions21PASS/exit0 and compile3PASS/exit0, matching
final primary3file pins. Unchanged remote Peer fixture reconciled against unrelated
local UTF8 hygiene; imported behavior identical, no unrelated fixture upload.
P3 ONLY TestGateway8782 refreshed once: exact owned oldGatewaySIGTERM, new resident
PID/start/interpreter/modulepath/sourcehash/actual executed-bytecode proof verified.
Native9101/Bridge9801 and3workers retained exact identities; Native restartFALSE,
protected resource signals0. No fullGPU4 restart needed. Native manifest preserved.
P4 fresh distinct manual3human slots atreadiness2026-12-11T07:20:07.861423Z,
max300000.000ms/session,1concurrent, window1200000.000ms; fixed deadline
2026-12-11T07:39:19.261311Z /15:39:19.261311UTC+8. Debug/S1Bonly/MOCKtools/
BackOfficeOFF. Assistantapp/nativeWS0,ASRload0,warmup0,realMario0/full8UNRUN.
Gatewayloopback listener/health and local static/capability GETs passed. Deadline
cleanup ONLY newly owned browser app/forward/watchdogs, persistentGPU4stack kept.
User received fresh localhost URL promptly; prior human2/2 and automated1/1 spent
ledgers untouched. No automatic lease extension or unrequested session reset.

Effective resident energy VAD floorRMS0.015, multiplier3.0, threshold=max(floor,
3x20th-percentile recent noise RMS), start300.000ms/stop900.000ms. Candidate peak
floor0.012 unchanged; bounded32000samples/16000Hz; eviction report5000.000ms.
Metadata RMS/counters are not microphone classification or playback positions.
Primary final receipt/sourcepin/phase-exit/nativepreservation checks exit0.
Canonical current_runtime_scope=gateway_rolling_preroll_scope.runtime; old scopes
preserved. Historical fullstack stop argv contains oldGateway identity and MUST
NOT be used; future effects require fresh separate Native/Gateway receipt checks.
Humanconnection/modelbehavior/latency/render/physicalaudibility UNVERIFIED. R5strict
qualification remains PARTIAL/BLOCKEDcategory7 and full8spent1/1. Scoped deliverable
DONE means requested fix/offline/refresh/manualREADINESS, not human/model success.

Evidence: gateway-rolling-preroll-r1-operator-20261211-session1/readiness-receipt.json,
proposed-canonical-runtime-update.json and authoritative private logs; primary
sibling final-acceptance.json. Product source lines: realtime.py35-42/244-276,
305-351/402-451,668-805/1820-1823. Tests: native_roundtrip656-859 and input_ingress279-346.
No commit/push/merge/stash/reset/cleanup/GPU3/resident1.5/MPS/sharedweights actions.

## GPU4-MANUAL-R1 — BLOCKED/category7; connection failure DIAGNOSED

Additive manual-window scope under the existing canonical v3 plan; R5 strict
qualification remains PARTIAL/BLOCKED category7 and its full8 allowance stays1/1.
Actual user approval: user said "approve" immediately after the primary proposed
one20-minute browser manual window, up to2human sessions of at most5minutes each,
one concurrent, debug UI/microphone/audio, real Tag responses and MOCK tools only,
ZERO assistant-driven model sessions, no source upload/install/model restart.
This is new bounded HUMAN authority, not renewal of any automated live grant.

Primary owns canonical plan/CHECK/CURRENT and private handoff. One server operator
owns current process/source/readiness checks and authorized browser gateway/local
SSH forwarding, using selected existing GPU4 resources. Inspect and reuse the
current runtime, browser/configuration and guarded finite-window patterns first.
Phases: M1 fresh exact ownership/loaded-source and browser/configuration feasibility;
M2 reuse verified resources or prepare only the approved browser-facing window and
strict local forwarding, with1200000.000ms maximum lease, human session cap300000.000ms,
2sessions/1concurrent, debug presentation, S1B only/S1A disabled/BackOffice OFF,
no real Mario or auxiliary ASR load authorized; M3 bounded static/health/capability
GET readiness (no Start/microphone/app/native WS), promptly publish URL/deadline in
UTC and UTC+8, remaining slots and bounds. Expiry closes only window-owned access/
processes; persistent GPU4 model stack remains untouched. No automatic extension.
If existing browser startup requires model restart, source change, dependency
installation, new GPU/ASR load, changed protected contracts, or acceptance/security
relaxation, stop that operation and report the smallest missing decision.
Acceptance: fresh verified target/source, usable local manual URL, enforced finite
human-only bounds and expiry, explicit owned-runtime disposition. Readiness does
not establish model/ASR/tool/render/physical-audio success or repair R5 evidence.
Private canonical handoff remains gpu3-gate2-planner-r1/round1-handoff.json with
current_runtime_scope=source_fenced_barge_scope.runtime; add a distinct manual
scope rather than overwrite historical runtime/claims/counters. New supporting
private evidence: gpu4-manual-r1-20261211-session1. No Git lifecycle action.

### Manual preparation evidence — primary

- Windows-control executable check: `py -3.14 -I -B -c <stdlib environment probe>`
  exit0; Windows11 x64, CPython3.14.7; json/pathlib/subprocess imports available.
- `py -3.14 -I -B - <canonical-record approval/content check>` exit0: exactly one
  manual section per record, prior R5 blocker retained, canonical handoff parses
  and still selects source_fenced_barge_scope.runtime.
- `py -3.14 -I -B - <private approval/baseline snapshot>` exit0: preserved original
  canonical handoff plus record hashes in gpu4-manual-r1-primary-20261211-session1.
- One server operator owns remote/browser/forward preparation. Readiness, URL,
  actual deadline and enforceable human allowance pending; no readiness claim yet.
  Primary has made no remote/model/service/Git operation.

### Manual readiness consumption and user-reported connection failure

Operator m1-corrected/m2-stdin/m3 each exit0; exact private argv/exits retained.
Readiness-receipt exit0/ambiguous=false/HTTPready=true.62source/14helper pins and
43retained executed-source observations verified; Linux3.12.16/Tag1.6.2.
Remote/local static+health+capability GET passed;6route guard checks passed without
sockets. CPU-only browser app/watchdogs/strict local forward active only until
2026-12-11T06:30:42.545169Z /14:30:42.545169UTC+8. Human2remaining atreadiness,
concurrent1/session300000.000ms/window1200000.000ms; current remaining unknown
after user attempt. S1Bonly/S1Adisabled/BackOfficeOFF/MOCKtools; ASRnotloaded.
Assistant app/nativeWS0,model/ASRloads0,sourceuploads0,installs0,modelrestarts0,
persistentstacksignals0 atreadiness. Expiry cleanup only owned access; persistent
GPU4 stack untouched. Human/model/render success not established.
Primary readiness consumer assertions/phase exit checks exit0. Earlier optional
broad artifact scan exit1 on empty failed-transport stdout; corrected named-phase
scan exit0. One oversized local reconciliation command failed shell parsing exit2
before execution; split receipt/handoff consumer then exit0, no runtime effect.
Canonical handoff gained only manual_window_scope, all previous fields retained.
Evidence: gpu4-manual-r1-20261211-session1/readiness-receipt.json; primary sibling
readiness-consumption-and-user-failure.json. R5strict acceptance unchanged.
User now says "connection failed, diagnose this for me." One operator assigned
bounded current-log/status/source diagnosis, no new WS/inference/restart/edit or
lease extension. Human connection acceptance PENDING; cause not yet established.

### Manual diagnosis disposition — confirmed ingress failure; no retry

User clarified failure occurs after Start Conversation, not page load. Both human
attempts configured S1 successfully, then gateway audio ingress raised
`RuntimeError: direct input onset exceeded the bounded candidate buffer`.
Unresolved-onset buffer capacity32000samples at16000Hz =2000.000ms source audio;
actual microphone cause unverified. No private audio inspected. Existing regression
expects fail-closed behavior; do not remove/enlarge guard without justified design.
Both human slots consumed: remaining0, future admission403; no reset/extension.
Standalone diagnosis COMPLETE; manual acceptance NOTDONE/BLOCKED category7 because
source correction/restart are outside this window and no human allowance remains.
Need user direction for bounded gateway onset/error correction and offline tests;
any activation/restart and fresh human attempt require applicable actual authority.
No changes/signals/newWS/model/ASR/claims by diagnosis; leave owned access to fixed
expiry and preserve persistentGPU4 stack. R5strict qualification/1of1 unchanged.

Evidence: gpu4-manual-r1-20261211-session1/connection-diagnosis-01/
diagnosis-receipt.json, safe excerpts/hashes and exact SSH argv/exits. Three bounded
remote diagnostic phases exit0; localhost health/capabilities HTTP200. Application
upstream_closed at2026-12-11T06:14:30.754Z and06:14:43.042Z, same gateway exception
twice. Local/remote/retained loaded-source match. Source: realtime.py630/642 and
test_s1b_native_roundtrip.py656 fail-closed regression. No tests rerun: standalone
read-only diagnosis, not implementation. Primary receipt/bounds/exit consumer exit0.
Canonical manual scope updated; all non-manual handoff values preserved. Threshold/
policy correction not proven; onset trigger could not be determined from telemetry.

## SOURCE-FENCED-BARGE-GPU4-R5 — PARTIAL; BLOCKED/category7; P5 RECONCILED; no retry

### P4/P5 final disposition — client PASS; strict acceptance FAIL

The approved ONE direct full8 + barge-in ran. Exclusive claim:
2026-12-11T05:18:53.017294+00:00; **full8 used1/allowed1**, **two-input0/0**.
No separate precheck, reconnect, second session or automatic retry. Actual approval
is retained below; later "continue" and generated records do not renew the grant.
P0-P3 source/offline/activation Gate1 passed. P4 client driver exit0/PASS: one WS,
eight inputs/distinct speech-start owners, T2/T5 genuine proposals through DEMO_CAR
MOCK, T7cancelled-with-PCM and T8fresh owner/new response/completed PCM. These are
client/Gateway observations, not Native causal provenance or real Mario execution.

Strict postrun acceptance FAIL: bound_admitted_provenance=false,
genuine_mario_skill_result_flow=false, complete_critical_capture=true;
input_request_call_mappings EMPTY. Frozen consumer reproduces EvidenceError:
native_output_alias_unmapped. First failing capture request-02 is
superseded_unreleased, with real Stage0 completion but no matching required
Native output_mapping record. Other requests HAVE mapping records; the gap is
request-specific, not the earlier public response alias-allocation problem.
Separately, wire635received/0sent leaves transmitted result submissions and
continuation requests unavailable. Missing evidence does not establish stale
ownership/renewed null poisoning. No inferred mappings or weakened acceptance.

P5 verification/records/report COMPLETE; **R5 acceptance NOT DONE**. Primary
confirms material category7: required strict proof is missing and the only live
allowance is exhausted, so acceptance cannot reasonably be met within current
operational boundaries. Stop affected further live work. Next requires actual
user direction for evidence-retention correction and any additional bounded live
verification; no new source/model/service action or attempt is released here.

Capture20/64requests,1/24runs,rejected0; critical truncations/drops0/0. Eleven
snapshot-only truncations remain. Stage0 completion19/20, including9/9completed
requests; Native close ACK/persisted footer sealed. Footer closed but broad
capture_complete=false/inventory_complete=false. Critical completeness does not
mean full snapshots or GPU drain. Native input.cancel/owner-clear ACK was NOT
separately established; owner witnesses are not that ACK. Native GPU stop/drain,
semantic history, complete four-hop, client render and physical audio unverified.

Primary independently verified87files/5586658bytes,62local source/14helper pins,
and10WAVs matching349received PCM chunks/1624320bytes. Postrun receipt dated
2026-12-11T05:21:20.848507+00:00 verifies unchanged owned source and persistent
Native/Bridge/Gateway+3workers running; GPU4used53259/free19613MiB. No subsequent
stop/restart/reupload/retry/GPU3/resident/MPS/shared-weight/Git action. Private
stop argv validated NOT RUN; fresh ownership validation required before any
future separately authorized signal. Older R1-R4 and other active plans preserved.
Evidence: source-fenced-barge-gpu4-r5-p4-operator/received-data/collect-2e7651b45c;
source-fenced-barge-gpu4-r5-primary/p5-primary-reconciliation.json.

#### Actual exits, per-turn client evidence and limits

Driver0/PASS; controller terminal exit_status0 but strict_postrun_pass=false.
Strict controller rejection uses failure path5; RPC/local invocation2,
remote_completion_unknown=false. Known completed strict failure, not a timeout.
No turn UNRUN. Association remains serialized_client_window_not_native_causal_proof.

| Turn/response | Terminal | Received PCM bytes | Chunks | input_last_sample_send_to_first_audio_received_ms | input_first_sample_send_to_response_done_ms |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | completed | 90240 | 20 | 474.537 | 1972.978 |
| 2 lead | completed | 63360 | 14 | 183.685 | 7137.205 |
| 2 continuation | completed | 188160 | 40 | 1346.925 | 8327.942 |
| 3 | completed | 170880 | 37 | 1230.606 | 5595.062 |
| 4 | completed | 90240 | 20 | 988.879 | 4651.166 |
| 5 lead | completed | 86400 | 19 | 2688.516 | 9718.282 |
| 5 continuation | completed | 151680 | 33 | 3921.284 | 10617.538 |
| 6 | completed | 170880 | 37 | 1709.055 | 6047.381 |
| 7 | cancelled | 11520 | 3 | 1840.326 | 4245.460 |
| 8 | completed | 600960 | 126 | 3465.580 | 8746.979 |

Both metrics are durations from original same-client monotonic_ns readings,
rounded once: last associated input PCM send -> first response PCM receipt;
first associated input PCM send -> response terminal observation. Clock domain:
backend_monotonic, report round1-client instance/origin. Continuations retain
original input anchors, not result-send anchors; T7done means cancelled. No
linguistic speech-end, engine-generation, render or physical latency claim.
Approved energy-anchor->first PCM: T1=1174.011ms,T2lead=983.637ms/
continuation=2146.877ms,T3=2029.840ms; T4-8unavailable, not linguistic ground truth.
No cross-clock subtraction or latency-SLO acceptance. All10WAVs are monoPCM16/
24000Hz, byte-identical to wire; received audio is not render consumption.

T2call_e772ecb3c73d/T5call_aad9002bced5: genuine received mario_skill proposals,
publication, exact accepted output echoes, Gateway tool_result_delivery accepted
and completed continuations observed. Native continuation captures request-05/
request-13 completed with call/input/parent/output-hash bindings. These partial
observations do NOT upgrade failed strict flow or prove Native KV/semantic commit.

T7had3PCM chunks/11520bytes and target open at cancellation. First T8interrupt
frame was sent before T7terminal observation; same-client first-audio receipt ->
first interrupt send0.273ms is NOT cancel-processing/GPU-stop latency. T7cancelled;
T8genuine new speech_started/input owner/new response completed126chunks/600960bytes.
Gateway retained speech_control/cancel/local_only. A separate actual Native
input.cancel/owner-clear ACK is unavailable; do not relabel owner witnesses as ACK.
Source supports ordered logical cancel, but its live ACK/GPU-stop/drain/history
and full causal cancellation/recovery qualification remain unverified.

Before inventory0files; after20metadata/raw pairs+footer=41files/212134bytes;
admitted/finished/written20/20/20. All-new accounting/raw integrity PASS. Snapshot
incomplete11/critical incomplete0. Missing twentieth Stage0 completion observation
is not invented. Native close ACK/footer seal differs from input.cancel ACK.

Existing unchanged-version checks: Windows-test3.12.16 product51PASS; configured
Linux-test3.12.16 product51PASS,budget9PASS,compile7PASS; Windows-control3.14.7
selected tooling51PASS (9producer+42private); Linux POSIX workspace17PASS.
Protected8contracts verified. Local pre-spawn correction4PASS/compile3PASS.
Intermediate failed imports/serializer/readers and first startup unavailable
remain historical, not passes. Optional realEXDEV UNRUN; no unrelated300+matrix,
installation or installed-framework source patch.

P5 Windows-control3.14.7/-I analysis verified87SHA/size entries/missing0,
62source/14helper pins,10WAVs vs wire and all20raw/request-integrity checks.
Trusted local frozen consumer reproduced the SAME provenance failure; no received
snapshot script executed. These are offline evidence checks, not a live retest.
InventorySHA:af0ec1a6bb4be50ae44bcaabcc69b1b1caafbb83ef00b5035cf1834fd5ee3325.
ClaimSHA:f7683c28c971c1b369c5df2ca90f03c752f23d548f6a04cfe8b1c8454c9a3bd3.

Runtime89samples, sampledpeak53259MiB/minfree19613MiB, errors0; truepeakunverified.
Post-boundary owned logs:0TimeoutError/0framework-abort/0traceback matches.
Persistent services LEFT RUNNING as postrun verified, exact private identities
unchanged. No after-test stop/restart, new request or protected service action.
Authoritative relative snapshot refs: full8/report.json,
evidence/full8-critical-gates.json,receipts/full8-controller-claim.json,
private-tool-capture/capture-status.json; collection inventory.json and
postrun-state.json; operator logs/invocation-terminal.json. Canonical private
handoff:gpu3-gate2-planner-r1/round1-handoff.json,
current_runtime_scope=source_fenced_barge_scope.runtime. Primary owns disposition.

### Historical R5 checkpoints — superseded by P5 above



### P3 Gate1 RUNTIME-CONFIRMED; primary releases ONE directP4full8

Primary parsed actualfresh final-state/phase receipts:62source/14helpers/41prepared
verified, LQruntimeLinux3.12.16/Tag1.6.2, residentNative/Gateway and3GPUworkers
fresh executedcode/source proof. SourcepinSHA unchanged;2TRTplans LOAD/noBUILD,
KV23744tokens; qualifiedidle60594.424ms, GPU4used53175MiB/free19697MiB,
sampledminfree19697MiB/queryerrors0 (truehardwarepeakunknown). Controllerexit0,
Gate1RPC/finalstatechecks exit0. Native+Bridge shareonePID; exactleaders/workers/
boot/start/PGID/SID/tokens/stopargv stayprivate. Stackpersistent/running asverified.

ALL3initialstartupchecks completed; built-in realtimefirstattempt unavailable,
existingsecondattempt completed matchingresponseID/4validPCM16chunks126720bytes.
Noexternalretry/clientprecheck was added and firstunavailable result is retained.
This startup sequence is not the functional full8 allowance or a renewed budget.
Originalclaim/companion preserved, firstactualcontroller/native launchONE.

Actualevidence:source-fenced-barge-gpu4-r5-p3-first-spawn-operator/phase-result.json
and receivedfresh-final-state/collection summaries. Canonical runtime nowACTIVE
Gate1PASS withactualPID/source/worker proof and validatedNOTRUNstopargv. OldR4
runtime receipt dictionary remains history; R5current pointer no longerunverified.

Under existinghumanR5approval, primary releasesP4only: SAMEfreshresidentpreflight,
ONE full8+barge/freshcapture snapshot/max1WS8inputs, existing720000.000ms hard /
60000.000ms turn bounds, no2input/singlecheck/reconnect/autoretry. Exclusiveclaim
recordsactualconsumption; allowancecurrentlyreserved0/1 beforeinvocation. Any
failure endsfurtherlivework, preservestrictgates/source/driver andactualclose/
footer/captureevidence. No launch/change/stopauthorizationinP4. KeepGPU4stack
running absentapplicablefatalownedrecovery, GPU3/residents/MPS/weightsuntouched.
Nativecancel/drain/history/completefourhop/clientrender/physicalaudibility remain
unverified; codeandGate1 do notprovefunctional8turnsuccess. PrimaryP5afterresult.






### P3 first actual spawn confirmed; observation/Gate1 still pending

Interim operator evidence CHECK-CONFIRMED: freshpreflight source62/helper14/
prepared41match; conditionalhook and2TRTplans unchanged. GPU4physicalidentitymatch,
0MiB/noapps and approvedportsfree BEFORE spawn. resume-pre-spawn ranONCE/exit0,
retainedoriginalclaimSHA, actualstartupcontrollerPID/start/PGID/SID and reviewedargv
receipt collected. Primary parsed and checked that receipt. Exact identities remain
private. This is FIRSTcontroller Popen, not native/Gateway readiness or Gate1.

Same operator has bounded background metadata observation still active; do not
spawn a competing observer/operator or poll its task output. It will validate
readiness then Gate1 if eligible, with no launchretry/full8 path. Native/service
active state remainsUNVERIFIED pending actualreceipts, not inferred from controller.
Canonical current runtime points R5startup-controller/readiness-pending. P4full8
stillunreleased/unused0/1; no separate2input/clientinference. Persistent stack
remains under its existing lifecycle and startup bound; no extra lease/cleanup.

### P3 actual effects and pre-spawn directory correction

CHECK-CONFIRMED fresh R4ownership/boot/process/executed-source proof57source/14helper
PASS. SIGTERM-only stop-old exit0; postcheck noownedmembers/listeners. Canonical
active sync62selected/0conflicts,7uploads(5replacements+2adds), verify62PASS AFTER
stop. Active-verify/finalize/prepare-cache exit0; task-conditional R5hook installed,
oldhooks preserved,2pinnedTRTplans reused/freshcompiler caches. Sourcepins unchanged.

Launch RPC exit2 before Popen: missing R5logs parent forstartup-controller.log.
Original startup-controller-claim was written and RETAINED. Exact source ordering,
traceback and fresh final-state evidence prove controller/native/gateway starts0,
GPU4used0MiB/noapps, noisolatedlisteners/oldmembers. Readiness/Gate1/P4 UNRUN.
Authoritative source-fenced-barge-gpu4-r5-p3-execution/p3-execution-receipt.json.
Canonical current-runtime pointer now names R5NO_PROCESS_PRE_SPAWN; oldR4runtime
receipt dictionary stays immutable history, no synthetic runningPID/stopcommand.

Primary ordinary correction in PRIVATE primarycontrols ONLY (frozen14helpers and
product bytes unchanged): guarded resume-pre-spawn completes the SAME retained
first-launch claim. Requires originalclaim/failure hashes, sameboot, fresh62source/
GPU4idle/portsfree and absence of controller/native/gateway/readiness/full8/resume
evidence; validates/creates ownedstartupdirectories, preservesoriginalclaim and
creates ONEexclusive companionclaim BEFORE first Popen of original reviewed
start-controller argv. Any spawned/uncertain evidence forbids resumption; no claim
delete/rename, no Native launch retry or budget renewal. Existing1800000.000ms
startup observation bound/persistent lifetime remain unchanged from actualspawn.

Fourfocused privatecontrol contract checks PASS/exit0; compile3PASS/exit0. The first
large local Bash patch command hit shell quotation parsing before edits; saved
trusted local patch script applied/checked correction, no remote effect. New
approval-bound/hash-bound p3-pre-spawn-operation-authorization permits ONLY
resume-pre-spawn/observe/gate1. Singleoperator executes freshchecks/firstspawn/
readiness; no re-stop/reupload/refinalize/cache repeats, no modelclient/full8.
Full8 unused0/1; physicalGPUstop/drain/history/playback remain unverified.

### P3 local reader correction — no remote effect or launch consumed

First P3operator returned before SSH: ad-hoc JSONinspection used Windows default
GBK and failed UnicodeDecodeError/exit1. No file/remote changes, signals, transfer,
hook/cache/launch/observation or model sessions. Frozen controls already read
UTF8 explicitly; no control-source patch required. Primary reran the inspection
with explicit UTF8:PASS; same P3authorization/62source/14helpers remain unchanged.
This ordinary operator-reader correction is not a material blocker or launch retry.
Resume the already approved P3 sequence; full8 remainsunreleased0/1.

### P2 complete; primary advances unchanged approved P3

CHECK-CONFIRMED Linux-test3.12.16 exact product51PASS,0failures/errors/skips and
51unique actual IDs/no loader placeholders. Failed import surface rerunFIRST1PASS.
Canonical candidate62verified (60unchanged+2newfixtures); private41entries/14helpers
verified. Reused exact unchanged POSIX17/budget9/compile7 proofs after hash checks.
Candidate metadataRPC exit0, old_source_intact=true; source-pins SHA is recorded
privately with receipt. Primary independently checked all local62 source hashes,
41prepared hashes and received candidate binding. Authoritative evidence:
source-fenced-barge-gpu4-r5-p2-final-operator/p2-final-operator-receipt.json.
No runtime effect/model attempt occurred duringP2; .pth template stayed inert.

Under actual existing R5human approval, primary releases P3 ONLY: fresh R4exact
boot/PID/start/PGID/SID/token/member/source checks, graceful owned stop/postcheck
BEFORE active replacement, canonical62source sync with mandatory exclusions and
R5-contained staging, activeverify/finalize, existing narrowly conditional task
attestation hook, compatible2TRTengine-only reuse/fresh compiler caches, ONE launch
and actual resident/worker source/code/readiness Gate1. No install, SDK source
patch/general framework monkeypatch, protected service/GPU3/MPS/weight mutation.
Persistent stack must remain active after ordinary success/failure; no short
lease or cleanup-on-test-exit. No launch retry or 2input precheck. P4full8 is NOT
released yet, counter0/1 unchanged; primary validates realGate1beforeP4 release.
Canonical runtime pointer remains historicalR4 while transition is pending; no
newPID/running state is invented. Single operator owns P3effects; receipts decide
actual stopped/active state. Authorization file binds payload/bundle/script and
actual approval hashes; generated state is not consent or activation evidence.





### P2 qualified-closure/fixture-identity correction — checked; v3 retest executing

Primary local4focused checks PASS/exit0, compile3PASS/exit0. Closure now follows
qualified and relative local imports (including product dependencies), caches
module-path lookup and limits local traversal to128nodes. First overbroad
external-import path checking exceeded the120000.000ms technical command bound;
that failed run is retained, not reported as measured latency or a pass.
Local filtering/cache resolved it without removing assertions. Negative cases
reject both missing qualified fixtures, changed existing fixture bytes and an
unexpected runtime file even when its bytes match. Only the three named support
fixtures may preexist with exact candidate bytes/size; original57 runtime source
baseline and old14helpers remain unchanged and required before stop.

NEW inert v3 bundle/payload/candidate-only operation authorization bind62sources,
14helpers and unchanged41prepared files. V1/v2 preserved. Core product/source
receipts51+51 and POSIX17/budget9/compile7 are unchanged-version evidence, not
invented new passes. One operator now adds/verifies only the two new candidate
fixtures, reruns the failed import surface then exact51product cases, and runs
candidate-only metadata RPC. Reuses exact unchanged9/7/17results; no full matrix,
active source write, process/GPU probing, stop/launch/model/bootstrap operation.
Full8 remainsunused0/1; realEXDEV optionalunrun. P3 release waits for actualP2proof.

### P2 corrected transfer — verified60/41; qualified-fixture correction pending

Second operator verified original serialized POSIX failing case FIRST:1PASS;
then all17workspace cases PASS, no skips/errors, exit0. Canonical preview60new/
0conflicts, upload60/verify60/post-testverify60 PASS; private41entries including
14helpers staged/verified. Actual bytecode/temp/cache remained insideR5; transfer
workspace empty, conditional hook NOT_INSTALLED. Real EXDEV remains optionalUNRUN.

Linux product selection did NOT pass:31runner entries,21PASS/10import errors,
zero assertion failures/skips; intended51cases incomplete. Qualified fixture
imports exposed missing test_mario_integration and test_s1_application. Producer
budget9PASS and changed compile7PASS. Candidate RPC exit2 with no verification
receipt: its blanket new-file absence guard rejected pre-existing ingress fixture
whose actual SHA matched exact candidate bytes. Old57source/14helper hashes passed
before that guard. No active-source replacement or GPU/service/process/listener
probe, stop/launch/install/model session occurred. Runtime release remainsfalse.

Primary traced full qualified/relative local import closure:34local Python modules,
12test fixtures, exactly the two missing fixture files above; no Mario reference
runtime analysis/inference. Source selection expands only to62. Guard correction
permits only the three explicitly named support fixtures when their existing
bytes/size equal candidate, still refuses all unexpected new runtime files and
protects unchanged57baseline. Focused correction validation is pending; preserve
all actual failure receipts. No generated marker is approval or runtime proof.

### P2 ordinary correction/retest — first upload0writes; no runtime effects

First operator actual result: candidate preview59new/0conflicts; private preview
41entries/14helpers/0conflicts. Canonical upload exit1 before first write because
serialized POSIX worker omitted contextlib; verify exit1 confirmed absent source.
Focused POSIX11cases:10PASS/1FAIL, original serializer case reproduced it. All
candidate/product51/budget9/compile7/candidateRPC dependent checks remained UNRUN.
Postcheck candidate absent, transfer workspace empty, source0/59/helpers0/14/
prepared0/41. Only authorized R5 directories/isolated test artifacts were created.
Selected Linux-test actual3.12.16, nonrootUID1000; separate imports numpy2.3.5,
aiohttp3.14.5, websockets17.4. No normalization/install. Preserved actual failure
receipt under source-fenced-barge-gpu4-r5-p2-operator. This is IN_PROGRESS ordinary
correction, not a child-label material stop or permission for runtime work.

Primary added a cross-platform serialized dependency regression (RED exit1),
then included contextlib in canonical remote_program imports. First editing
attempt stopped on exact-string matching, and its shell's following GREEN label
was not evidence: retained log actually failed. Corrected source then ran via
checked subprocesses:2targetedPASS/exit0, compile2PASS/exit0, authoritative
serializer-correction-receipt.json. Do not report that earlier failed GREEN as PASS.

Import-closure inspection identified exactly one omitted existing fixture:
live/tests/test_s1_input_ingress.py. Source selection is now60 (original57
unchanged plus2R5tests plus1fixture), not59; closure guard rejects missing fixtures.
Three affected private controls tests PASS/exit0, compile3PASS. Also replaced
stale36 product-count reporting with the actual targeted receipt count. Product
implementation/helper14 bytes and genuine51+51 offline receipts unchanged.

Preserved v1bundle/payload/proofs. NEW inert finalized-preparation.v2.bundle.json,
activation-payload.v2.pending.json and candidate-v2-only authorization bind source60
and corrected sync/control hashes; local target evidence/41prepared entries stay
unchanged. One operator reruns original failed POSIX case FIRST, then focused
workspace checks, exact60 canonical candidate transfer, private41 staging,
Linux51+9/compile7 and candidate-only metadata RPC. No active-source write,
service/GPU/process probing, stop/launch/bootstrap/model action or live retry.
Native GPU stop/drain/history and real EXDEV remain unverified; strict gates stay.
Full8 unused0/1, no two-input authority; current runtime pointer still historicalR4.






### P2 candidate release — local freeze complete; Linux checks executing

Contained source-sync support owner released both scoped files. Windows-control
3.14.7 compile2PASS;16selected filesystem/config/transport cases:15PASS/1POSIXskip,
exit0. Real junction and sharing-violation recovery checks ran; POSIX ownership/
permission branches and real EXDEV remain unrun. Copied authoritative log and
source hashes into primary private evidence, preserving the original log.
Optional remote_staging_root requires remote_artifact_root; current task config
uses an R5-contained transfer subtree (candidate source is its sibling), not the
whole R5 root as an artifact ancestor of candidate source. Defaults and mandatory
source exclusions unchanged. No source-sync bypass.

Primary froze59product-source entries and14private helpers against corrected51
product and51tooling test receipts; all six existing targeted coverage categories
validated. Local finalized bundle/pending payload and actual approval-bound
candidate-only operation release are prepared. This local freeze is NOT runtime
activation, GPU readiness or model permission renewal; conditional hook remains
NOT_INSTALLED and canonical runtime_released=false.

One server operator owns P2: canonical exact-subset candidate preview/upload/verify,
private prepared-tree transfer, focused51product+9producer Linux CPU checks and
changed POSIX helper boundaries under R5, then candidate-only metadata verification.
No active product replacement, GPU/service/process/listener probing, stop/launch,
bootstrap installation, dependency install or model/ASR/Mario session is released.
Original linux-test and runtime bindings remain separate and untouched. Required
checks remain pending until actual operator evidence returns; full8 stays0/1.

### P2 inert controls and source-sync staging support


Profile reconciliation: current Python product rule requires necessary Tag/Live
regressions on configured linux-test; Windows is supplementary. Execute ONLY the
corrected focused selection plus changed POSIX source-sync checks, not a historical
full suite. A new private selected-offline-test-binding preserves the original
linux-test record and pins its read-only test executable separately from the LQ
runtime executable. SSH endpoint tuples match; candidate sources and ALL test
outputs/temp/cache stay under R5. Interpreter/imports still need actual separate
verification. This is offline acceptance, not service activation or a model run.


The local preparation owner released six NEW private primary-control scripts:
r5_controls, freeze_preparation, build_activation_payload, phase_rpc,
remote_control and test_primary_controls. Windows-control3.14.7 compile6PASS;
13focused callable tests PASS/exit0. Actual preparation rejected concurrent
product-source drift (expected exit2, empty stdout/redacted stderr), proving no
stale36-test snapshot was ratified. No prepared config/final source hash freeze,
conditional hook installation, source upload, runtime release or model attempt.
The finalizer's original36-case selection must be reconciled with the genuine
corrected product receipt; do not force the prior count or rewrite that receipt.

Concrete supporting scope adjustment: canonical source-sync currently places
its lock/staging/recovery beside active source, outside the R5-only task artifact
workspace. One tooling owner now owns ONLY .claude/tools/sophon-source-sync.py
and .claude/tools/tests/test_source_sync.py to add an optional explicitly bound
contained staging workspace, preserving default behavior, identity/atomic-write
checks and ALL mandatory upload exclusions. No bypass/custom whole-tree upload.
This related support change stays within the authorized source-transfer objective
and correction boundaries, not a new resource or approval. New POSIX persistence
behavior requires only its focused POSIX checks under R5; no product/Linux matrix,
GPU/model/service action. Primary retains controls/records/handoff ownership.


### P1 corrected local handover gate — CHECK-CONFIRMED

Related caller documentation: live/README.md now distinguishes strict direct-input
Native cancellation/owner-clear from legacy local-only paths. Added offline-proof
limits and checked both focused-test references; no runtime claim or new upload
selection. README is not in the old57/new59 activation source set.

Correction owner released the same scope. Windows-test3.12.16:51PASS/exit0,
zero failures/errors/skips (32R5 cases +19selected ingress/ownership/close cases);
compile5PASS/exit0. Primary compared all five final source hashes and independently
verified all8original protected contracts:PASS. Tagduplex bytes are unchanged
from initial R5; adapter/gateway/two new test files changed. Exact new evidence:
source-fenced-r5-correction-bYdl1tCE/validation-receipt.json. Old RED/intermediate
failures and previous36-test evidence preserved, not overwritten.

Actual order: local fence -> ingress/write locks -> supported Native input.cancel
-> owner=None update -> exact None receipt -> genuine B onset -> exact B receipt
-> B PCM. Stateful substitute retains A alias across yields and verifies fresh B;
rejected/unbound errors, blocked/failed/cancelled transport, repeated idle and
pending-A-ACK races fail closed. None receipt is an ordered-dispatch barrier, NOT
independent cancellation success, GPU drain/history or actual runtime proof.
close_stream remains no-op; genuine later Stage0 completion/persistence remains
required by unchanged postrun gates. Missing real evidence cannot become PASS.

Primary reconciled controls with the genuine corrected51-case receipt (complete
explicit IDs, no forced historical36 count); compile3PASS and4affected controls
checks PASS/exit0. First reconciliation stopped at CRLF string matching after
updating only the private receipt pointer; its selection error retained in tool
history, then corrected with line endings preserved. No product receipt edited.
Source-sync support owner still active; final freeze and focused Linux checks
remain pending. R5runtime released=false; source upload/restart/full8 all unused.

### P1 targeted correction — framework response/request handover

Read-only review returned PARTIAL, not approval or a material blocker. Primary
resolved its exact missing framework text through the pinned runtime binding
(source reads only, exit0): zero projected events have no response cleanup in
model_channel.py550-603; rollover1123-1135 requires a strictly newer model turn;
repository projection may retain the active old turn. Thus an already-active A
can survive suppression and its fenced alias can be reused for valid B. The
previous local allocation stand-in did not exercise this state transition.

Correction remains IN_PROGRESS within the approved cancellation scope. Existing
wire input.cancel is accepted (realtime_commands.py288-289, commands.py263) and
runner.py587-588 awaits its lifecycle handler; that handler closes request/
response state and advances the epoch. Standard input_audio_buffer.clear alone
is only ClearInput/_on_clear_input, NOT evidence of response cancellation.
Product correction owner owns the same three modules and two new R5 test files,
adds a focused already-active-A/suppressed-terminal/genuine-B regression and
orders the supported cancellation before exact owner-clear/new-owner ACKs. No
SDK patch, guessed join, synthetic terminal, parser/prompt/merge change or GPU
stop/drain claim. Old36PASS evidence is retained, not final proof of the corrected
version. Existing51 tooling passes remain version-bound and unchanged.

Primary private source excerpts: framework-handover-source.txt,
framework-output-cleanup-source.txt, native-cancel-control-source.txt and
native-clear-dispatch-source.txt. No serving imports or runtime probes. Inert P2
control preparation continues independently; no final hash freeze/runtime release
until correction acceptance. Full8 allowance unchanged0/1; no precheck/retry.

### P1 actual local evidence — implementation released; acceptance review pending

Both implementation owners released their disjoint scopes. Windows-test
CPython3.12.16 product lifecycle/projection selection:36PASS, exit0; producer
budget selection:9PASS, exit0. Windows-control CPython3.14.7 budget/controller
20PASS, continuation/path9PASS, seal/barge13PASS, all exit0. Modified seven
product/test files and fourteen prepared helpers compiled successfully according
to their exact receipts. Primary compared all seven final source hashes with
those receipts and independently verified tools.py plus six protected AST pins
and _input_voiced (8checks):PASS. No unrelated full suite/Linux run was invoked.

Authoritative private evidence: source-fenced-r5-product-8w_mm5_k and
source-fenced-barge-gpu4-r5-prep/receipts/tooling-p1-validation.json. Preserve RED
failures and all prior R4 evidence. Empty project suppresses new alias allocation;
review of already-active framework response/request handover is still pending,
so local passing tests are NOT activation or full8 acceptance. P2 new primary
controls are being prepared INERT; no final source release before that review.
R5 full8 remains0/1; no two-input allowance, upload, restart or runtime probe.
Current runtime authority remains the historical R4 receipt pending fresh proof.


Actual human approval2026-12-11 (latest pasted_content71d3): pure editable-repo
pivot, no third-party patch/monkeypatch. First verify project suppression; then
cancel closes active GatewayVAD, retires old input, acknowledges Nativeowner-clear,
holds post-cancel output until genuine new speech_started/ownerACK. Nativeproject
suppresses cancelled/superseded verified request owners before alias allocation.
strict_v3/helper unknown-response checks, Nativeownership equality, _input_voiced,
turn_merge, tools.py parser and six protected prompt/render/route pins unchanged.

P0 binding reconciliation: linux-test development interpreter differs from pinned
R4runtime; SSH endpoint tuples match. Preserve that unrelated interpreter binding. Rechecked exact R4installed dispatcher
and capability defaults through its frozen activation-session with strict alias
resolution; source reads exit0. R5private runtime-session owns that existing
resource; do NOT select deployment from current test-host defaults. No runtime
probe/change. Canonicalhandoff R5scope added, current_runtime_scope still R4.

P0 CODE-CONFIRMED: installed vllm-omni0.30 model_channel.py605-631 iterates project
without fallback; zero yields -> (None,False), never enters alias allocation948.
Earlier allocation273 requires supports_concurrent_turn_requests; config.py99
False and Tagcapabilities1281-1289 does not enable it. Existing mute/terminal
zero-yield patterns reused. Source reads only, no serving imports/probes/edits.
Existing upstream alias mapping remains unavailable; no guessed downstream join.

DesignB: explicit cancel/input-boundary/ordered metadataACK fence; real new onset
allocates next input, never artificial900.000ms driver delay. Drop old partial /
candidate input at cancellation rather than mixing with new owner. Source outputs
use immutable request owner and actual current/retired state, not alias ordinal
or latest Gatewayowner. In-flight output is fenced across owner-clearACK/new-owner
admission; no NativeGPUstop/drain/history claim. Capture64requests, independent
24runs; same per-request limits, immutable inventory, consumer/seal/footer edges
consistent; capture payload<=5529600bytes, validator ceiling6MiB.

P1 product owner: Tagduplex, Liveadapters/realtime, new focused lifecycle tests.
Tooling owner: Tagtool_diagnostics/existing capture tests, NEW R5private helpers/
budget consumer/seal/tests and full8-only one-shot controller; R4helpers immutable.
Primary: existing plan/CHECK/CURRENT, canonicalprivatehandoff, final acceptance,
protected pins, preparation and operator releases. One writer per file.
P1 compile modified files and targeted cases only (alias-prevention / cancelled
or superseded source output, activeVADfastbarge, queued output before/after owner
admission, valid new owner, unknown/conflicting ownership,64budget/consumer/seal).
Windows-test3.12.16 product; windows-control3.14 controls where applicable. Linux
specific checks ONLY if POSIX persistence behavior changes; NO300+suite matrix.
P2 verified candidate/active hash manifests and private R5preparation, no installs.
P3 fresh exact R4owned receipts/source/member verification, stop old task stack
BEFORE active-source replacement; mandatory sync exclusions; isolated R5root/
caches, ONE reviewed launch and actual-loaded-code/readiness Gate1.
P4 directly ONE fresh full8/barge on GPU4, fresh inventory, NOtwo-input precheck,
existing720000.000ms hard/60000.000ms turn bounds, zero auto retries; any failure
STOP further live work. GPU3/residents/MPS/shared env/weights/Mario/ASR untouched.
P5 preserve all evidence, strict postrun provenance/tool/Stage0/seal/footer/budget
gates and per-turn client metrics; leave GPU4running. No Git lifecycle authorized.
R5full8 allowance0/1, two-input0/notauthorized; R4historical1/1 unchanged.

P0 actual checks: local source/caller/config reads and bounded strictSSH text reads
of selected installed dispatcher/config; source-read commands exit0. Initial
source command had a printf header warning, no source omission; corrected printf
in next read. No imports/tests/process/GPU/service probes. Gate scoped to Tag,
not arbitrary concurrent-turn profiles. Pure-repo objective supersedes preceding
alias-origin source gate that correctly stopped all edits. Approval recorded from
actual latest human message, not generated state. No R4 helper/handoff mutation.

## CONTINUATION-PROVENANCE-GPU4-R4 — PARTIAL; BLOCKED/category7; no retry

### R4 P4/P5 PARTIAL; check ALL strict PASS; full8 FAIL; BLOCKED/category7

Actual ONE frozen conditional controller invocation: checkdriver0/PASS, ALL3strict
owner/genuine-tool-flow/critical-capture gates TRUE, allnew accounted/rawintegrity
TRUE, critical truncation/drop/fail0/0/0; snapshot-only8 separated. Eight mappings:
oneGreeting/sevenTurn2owned; completed parent->tool_continuation child explicit
registered-call/accepted-resultSHA/owner proof PASS. Actual rawStage0/nativecloseACK/
matching persisted footer PASS. R4continuation proof fix is runtime verified for
this bounded check, not a claim of full8acceptance.

Same controller immediately claimed ONE fresh same-stack full8. Turns1..6 completed
audio, genuine matching tool-result echoes/audio continuations at2/5. Turn7 target
open with11520bytesPCM; localcancel sent, Turn8firstframe before targetterminal,
target subsequently cancelled. Turn8started but notfullysent, inputID remained
UNBOUND. At wireline612 new response.created (not registered previously) arrived;
frozen helperfull8.py119 rejected unknown_or_duplicate_response because its current
Turn8has no speech_started owner. Actual ID was NOT a demonstrated duplicate.
Native engine request/capture association still unverified. Gatewaylog142/144 does
map this response to an adapter-scoped native_request alias; that is NOT verified
mapping to engine planned-request/capture identity. No timing/counter inference.
No observed proof here that the new response belongs to Turn8 or that audio
ownership was poisoned; no policy pivot/frame patch/helper relaxation authorized.
Turn7driver result remains IN_PROGRESS because exception preceded final scenario
assignment; observed cancelled terminal reported separately, not rewritten PASS.
Turn8FAIL; driver/controller5; original outcomePARTIAL retained. No retry.

Full8postrun strict diagnostics separately FALSE/FALSE/FALSE, rawintegrityTRUE,
allnew accountedFALSE, critical truncation/drop/fail0/0/3; snapshot-only16. Process
capturecap24 reached (check8+full8admitted16; full8rejected18), so no completefull8
census claim. Codes admission_terminal_or_footer_census_incomplete,
admitted_provenance_unbound_or_mismatched,
genuine_call_result_receipt_or_continuation_incomplete. This separate diagnostic
limit is NOT the helperresponse assertion's demonstrated cause. Full8actualNative
closeACK+matching persisted footer SEALED; no GPUstop/drain proof or acceptance
upgrade. Original two-input predicate NOT misapplied to eight-input report.

Client receipt metrics below, SAME client monotonic origin only. Last->audio is
final fixture-frame sendcompletion to first nonemptyPCMreceipt; First->done is
first fixture-frame sendcompletion to terminalreceipt. Negative values mean
response arrived before input finished; no cross-clock subtraction/render claim.
| Full8turn/response | Last->audio_ms | First->done_ms |
| --- | ---: | ---: |
|1|87.827|2226.289|
|2proposal|152.334|7281.526|
|2continuation|1492.727|8145.152|
|3|-248.988|4042.812|
|4|4.919|4021.376|
|5proposal|190.916|7348.192|
|5continuation|1571.888|8256.513|
|6|-235.681|4434.264|
|7cancelled|289.098|2895.310|
|8|unavailable|unavailable|
Barge firstaudioReceipt->interruptFirstFrameSend0.191ms, not interruption-to-silence
latency. Turn8recovery NOT established; physical playback, NativeGPUcancel/drain/
history, semantic memory correctness/fullfourhop/latencySLO remain unverified.

Primary SHA/size verified141snapshots/8478335bytes. Receipt p4-operator-20261210/
p4-receipt.json SHA53861eb5a4051611323570110fa31e85ba840de5cf29bc6849027da825b04c17;
full paths under private continuation-provenance-gpu4-r4 evidence roots. Retained
report/wire/boundary/parent-mapping/clientmetrics/full8postrun diagnostics, primary
p4-primary-reconciliation.json; no raw payload copied here. Lastfresh runtime
UTC2026-12-10T10:44:25.035141+00:00: same57source/14helpers/sourcepins, owned stack
left running, used53265MiB/free19607MiB; stop validated NOTrun. Counters1/1, retries0.
No source/helper/config/restart/install/protected/GPU3/Mario/ASR/Git operation.
Human later said continue during P5: primary continued retained LOCAL reconciliation
and report only; no explicit new live allowance specified or consumed. All attempts
consumed and full8acceptance unmet, category7 blocks further live effects. Report
exact boundary; no automatic correction/retry. Other active plans/history preserved.



R4 P3 Gate1 RUNTIME-CONFIRMED PASS; existing approval P4one-shot release.
Actual fresh R3identity/source/all-members verification; owned SIGTERM exit0 and
zero-member/listener postcheck BEFORE source replacement. Canonical6known
replacements/zero additions/conflicts/57inventory; guarded finalizer,TRT2cache,
ONE detached launch/controller,primary activation gate,collection all exit0.
Exactly2unique TRT plans/3LOAD observations/zeroBUILD/no historical compiler reuse.
Tag1.6.2/Linux3.12.16 fresh executed Native/Gateway modules and actual worker/start
identity verified. Qualified idle60231.583ms. Startup3checks completed; inherent
realtime warmup first unavailable, second completed within existing2attempt cap,
4audio chunks/155520bytes. Original16K/thinkerKV23744tokens retained. No startup
error/OOM/fallback. Sampled GPU used53171MiB/free19701MiB; true hardware peak,
GPUdrain/physical playback/full four-hop remain unverified.

ReadinessUTC2026-12-10T10:33:54.678718+00:00; lastfreshUTC10:34:16.984277.
Primary independently SHA/size verified53files/952176bytes and14frozen helpers;
actual oldstop zero proof inspected. Source-pins SHA
5f971927a8032b29b4ac78129b85fd0f46d38b1f6a37775696b8f2717d60299e.
Receipt continuation-provenance-gpu4-r4-p3-operator-20261210/p3-receipt.json SHA
31888b4ea520757c17ddb54fcd1fb89a89e936cec8bc7fbc4617dc290cdf2a2e.
Private activation/evidence/activation-gate-primary.json binds actual fresh code,
not package/disk/health alone. Only NEW conditional R4bootstrap added; no install/
repoint/general venv mutation. Operator-local false preflight/file-type/shell
preparation failures retained, corrected without frozen code/helper edits or
extra launches. No protected probes/operations/GPU3/ASR/Mario/provider/Git.

Canonical current runtime now continuation_provenance_scope.runtime. R3runtime
explicitly stopped/historical; its old stop helper must not be reused after new
source overwrite. R4persistent left running/no expiry, capacityONEsession; validated
new stop argv NOT executed. Actual R4P4counters0/0 on P3handoff. Existing HUMAN R4
approval now releases ONE frozen conditional controller after fresh same-stack
preflight; only clean ALL strict gates incl continuation inheritance/rawStage0/
Nativeack/footer releases immediate ONE fresh full8/barge. NOretry/source-helper-
config change/restart. Any failure stops further tests, preserves boundary, leaves
GPU4running. Primary owns records/handoff; ONE P4effect/evidence owner to assign.


R4 P2 CHECK-CONFIRMED PASS; existing human approval releases P3activation ONLY.
Linux3.12.16 product224/compile13 +private92/compile14 PASS, no failures/errors/skips;
real framework0.30.0/duplexjev0.3.0,30loaded candidate-source hashes. Positive POSIX
0700/0600/UID/rawhash/footer/session isolation/writer drain/rawStage0 tests PASS.
Historical rejection actually executed/read-only hashes unchanged; temporary
fixtures cleaned. Controlled-writer producer->consumer join all3gates PASS,
8830/8830metadata/785footer bytes; same planned ID/distinct captureIDs. Not live or
physical measurement. NumPyLinux2.3.5 versusWindows2.5.5 preserved, no installs.

Canonical62additions/upload/verify exit0/zero conflicts;62candidate/57oldR3active/
31preparation/14helpers/6fixtures exact; active inventory unchanged. Primary verified
8JSON evidence plus2transport files/231892bytes against collection receipt, local
62source/14helpers against accepted receipts. Authoritative full logs retained
remotely. P2receipt SHA6d6cc1672ace0e0075b19e75f96c438088dc7dce9b8f55d3da6f0d5b38c454c1,
continuation-provenance-gpu4-r4-p2-operator-20261210/p2-receipt.json. No active-source,
venv/bootstrap/GPU/process/port/endpoint/model/live operation. Actual process
freshness NOT proved by these static hashes. Local pre-execution quoting/encoding
corrections did not duplicate tests/effects. Finalizer adapted to real private-linux
receipt path/field names; locally compiled, not executed.

P3 ONE effect owner: freshly verify current R3receipt/source/start/boot/token/all
members, graceful exact-group stop and zero-member/listener postcheck BEFORE active
6replacement/57verify. Do NOT use historical R2/top-level runtime. Guarded payload
requires actual oldstop receipt +Linux224/92hashes,57source/14helpers and all contract
flags. Expected new source-pins SHA5f971927a8032b29b4ac78129b85fd0f46d38b1f6a37775696b8f2717d60299e.
Same reviewed attestation mechanism: NEW conditional isolated R4pth ONLY, preserve
R3/other files; not install or framework monkeypatch. TRT2only/currentR3cache source,
fresh compiler caches, ONE detached launch/finite observation/no relaunch after
control timeout. Actual loaded Native/Gateway/workers/1.6.2 source identity and
qualified readiness Gate1 MUST PASS before primary P4release. P4attempts0/0.
Unknown/reused identity/foreign allocation/conflict stops effects. Preserve GPU3/
residents/MPS/shared/other users; keep taskGPU4persistent after ordinary failure.
Canonical runtime remains recovery_gate_scope.runtime until real P3receipts are
reconciled. Primary owns records/handoff/phase release; no P3effects claimed yet.


R4 P1 final Windows CHECK-CONFIRMED PASS:224product/compile13 and92private/compile14,
zero failures/errors/skips, BOTH actualWindows3.12.16; private first91test failure
retained and targeted2retest PASS before full92PASS. All14helper hashes stable;
31preparation files frozen,62candidate sources,6active replacements/57inventory.
No runtime release: finalized/Linuxpass/sourcehash flags remain false. Original
candidate-only ingress test preserved outside active inventory. Parser/prompts/
audio ownership/turn_merge unchanged; no assertions/budgets weakened.

Existing actual R4human approval releases P2CANDIDATE ONLY: one new private root,
canonical source preview/upload/verify with mandatory exclusions, full isolated
Linux3.12.16 product224/private92/positive POSIX persistence/drain/actual framework/
producer-consumer join and source hashes. Static currentR3active57hash verification
is not loaded-process proof. NO active source overwrite/bootstrap/cache copy/
service/GPU/port/health/model/ASR/Mario/install operations. Current R3runtime pointer
unchanged; new R4attempt counters0/0. One operator, primary owns records/phase release.
Evidence: continuation-provenance-gpu4-r4-primary/{windows-final-01,controls-final-02}/
receipt.json; prep/{prepared-manifest,offline-preparation-receipt}.json.


P1 implementation RELEASED and Windows product CHECK-CONFIRMED:224PASS/compile13,
zero failures/errors/skips, exact3.12.16; protected parser/6prompt/_input_voiced
pins PASS, logging copies identical. Six repo files changed: duplex/diagnostics/
both logging allowlists/test_tag_tool_diagnostics/test_logging_contract; only new
routine allowlist capture_id. Private consumer/test files changed separately.
Explicit sophon.tool_continuation.v1 proof uses capture inventory/run/raw_file
identity+digest (planned_request_id reuse handled), actual publication/call/
first accepted result SHA and parent owner; audio proof remains strict. Actual
caller->writerbytes->consumer offline join PASS,8751/8748byte metadata/778footer;
R3request08 still honestly rejected. Agent code/grammar/protected/retention proof
is offline, not GPU/native activation acceptance.

Primary final private first run91tests/90PASS/1error, no skips/failures: controller
fixture omitted new continuation release flag. Ordinary targeted correction ONLY
fixture finalization and added missing/false/integer flag rejection-before-claims
regression; original assertions retained. Original failing case then new case2PASS.
Full92test combined rerun pending, NOT a passing full gate yet. Original logs
retained. No product/helper-runtime logic weakened or timeout/budget expanded.

Candidate freeze62source/6actual active replacements/57active inventory, not the
initial automatic58inventory proposal: existing candidate-only ingress test stays
candidate-only. No remote transfer/effect. Staged/active hashes remain pending
Linux/canonical sync before source/process activation. No legacy optional suite
PASS claim: historical reviewed-source pins refused changed module, preserved.
New Windows cache compiler filenames shortened inside task directory; no external
cache write. P2 not released while private full gate pending.


P1 primary control preparation CHECK-CONFIRMED (not full acceptance): verified
registered windows-control3.14.7 and actual Windows-test3.12.16 imports separately
(numpy2.5.5/aiohttp3.14.5/websockets17.4). Both final product/private runners now
select exact Windows3.12.16; newR4staging selection explicitly UNFINALIZED and all
runtime release flags false. Primary remaining-helper scope: require continuation
contract release flag; reuse current R3TRT source; stop immediately if full8barge
window already closed before input8. Original8turn/audio/barge workload and
budgets unchanged. Focused closed-window/no-audio/open-target tests RED then3PASS,
zero failures/errors/skips,3.12compile2. Full suites/Linux/source freeze PENDING.
One implementation owner exclusively owns producer/private-critical consumer/tests;
primary does not duplicate its discovery/edits. Current R3GPU4 unchanged; no SSH/
source upload/environment mutation/service/GPU/live operations in this preparation.


Actual human approval2026-12-10 (pasted_content71d3): verified parent request/
tool-call -> continuation inheritance; missing/mismatched/unbound/unverified
parent REJECTED. No fabricated voiced assignment, no weaker audio-origin proof.
strict_v3/audio ownership/turn_merge/parser/prompts UNCHANGED. Prior R3driver
success remains distinct from failed strict acceptance; historical1/0 preserved.

DesignB: diagnostic-only immutable parent/call/accepted-result link at existing
owning boundaries. planned_request_id alone NOT unique (R3request07/08 reused it);
use existing capture inventory/run/request-file identity plus actual call ID,
exact session and owner mapping. Consumer verifies bounded parent->publishedcall->
accepted result->continuation chain against verified parent capture, not current
latch or self-reported inherited owner. Audio validation remains strict. Missing/
ambiguous mappings explicitly incomplete, no new public protocol or four-hop IDs.
Fabricated audio assignment or simply relaxing seen/owner checks rejected.

P1 ONE owner implements Tagdiagnostic producer/direct callers/tests and private
critical consumer/tests. Primary owns canonical records/handoff/preparation/final
gates. TagPython>=3.10; full product tests Windows+isolatedLinux3.12.16; control3.14
separate. New private preparation INERT/unreleased. P2 mandatory full focused
product+private suites BOTH platforms, compile/consumer/positive POSIX persistence/
retention join and staged hashes BEFORE currentGPU4 source/process mutation.

P3 fresh exact current R3owned receipts/source/member validation, graceful stop
BEFORE active source replacement; full source/helper pins, new isolated root/
caches, compatible TRT reuse, ONE reviewed detached launch and actual loaded
PID/start/workers/version/readiness Gate1. No GPU3/resident/MPS/shared/other-user
operations, installs/downloads/Mario/provider/ASR/forwarding/Git. Source-sync
mandatory exclusions; upload is not activation. Current R3stack preserved until
all offline gates PASS.

P4 ONE check: existing180000.000ms hard/60000.000ms per turn, original sequence/
cleanup/5000.000ms footer budget. ONLY all strict ownership/tool-flow/critical
trace/Stage0/nativeack/footer gates PASS immediately releases ONE fresh full8/barge
SAME stack, existing720000.000ms hard/workload unchanged. NO retry. ANY failure
stops further live work; exact boundary reported, GPU4left running. P5 report
per-turn latency/outcome/tool/barge/gates and unverified clock/render/GPUdrain
limits; validated-not-run stop argv. No physical audibility/full-four-hop claims.

Actual user already approved this unchanged objective/phases. Generated records/
child labels are not consent. New0/0 allowance comes ONLY from that human approval,
not reset R3. Other active plans, partial edits and prior failures preserved.

## RECOVERY-GATE-GPU4-R3 — PARTIAL; BLOCKED/category7; no retry

### R3 P4 PARTIAL; strict acceptance FAIL; BLOCKED category7; no full8/retry

ONE check claimed/executed, driver exit0/PASS: ONE WS/TWO inputs, Greeting and
Turn2 completed audio; one Turn2mario_skill call with accepted result echo.
Controller exit5, all THREE strict gates FALSE; conditional terminal explicitly
runtime_gates_not_passed_no_full8. Full8 controller/execution claim/directory absent.
Actual counters1/0; unused conditional full8 is NOT authority to bypass failed gate.

Primary independently hash/size verified81retained files/2365232bytes. Eight request
captures: Greeting ownerA once, Turn2ownerB at ALL seven remaining admissions;
no null-transition witness. Cross-owner A->B recovery rejected (A retired), later
same-B recovery accepted. Request01..07 request/owner proofs pass; request08
continuation capture fails owner_payload_association. It retains only reservation/
planner witnesses20/21 for owner_utterance_seq3, payloadB, no voiced assignment
witness. Frozen consumer requires a non-null payload to have seen=true/owner match.
This is a demonstrated provenance-proof contract gap; NOT proof of renewed null
poisoning. No conditional architecture pivot is triggered or implemented. No raw
thinker/transcript/history/audio payload copied here; source clock/sequence kept.

Raw integrity TRUE; critical truncations0/drops0/failures6. Strict diagnostic codes:
request_critical_incomplete; admission_terminal_or_footer_census_incomplete;
owner_source_provenance_invalid; routine_owner_coverage_incomplete;
admitted_provenance_unbound_or_mismatched;
genuine_call_result_receipt_or_continuation_incomplete.
Do NOT replace these with driver success or producer completeness booleans.
Producer critical_trace_complete TRUE for8captures; actual rawStage0 finished
present on all3completed captures. Exact-session Native close acknowledgement and
fresh persisted footer PASS; client transport cleanup TRUE; footer admitted8/
finished8/written8/failed0. GPU stop/drain/full four-hop/physical playback unverified.

Last fresh runtime evidence UTC2026-12-10T08:13:14.120294+00:00: same57source/14helpers/
source pins, taskGPU4persistent stack left active; stop not called, validated stop
argv NOT run. Operator was interrupted before final narrative; primary reconciled
retained local files ONLY, no additional SSH/session/test/source/helper edits or
restart. Other active plans/prior failures preserved. Existing one-check allowance
consumed; strict gate cannot satisfy acceptance within remaining operational bounds
(category7). Further live attempt needs actual human allowance; no automatic retry.

Evidence: recovery-gate-gpu4-r3-p4-received-data-20261210/{collection-manifest.json,
final-runtime-state.json,runtime/evidence/singlecheck-critical-gates.json}; primary/
p4-primary-reconciliation.json. Proposed next correction is OFFLINE explicit verified
parent-request/call->continuation ownership provenance, not fabricating an audio
assignment or weakening the consumer. No correction/test has been run for that
proposal. Report and await direction; GPU3/residents/MPS/shared resources untouched.


### R3 P3 Gate1 RUNTIME-CONFIRMED PASS; approved P4 one-shot release

Actual old owned SIGTERM postcheck: zero members/listeners BEFORE active source
replacement. Canonical11files (10known replacements/1addition), zero conflicts;
complete57source/14helper pins verified. Finalizer/cache/single detached launch/
startup/activation/collection all exit0. Exactly2unique TRT plans/3LOAD observations/
zeroBUILD; no compiler cache reuse. Linux3.12.16/Tag1.6.2 freshly executed Native
and Gateway modules bound to actual starts/workers. Qualified idle60492.446ms;
startup checks3completed; realtime warmup completed within existing2attempt bound.
Readiness UTC2026-12-10T07:58:57.703745+00:00. Sampled GPU used53173MiB/free19699MiB;
true peak/GPU drain/physical playback/full four-hop remain unverified.

Primary independently hash/size verified45private files/1020938bytes and14frozen
helpers. Source-pins SHA6a5dbd8a96c002131dffb8a532016731b61f5c2dd9e1d32cba06929e37f88d3c.
Receipt: recovery-gate-gpu4-r3-p3-operator-20261210/p3-receipt.json; received-data
activation/evidence/{activation-gate-primary,phase1-ready}.json. Canonical private
current_runtime_scope now recovery_gate_scope.runtime; old R2explicitly stopped/
historical. Exact private process identities/stop argv retained; stop NOT run.
Persistent R3stack running, no P4attempt yet.

Existing actual R3human approval releases P4ONE conditional controller invocation:
fresh same-stack preflight, ONE bounded Greeting->Turn2; only boundB+genuine
mario_skill+complete Stage0/nativeack/persisted-footer gates PASS releases ONE fresh
full8/barge on SAME stack. Counters last verified0/0; reconcile actual claims even
on timeout. No auto retry/source-helper-config edit/restart. Null poisoning means
STOP/pivot proposal ONLY, leave GPU4running. Primary owns records/handoff; ONE
operator owns P4effects/evidence. GPU3/residents/MPS/shared/other-user resources
untouched. No install/download/Mario/provider/ASR/forwarding/Git. Local UTF8 read
and long-shell quoting errors corrected before record execution, no remote effect.


### R3 P2 CHECK-CONFIRMED PASS; unchanged approved P3 activation release

Isolated Linux3.12.16:218product PASS/compile13 and81private PASS/compile14,
zero failures/errors/skips. Actual native framework0.30.0/duplexjev0.3.0 used,
candidateTag origin verified. Actual POSIX0700/0600/UID/rawhash/footer/distinct
sessions/independent writer drain PASS; historical rejection ran, temporary
fixtures cleaned. NumPy2.3.5 vsWindows2.5.5 disclosed/unchanged. No install,
GPU/service/endpoint/model probe or active source change in P2.
Canonical62additions/zero conflicts, upload/verify before+after exit0;31prepared,
14helpers,13Windowsreceipt,30loaded candidate hashes match. Primary independently
verified7received files/83541bytes and current62source/14helper hashes. Local
control quoting corrections retained; no duplicate preparation/tests/launch.
Evidence: recovery-gate-gpu4-r3-p2-operator-20261210/p2-receipt.json SHA
6aac40c51d8ffbbe9dd2d7343e8cd9255fc0410caa068db655e265b9a2adcfcf;
private received-data directory retains hash-verified receipts/logs/manifest.

P3 uses SAME actual human R3approval: fresh exact R2owned receipt/source/member
validation and SIGTERM bounded postcheck BEFORE active source replacement.
Canonical11selected changes/complete57source+14helpers verification, guarded
finalizer requires actual LinuxPASS and oldstop receipt. Exactly2compatibleTRT
plans, fresh compiler caches; ONE detached launch, bounded observation/no
relaunch on control timeout. Fresh executed-code/PID/start/worker/Gateway/1.6.2
readiness+qualifiedidle gate MUST PASS before any live attempt. Counters0/0.
Preserve GPU3/all residents/MPS/other users/shared resources; no protected probes.
Package versions/editable destination unchanged. Same reviewed task-conditional
attestation mechanism as R2: NEW isolated R3bootstrap only, preserving old files;
not dependency installation/global framework patch/general venv mutation.
Unknown/reused identity/foreign allocation/conflict stops affected effects.
Primary owns records/handoff/phase release; one P3effect owner. Keep taskGPU4
persistent after ordinary failure. No Git or unrelated cleanup. Guarded primary
payload/finalizer/gate prepared locally, NOT yet executed or runtime proof.

### R3 P1 integrated offline PASS; P2 candidate-only release

Private critical-gate owner released two files, Windows-control3.14.7 suite63PASS/
zero skips, compile2 and machine-readable success/unbound consumer smokes PASS.
Requires actual rawStage0 completion source and complete frozen2-5owner witnesses,
matching routine witnesses, nullable operands and reservation/planner/source/fence
association. Historical incomplete R1evidence remains rejected. Existing footer/
raw/flow/ownership gates/bounds unchanged; bounded owner-only summaries never
skip proof validation. Agent final helper/controller/seal hashes stable.

Primary combined private control81PASS/zero failures/errors/skips, compile14;
includes boundclose/footer/controller tests and historical rejection. Actual
product producer->final consumer _request_integrity/_raw_integrity join PASS
at39/80IDlengths with4source witnesses and3000snapshot storm, critical7457bytes,
metadata12079bytes. This is offline/mock-disk proof, not actual POSIX/nativeclose.
Windows product218/compile13 acceptance unchanged. Controller tests without an
actual bound close remain native_close_pending; no receipt fabricated.

Frozen31private preparation files/14helpers; product staging62/expected218.
Source/owner/Stage0/seal contract flags finalized as offline contracts, BUT
runtime finalized=false/Linuxpass=false/source_hashes_verified=false. No R3
remote mutation/attempt so far. Active R2 scope remains current, not freshly
probed. P2 owner receives candidate preparation/source sync +isolatedLinux full
218product/13compile +81private/14compile/actual framework/positive POSIX persistence
and source hashes only. No active source overwrite/.pth/cache-copy/service/GPU/
port/health/model query/install. Mandatory source-sync exclusions apply.

Primary owns canonical records/handoff/final release; no implementation child
active. Existing approved P2 proceeds continuously; no new user approval inferred
from task notifications. Runtime/activation release requires mandatoryLinux PASS
and later exact receipt-safe R2stop BEFORE active replacement, not this record.

Evidence: recovery-gate-gpu4-r3-consumer-offline-20261210/{test-verification.json,
smoke-verification.json}; primary/controls-final-01/{tests.log,receipt.json};
primary/retention-join/receipt.json; prep/offline-preparation-receipt.json and
prepared-manifest.json. All previous failures and R2non-pass retained.

### R3 final Windows product gate CHECK-CONFIRMED; Linux/runtime NOT released

Stage0 owner released Tagduplex/tool_diagnostics/diagnostics tests: selected
Windows-test3.12.16 diagnostics56PASS/zero skips, compile3/protected contracts
PASS. Raw project_intermediate_output always returnsFalse, observes actual
context.segment_finished with frozen Native session/fence mapping and explicit
completion_source, no text accumulation/parser/early publication. Projected
finished is now separate projected_finished; completed captures without retained
verified rawStage0 have stage0_completion_missing and false completeness/footer.
Speculative held/released/non_speculative/dropped/fenced/unknown snapshots retained.
Actual installed orchestrator source also confirms context.identity.session_id
and stage fence construction. No global framework edit or output policy change.

Primary final eight-module Windows-test3.12.16 union:218PASS, zero failures/errors/
skips; compile13/protected parser+six prompt ASTs+_input_voiced/logging parity PASS.
Actual env numpy2.5.5/aiohttp3.14.5/websockets17.4 verified separately. Original
combined run218 had217PASS/1QueueEmpty error: existing readonly poll fixture set
adapter._closed BEFORE returning events, contradicting newly required close fence.
Ordinary correction ONLY live/tests/test_s1b_direct_readonly.py: close fake on NEXT
empty poll; ownership assertions unchanged. Original failing method retestPASS,
then full unchanged218union PASS. No product gate/deadline/assertion weakening.
This related fixture is primary-owned additional affected file, not policy pivot.

Actual producer retention probe with observed ID lengths39/80, A->B recovery,
reservation/planner4source witnesses and3000snapshot observations: criticalPASS,
rawStage0observed/published1; metadata12079bytes, critical lane7457/9200bytes;
only snapshot_event_bound. No critical budget expansion. Source producer methods,
not replacement ownership/parser logic; mocked disk boundary on Windows, NOT
actual POSIX or runtime proof. Final mandatory Linux positive persistence remains.

Product-only staging selection now finalized:62source/fixture paths,13compile,
expected218/zero skips;11reviewed active changes, complete active inventory57
PENDING remote verification (retains55R2baseline plus2related tests). Native VAD
asset unchanged/not newly uploaded; excluded docs/private/unrelated work omitted.
Private gate writer still active; prepared-manifest/runtime flags NOT finalized.
No SSH/source upload/remote write/GPU/query/restart/live attempt. R3counters0/0.

Evidence: private recovery-gpu4-r3-p1b-gsib90b1/{red.log,green-final.log,compile.log,
checks-and-hashes.json}; primary/windows-final-01 retains failure; windows-poll-
retest/test.log; windows-final-02/{tests.log,receipt.json}; windows-environment/
environment.json; retention-probe/receipt.json; windows-product-gate.json.
Next: reconcile private consumer/controller interfaces/tests, freeze helpers,
then canonical candidate sync +isolatedLinux full focused/persistence/hash gate.

### R3 Native close slice CHECK-CONFIRMED; primary bounded consumer integration

Separate Live writer completed/released adapters.py +new test_native_close_trace.py.
Selected Windows-test3.12.16: new24close +8strict ownership/correlation PASS,
zero skips; compile2/Python3.10 grammar/LF checks PASS. Initial RED3 errors then
GREEN3. Earlier combined32run had31PASS/1stale-owner outer1000.000ms timeout;
unchanged case passed individually and unchanged32rerun PASS. Failure retained,
no assertions/deadlines weakened. Final full focused Windows/Linux gates pending.

Actual supported session.close sent under existing write lock, receiver alive;
TOTAL lock/send/ack bound2000.000ms. Only pending issued close +unexpired exact
TOPLEVEL session_id terminal qualifies. Wrong/missing/late/unsolicited/socket-only
are native_close_pending; no request-ID echo requirement. New input/control stops,
queue backpressure releases; repeated/concurrent close share one command/outcome,
caller cancellation propagates after owned cleanup. native_close_receipt is an
immutable metadata snapshot, not local completion. Routine adapter event
native_session_closed/receipt/observed has exactnative_session,UTC/monotonic_ms/
origin and unbound four-hop identities; native_stop/native_drain unverified.
No new allowlist needed; no raw reason/details, no GPU cancellation claim.

Primary added private native_seal.py/test_native_seal.py and integrated existing
attempt_controller/singlecheck/full8/persistent_ops (not repository product).
Windows-control3.14.7:18focused pure/bounded-JSON/controller tests PASS; compile6
initial PASS; inert controller dry-run parsedJSON, zero claims/sockets; singlecheck
--help PASS. Exact Gateway->Native session_open join +actual close receipt +separate
matching-session persistedfooter are required. Client transport cleanup is its
own bool; no equivalence to Native close. Same5000.000ms receipt/footer wait;
no timeout expansion. Missing receipt/footer marks native_close_pending and
fails critical capture. Full8 child outer cap tightened inside720000.000ms to
reserve diagnostic margin, not expanded. Release now explicitly also requires
owner/Stage0/Native-seal contract flags. All runtime release flags remain false.

Tooling critical-gate owner remains independent, changing only its two files;
primary controller compatibility will be reconciled after handoff. Final combined
private tests/Linux positive persistence still pending. No source upload/remote
write/.pth/cache/service/GPU/model attempt/Git effect. Current R2 runtime scope
unchanged and R3attempts0/0. Scope does not include historical native speech-control
suite pins or evidence refresh; affected focused acceptance uses new close suite.

Private evidence: recovery-gate-gpu4-r3-adapter-close-L7N2Ev3p/output/
{final-close-suite.log,final-correlation-subsets.log,final-focused.log,final.sha256};
primary controls under recovery-gate-gpu4-r3-prep/prepared/helpers/.

### R3 P1a handoff CHECK-CONFIRMED; P1b scopes released

Tag recovery owner completed and released scope. Windows-test CPython3.12.16,
actual numpy2.5.5/aiohttp3.14.5/websockets17.4: baseline166PASS, recovery RED6
expected failures and witness-bound RED1, final seven-module182PASS/zero skips,
compile8PASS. Protected parser/six prompt ASTs/original _input_voiced AST and
original two WAV hashes PASS; logging copies identical. This is P1a evidence,
NOT final P1b Windows/Linux/runtime acceptance. No SSH/GPU/service/network/model/
install/Git effects. Prior R2 edits preserved. Primary verified summary/manifest
identity; final product identity will change during P1b, so P1a hashes are scoped.

Recovery inspects all voiced preroll owners; current latch alone cannot authorize
merge. Only one verified non-retired source owner equal to previous audio owner
within MERGE_WINDOW can prepend actual previous samples. A->B/previousUnknown
refused; sticky-null mixed/unknown rejection remains unchanged. Owner-only first/
null/recovery/reservation/planner witnesses carry explicit nullable operands,
frozen source mapping and original clock metadata. Witness loss fails private
critical completeness; process bound remains2088960bytes/defaultOFF capture.

P1b product owner exclusively acquires Tagduplex/tool_diagnostics and diagnostics
tests for actual rawStage0 observation/completeness. Separate existing Liveowner
still owns adapters.py/new close test. Private tooling owner exclusively acquires
inert rcg4r3 critical_gate.py/test_critical_gate.py for actual owner/Stage0 schema;
primary owns controllers/configuration/final integration/canonical records and
private handoff. No duplicate implementation scopes. No runtime flags released;
R3two-input/full8 attempts0/0, current R2runtime scope unchanged.

Evidence: private recovery-gate-gpu4-r3-p1a-ANjlSh/{validation-summary.json,
final-seven.log,final-seven.json,compile.log,final-manifest.json,p1a.delta.txt}.
ManifestSHA dd7f26ab198b100ca34a6036bf6f384194bb44dddcc9949b7b8c11c1383e54a7.
Next: finish disjoint P1b/product-consumer contracts, final full Windows gate,
then staged isolatedLinux gate before any GPU4source/process mutation.

### R3 Native lifecycle contract CODE-CONFIRMED; independent Live close slice

Read-only selected-isolated installation source verified: duplexjev-vllm0.3.0,
vllm/vllm-omni0.30.0, Python3.12.16. No GPU/process/service/log/endpoint/model query,
remote write/import/test/upload/install. Historical shared-reference interpreter
was NOT used. Source excerpts/hashes retained privately, downloaded source DATA
never executed. Collector-only excerpt-bound/receipt syntax errors corrected;
no runtime effect.

Actual Stage0 boundary: raw project_intermediate_output hook context.segment_finished,
constructed from engine segment completion or raw request completion BEFORE data
plane projection. model_channel deliberately forces intermediate projected
output.finished=False, explaining R2missing Stage0finished despite finalStage2.
Tagordinaryreply decide_output returnsNone, so intermediate hook can observe raw
boundary while preserving defaultFalse return/no forwarding/text accumulation
change. Check/direct-decision branch preserved. Producer completeness mustrequire
verified rawStage0 for completed captures; no Stage2 fabrication/consumer weakening.

Actual close: resumableTag socketdisconnect detaches lease (default30000.000ms
grace), NOT immediate nativeclose. Existing session.close command fencesmanager
admissions, cancelsappend/active response, invokes plugin.data_plane.close_session,
then worker/stage cleanupattempt and SessionClosed event. SessionClosed doesNOT
prove GPU cancellation success or queuedfooter persistence. Exact protocolshape
session.closed with TOPLEVEL session_id/reason/event confirmed read-only from
selectedinstalled events.py; no invented echoeventid requirement.

Related Live adapter close correction assigned EXCLUSIVE adapters.py +NEW
live/tests/test_native_close_trace.py to one productowner, parallel with existing
Tagrecovery/logging/testowner. Keep recv alive for actual boundNativecloseack,
stopnew admissions, send supportedclose, then await/cancel/close ownedresources
withinexistingcleanup12000.000ms; independentfooter drain5000.000ms remains.
Missing/unbound/wrongsession/socketonly acknowledgement =>native_close_pending,
not proofNativeclosed. No frameworkmonkeypatch/new policy/globalsettings change.
Primary owns subsequent rawStage0 integration only AFTER Tagowner handoff, and
consumer integration after actual eventcontracts; finalWin/Linux fullsuite gates
stillpending. CurrentGPU4stack untouched; R3attempts0/0.

Evidence: recovery-gpu4-r3-native-source-c5bba88c7f/data/{source-receipt.json,
excerpts1.json,excerpts2.json,final_boundaries.json}; primary native-close-schema/
data/close_schema.json. Native contract follows installed sources, not speculative
assumptions or an assertion that all asynchronous native teardown succeeded.



Actual human confirmed cross-turn recovery fix +owner-transition telemetry +real
Stage0 completion/Native seal-drain trace fixes, mandatory offline-first Windows
and isolatedLinux3.12.16 full focused gates/hash verification, then ONLY taskGPU4
restart/ONE bounded Greeting->Turn2check. Only if boundB admissions/genuine
mario_skill end-to-end/complete Stage0+footer trace all PASS, ONE fresh full8/barge
on SAME stack. No auto retry. Keep GPU3/protected/resident/shared services untouched;
leave GPU4running unless applicable failure requires safe owned stop.

Explicit exclusions this run: tools.py parser/prompts/_input_voiced semantics,
strict_v3, stale/mixed/unbound rejection unchanged; NO turn-level policy pivot
implementation. If another frame/preroll/tail mismatch still poisons ownerNULL,
STOP immediately, retain exact transition trace, leaveGPU4running; no ad-hoc frame
gate patch/retry. Report minimal turn-level execution-gating design preserving
cross-owner merge refusal and strict stale/superseded pre-execution publish/Bridge
suppression, then await actual confirmation before pivot/further live attempts.

DesignB: recovery eligible only SAME verified/non-retired new utterance owner;
unknown/A previous audio cannot prepend to B. Default-OFF private bounded capture
and routine allowlisted owner-only first/null-transition/recovery decision/
reservation/planner witnesses with UTC+monotonic_ms/domain/origin; no audio/prompt/
history payloads. Actual NativeStage0 boundary must be established from installed
framework contract, not fabricated from Stage2; completeness requires it. Transport
cleanup and Native sealing/drain are distinct; native_close_pending remains failed
within existing budgets, no timeout expansion or weakened consumer.

Phases: P1a product recovery/owner witnesses/regressions; parallel bounded read-only
installed-framework source discovery (no model/GPU probes/imports). P1b actual
Stage0/close trace integration +final full Windows gate. P2 NEW private staged
source/isolatedLinux full focused/hash/actual-loaded-source check BEFORE current
GPU4source/process mutation. P3 receipt-safe oldstop BEFORE active-source replacement,
verified activation/freshidentity/readiness, ONE detached launch; no relaunch on
control timeout. P4 ONE WS/max2inputs/checksequence145000.000ms +cleanup12000.000ms/
hard180000.000ms/turn60000.000ms; conditional ONE fresh WS/max8/fullsequence
700000.000ms +cleanup12000.000ms/hard720000.000ms, original barge workload. P5
private evidence/report/current owned receipt/validated stop-not-run argv.

Primary owns existing plan/CHECK/CURRENT/canonicalprivatehandoff/protectedpins and
phase release. One product writer at a time owns Tagduplex/diagnostics/logging
copies and direct caller/tests. One operator owns bounded framework source reads;
later staging/runtime assigned only after exact scope release. Private control
helpers separate from product; no child delegation or required review panel.
Preserve R2partial edits/history/otherplans; prior R2check consumed, full8unrun.
New R3 check/full8 counters0/0 are actual new human allowance, not reset R2budget.
No install/download/globalframeworkpatch/Mario/ASR/Git operation authorized.

## PROVENANCE-FIX-GPU4-R2 — final PARTIAL / BLOCKED category7, STOP

Mandatory offline gates Windows3.12.16=166PASS/Linuxisolated3.12.16=166PASS,
zero failures/errors/skips; private critical consumer38PASS on each. Candidate
61hashes/active8uploads verified, complete55source/12helper pins; fresh resident
Tag1.6.2 identity/readiness/warmup/qualifiedidlePASS before client test.
This does NOT establish functional fix success: actual live check FAILED.

ONE conditional controller exit5: ONE WS/TWO inputs, Greeting audio completed,
Turn2audio completed but natural_tool_proposal_not_seen. Zero client tool calls,
route operations/revision remain0. Native7admissions: Greetingstage0-turn0 owner
BOUND; Turn2internalstage0-turn1..6 allNULL despite current native latch bound.
Requests2..5 superseded_unreleased, request6superseded_muted, request7completed.
Final request raw145UTF8bytes SHAfff5e6269240da9819b735fe244bca27a830c7b0a8cb5ecb8bed429ac172c12a,
valid mario_skill/native parser accepted1; terminal pre_filter_count1,
post_filter_count0/published_count0, input_suppressedtrue, finalreasoninput_unbound.
Permanent routine logs and private terminal record AGREE. No parser/prompt/
ownership relaxation applied. Strict rejection is correct; R2 onset repair is
INSUFFICIENT for real sequential Turn2. Remaining first-loss location unproven.

Critical evidence: all7raw hashes intact and7terminal records retained; no
critical-event-budget truncation/drop flags. All7optional snapshots clipped.
Producer critical_trace_completetrue/footercountcriticalincomplete0 does NOT prove
required lifecycle completeness: both completed requests lack observed native
stage0_lifecycle stage_finished; strict consumer rejects them. Live gate also
had no closed-run footer within bounded drain; footer is present in later
collection,7admitted/finished/written,0failed/rejected. Do not compute cross-origin
latency from those observations or upgrade failed gate after collection.
Saved gate: bound provenanceFALSE/genuine resultflowFALSE/completecriticalFALSE,
all_new_requests_accountedFALSE/rawintegrityTRUE. Native internalcounter6 reflects
seven internal planned replies, NOT sixth user input; repeated-caption lineage
remains PARTIAL because optional snapshots are clipped.

Controller correctly emitted singlecheck_failed_no_full8. Actual exclusive
claims: singlecheck1/1USED, full8=0/1UNRUN/conditional authority not released;
NO retry/reconnect/extra model session. User's explicit failure STOP applies.
Category7 direct evidence: required ownership/tool/critical gates failed and
only authorized check allowance consumed; approved sequence cannot advance to
full8. Further corrective implementation/new runtime check requires actual user
direction; no generated approval, no automatic extension or assertion weakening.

P5 collection63files/1889946bytes independently hash/size verified into NEW private
data directory, scripts separate; includes raw/metadata/footer, private wire,
reports/audio, routine logs, source/loaded/readiness and claims. Complete retained
artifacts do not imply complete four-hop/native lifecycle/render/audibility.
No TimeoutError/traceback/frameworkabort in driver's bounded post-test log window;
no GPUfatal/OOM reason to stop the stack. Final fresh read-only ownership/source/
health check exit0 at04:40:30.493Z confirms SAME taskGPU4services persistent,
source55 valid, singlecheckclaimtrue/full8claimfalse, GPUused53247MiB/free19625MiB.
Stop argv validated against current owned receipt groups and retained PRIVATE,
NOT RUN; helper must revalidate at any later execution. GPU3/protected/shared
services untouched; no package/model download/install/Mario/ASR/Git operation.

Authoritative local evidence: provenance-fix-gpu4-r2-received-data-1feea63fd5/
collection-manifest.json, singlecheck/report.json, evidence/singlecheck-critical-gates.json,
private-tool-capture/request-07.json +raw and capture-status.json. Primary
runtime-evidence-summary.json and final_status-503f7e2990.stdout retain final
state/identities/stop-not-run argv. Canonical private handoff pointer now R2runtime;
old R1runtime is stopped/historical. Preserve all partial edits/other plans.

## PROVENANCE-FIX-GPU4-R2 — actual user approval (historical approval/execution below)

### P3 fresh activation/readiness PASS; one-shot live controller invoked

Same detached startup controller reached PHASE1_READY_PERSISTENT after bounded
observation (20responses), no relaunch. Primary fresh Gate1 verifier exit0:
source55/helper12, selected isolatedPython3.12.16, required native modules freshly
executed by an actual native owner and gateway entrypoint/realtime/logger source
attested; exact receipt PID/start/boot/token/path/hash checks. Warmup ready,
TRTloadtrue/buildfalse, qualified_idle_ms60306.321, targetGPU4free19701MiB.
No inference/ASR/browser request used merely to establish missing sourceidentity.

Existing one-shot conditional-attempts controller invoked ONCE after gatePASS.
Its exclusive claims govern actual test consumption; counters were0/0 before
invocation, not asserted current while command runs. Required three two-input
runtime gates and conditional full8/barge outcome are PENDING. Same stack is
persistent; no automatic retry/stop or protected resource action. Complete
four-hop correlation, nativeGPUcancellation and audibility remain unverified.
Evidence: primary activation_gate-fac59d1307.stdout; remote evidence/
activation-gate-primary.json and phase1-ready.json; final startup observation.

### P3 actual partial effects reconciled; ONE fresh launch under observation

Runtime operator verified old R1 boot/PID/start/token/executed-source receipts,
SIGTERM stopped only task-owned groups: remaining0/listeners0. Activation preview
all eight remote-before hashes matched approved baseline; canonical upload8/
verify8 exit0. Local payload-generation quoting then failed before finalizer
RPC; missing-payload invocation also failed locally before remote effects.
This ordinary pre-live control error consumed NO launch/live allowance.
Operator retained8private files/46992bytes; primary independently hash/size
verified all eight. Old R1 stack is now STOPPED, not persistent/current.

Primary corrected only local payload creation, preserved all primary-payload
fields except exact actual stop-postreceipt. Finalizer RPC exit0: full55active
source/12helpers and mandatory offline gates checked; capture options/runtime
flags and selected-isolated-venv conditional bootstrap finalized. Source-pins
SHA348e7669c331df0aa48f3cfddd1eb93817dae969c9583084ff97576760412ba2.
Compatible two-TRT-plan preparation exit0, no compiler-cache reuse. ONE detached
launch exit0; same controller now under finite observation, NEVER relaunch on
SSH/control timeout. Fresh resident identity/readiness NOT YET PROVEN; no check
or full8 claims/attempts issued. Primary now owns runtime execution/collection
as prior operator returned; file ownership sequential, no duplicate operator.

Actual receipts: runtime-bc3c940fa6/execution-receipt.json and retained-data-
f2b2b3322f/hash-manifest.json; primary finalize_activation-63034c07a5;
prep commands/prepare-cache-9c1f0e1686 and launch-detached-632ed51221.
No protected/GPU3/GPU5/Mario/ASR/package/model operations or source/prompt/parser
changes added. Next: same startup controller READY/BLOCKED; fresh Gate1 verifier
before conditional one-shot controller. No generated flag is human approval.

### P2 mandatory offline PASS; P3 released under unchanged actual approval

Windows3.12.16 full focused166PASS/0failure/error/skip. IsolatedLinux3.12.16
same166PASS/0failure/error/skip, compile8, actual native projection framework
real_vllm_omni=true; candidate modules including test dependencies loaded beneath
new staged root,61source hashes checked before/after. Canonical upload61/verify61
exit0; no active-source replacement or services touched in P2. Linux NumPy2.3.5
versus Windows2.5.5 disclosed; aiohttp3.14.5/websockets17.4 match; no install.
Positive POSIX diagnostic persistence branches executed in this union.

Critical private consumer: final producer .run-02..24 sibling and footer exact
inventory/run/native-session identities reconciled by primary. Windows-control
3.14.7 focused38PASS and isolatedLinux3.12.16 same38PASS/0skips, including oldR1
unbound/incomplete rejection. No fixture/raw normalization, no driver-exit-only
advance, bounded5000.000ms writer drain; complete critical trace distinct from
optional snapshot loss/full four-hop completeness. Runtime release remainedfalse
during offline preparation. Source/prompt/parser pins independently unchanged.

Ordinary control correction: initial preview wrapper dynamic import lacked
sys.modules registration; failed locally before SSH/manifest/upload. Primary
registered canonical module, py_compilePASS, preview61/no conflictsPASS. Remote
prepare29files executed ONCE, never repeated. Candidate upload/verify and Linux
gates then passed as above. No high-risk/safety/acceptance expansion.

Primary releases ONLY existing approved P3 and its conditional P4: exact R1
receipt-safe stop BEFORE active source replacement; canonical eight-file upload/
verify; complete55source inventory (baseline54 plus new scoped test),12helper
pins; isolated conditional bootstrap and capture options; exactlytwo compatible
TRTplans/fresh compiler caches; ONE detachedGPU4launch then finiteobservation,
fresh resident source identity/readiness BEFORE ONE two-input check. Full8 only
if all actual three runtime gates pass cleanly; sameprocesses, ONE freshWS,
original bounds, no retry. If any miss, collect trace/stop advancement/report.
No GPU3/resident/shared/Mario/ASR/install/download/Git scope. Leave newstack
persistent unless failure requires safe owned stop. Attempts currently0/0.

Receipts: private prep commands/offline-054fe91b28; primary staging-upload.log,
staging-verify.log, linux_tooling-33e96efe54.stdout; remote offline-linux/receipt.json,
offline-tooling/receipt.json. Initial preview error/preparation29 preserved in
provenance-fix-gpu4-r2-p2-execution-ce4d7a4f8a/execution-receipt.json. Primary
activation payload/finalizer are local-only, require actual old-stop postreceipt
and verify all offline/hash gates again before any runtime flags become true.

### P1 final Windows gate PASS; P2 candidate selection frozen

Final scoped lifetime correction: process-wide inventory, exact plugin/fence
session owner; first new capture leaf plus generated .run-02..24 sibling leaves.
Close queues only that session's immutable footer after its finite request writes.
Shared24requests across sessions/plugins, at most24runs; payload bound2088960bytes
<2MiB, footer enforced1024bytes (normal750/stress902). No current-latch repair,
parser/prompt/ingress change in this correction. Closed footer certifies ONLY
admitted_before_close; inventory_complete=false, never whole-launch coverage.

Windows-test/Windows/CPython3.12.16 final union166PASS/0failure/error/skip,
exit0: diagnostics38/nativecorrelation29/roundtrip11/loggingcontract9/boundaries25/
directreadonly27/ingress27. Original planner ->close ->second session RED/GREEN.
Three correction files py_compile exit0; prior unchanged-file syntax evidence
retained. Positive POSIX persistence branches remain required Linux work.
Primary independently verified parser whole-file +six prompt/template AST pins,
both logging helpers identical, and all final correction receipt hashes.

Finalized61file staged selection/eight changed files/seven test modules/expected
166tests/0skips/hash inventory. Private critical consumer still under its assigned
owner: final directory/footer/API reconciliation and prepared-manifest rebuild
required before remote preparation. No remote writes/upload/Linux product test/
restart/liveattempt performed here; new attempt counters remain0/0.
Evidence: provenance-fix-gpu4-r2-capture-wGXnDz/{final-receipt.json,
producer-contract.json}; provenance-fix-gpu4-r2-primary/{final-contract-review.json,
finalize_candidate.py}; private prep offline-selection.json. No new human approval
inferred from automated completion; original actual R2 approval governs.

### P1 source fix / Windows initial gate; ordinary lifetime correction pending

CODE/CHECK-CONFIRMED first loss: Live `_ingest_audio` sent soft onset before
its VAD recognized a candidate; samples could exceed native Tag0.012floor while
still forwarded under null/previous owner. Tag correctly retained mixed/unbound
voiced provenance in preroll/utterance/reservation/planning/admission/recovery.
Source fix holds potentially native-voiced samples at existing pre-send boundary
until real gateway input allocation and existing native metadata/ACK barrier.
Conservative peak check covers320/512framing. No classifier/DSP/identity allocation/
parser/prompts/rejection relaxation. Rejected candidates keep prior ownership;
32000sample cap/fail-closed cleanup intact.

Pinned original fixtures offline source proof: first affected gateway16k ranges
[1920,2240) greeting /[2240,2560) Turn2, sample_rate_hz16000, integer source
coordinates, consumed_samples0. Baseline unbound admission/parsed1/filtered0/no
bridge; corrected bound all hops/parsed1/retained1/bridge1. This is NOT a newly
observed historical runtime trace; Windows production resampler used interpolation
fallback (SciPy absent). Native counter6/repeated fragments remain speculative/
recovery request sequencing, not sixth user input or full historicaldup proof.

Windows-test CPython3.12.16 initial full focused155PASS/0fail/error/skip, compile8
exit0. Union: diagnostics27/nativecorrelation29/roundtrip11/loggingcontract9/
boundaries25/directreadonly27/ingress27. Separate2400snapshot/9200critical/
650selection/1800terminal byte lanes, coalescing/explicitcriticaloverflow, routine
owner presence/pre-post counts/publicationreason with dualclock/domain/origin and
explicit unbound four-hop IDs; logging copies identical, raw remains private.
155PASS is provisional, not final gate for later source corrections.

Primary review found same-process two-session capture defect: first sessionclose
closes plugin-wide CaptureRun permanently. Necessary ordinary correction assigned
one product owner ONLY diagnostics/lifecycle/test scope: distinct closed-run-safe
session captures, GLOBAL24requests/<2MiB retained, real identity and writer owners.
No functional ingress/parser/prompt change. Final Windows union/hash must rerun
before staging. Separate tooling owner integrates private fail-closed critical
adapter and failure-trace controller; no SSH/product edits. Primary owns modified
private Linux helper post-test candidate-loaded modules +actual native-framework
assertion. Mandatory Linux and runtime gates remain UNRELEASED; attempts0/0.

Evidence: provenance-r2-product-q7m4/{final-receipt.json,source-proof.json,
full-focused-final.log}; primary static staging candidates61files UNFINALIZED.
New unrelated untracked documentation PNG preserved, not inspected/transferred.

### Independent private preparation accepted provisionally (no runtime release)

Operator preparation only: Windows-control3.14.7 compiled18helpers/18private
helper testsPASS; isolatedLinux3.12.16 in-memory syntax18PASS, zero remote writes/
product tests/uploads/GPUqueries/serviceops/liveattempts. Canonical source-sync
supports NEW task-private staged candidate for required Linux CPU gate while old
active source/stop receipt stays intact; only after both offline passes stop old
owned stack, upload active target, finalize source/capture integration and launch.
Reviewed caps: check145000.000ms sequence/12000.000ms cleanup/180000.000ms hard;
full700000.000ms sequence/12000.000ms cleanup/720000.000ms hard; turns60000.000ms.
Critical-schema adapter deliberately fail-closed/unintegrated. Primary review
requires two-session capture lifetime on SAME processes, failure-path trace
collection, actual candidate-loaded modules, and complete source pins before
release. Product owner result pending. No readiness or new test pass inferred.
Private preparation provenance-fix-gpu4-r2-prep; primary integration-review.txt
records concrete follow-ups. This changes no state/approval/attempt counter.



Actual human directs targeted provenance-source fix and permanent diagnostics,
offline-first mandatory full focused Windows +isolatedLinux Python3.12.16 gate,
verified hashes, then task-ownedGPU4restart and ONE Greeting/Turn2check. Only if
that check cleanly proves bound admitted ownership, end-to-end valid mario_skill,
and complete critical parser/ownership/terminal capture, immediately run ONE
fresh full8turn+barge acceptance on SAME running stack. No automatic retry after
any gate miss/failure. GPU3/resident/shared services untouched; leave taskGPU4
persistent unless failure requires safe stop. Prior R1allowance remains consumed.
This is actual new human approval, not generated state/child-notification consent.

Design B: trace exact first loss through real buffer/reservation/planning/
admission/recovery before editing; preserve verified provenance at its source,
never copy current latch onto unknown input. Parser/prompts/stale/mixed rejection
are explicit exclusions. Bounded private diagnostics reserve/separate critical
admission/lifecycle/parser/ownership/publication from token/caption capacity;
critical-path bounds and fail-closed incompleteness explicit. Routine metadata
logs expose owner presence, pre/post counts and final reason, with inspected
allowlists/consumers, dualclock_ms/domain/origin, no raw payloads or new framework.

One product owner writes duplex/diagnostics/logging contract plus directly
necessary callers/tests, never tools.py parser or prompts. Same owner writes
both identical product logging helpers if shared contract changes. Primary owns
canonical plan/CHECK/CURRENT/privatehandoff/review. One operator owns private
preparation, canonical excluded source-sync and later authorized Linux/runtime
execution ONLY when primary releases its gate; children do not delegate.

P1 trace/RED/fix/regressions +Windows3.12.16 full focused union/compile/hash.
P2 canonical source-sync +isolatedLinux3.12.16 full focused union/compile/hash,
no model/service effects before mandatory offline gate. Preserve current stack
and old executed-source evidence while preparing test/activation strategy.
P3 only after100percent offlinePASS, receipt-safe taskGPU4activation +fresh
identity/readiness and ONE bounded2inputcheck (1WS/<=2inputs/<=60000.000ms each,
<=180000.000ms overallincludingcleanup/no reconnect). Gate on all three actual
runtime criteria, not only driver exit0. P4 strictly conditional ONE fresh
8turn+barge scenario on same stack; preserve existing scenario's bounded phases
and caps, at most1newWS/8inputs, no retry. Keep private raw/audio artifacts and
incomplete native IDs explicit; record exact caps before releasing execution.
P5 collect/report code drop point/diff/checks/live results/current owned stack/
validated stop-not-run argv. Any miss stops live advancement immediately.
No install/download/Mario/ASR expansion/dualGPU/protectedoperation/Git delivery.
Canonical correction boundaries/seven material categories apply; this does not
require another approval between unchanged approved phases.


## TURN2-CAPTURE-GPU4-R1 — final PARTIAL; STOP / category7

The actual single allowance is consumed: ONE WebSocket / TWO speech inputs,
repro exit5 `natural_tool_proposal_not_seen`. No reconnect/retry/fix/full8turn/
barge/GPU3 work. Earlier pending/UNUSED checkpoints below are historical.
Required runtime parser/filter/publication observations are missing; diagnostic
acceptance is NOT DONE. Actual user requires confirmation before a fix/new test.

- Activation/readiness PASS: original controller only,54pins verified, fresh
  Native/Gateway interpreter/Tag1.6.2/executed duplex/tools/diagnostic hashes,
  owned loopback listeners, TRT LOAD/noBUILD,3initial warmups and qualified
  realtime completion, qualified idle60089.346ms. Isolated Linux CPython3.12.16.
- Greeting/Turn2: completed PCM16 audio405120/80640bytes,202560/40320samples at
  24000Hz,85/18chunks; received-source ranges[0,202560)/[0,40320),
  consumed_samples0. Genuine calls0/results0; RouteSession cleanup pending0.
  Last-input-frame-send to first audio receipt807.279/167.650ms; first-input-
  frame-send to response.done3241.472/7289.877ms, same client monotonic origin.
  Not render/audibility/semantic proof. Budget unconfigured/fulltrace incomplete.
  Bounded logs0TimeoutError/0abortlines/0tracebacks. GPU4 sampled peak53247MiB,
  minfree19625MiB/112samples/queryerrors0; true peak unverified.
- CollectionSSH exit0,49files/2098719bytes. Primary independently verified all49
  sizes/hashes,54inventory hash and three actually loaded diagnostic modules.
  Data was not executed; isolated consumers/scripts separated. Footer7admitted/
  7finished/7written/0failed, but5incomplete (`event_bound`). All7raw intact.
  Request07raw146bytes SHA256
  `baf0265b21996957621d8b575e754db5fd112a5510437e62e6c3e9286cc1024a`.
  Per-token raw/caption events exhausted12000eventbytes before critical events.
- RUNTIME-CONFIRMED normalized native tools equal normalized gateway schemas:
  switch_script +direct read-only mario_skill. Schema SHA256
  `79015e14d0f62ccf7c546173b3f713a56dc7f96593b2e0ded18509c7266c841a`.
  Captured raw has complete Hermes-wrapped registered call. A(registration) and
  B(no emitted tool call) excluded for this captured request; no malformedJSON.
- RUNTIME-CONFIRMED admission: request_input_correlation=true, request owner
  null despite valid current Turn2latch. All7admissions unbound. Pinned source
  assigns provenance before admission; no later repair from current latch.
  CODE/CHECK-CONFIRMED offline original-method reconstruction: actual parser
  accepts1candidate, `_announce` marks input_suppressed, finish parses1 but
  publishes/registers0. This is NOT a saved runtime parser observation.
  Native log1533 completed tool_parse/count0 remains post-filter. Supported
  mechanism is unbound provenance/strict owner suppression; exact live pre-filter
  count/cache/finalflags and FIRST provenance-loss location remain UNPROVEN.
- Three bounded source-only SSH reads exit0 traced buffer reservation -> runner
  -> AppendAttempt -> model channel -> planner. Inspected path forwards payload;
  no evidence justifies blaming framework normalization/global patch. No product
  imports/model/GPU/service operations in these reads. Windows-test3.12.16
  reconstruction exit0; private syntax checks PASS. Initial receipt inspector
  wrongly assumed dict versus list, corrected read-only; no product effects.
- Current client acknowledgment has two language fragments, not historical
  identical-Chinese repetition. Request06(turn5) and07(turn6) raw/captions hold
  respective fragments once;06later superseded/muted,07completed. Wire130-138/
  161has both under one public response. Supports premature-reply/recovery stream
  composition, not duplication inside request07raw. Exact native-request/public-
  response binding/retraction trace incomplete; historical cause NOT proved.
  stage0-turn6 is native counter0..6/seventh request, not sixth client input.

Category7: critical runtime observations evicted and1/1live allowance consumed;
complete capture cannot be recovered within current bounds. Proposed NOTAPPLIED:
fix first loss of verified voiced-input provenance in buffer/reservation/planning;
never relabel unknown/mixed/stale input from current latch. Exact edit site needs
bounded offline tracing/regression. Also reserve bounded critical parser/owner/
terminal events separately from token snapshots, keeping total byte caps.
No parser/prompt weakening, functional edit or new attempt authorized here.

Task-owned GPU4 services remain persistent/noexpiry; identity verified at
2026-12-10T02:37:39.887Z. Private handoff turn2_capture_scope.runtime owns current
PID/start/GPU/listeners and exact receipt-validating stop-owned argv NOTRUN.
Capacity one session, not four-user qualification. No active child/Git mutation/
cleanup; other plans/history preserved. STOP for actual human confirmation.

Private evidence: turn2-capture-r1-received-data-k_3n44dn/{collection-manifest.json,
collection-current-state.json,repro/report.json,repro/wire-private.jsonl,
private-tool-capture/request-07.json,request-07.raw.txt,capture-status.json}.
Parent source/check reconstruction and integrity receipts in
turn2-capture-primary-r1/{reconstructed-state-result.json,
parent-evidence-verification.json,read-provenance-*.command.json,
read-append-owner-transfer.command.json}. Raw/audio/connection values stay private.

### Capture activation progress — 2026-12-10 (supersedes preparation-only checkpoints below)

- P1 diagnostic implementation complete: `tools.py`, `duplex.py`, new
  `tool_diagnostics.py`, two directly affected AST fixtures and new diagnostic
  tests. Windows-test CPython3.12.16: 22 new tests and final union117 PASS;
  six-file compile PASS; 505 bounded baseline/observer parser-parity cases PASS.
  No functional parser, ownership, prompt or deadline changes.
- Authorized old task-owned GPU4 stack stop exit0: receipt-validated SIGTERM,
  remaining owned members0, isolated listeners0. Historical Native64983 and
  Gateway89645 are no longer current. GPU3/resident/shared services untouched.
- Canonical source-sync selected6/conflicts0/upload6/verify6 plus independent
  verify6 exit0; mandatory control/doc/private/env/model exclusions retained.
  Linux isolated Tag1.6.2 CPython3.12.16 on Linux5.15: compile6 exit0, union117
  PASS in21350.000ms, actual installed native-framework selection verified.
  NumPy2.3.5 versus shared Windows2.5.5 disclosed; aiohttp3.14.5 and websockets17.4.
  No dependency install or model sessions during offline verification.
- Final source inventory54, SHA256
  `deee5088eb55bd2e5243b37b2f26ea02abb1703675498324db902ad5f55848ba`;
  diagnostic env/required modules finalized; task-conditional bootstrap installed
  only in selected isolated venv. Compatible2TRT plans only; fresh compiler caches.
  Initial finalization used an empty template and failed its identity assertion
  before any launch; corrected from retained baseline, verified all unchanged
  sources, finalized54 successfully. No acceptance assertion weakened.
- ONE detached controller launch exit0 at2026-12-10T02:23:57Z. Latest finite
  observation: controller_running, readiness pending. No duplicate launch.
  Startup observation <=1800000.000ms, not a service lease. Launch-command success
  alone is NOT activation or readiness proof. New Native/Gateway identity pending.
- Primary owns canonical records/private handoff; one server operator now owns
  observation, fresh identity/readiness, then the ONE bounded two-input attempt
  and private collection. Attempt UNUSED at this checkpoint. Raw artifacts stay
  private; no functional fix, retries/full8turn/barge or GPU3 work authorized.
- Private evidence: `turn2-capture-primary-r1/linux-offline.*`,
  `finalize-activation-v2.*`, `source-sync.json`; operator commands include
  `stop-current-5b93be72ab`, `launch-detached-f893f21008`, `observe-5a892e572b`.
  No commit/push/reset/stash/cleanup; earlier evidence and other plans preserved.

### Prior read-only diagnosis reconciled before capture

The actual read-only request was fulfilled without code/record/privateartifact edits, parserexecution, servicecalls or model/GPUoperations. SelectedSSH/stdlibrary source/artifact reads exit0. Sourcehashes5/5 matched local; retained loadedmodulepins bind actual Tagduplex/tools and gatewayadapter. Gateway acceptedwireline2 has exact2tools/auto/directreadonly and gatewaylog15has_tools=true; adapter->native outbound payload/nativeactive normalizedtoolstate not captured. Bridge has no separatetool-schemaregistrationhop.

Exact public Turn2transcript at retainedwireline81 is `让我查一下。
让我查一下。
`; this is POSTSTRIP, not raw. Native log1531 tool_parsecompleted/count0 is post-cache/post-ownershipfilter. Pinned duplex1744-1746+tools52-53 prove literal `<tool_call>` existed in raw, but neither exactpayload nor rejection/suppression state was persisted. No definitive parser-versus-ownerclassification available from historicalevidence. SOPHON_DEBUG_DIR absent; debugdump would receive a_text ratherthanraw anyway. Historicalstage0-turn6 is a nativeinternalrequest suffix, not userturn6. OldWSclosed at log33/35, so remaining6cannotresume in thatclosedWS. Freshownedprocessidentity read via /proc stat only still matched Native64983/Gateway89645; no runtimechanges.

## TURN2-CAPTURE-GPU4-R1 — actual approval / IN_PROGRESS

Private operator preparation DONE, not activation: new exclusive taskroot t2cap-r1; reused6runtimehelpers, copiedONLY2pinnedTRTplans/read-onlytokenizeralias, freshcompiler/autotunepaths, filesystemguardsprotect oldevidence/model/venv. Windows-control3.14.7 syntax14privatefiles exit0; isolatedLinux3.12.16 syntax6 exit0, twofixture/twoinput validation exit0/0sessions. No stop/start/restart/inference/GPUquery/.pthinstallation/productupload. Primary reviewed lifecycle/ownedSIGTERM/detachedclaim/sourcereceipts and bounded2inputdriver. Captureoptions/sourcepins remain explicitly UNFINALIZED until productversion passes.

Primary resolved pendingIPCfact via boundedsource-onlySSHreads exit0: installed vllm/utils/network_utils.py157-159 returns `ipc://{base_rpc_path}/{uuid4()}`; vllm/envs.py713-714 defaultsbase totempfile.gettempdir; relevant stage startup/sharedmemory consumers add no pathnamesuffix. Complete generatedsuffix37bytes (slash+UUID36), preparedTMPDIR51bytes =>88pathnamebytes <=107. No GPU/model calls. Private sampler already retains rawclockreadingsinternally and emits sample_started_mono_ms; attempted redundantcorrection stopped on uniquematchassertion before modifyinghelper. Originalhelperhash remains unchanged. Privatecontrolmocksuccess+timeoutexitreceipt consumerchecks2PASS with zeroSSH; sourcepreviewexclusion/traversalnegativechecks2PASS/zeroSSH.


Primary privatecontrol helper prepared independently (outside product/operatorfile scopes): windows-control CPython3.14.7, `-I -m py_compile` exit0, safe `--help` exit0;3invalidargument rejectionchecksPASS/exit2, stdoutempty and zeroSSHcalls. Helper uses pinnedalias resolution, strictSSH/no forwarding/multiplexing, explicitexistingisolatedinterpreter, finitecommandtimeouts and private stdout/stderr/exitreceipts. No sourceupload, stop/restart or liveattempt yet at this checkpoint.


Actual human explicitly approved minimal request-scoped diagnostic capture and ONE bounded Greeting -> Turn2 reproduction on GPU4. GPU3 unallocated, resident services untouched; only task-owned GPU4 Tag1.6.2 restart as needed. No parser/ownership/prompt fix or full8turn/barge acceptance until another confirmation. This lifts the previous read-only restriction for THIS capture scope only.

Design B (diagnostic state/lifetime only; public semantics unchanged): default-OFF opt-in task-private capture, limited to negotiated client-tool requests and bounded requests/events/raw bytes. Capture native normalizedtools/schemahash; exact stage0raw before stripping, explicit truncation/incompleteness; parser candidate/rejection reasons, pre-filtercount/cache-use; input owner/suppression/supersession; publicationdecision; stage/text provenance to explain duplicate acknowledgment and internal stage0-turn6 without equating native request-turn IDs with userturn2. No routine rawlogs/fullprompt/history/audio dump. Preserve parser return/UUID behavior, strictrejects, ordering, ownership/deadlines/prompts. Report unknownIDs and incompletecapture honestly; UTC+monotonic_ms/domain/origin and integer samplecontracts apply. Capture errors must not alter product behavior.

Owners: sophon-python-dev alone writes Tag diagnostics/directlyaffectedtests. Primary alone owns canonicalrecords/handoff and private runtimehelpers/SSH. Initial product scope tools.py, duplex.py, optionalsmallcapturemodule and focused live/tests. No framework/global/protectedruntime edits or Mario inspection.

Continuous authorized phases: P1 implementation +focusedWindows3.12 RED/GREEN/compile; P2 mandatory-exclusion preview/reconcile/upload/verify +isolatedLinux3.12 regression; P3 receipt-safeSIGTERM existingtaskGPU4stack/postchecks, freshisolatedlaunch with newsourcepins/captureconfig/newrunroot/compatibleTRT/freshcompilerpaths/GPU4only/loopback/persistentlifecycle, freshloadedidentity/readiness beforelive; P4 ONEWS/existingGreeting+Turn2fixtures/<=2speechinputs/<=60000.000ms observationeach/<=180000.000ms overallincludingcleanup/no reconnect orretry. Use unchanged strictdirectreadonlycontract; collect evidence/reportcause/smallestfix then STOP for userconfirmation. Keep taskstackactive aftertest unlessfatalGPU/OOM/unrecoverablehang; preserve historicalevidence. No functionalfix/full8turn/barge/dualGPU/package-or-modeldownload/unownedoperations.

Acceptance: diagnostic defaultoff/noeffects; unchangedparser/ownerbehavior; boundedprivate artifacts and correctobservabilityfields; actual freshprocessidentity; exactraw/candidates/filterdecision or explicitlimitation; definitivecause only ifproven. Notreproduced/inconclusive grants no extraattempt. OriginalRound1PARTIAL/priorACKfix retained.

## ACK-FIX-GPU45-R1 final round result — PARTIAL/exit5; GPU4 KEEP ALIVE

- ONE live WS,2speechinputs sent, driverexit5 (`natural_tool_proposal_not_seen`). Turn1PASS_AUDIO_COMPLETED; turn2FAIL required tool criterion despite explicit completed/nonempty PCM response.6remaining inputs UNRUN;0genuine tool calls,0accepted tool results, barge-inUNRUN. No reconnect or second round. This is not eight-turn/S1B qualification.
- Exercised strict ingress proceeded to audio instead of the historical ACK timeout. Source/installed-framework regressions plus actual new-code live audio support the targeted correction; adapter-native ACK packets were not separately captured. No generic fallback or deadline change. Client wire has2speech_started/2response.done/38audiochunks and no function proposal; metadata confirms direct-readonly policy, tool_choiceauto,2expected tools, debugmode.
- Post-boundary metadata-only native inspection: `tool_parse` terminal completed/count0 for one released native request; no `tool_call` publication observed. Why zero valid calls were parsed is UNPROVEN (model output/schema/parser versus causal ownership details require targeted evidence). Do not equate absence of a public proposal with proof that the model never emitted any tool-like syntax. Speculative local-invalidation/drop records are retained, not nativeGPUcancel proof. No new model sessions for analysis.
- Received audio: turn1=97920bytes/48960samples/21chunks; turn2=76800bytes/38400samples/17chunks; bothPCM16/24000Hz. Half-open output sample ranges[0,48960)/[0,38400), received-not-rendered domain, consumed_samples0. Latency durations from same-origin unrounded monotonic readings: input_last_sample_send_to_first_audio_received_ms **428.749 / 193.758**; input_first_sample_send_to_response_done_ms **1932.778 / 7279.767**; approved energy-boundary-frame-send to first receipt **1129.131 / 993.742ms**. Energy anchor is not linguistic speech-end truth; client receipt is not render/audibility. No configured latency budget, four-hop trace incomplete/nativegeneration-delivery/releaseunknown.
- Bounded post-round logs:0TimeoutError,0framework-abortlines,0tracebacks,0ownership-timeoutphrase matches. This is the inspected owned log window, not proof every backend path or barge/cancel was exercised. Sampled GPU4peak53245MiB/minfree19627MiB;110samples/queryerrors0/maxsamplinggap591.553ms. True peak unverified; no memory-pressure failure observed.
- Fresh postrun ownership validates active Native/Bridgeleader64983 and Gatewayleader89645 with ownedmembers/receipts; same loopback routes, services retained. Manual SIGTERM command saved to private `manual-stop-NOT-RUN.txt`, helper hash pinned and syntaxvalid; validation of current receipts performed, **stop command NOT EXECUTED** and must revalidate at later use. GPU5notallocated; no protected probes/operations. No active implementation/review child remains.
- Read-only review: no introduced correctness finding in2file change, checked relevant retained native projector/serializer source; tests/SSH not rerun by reviewer. Windows fake is contract coverage only; real Linux module selection explicitly verified. Concurrent external HEAD advance to `dbb465e` included the product/test changes; this primary/reviewer issued NOcommit/push. Current2rawsource hashes still match transferred/tested/attested versions; no overwrite/reset of external commit.
- Primary disposition BLOCKED/category7 for original functional acceptance: finite round consumed with zero valid call; smallest next step is a scoped zero-call diagnosis and applicable next-trial decision, not fake execution, timeout increase or blind retry. Actual new human question "try gpu3 + gpu 4?" acknowledged; clarification requested for split one-instance versus independent-replica meaning. No GPU3 allocation or GPU4stop/restart/newlive traffic performed for that question yet.
- Evidence: localprivate `tag162-ack-fix-gpu45-r1/{phase4-live.command.json,phase4-live.stdout,live-safe-summary.json,inspect-round-failure.stdout,inspect-tool-lifecycle.stdout,manual-stop-NOT-RUN.txt}`; remote round1report/rawpayloads/audio remain in task-owned private run. Existing canonical private handoff `gpu3-gate2-planner-r1/round1-handoff.json` has new `latest_continuation`, preserving prior GPU3STOPPED/teardown fields as historical, not currentGPU4state.

## ACK-FIX-GPU45-R1 - APPROVED / IN_PROGRESS (2026-12-09)

Actual user approval recorded: user directed fixing the CODE-CONFIRMED ownership ACK bug, deploying isolated Tag 1.6.2 on verified idle GPU 4/5, and continuing offline + automated live tests ("continue"). Starting P1 (RED/GREEN product fix + local Windows-test 3.12.16 regression) -> P2 (mandatory-exclusion source sync + Linux-test 3.12.16 real `vllm_omni` projection regression) -> P3 (target-only GPU 4/5 check, isolated 16K deployment + Gate 1 fresh-process identity/readiness) -> P4 (bounded Gate 2 Round 1 live test, keep-alive + validated-not-run stop command). Protected resident Tag 1.5.0/8780/8781/MPS/other GPUs strictly untouched.

### Actual continuation evidence — P1/P2/P3, live outcome pending

- Primary is the sole product/test and canonical-record writer; separate read-only reviewer assigned only the two-file delta. Pre-existing workflow/skill/records retained, no Git commit/push/reset/stash/cleanup.
- Changed product: `tag/plugin/sophon_realtime/duplex.py` emits typed `SessionUpdated(event_id=<initiating request ID>, session=realtime_session_payload(...))` via existing `emit_events` after the unchanged append-tail barrier and successful buffer latch. Existing dictionary-only test sinks retain their path. No framework source files changed; strict adapter and deadlines unchanged.
- New tests in `live/tests/test_s1b_native_roundtrip.py`: projected ID-loss witness, strict receipt acceptance for initial null owner and named owner, ordinary/generic projected echo rejection, append-tail failure and stale-owner rejection. Windows uses a contract fake (not framework/runtime proof); selected isolated Linux environment imports actual installed `SessionEmitter`/projector/typed serializer (`harness_real_vllm_omni=true`). Manager identity bind and transport are controlled in-memory boundaries, not an actual network/engine actor test.
- Windows-test CPython3.12.16 with numpy2.5.5/aiohttp3.14.5/websockets17.4 verified. Baseline58PASS after correcting invocation (`PYTHONPATH=.;live/tests` on Windows); initial package-style invocation had2 import errors, POSIX separator retry had3 import errors. RED new4tests:2PASS/2ERROR (ownership timeout reproduced); GREEN focused62PASS/exit0, direct-readonly27PASS/exit0; `-m py_compile`2files exit0. No assertions removed to pass. Rejected oversized shell commands had parsing errors before edits, then split heredocs succeeded.
- Source-sync full preview exit2 exposed9 conflicts/56adds. Only the2 intended files were selected in a scoped manifest; other7conflicts/additions untouched. Required root exclusions enforced by helper; upload2/verify2 exit0 and separate verify2 exit0. Local source authoritative; remote product pre-fix pin reconciled with retained diagnosis and unchanged roundtrip fixture.
- Linux first check used wrong test-root path and exited1 (no model/service launched by that command). Corrected source root from binding: CPython3.12.16, isolated Tag1.6.2 venv (private path retained); actual framework imports true, compile2 exit0, focused62PASS/exit0. The general configured linux-test interpreter remains separate; this run deliberately uses the selected isolated Tag1.6.2 environment where the native framework is installed.
- GPU4/GPU5-only preflight: same RTX PRO5000 Blackwell model,73415MiB total,3MiB used/72869free, no computeapps; dedicated ports free. Chose GPU4 only; GPU5 not allocated. Fresh caches +2hash-pinned TRT plan files reused, zero historical compiler-cache reuse; model/shared historical roots protected. Task-private6helpers compiled and6WAV/8input artifacts validated without live sessions. Added conditional task-run `.pth` only in existing isolated venv; protected venvs unchanged. No package/model download or dependency installation.
- Native launch control call timed out after580s; this was a control observation timeout, NOT model failure/restart. Existing owned controller/services continued. A bounded continuation observed the same launch (no second Native/Gateway) and qualified it. Native startup initial3/3completed; realtime2attempts/1completed; TRT LOAD/noBUILD; thinkerKV23744. Fresh PID/start-bound executed-source evidence includes updated duplex hash;52productpins verified; loopback Native/Bridge/Gateway listener ownership verified, health200/404/200 and WS route426 metadata. Ready GPU4used53171/free19701MiB. No GPU5 allocation, protected probes or protected operations.
- P4 ONE WS/up to8speechinputs now running through existing private Round1 driver after its fresh-identity preflight. No extra reconnect/retry budget. Result, actual live ACK/audio/tools/barge/latency and final active-service/stop-command verification remain pending; offline/startup success is not Gate2 qualification.
- Private continuation evidence: `%LOCALAPPDATA%/Sophon/evidence/tag162-ack-fix-gpu45-r1/`; remote task root and exact endpoints/receipts remain private. Canonical private handoff remains primary-owned, historical STOPPED/GPU3 evidence retained.

## Round1 ownership ACK diagnosis - DONE; CODE-CONFIRMED defect

Actual human request: "please continue help diagnose why we failed." Standalone read-only diagnosis completed; no product fix/restart/retest inferred. Stack remains stopped per retained teardown receipt, not a fresh service/GPU probe.

### Source-proven mechanism

- `adapters.py:108-125,384-404` sends an `evt_...` ownership request, then withholds associated PCM until exact initiating ID plus owner confirmation; deadline **15000.000 ms**.
- Tag `duplex.py:1997-2064` waits append-tail, latches the actual buffer and emits an internal dictionary carrying initiating ID and owner. Native `session/emitter.py:101-114` projects it; `realtime_events.py:771-772` constructs `SessionUpdated(session=...)` without forwarding `event_id`. Metadata is preserved by `realtime_session_payload:711-741`.
- `protocol/realtime/events.py:32-33,47-59,102-104,144-148` allocates a new `event_...` ID and serializes it; `protocol/duplex/events.py` re-exports the same typed class. The prefixes cannot match. `session/manager.py:332-349` binds session/epoch only; `entrypoints/duplex/serving.py:526-538` sends typed `to_realtime()` output, not the original dictionary.

**CODE-CONFIRMED** compatibility defect explaining the timeout; not captured-wire proof that the historical native ACK traversed this path. Startup warmup does not exercise strict input-owner metadata.

### Runtime evidence and coverage gap

- Settled Gateway log `received-audit-e9qyhxbx/.../logs/gateway-8782-v2.log:14-15,27-33`: session binding and client append -> `realtime.py:407,596` -> `adapters.py:119` ownership timeout. One traceback/two textual message appearances, not two established incidents. Driver exit5/PARTIAL; turn1 failed, turns2-8/tools/barge-in unrun.
- Pending owner and native request/ACK pair are unknown. Source/event ordering favors an initial null/unowned transaction, but this remains HYPOTHESIS; failing call was client ingress, not background idle feed. Only354 native-log bytes followed the boundary: accepted/open WebSocket plus HTTP200, no native ownership or audio-ingress receipt. No separately retained earlier receive-loop failure does not prove receive-loop health. Local driver `wire-private.jsonl` is absent; its client/Gateway capture would not by itself prove adapter/native traffic.
- `test_s1b_native_correlation.py:346-381` mocks emit as list append. `test_s1b_native_roundtrip.py:22-35` directly JSON-serializes the internal dictionary. `test_s1_input_ingress.py:35-39` supplies matching fake IDs; negatives correctly reject stale/generic echoes. These tests bypass the actual native projection boundary.

### Actual checks and next action

- Windows-control CPython3.14.7; selected isolated Linux source-reader CPython3.12.16. Four bounded strict-SSH source-only reads exited0 (`-I -B -S`); eleven source files retained with raw SHA256. One guessed manager location was absent; actual `session/manager.py` resolved from its context type reference. No product/framework imports, tests, install, model traffic, GPU queries or service operations.
- Product pins: local adapters/realtime/Tag-duplex **3/3 match** retained Round1 manifest. Projector/event-vocabulary historical reference hashes **2/2 match**. This is source reconciliation, not new loaded-runtime attestation.
- Private evidence: `tag162-ack-diagnosis-pr51dt9r/{code-findings.json,source-evidence-manifest.json,product-source-pin-comparison.json,source/}`. Existing canonical private `gpu3-gate2-planner-r1/round1-handoff.json` links diagnosis while preserving stopped-service fields. Read-only child completed; none active.
- Record validation: `git diff --check -- <existing plan> <existing CHECK> doc/check/CURRENT.md` exited0; Git emitted LF/CRLF working-copy advisories only. Insertion anchors were unique and historical/other-plan sections were retained.
- No product/test/skill edits or suite replay. Original qualification remains BLOCKED/category7; fix/retest UNRUN. Proposed next scope: targeted Tag/native receipt compatibility correction plus actual projection -> typed serialization -> strict-adapter regression, preserving latch/barrier, stale rejection and deadlines. Implementation/fresh activation/live retry requires applicable user direction; this analysis grants none.

## User-directed teardown - DONE; GPU3 released

Actual explicit user stop/release instruction executed with fresh boot/PID/start-tick/PGID/SID/kernel-token and executed-guard ownership validation. Helper/source-manifest hashes matched. Stop helper and SSH/controlexit0; SIGTERM only to owned Gateway4170348 and Native/Bridge4156667, failed Gateway4168273group empty/skipped, noSIGKILL. Final2026-12-09T09:00:59.989629UTC after1963.576ms observation: allownedgroup/sessionmembers(includingzombies)absent, ports9101/9801/8782no listeners, GPU3no computeapps/used0/free72872MiB. NoGPU reset/disable, MPSchange, protectedprobe/operation, sourceupload/newmodelsession, filesystemcleanup or restart. Env/config/cache/evidence retained; controlchildrenjoined. Private canonicalhandoff updated STOPPED; previouskeep-alive pointers below superseded byactualuserdirectionandcompletedstop.

Remote receipts/logs: Gate2/attempt2/teardown-20261209T090057Z-bc13479174, including stop.stdout; fresh validation receipt in attempt2/retry-ipc/receipts/explicit-stop-before-18cd7f6f3ff04ce8a8fbc42e3d7ca052.json. Local evidence tag162-gpu3-teardown-1w7m3s4c/{command.json,teardown.stdout}; primary independentlychecked postconditions, recorded gpu3-gate2-planner-r1/teardown-acceptance.json. Original Round1 PARTIAL/ownershipACK blocker unchanged, no retest or live qualification inferred.

Separate direct documentation deliverable: new .claude/skills/isolated-gpu-model-deploy/SKILL.md plus brief pointer in .claude/workflows/sophon-workflow.md. Seven operational sections cover isolation, fit/precision/fixtures, lifecycle/context, caches/Linux, readiness/ownership, Gate2limits, SIGTERM/handoff/anti-overhead. Corrects MiB/GiB baseline and distinguishes configured4GiB TRTworkspace from proposed16GiBtransient planningreserve; v2.0precision/fit explicitlyunverified. Local frontmatter/links/LF/content/unitchecks and4nonexecuted GitBash syntax examplesPASS; no runtime command from skill executed. NoGPU/offline suite or modeltest used for docs. Initial documentation checker selected wrong Windows bash/locale; rerun with explicit GitBash+UTF8passed. No unrelated source edits/commit/push.

## Actual user teardown instruction - cleanup IN_PROGRESS

Human now explicitly said "now help me stop tag 1.6.2 and then continue conclude the skill", followed by "we need to exit gpu3 too". This authorizes receipt-validated SIGTERM of the isolated Native/Bridge/TestGateway and release of its owned GPU3 workers, superseding keep-alive for this teardown only. It does NOT authorize GPU reset/disable, MPS/protected-service operations, unrelated-process signals, model retest or environment/evidence deletion. One operator dispatched with exact current receipts and bounded postchecks; result pending. Documentation skill/pointer work is independent direct work, no offline/GPU tests or new plan artifacts. Original Round1 qualification remains blocked; no new live scope inferred.

## GPU3-GATE2-R1 final outcome: startup PASS, Round1 PARTIAL, KEEP ALIVE

Primary decision: BLOCKED/category7 for remaining live qualification. One strict-policy Gateway/native WS opened; first32748-sample greeting sent, but Gateway RuntimeError native input ownership confirmation timed out (adapters.py119 via realtime.py596). This is15000.000ms ownership-ACK deadline, NOT10000.000ms live turn-check timeout. No public speech-start/inputID, responseID orPCM; exit5/PARTIAL, input1FAIL/7UNRUN,0tools/results/barge,0reconnect/Round2. Native cause (missing vs rejected/mismatched receipt) UNVERIFIED. Exact initiating event_id plus metadata input_item_id echo is required. No product fix, timeout increase, v3 bypass or another session attempted. Next affected owner primary/product must resolve ownership-ACK evidence/correction within applicable scope, not more cache changes. Keep services active while blocked.

Cache correction PASS: fresh writable compiler/autotune/runtime paths in Gate2attempt2; no historical Torch/Inductor/Triton metadata reused.2prebuiltTRT engines LOAD/noBUILD, hashes unchanged; historical/model filesystem guard byte-identical. Contained Gate2/t2 temp path fixed107-byte ZeroMQ IPC limit. Private receipt checks retained intact owner token plus exact PID/start-bound source attestation when worker title obscured run bytes. Gateway _main checker corrected marshal reference-sensitivity, retaining all code-field/nested-constant comparisons. Failed helper/manifest/log artifacts preserved.52product sources unchanged; no93/56reruns/8K/install/download/protected probes/operations. Three missing approved WAVs source-synced3/3 with mandatory exclusions.

Startup/basic metadata readiness PASS: selected Linux3.12.16; all3GPUworkers Tag1.6.2 executed-source attested, Gateway _main execution attested. Verified16K config unchanged (efd9b3a716454c263db6cd2e5e5b9b33d79db5396bec9241cf4f65fd080504ed). Initial checks37562.741/374.482/41.634ms. RT0unavailable; permittedRT1completed,4chunks/119040PCMbytes,8539.326ms. Final summary3/3checks+1qualifiedRT. Gatewayhealth1081.346ms. These startup observations are NOT Gateway conversation qualification.

Last targeted audit2026-12-09T08:35:56UTC: Native/Bridge PID=PGID=SID4156667,startticks79747364; Gateway PID=PGID=SID4170348,startticks79854819. Loopback9101/9801/8782 receipt-owned. Native/Gatewayhealth200, Bridge expected root404. NO expiry/servicelease. ServicesLEFTACTIVE, stopNOTexecuted; client/RouteSession/finitecollectorjoined, pendingoperations0. GPU3used53171/free19701MiB. Startup/limitedRound1sampledpeak53171/minfree19701MiB; startup963samples/maxgap583.475ms, Round1 29/maxgap596.740ms,0queryerrors. Receipt-correction interval not continuously monitored; peaksLOWERBOUNDS. TTFA/perturnlatency unavailable (noaudio), notzero/PASS. No8turn/tool/cancel/render/audibility/semantic/fourhop qualification. Settled owned logs:0TimeoutError/nativeabort lines,1Gatewayhandlertraceback; duplicate ACK-error text is not2incidents. Live10s backend path NOTexercised, so no stabilityPASS.

Canonical private handoff gpu3-gate2-planner-r1/round1-handoff.json and parent-acceptance.json: parent verified43downloadedrawfiles,current52producthashes,unchangedFSguard,cachecontainment,qualifiedstartup,partialRound1 andmanualstopcode without executing. Operator evidence tag162-gate2-attempt2-_3mnhh8a. Remote currentroot Gate2/attempt2/retry-ipc has evidence/phase1-ready.json,round1/report.json,round1/final-audit.json,logs/gateway-8782-v2.log and receipts/native-16k.json,gateway-8782-v2.json. Current source/helper manifest SHA32f3bc5bab5843d5997c76c9128da15b71e5e28ee0ebdc9ec2dda18ec592e633. Task-private endpoint binding used; global bindings untouched. Warmup history and unrelated local work preserved.

Manual stop command (selected Linux only; validated, NOT RUN): exact selected venv python -I -B -X pycache_prefix=/projectb/lq/sophon-realtime/diagnostics/tag162-gpu3-gate2-live/attempt2/control-pycache /projectb/lq/sophon-realtime/diagnostics/tag162-gpu3-gate2-live/attempt2/helpers/persistent_ops-resume.py stop-owned. Checks present receipts/kernelboot/PID/start/token/ownPGID before SIGTERM; skips absent/empty failed gateway state; noSIGKILLfallback. Explicit user teardown or stated fatal exception only.

## GPU3-GATE2-R1 cache-only retry - actually authorized / IN_PROGRESS

Phase1 attempt1 failed before warmup in Torch/Inductor autotune cache write_atomic: unchanged historical/shared-model write guard raised PermissionError. Exact refused destination was not retained; copied compiler metadata contained historical absolute paths, so cache-relocation failure is supported, not a proved exact destination. Native exited itself; no stop/retry/lease, gateway0/Round1zero. Owned group empty, isolated ports absent, targetGPU3used0/free72872MiB at final snapshot.52source pins/config unchanged;2TRTengines copied with exact hashes, but LOAD/readiness not reached. No protected probes/operations or product changes. Failed attempt artifacts preserved under Gate2root.

Actual human NOW explicitly said "Fix only the blocked cache path and retry launching" and directed: retain2prebuiltTRTengines, do NOTcopyhistoricalTorch/Inductor/Tritoncaches, route their/autotune/runtime cache paths to FRESH writable Gate2-only directories, keep historical/shared-model guards intact, skipoffline suites/newapproval gates, then readiness->Round1->KEEPALIVE. This is actual narrowly scoped retry authority, not an automatic retry inferred from failure. Resume ordinary targeted private cache/config correction only; no Torch/framework/product patch, no engine rebuild, no8K/93/56/probereruns. Preserve attempt1 outputs and old copied compiler caches as failed evidence, but never use/copy them into this retry's runtime namespace.

New operator owns cache-only prep/retry plus ready-to-Round1 unchanged approved continuation, one writer private runtime files; primary alone canonical records. Existing supported closed read-only gateway flag/policy and eight-turn handoff remain applicable (gateway never launched, so configure correctly at FIRST start). No ASR/realMario/BackOffice calls or generic guard bypass. Warmup historical source/cache/evidence remain untouched, latest actualuser cache direction supersedes earlier all-compiled-cache reuse optimization. No auto-teardown/shortlease; fatalGPU/OOM/unrecoverablehang exception only, otherwise keep active services afterRound1.

## GPU3-GATE2-R1-v1 Phase1 dispatched / Round1 interface resolved

One server operator is launching persistent16K Native/Bridge/TestGateway only; readiness result pending. No offline implementation children or passed-suite/probe reruns. Primary independently read actual gateway/Realtime/adapter/route callers and existing fixtures to choose Round1, not duplicate launch work. Private planner handoff gpu3-gate2-planner-r1/round1-handoff.json and fixture-pins.json define ONE8-input WS session, no reconnect/retry, bounded720000.000ms overall/60000.000ms per-turn observation (not changes to10000.000ms live backend timeout), max8genuine toolcalls and deliberate turn8 interrupt of turn7. Six existing WAV contracts/raw hashes checked, no model/network/offline suites.

Configuration dependency found from consumer source: ASR-disabled GENERIC tool guard correctly rejects unavailable current query; GROUND=0 cannot bypass that barrier. Existing closed s1b_direct_readonly_v1 is the intended ASR-independent native input_item_id latch path and requires trusted gateway --s1b-direct-readonly plus exact immutable tool schema. Use existing RouteSession(s1_b,direct_readonly=True) instructions/tools/execute and synthetic_vehicle_query (DEMO_CAR,true,4seats), no real Mario/BackOffice/provider. This is a supported fixture-policy selection, NOT legacy correlation downgrade or generic guard weakening. Before Round1 ensure the new task-owned gateway was launched with this flag; if needed correct ONLY its startup configuration/receipt before traffic, preserving persistentNative/Bridge/cache and never protected services. No product edit/93/56rerun warranted by unchanged code.

Explicit cancellation default is local-only and cannot prove nativeGPU stop/drain/history; keep that limitation separate from observed natural barge-in/cancelled terminal and recovery. Noninterrupted spoken replies require completed+actual same-responsePCM16; deliberate interrupted replies and tool-only terminals are not successful spoken completion. Metrics are same-client-clock receipt latencies, not browser render/audibility, and unknown native IDs/release remain unknown. Other repo audio provenance preserved, not assumed synthetic; approved first3energy speech-end positions retain their original nonlinguistic status. Future service teardown only on explicit instruction or stated fatal exception; no Round2 automatically follows.

## GPU3-GATE2-R1-v1 actual scope transition approval - IN_PROGRESS

After Warmup-R1 completion, actual human explicitly authorized: persistent isolated16K Tag1.6.2 strict_v3 on physicalGPU3 only, Native9101/Bridge9801/TestGateway8782 loopback; reuse exact verified interpreter/config and built task-private TRT cache, skip8K and passed93/56suites/probes; new separate Gate2 artifact root; automated Round1 up to8turns covering nonempty completed audio, multi-turn/tools/barge-in/10s live timeout/unexpected aborts/latency/VRAM; KEEP services active afterward, no short controller lease or automatic teardown except fatalGPU/OOM/unrecoverablehang. User said "Do NOT pause for another approval gate unless you hit an actual blocker." This is real approval of the user-supplied execution plan, not a child/record inference. It explicitly supersedes Warmup-R1 one-shot/no-gateway/auto-teardown limits for NEW scope only; Warmup evidence remains historical and unchanged.

Primary owns existing plan/CHECK/CURRENT and canonical handoff. One operator owns new Gate2 runtime prep/launch/receipts, no product edits or offline implementation delegation. Exact selected target env unchanged. All new logs/config/audio/receipts under separate lq Gate2 root. Reuse compiled cache artifacts without rebuilding TRT or writing Warmup historical evidence (copy/pin existing compiled artifacts into new task-private namespace if loader needs writable cache). No shared weight copies/writes/downloads/installs, no protected resident/env/gateway/MPS operations OR probes, no service wrappers. Fresh checks target onlyGPU3 and isolated ports/owned PIDs; previous snapshots not reservations. Preserve recorded baselines in MiB(53247used/19625free), do not confuse them with GiB.

B-level operational lifetime decision supplied by human: persistent task-owned processes with fresh PID/PGID/SID/start-tick receipts; finite startup/test/collector bounds remain, but NO service lifetime timeout. Later stop command must revalidate receipts before SIGTERM and is reported, NOT run. Gate1 fresh-source identity/readiness precedes Gate2 traffic; no redundant CPU suites/probes when source unchanged. Default strict_v3 stays unchanged (no invented mode flag or fallback). Test Gateway startup disables unrequested real Mario/BackOffice/externalbusiness dispatch and auxiliary GPU/ASR loads; use existing read-only mock/tool fixtures for function handoff, explicitly label mock evidence. Native audio remains real model inference. Use existing protocol/runner patterns rather than treating stale skill-era blocker text as a veto over approved implementedv3 transport. If existing runner cannot cover8turns, compose bounded task-private driver from actual interfaces, no product rewrite or fabricated pass.

Round1 is bounded automated traffic, not an unlimited retry allowance: up to8ordered speech inputs with function-call handoff and deliberate barge-in/cancel case; cancelled response is an EXPECTED control result, not a successful completed/audio response or unexpected abort. Normal completed responses require actual nonempty response-matched PCM16 and explicit completed status; do not count tool-only terminals as spoken success. Report missing capability, absent tool proposal, invalid receipt, zero-audio completion, timeout or unexpected abort honestly; no repeated sessions merely to obtain a pass. Timings use same-origin raw monotonic readings, explicit boundary-specific ms/UTC/domain/origin; samples remain integer coordinates, four-hop IDs/release unknown unless verified. TTFA is client receipt, not browser render or physical playback.

## Warmup-R1-v1 final acceptance - DONE (startup-only batch)

Actual approved batch completed: ONE fresh-private-cache8K startup PASS, followed only after all8K promotion gates by ONE16K startup PASS; controller exit0 STARTUP_DIAGNOSTICS_COMPLETE. Each phase3/3 initial checks completed; strict completed native response with actual same-response valid PCM16:8K second permitted realtime attempt4chunks/151680bytes,16K first5chunks/167040bytes.8K first realtime was normally unavailable, not success; no failed/error/cancelled structured Tag events in either full native log. No retries, timeout increase, gateway/ASR/browser/business/Gate2 traffic in Warmup-R1. Live timeout remains10000.000ms; startup-only60000.000ms opt-in.

Observed8K initial check37041.735ms including HTTP open-to-headers37037.861ms/body0.261ms, above former10000.000ms startup socket budget and below60000.000ms. Remaining8K checks489.706/46.852ms;16K initial checks8672.065/440.797/45.438ms. Each of6POSTs actually observed responseID chatcmpl- plus its transmitted client alias. This supports insufficient cold-request budget for this observed first call, not an identified native-stage cause or reconstruction of missing original traces. All12runtime process-context snapshots lacked async task state; caller stack showed urllib response-header wait. No task ownership/four-hop/physical-playback claim.8K first normal unavailable realtime39300.439ms, permitted second qualified8081.365ms;16K qualified14950.018ms.

Thinker KV23744tokens in both phases; fresh8K TRT written+loaded,16K reused task-private engine. Qualified60000.000ms idle completed both. Sampled startup peak53231/53247MiB; startup minimum/idle minimum free19641/19625MiB, above4096/6144MiB thresholds. Startup samples1573/389; measured idle122/121. Raw-ns-derived measurement-window maximum gap568.160/574.814ms,0queryerrors.2216total observations; maximum recorded gap INCLUDING later cleanup647.987ms, maximum memory-query-start-to-return217.366ms. Peaks are sampled LOWER BOUNDS, not transient-peak exclusion. Parent corrected an initial validator assumption: measurement snapshots precede additional same-idle-labelled cleanup samples(5/4); explicit reported sample-count prefix matches phase gap metrics. No runtime evidence changed or rounded-clock subtraction used.

Linux3.12.16 corrected helpers56PASS/0skips(exit0), helper compile/config/source checks PASS; prior same-source Linux product93/compile8 reused. Actual safe Tag1.6.2 imports, invalid bindingexit91/inert other-RUN, REAL fork/inherited attestation and owned cleanup/refusal probes PASS (fork deprecation warning retained).52source pins matched before/after; parent independently verified85downloaded raw files,52local/remote pins,64loaded-code observations and all6GPU-worker identities across2phases. Both native groups SIGTERM-only/exit0, outercontroller exit0; no owned processes/groups/sessions, diagnostic ports orGPU3computeapps at final audit; GPUused0/free72872MiB. Protected resident/MPS/gateway process/listener identities unchanged;64232non-pyc metadata records+297selected content hashes unchanged, not full library/weight audit.10protected local+5historical evidence hashes verified; unrelated concurrent edits preserved.

Private canonical handoff: tag162-warmup-r1-hybyyapr/operator-resume-01/{operator-receipt,analysis-receipt,download-receipt}.json and primary-review/runtime-evidence-validation.json. Actual remote pin SHA91f54198834351cc49be385dd122633d5cccac3646acc02f20752f67c513df06; source manifest SHAe608df9fa959f084a965f71ef95bf5308a7450d416f70e47966f476789b21b62. Warmup evidence/config/cache/env/one-shot marker retained. Isolated runtime was stopped after this batch; this is NOT persistent deployment, live8turn/quality/barge-in/full-duplex/four-hop sign-off. Later human scope transition is recorded separately, not retroactive Warmup-R1 authority.

## Warmup-R1-v1 Linux prerequisite correction - IN_PROGRESS, startup budget unused

First operator completed conflict-safe source52/52 verification (5writes,47unchanged), Linux3.12.16 product93PASS(exit0), compile8PASS(exit0), actual source/config validation and guard binding reproduction. No model/controller/gateway/monitor launched;8K0/16K0, one-shot claim and fresh runtime cache absent. Resident/MPS/gateway identities/listeners and selected protected environment metadata/content unchanged; no activation claimed. Actual Linux NumPy2.3.5 differs from Windows2.5.5, aiohttp3.14.5/websockets17.4; no dependency install. Complete receipts private under operator/.

Ordinary in-scope test-fixture defects found BEFORE model launch, not a material boundary: negative bootstrap fixture used valid exact-venv binding; Python test children omitted -B/explicit pycache containment under -I. Guard correctly accepted valid binding(exit0) and rejected invalid token(exit91), so guard NOT weakened. Primary assumed finished helper-test scope, added2regressions (RED2errors), made negative token deliberately invalid at selected prefix and centralized child argv -I -B -X pycache_prefix=<contained fixture root>. Windows-control3.14.7 final56PASS(no skips,exit0), changed test compilePASS. Controller/observer bytes unchanged; new test raw SHA a55f08c3d27035e5be8f9994b788f9be8698583edc1342947db3a395327ecb41. Old54test receipt retained, new correction receipt separate.

Parent independently rehashed local52 and matched downloaded remote52pin entries. Local-generated and downloaded source-pins JSON differ only serialization (semantically equal); actual remote raw SHA91f54198834351cc49be385dd122633d5cccac3646acc02f20752f67c513df06, not local serialization SHA. Next operator resumes at corrected Linux56suite/import/fork/owned cleanup prerequisites, reuses unchanged product93/source52 passes, then unchanged ONE8K/strictly conditional16K and teardown authority. No extra approval/retry consumed or inferred, no Gate2. Unrelated concurrent edits remain excluded/preserved.

## Warmup-R1-v1 offline acceptance - PASS; operator source/Linux/startup phase next

Product owner delivered5repository files and92focused Windows-test3.12.16 passes/compile5. Primary assumed completed product scope only for a targeted warmup-only X-Request-Id header plus client_request_id allowlist/regression, based on read-only installed-framework source mapping. RED failed on missing header; GREEN final union93PASS(exit0), joined actual-product/frozen-parser4casesPASS(exit0), compile5PASS(exit0). Header is only on startup POST; ordinary live header/body/default10s untouched. Explicit planned client alias remains separate from unobserved native ID. Parent compared all5original Tag class ASTs and HTTP body AST against pre-change snapshots: unchanged. Logger copies identical. Prior10protected hashes verified by product owner; prior5evidence/helper hashes verified by parent. Unrelated concurrent edits preserved/excluded.

Producer and consumer ACTUALLY agree on ready-start, sequential paired checks, qualified realtime status/audio fields and final counters (real product JSON through pure original helper parser, not synthesized approval). Primary accepts Warmup-R1-v1-reconciled and actual timeout env SOPHON_WARMUP_HTTP_TIMEOUT_S. Private helpers54tests/compile3 remain passing for unchanged bytes. Final product93 =31warmup+33logging+29current native correlation/latch; historical native speech expiry test separately had1immutable extraction guard harness error, not a behavior pass, no pins/assertions weakened. Current-source owner-fencing regression passes; old harness limitation retained.

Selected-env read-only source inspections confirmed native projection uses response.output_audio.delta with response_id/delta and PCM format conversion, nested ResponseDone.response/status, including completed/failed mapping. This is CODE-CONFIRMED only, not loaded-schema or model readiness. No new model/HTTP attempt, upload or activation yet. Primary froze52explicit source/test paths; mandatory source-sync exclusions unchanged. One operator now owns conflict-safe source/helper transfer, exact isolated3.12Linux offline/bootstrap/fork checks, then ONE8K startup with fresh private caches/source identities and strictly conditional16K. All8K gates including60s idle/headroom/actual thinkerKV required. Initial60s stall stops immediately, no increases/retries/Gate2. Helper intentionally starts no gateway; native health is metadata only.

## Warmup-R1-v1 tooling handoff - local checks passed, contract reconciliation pending

Private tooling owner completed54focused safety regressions (windows-control CPython3.14.7, exit0/no skips) and py_compile3(exit0), after RED evidence. Structured readiness/failure parser, raw-nanosecond gaps, fresh pins/observer/one-shot binding and bounded process-context snapshots implemented in NEW private copies only. Parent reviewed parser/monitor/receipt/fork paths and confirmed5retained prior evidence/helper hashes unchanged. Linux/fork/bootstrap/activation/GPU/idle/16K remain UNRUN. No remote model attempt started.

Consumer requires ready-start, exact final counters, response_status/strict_status and positive actual audio_chunks/audio_bytes. These are explicit consumer field choices, NOT producer agreement. Product owner still active; primary must reconcile actual producer fields before marking manifest reconciled and dispatching operator. New private input requires semantically unchanged JSON-encoded YAML configs. No gateway launch in this helper, metadata native health only. Concurrent unrelated/uncertain edits in4protocol HTML files and1local command text appeared during work: captured privately, excluded from scope/transfer and preserved; no attribution to Warmup-R1 implementation.

## Warmup-R1-v1 actual approval - IN_PROGRESS offline corrections

Human said "Approved. Proceed with Warmup-R1-v1 as proposed" and explicitly approved offline60s warmup-only/10s live separation, phase/correlation evidence, actual-audio readiness, helper fixes/regressions, ONE fresh-private-cache8K startup onGPU3, strictly conditional16K, immediate stop if initial request stalls under60s, no increases/retries and no Gate2. Primary recorded actual approval before edits. Product and private tooling owners have non-overlapping scopes; one runtime operator follows only after offline acceptance. Exact independent environment remains lq/workspace; resident1.5/MPS/gateways/weights protected. Other dirty work/plan sections preserved.

Fixed producer/consumer handoff for independent owners: env SOPHON_WARMUP_HTTP_TIMEOUT_S explicitly60 for new diagnostic, ordinary live default10 unchanged. Structured events warmup_turn_check(step0..2), warmup_realtime(step0..1), warmup_ready; phase start/terminal; outcomes attempt/completed/failed/unavailable as appropriate. Readiness requires each turn-check completed plus at least one status/audio-qualified realtime result and final warmup_ready completed. Any initial turn-check failure emits failed final summary and RETURNS before another check/realtime; controller stops that sole native attempt. No initial60s timeout loop retry. Explicit realtime error/failed/cancelled response is never success; normal nonterminal unavailability can only use existing bounded remaining realtime attempt, unexpected exception is fatal. New product owner documents exact resulting field contract and tooling owner keeps parser strict.

Product owner: Tag duplex/warmup, necessary coordinated Tag/Live logger allowlists and focused repository tests only; no private helper/record edits or runtime operations. Tooling owner: NEW local-private Warmup-R1 helper/observer/safety tests only; no repo product/records, no SSH/model/filesystem mutation remotely. Both use private tag162-warmup-r1-hybyyapr evidence subscopes. Primary owns records/interface reconciliation and review; no generated state is approval. Prior source/helper bytes captured,10protected source identities saved. Runtime phase cannot begin until both local handoffs and affected source/observer pin checks pass.

## Warmup-R1-v1 - diagnosis complete; proposed correction AWAITING_USER_CONFIRMATION

Read-only diagnostician completed local original-source and cloned-framework/retained-log inspection, no tests/imports/writes/model attempts. Primary checked exact source warmup149-230/live caller662-689 and AST test seam87-99. Trigger: shared turn_prob_http urllib POST timeout10000.000ms; accepted chatcmpl requests then response-side TimeoutError/client disconnect/framework abort. Not a turn-decision future/append deadline. Exact headers-versus-body wait not retained; backend input/scheduling/result-queue phase not identified. Three failures not repaired by subsequent realtime activity. Later different-context successes support but do not prove cold-budget hypothesis. Realtime helper accepts any response.done without checking status/audio, so that completion receipt alone is insufficient; it does not prove actual recorded audio failed.

Primary closed the retained-evidence gap as far as existing artifacts permit: strict identity SSH + compact-log.sh stdin request filter exit0; separate clonedCPython3.12.16 -I -B -S stdlib lookup exit0. The first request ID occurs only in raw log1093-1095(aborts), no stack/trace filename candidates or stack markers in inspected run evidence/logs. No new model/GPU/port/session probe. Nonfatal local control SyntaxWarning only; both checks succeeded. No retained blocked-task stage exists in those inspected artifacts; no whole-host absence claim.

Proposed Warmup-R1-v1 in same plan: offline Tag warmup/readiness + relevant existing logger allowlist/consumer corrections, private helper structured-failure/raw-clock fixes, focused regressions/compile; preserve live HTTP10000.000ms default and strict_v3, opt-in warmup-only60000.000ms socket budget as a bounded diagnostic NOT a proven fix. Refresh source/hash observer/new private cold-cache run namespace; one additional isolated8K startup observation and only approved conditional16K if all gates pass. Observe request phases/actual-ID mappings and qualified realtime audio/completion, never count later completion as recovery of failed initial checks. Total native/global leases and receipt-owned teardown retained. User GPU3 allocation/newenv source authority remains valid; resident/MPS/gateways/weights protected.

Initial impact map is in plan (Tag duplex, coordinated logger allowlists only as needed, focused tests; private helpers in new lq run root). No code changes, source uploads, installs/repoints, model/ASR/browser/session/restart attempts performed for proposal. No fix claimed, no product tests/compile run because no Python changed. Existing8K result and invalid historical gap evidence retained. Primary owns proposal/records/handoff, no active child; await actual approval of correction + next bounded attempt, not generated approval.

## Warmup-R1 - user-requested diagnosis / IN_PROGRESS

Actual user asks whether the turn-check TimeoutError can be fixed for Tag1.6.2 live testing. Primary resumes the existing plan at bounded retained-log/caller diagnosis with one read-only bug diagnostician; no test/implementation/deployment child. Identify exact timeout operation/lifecycle/deadline and evidence-supported correction before choosing source/test scope. No timeout suppression, warmup skipping or readiness weakening. Any consequential contract choice is recorded/presented before implementation; no runtime retry inferred from this fix question.

All earlier evidence/failed8K/teardown receipts retained; no new GPU attempt, upload, install/repoint, service start or ASR/browser/interactive conversation. New environment exact lq/workspace path remains authoritative; all resident1.5/MPS/gateways/weights protected. Source reference discovery through selected strict SSH allowed; no unrelated system/private-log audit. Primary owns canonical handoff; child findings do not set approval/state.

## GPU3-DIAG-v2 final handoff - BLOCKED/category7 after one8K attempt

Actual source route and preparation succeeded. Destination /projectb/lq/workspace/sophon-realtime/tag/.venv ALREADY existed; operator verified independent provenance (64229matching non-bytecode files, no shared source inodes/hardlinks/package symlinks back), reused that copy and rebased96wrappers/activation files. Offline Tag-only update to1.6.2 used new CPython3.12.16 with pip --no-index --no-deps --no-build-isolation --no-cache-dir --no-compile -e targetplugin, exit0. No old-env changes or Torch/TRT reinstall/download. Final64255RECORD rows0external targets; no old-env active.pth paths; source rehash64229unchanged and both old producer pins match. Superseded no-workspace venv not created. Prior CUDA distribution metadata caveat remains, no clean pip-check claim; actual new TRT build/load succeeded.

Source-sync preview/upload/verify succeeded:48verified,2uploaded,0conflicts;15plugin+31Live+2native-config/assets. Approved VAD/warmup hashes match; no shared model writes/copies. Manifest SHA987f6b04c3459e2aaa81fb10dfde79f2ee2da24828a81fa27db6a53a037b3647. Primary independently rehashed all48current raw local files and matched counts/upload2. Product/rule/showroom files unchanged. New helper/observer.pth/config/cache/log/evidence files are run-owned under lq; targetplugin extra generated files0 at final audit.

Actual8K: new GPUworker PIDs3938405/3945116/3954443 bound to start identities, new interpreter/prefix, Tag1.6.2 imported path and pinned executed-code identities. All observed compute PIDs had import attestation. Native healthHTTP200; actual TensorRT build/load observed from private run cache; thinker KVcapacity23744tokens. Sampled peak53231MiB and sampled minimumfree19641MiB;2034records,target500.000ms,no GPU-query-error rows. Qualified60s-idle window UNACCEPTED (0idle samples); test gateway attempt0;16K UNRUN. No physical playback/tool-turn/v3 freshness/latency qualification.

Failure evidence: bundled warmup3turn-check failures with TimeoutError, first realtime warmup unavailable, second completed. Cause unknown, not diagnosed as VRAM/precision/context/TRT. Operator observed structured failures and signalled validated supervisor3936006 in controllerPGID3936005; controller then receipt-validated nativePGID3936026 SIGTERM. Stop receipt signals=[SIGTERM], native exit0, remaining_members=[]; no runtimeSIGKILL escalation. Controllerexit2 is guarded-stop failure receipt, NOT acceptancePASS. Final audit04:41:16UTC: no owned groups/sessions, no diagnostic sockets9101/9801/8782, monitor stopped, GPU3no computePID/used0/free72872MiB. Protected workloads not operated on; their health not probed/asserted. Historical PIDs are NOT commands to replay without fresh receipts.

Known helper acceptance gaps: failure regex did not classify structured warmup failures automatically (operator review stopped promotion). maximum_sample_gap_ms derived from rounded mono_ms, not raw-clock readings; metric INVALID for accepted timing report. Exact raw sample gaps unavailable, not retroactively fabricated; peak is a sampled lower bound, not true hardware peak. Correct raw-ns collection/calculation and add structured-failure regression before any next runtime attempt. No helper fix or extra launch secretly performed after this result.

Executed final Linux checks: helper compile3/exact-config contract exit0;12safety tests PASS exit0 including protected groups/PID reuse/owned teardown/pinned-code checks; fork-bootstrap import-attestation test exit0. Final source/env/preservation/teardown audits exit0. These do not cover the known gap/failure-classification defects or establish warmup acceptance. Parent parsed retained startup/stop/environment/source receipts and transport hashes into private parent-handoff-validation.json exit0; raw production48file pins not normalized. Scoped final record whitespace check applies; no repository Python changed.

Material category7 confirmed by primary: clean8K warmup/idle acceptance failed on the sole approved attempt, preventing16K promotion; further runtime attempt exceeds unchanged no-extra-restart boundary. GPU/env/source blockers resolved for this route. No active child/owned runtime; main task not DONE. Smallest follow-up: retained-log/source warmup diagnosis plus helper corrections, then separately authorized bounded retry if warranted. No new downloads/resident/MPS actions or interactive session allowance inferred.

### GPU3-DIAG-v2 authoritative evidence and corrected ordinary failures

Run root: /projectb/lq/sophon-realtime/diagnostics/tag162-gpu3-v1. Preserve evidence/warmup-stop-decision.json, evidence/final-result.json, evidence/native-8k-resident-identity.json, evidence/final-teardown-audit.json, evidence/final-environment-and-gpu-audit.json and logs/native-8k.log. New environment remains /projectb/lq/workspace/sophon-realtime/tag/.venv; config/deploy-8k.yaml and deploy-16k.yaml retained (16K file presence is not execution). Recorded native argv: newvenv/bin/vllm serve sharedmodel --omni --host127.0.0.1 --port9101 --trust-remote-code --init-timeout1200 --stage-init-timeout1200 --deploy-config run/config/deploy-8k.yaml, wrapped by1800s timeout and receipt-owned new session. Exact launch/env/stop inputs and SSH statuses retained privately in gpu3-diag-v2-20261209-owner1; actual stop was supervisor SIGTERM followed by owned native group SIGTERM, not a broad shell process match. No hardcoded historical PID may be replayed.

Four initial prep receipts exited1 and were retained: destination-exists guard (verified supplied independent copy instead of overwriting); namespace CUTLASS __init__.py path assumption (corrected without reinstall); transient missing source.pyc during independence scan (non-bytecode files fully rehashed,96target-only rewrites preserved/revalidated); null-byte assembly in a target shell-check Python input (parse failed, corrected invocation exit0). Corrected inspection/relocation/shell steps exited0. These were targeted ordinary corrections, no additional model attempts or old-env edits. Source/protected identity proof remained strict.

Parent first raw-local helper checksum assertion exited1 because Windows helper files are CRLF but materialized remote UTF8/LF transport differs. Explicit UTF8/LF transport hashes matched final remote helper/observer receipts; corrected complete validator exit0. All48repository source hashes were validated as RAW bytes without normalization. Parent excluded invalid rounded-clock gap metric rather than changing original evidence. Final summary is based on retained actual receipts, not predicted runtime behavior or a new remote probe.

## GPU3-DIAG-v2 - actual environment amendment / IN_PROGRESS

Actual human instruction supplies /projectb/zm/workspace/sophon-realtime/tag/.venv to try, with any updates ONLY in /projectb/lq/workspace/sophon-realtime/tag/.venv, then use the latter. Primary records this as the authorized read-only-source/independent-copy route, not in-place resident modification. Target includes workspace; earlier proposed lq/sophon-realtime/tag/.venv is superseded. GPU3 allocation/startup-only8K->conditional16K/cleanup approval retained, no new session or download authority.

One remote execution owner will inspect source/destination safely, verify independent relocation, update only the copied Tag package/paths, then continue unchanged approved phases if viable. No installed-file linking back, source writes or symlinked fake environment. Audit wrapper/RECORD/.pth targets before using cloned pip. New env interpreter/prefix/module origins and actual resident loaded-code receipts must identify the new target. Prior missing CUDA runtime distribution metadata is not itself a runtime failure and is not being hidden/renamed. If a safe route fails, preserve evidence and STOP; no repeated whole-cache scan or network fallback. Primary owns canonical records/handoff, no other plan scope changed.

## GPU3-DIAG-v1 - mandatory offline guard STOP / BLOCKED(category3)

Primary accepted the bounded operator handoff and inspected relevant authoritative private inventory output (tool-results/blx448egc.txt) plus tag/install.sh14-21. Actual user GPU3 allocation/execution approval remains recorded and valid. Planner classification is category3: the required independently constructible offline dependency resource was not verified; the submitted label alone did not set state. The guard requires proof before creation, so no install/launch may be used to test an unverified substitution.

Three cache-guard SSH batches exit0, preceding strict alias identity checks exit0; LinuxCPython3.12.16 -I -B -S, metadata/archives only, no serving-framework imports. Inspected812uv distribution metadata records, uv wheels-v6/v8/sdists-v9/v11 and pip wheels/http-v2/http;1647ZIP-wheel candidates and870compressed-tar candidates; recursive depth8/filecap12000per-root/finite deadlines; no scan truncation reported. Named lq/projectb wheelhouses and common conda package-cache candidates absent. No override in inspected allowlisted cache environment fields. Source-format coverage bounded; no claim of whole-host absence/full integrity/transitive validation.

Reported unresolved metadata dependency: cached `tensorrt-cu13-libs==10.13.3.9` requires `nvidia-cuda-runtime-cu13` (no version constraint); no matching cached artifact identified. `nvidia-cuda-runtime==13.0.96` IS cached but not the same distribution name. Repository installer deliberately uses --no-deps for TensorRT; missing metadata dependency is therefore NOT conclusive runtime failure or proof offline deployment impossible. Runtime/ABI validity of that alternative and full independent offline closure were not established. Primary retained this distinction, did not order a needless package download or waive acceptance. Candidate cache also contains vllm0.30/vllm-omni0.30/duplexjev0.3/torch2.13/TRT10.13.3.9/compressed-tensors0.17 and gateway/build dependencies; presence is not verified installation.

Remote changed scope NONE. Final intended lq .venv remains absent. NO downloads, install/extraction/cache repair, source/asset transfers, config/helper/runtime-prep files, model copies/weight writes, reservations, signals or service actions. Owned runtime processes created0; no teardown required/performed. Native1.5/MPS/existing gateways not operated on; their continued health unverified, not asserted. Launch-immediate GPU/port checks not reached, so old availability is not renewed evidence. Phase1/2 startup peak, idle/free VRAM, cache capacity, health, loaded-source identity and8turn support all UNRUN. No successful model-load/activation/latency claim.

Smallest next prerequisite: a verified complete compatible offline route (missing declared runtime artifact OR demonstrated compatible/dependency-complete TensorRT --no-deps route with cached runtime), including full selected-artifact integrity/closure. Not merely another approval, and no automatic network/environment change. Any new approach/resource must respect existing authorization; unchanged phases can resume only after guard clears. Primary final handoff, no active child.

Local checks retained for this approved batch:66protected source files unchanged and101existing Live Python files byte-identical; approval/record whitespace check exit0. Final update changes only plan/CHECK/CURRENT; scoped git diff --check applies. No Python sources changed, so no compile/product tests applicable to this record-only stop delta. Other plans/dirty files preserved.

## GPU3-DIAG-v1 - actual execution approval / IN_PROGRESS offline-source guard

Actual human approval on2026-12-09: "Confirmed and approved to proceed with GPU3-DIAG-v1"; GPU3/PCI00000000:61:00.0 allocated, lq-only offline preparation/pinned asset transfers plus startup-only8K->conditional16K/native self-warmup approved. Guard: establish valid offline package/wheel source before creating .venv; if none, STOP prep and report missing artifacts, no network download or resident-env reuse/modification. Fresh ports/GPU check before launch and receipt-owned teardown explicitly required. This genuine approval resolves the prior ownership/launch authorization blocker; no new approval inferred from children or saved state.

Execution order: offline cache/wheelhouse completeness guard FIRST; no venv/transfers/runtime preparation before viable route verified. One execution owner for remote lq files/operations, primary for records/handoff. If route exists, perform approved phases continuously with exact planned acceptance/limits. If missing, report confirmed category3 resource blocker, retain partial evidence and STOP without attempting launch. No interactive eight-turn/ASR/browser/model evaluation authorized. Earlier Phase0 and alternative-route entries below are retained history, not current authorization limits.

## GPU3-DIAG-v1 - Phase0 discovery complete / BLOCKED category3

Actual user request: isolated strict_v3 Tag1.6.2 plan onGPU3,8K ignition then conditional16K, no resident/MPS/weight modifications, lq-contained environments/artifacts, STOP if ownership/deployment approval pending. Primary records only this actual scope; no generated launch approval. Existing resident-stop/legacy plans below are historical alternatives, NOT an execution path for this scope. Resident maintenance-window confirmation is not required merely to read/check an isolated proposal; GPU3 owner/allocation and actual independent-deployment authority are required before effects.

Primary owns plan/CHECK/CURRENT; read-only operator completed3/3SSH batches. No active child or implementation owner. No remote writes/model/service operations. Proposed exact config/commands and conditional phases are in the GPU3-DIAG-v1 section of the same plan; launch not authorized by this saved draft. Remote config materialization intentionally deferred while Phase0 remains read-only. No isolated environment/config/launcher/monitor is claimed created.

Local content checks: windows-control registered CPython3.14, PyYAML6.0.3 safe_load of both in-memory8K/16K drafts passed; asserted one session,4internal sequences/stage,all logical0,TP1, unchanged0.62/0.08/0.08budgets and speech-stage contexts. Generation asserted16K differs ONLY in thinker8192->16384. Source SHA4023461bda7c7c7f61b7912649bf5749be27481ebf3ffab0b6d052e070b7b2b1; proposed UTF8/LF8K SHA99bd970168c4943c7af8ba28a2cd7a4fa1e9ca5562e10b758d1c8ac1efd847af;16K SHA7cb6bf8687b1d5911189e102c709bb300fea976747092b2d99061e87996a6023. These are draft identities, not remote files/runtime acceptance.

Launch/health shell draft syntax: corrected explicit UTF8 + pipefail extraction of3bash blocks through bash -n exited0. Initial extraction failed local GBK decoding before reading commands; pipeline without pipefail masked that failure, so its result was not accepted. Corrected check reran successfully, no commands executed by syntax check. No Python source changed; compile/product/model tests not applicable to this planning delta.

### GPU3-DIAG-v1 final Phase0 receipt / blocked handoff

Operator actual3SSH resource/source batches exit0, strict alias identity matched, bound LinuxCPython3.12.16 -I -B -S and strict host-key controls retained. GPU3 index/PCI00000000:61:00.0 verified, total73415/free72872/used0MiB, no compute-app PID, Default mode. scontrol/squeue/qstat/bjobs unavailable and6selected scheduler indicators absent. Ownership UNKNOWN, not inferred from idle. Ports9101/9801/8782 clear in TCP/UDP IPv4/IPv6 snapshots; no bind/reservation. No startup memory/health result exists.

Target lq interpreter/pyvenv.cfg absent; VAD config/silero_vad.onnx and plugin deploy/warmup.wav absent. Both templates present2812bytes; pyproject1.6.2 SHA375b13d9c134d1d59577060c23721e8bcc4da8c39a1c0b7cc73a7b6a69d34270. Checked paths resolved inside lq. Root mode bits checked, no write/ACL/quota probe. External pip26.3/setuptools80.10.2/duplexjev-vllm0.3.0/Tag1.5/vllm+omni0.30/torch2.13 metadata is not an independent environment/offline build execution. No wheel install inferred.

Primary source asset pins exit0: VAD2327524bytes SHA1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3; warmup201004bytes SHAf07c0fa65862aafff653cb1d6c9df84496a28a370e7732ca1de8cf3939a21c18. No assets copied/decoded; no weights modified.

BLOCKED/category3: actualGPU3 owner/allocation and deployment/resource approval unresolved; intended isolated environment/assets absent. Need approval of presentedGPU3-DIAG-v1 with actual allocation and lq-only offline/source preparation/startup self-warmup scope. Resident1.5/MPS/gateways remain protected. No resident maintenance window needed for this isolated proposal. Read-only portion complete; remote materialization and Phase1/2 unrun. Config/commands are conditional drafts, not readiness/generated approval.

8K startup peak/steady idle/free headroom/health UNRUN;16K metrics/cache capacity/health UNRUN. No post-start PID/PGID/start/source receipts; no actual stop PID can be fabricated. Draft cleanup is receipt-guarded new-group-only TERM with finite lease; the explicit timeout command includes owned-child KILL after30s at lease expiry, not authority for shared signals. No signals executed. Retain logs/config/env/cache by default; no destructive cleanup.

Local acceptance: in-memory YAML8K/16K parse/contracts passed; corrected UTF8+pipefail extraction/bash -n of3command blocks exit0; scoped3-record git diff --check exit0 (Git LF/CRLF advisories only). A final oversized record-update heredoc failed shell parsing before body execution (exit2); split invocations used, no partial writes from failed call. No changed Python/product compile/GPU tests. Only plan/CHECK/CURRENT changed this turn; runtime/rules/showroom/unrelated files preserved. Primary handoff, no active child.

## One-GPU feasibility follow-up - assessment complete, deployment UNRUN

Request: check single-GPU deployment feasibility. Primary retained read-only ownership; no implementation/deployment child. Read local package metadata, one-GPU template/config and pipeline/config/cache consumers; bounded remote selected-model metadata and safetensors-header checks through strict-identity SSH, bound LinuxCPython3.12.16 -I -B -S. Both SSH batches exited0; nvidia-smi query exit0. No file writes remotely, no torch/framework imports, no tensor materialization, model calls or source/config changes.

Findings: one-GPU architecture exists, but template/doc targets80GB; physical cards73415MiB (~71.69GiB). Existing checkpoint quantization_config is compressed-tensors FP8 (per-channel weights/per-token dynamic activations; multimodal/lm_head BF16 exceptions). Checked17 indexed shard headers and all1807 indexed names;35923300576tensorbytes (~33.46GiB), of which31205621760FP8bytes and4717678816BF16bytes. thinker/config SHA b48dc9247bf75aa54ba2af1109ae9e2e5414db54ce0331dba8169ccd6f4405ba; index SHA b42808bf1a4663a3aecd2f3f46652476f28870a3b1632ff93833b4e19a712084. No checkpoint conversion/download assumed.

Current resident deployfile: thinkerTP2/0.75budget/131072context, speechstages onlogical1. Shipped singleGPU: TP1/default, allstage devices0, thinker8192context, budgets0.62/0.08/0.08. At BF16 KV precision,64layers*8KVheads*128head_dim*K+V*2bytes gives256KiB/token:2GiB at8192 versus32GiB at131072 for one sequence. KV estimate excludes weights, scheduler/allocator, CUDA graphs, speech models and TensorRT workspaces. Source TensorRT workspace default16GiB is a peak-risk input, not demonstrated allocation. No load/memory/latency validation performed. Template fractions alone cannot prove fit.

GPU snapshot2026-12-09T03:17:02.086402+00:00: GPU3free72872MiB and no reported allocated compute memory; GPU4/5 occupied by existing native per preceding placement audit. Free/idle does not grant GPU ownership. Optional isolated target onGPU3/separate ports could preserve resident service, but would require separate concrete scope/owner/config/resources approval; previous exact-PGID Gate1 authority does not automatically grant it. No MPS changes, port checks, environment construction, signals or launches. Existing missing payload/environment/identity conditions remain unresolved.

Conclusion: one72GB GPU with existing FP8 checkpoint and bounded short context is technically credible, not runtime-proven; current128K/TP2 settings are NOT a drop-in one-GPU fit. No change to4B, quantization, KVprecision, context acceptance or concurrency silently made. State remains BLOCKED for execution; assessment completed only. Local changes this turn are canonical plan/CHECK/CURRENT entries; scoped git diff --check applies. No Python changed; tests/compile/GPU model sessions not run or claimed.

## Latest path constraint / capacity follow-up - read-only, activation still BLOCKED

Actual follow-up: user requests our remote task-owned work stay under /projectb/lq; subsequent "if we have enough spaces for restart" is conditional interest, not completed owner/window fields or approval for a new environment implementation. Gate1 cannot use the earlier outside-boundary scratch/venv mutation sequence unchanged. No such mutation has occurred. Existing legacy compatibility and other plan outcomes remain intact.

Executed: Windows-control registered CPython3.14 with isolated stdlib driver; configured SSH identity matched before each connection. Two bounded SSH read-only batches via bound Linux CPython3.12.16 -I -B -S exited0. statvfs and /proc/meminfo reads, bounded du and nvidia-smi queries all exited0; candidate path existence checked only. No remote files/scripts/reports created, no product imports, installs, downloads, reservations, service operations or inference.

Observed at2026-12-09T03:11:19.676283+00:00: available disk2744417308672bytes (~2.50TiB); current external serving venv12571049984bytes (~11.71GiB allocated); RAM available560943386624bytes (~522.42GiB). Physical GPU4free16416MiB and GPU5free5961MiB while native is still running. Native PID319038 onGPU4 allocated56438MiB; PIDs319039/322744/324027 onGPU5 allocated56660/7500/2720MiB. MPS249259 onGPU0 allocated52MiB. Existing native placement was observed rather than inferred from logical deploy indices. An in-place native replacement would first have to release its old allocations; parallel full model capacity and subsequent1.6.2 load success are NOT established. Shared free capacity is not exclusive ownership/permission.

Disk space is not the demonstrated blocker. Outstanding prerequisites: actual responsible owner/confirmed window, an explicitly approved lq-contained environment/snapshot/relaunch approach, current source/build prerequisites and resident identity proof. No new runtime environment created; candidate directories absent. No model copy/download, external-env repoint, signal or restart. Local delta only this plan/CHECK/CURRENT; scoped whitespace check applies. Gate1/Gate2 remain unrun.

## Latest Gate 1 authorization - BLOCKED/category3 before execution

Actual human decision on2026-12-09 grants the specified temporary Tag1.6.2 activation-only sequence and retained rollback preparation, then STOP before Gate2. Corresponding latest plan section records objective/resources and safeguards. This supersedes earlier no-native-mutation scope only within its stated conditions; it does not authorize Gate2 or a legacy shim.

Direct blocker: protected-service owner/restart approval and confirmed gateway maintenance window are still literal placeholders in the user's submitted whitelist. Canonical protected-service rule explicitly blocks placeholders/unknown ownership. No responsible human identity, downtime confirmation or bounded window has been inferred. Category3: required protected-service authority/resource boundary incomplete. Owner primary sophon-plan. Smallest next action: supply actual responsible owner/authority and confirmed maintenance window; unchanged Gate1 sequence can then be assessed/executed without inventing approval.

Remote execution status: NOT STARTED. No SSH, process-environment snapshot, remote directory/file write, warmup transfer, editable repoint/install, process signal, restart/relaunch or model/ASR/browser action was performed for this request. MPS/native/gateways remain untouched by this turn. The mandatory snapshot has NOT been created. No child launched. No verification receipt or Gate2 readiness claimed.

Private environment contents must never enter these records or chat. If subsequently executed, snapshot validation/privacy, exact source payload, freshly verified native-only membership, bounded stop/relaunch waits, protected process checks and retained rollback material are required. A new diagnostic interpreter's import resolution or listening port does not substitute for resident loaded-code identity. If unavailable, report identity unverified and keep Gate2 blocked.

Local work this turn: updated only this CHECK, matching plan and CURRENT to reconcile real Gate1 authorization with the confirmed incomplete-whitelist blocker. Earlier legacy source findings, v3 CPU evidence, other plans, rule edits and unrelated dirty work preserved. Document-only validation: scoped git diff --check; no Python/runtime test is applicable to these record edits.

## Legacy Tag 1.5 baseline extension v1 - BLOCKED/category5 (user-required STOP)

Actual approval: user decision 2026-12-09 quoted in the additive plan section. Authorized local rules, prerequisite read-only source comparison, explicit opt-in Live mode and offline verification; NO source transfer, Tag edits, pip/repoint, restart/signal or live ASR/model/browser work. Marker `gateway_inferred_1_5`; baseline diagnostic readiness only, never native v3 sign-off.

Phase1 complete: read-only operator returned independent S1B incompatibilities beyond metadata correlation. STOP before Live edits as explicitly required by user. Primary owns policy/records and handoff; no active child. Original v3 native activation remains HOLD; all other plans and existing dirty work preserved. Private pre-batch raw-byte snapshots/protected-file hashes retained. No child completion is approval.

Material category5: foundational assumption that latch/receipt was the sole blocking difference is disproved. Source evidence: resident duplex.py618-619 publishes before speculative release/drop gate633-639, and proposal1042-1053 lacks native request/release state; result handler1055-1067 ignores call_id, uses latest history and does not deduplicate, versus target1783-1810; resident tools.py56-81 parsing also loses information. See additive plan disposition for detailed evidence. No safe preservation of current S1B tool/result semantics was established through Live-only latch bypass. Smallest next action: user selects a separately scoped diagnostic contract/approach. No runnable legacy live command can be marked ready.

Completed local edits: only additive AGENTS/workflow policy and this plan/CHECK/CURRENT. Live Python/docs, Tag, showroom and unrelated work unchanged. Planned legacy implementation/tests are NOT RUN, not waived or passed.

Windows-test3.12.16 local CPU checks selected. Current-source Linux regressions unrun (no transfer authorized). Final bounded live command is a proposal only, not model-attempt authority.

Corrections: snapshot helper first failed Python parsing before execution (exit1); Path.as_posix version passed exit0. A subsequent oversized multi-edit heredoc failed shell parsing before body execution (exit2); split invocations used instead. Neither failed invocation changed repository state. Existing partial/dirty edits preserved and attributed to earlier work.

### Extension checks actually executed / final handoff

- Read-only compatibility audit: Windows-control CPython3.14.7 identity checks exit0; strict configured SSH identity matched; eight bounded source-only remote commands using selected Linux CPython3.12.16 with -I -B -S exited0. No imports of product/framework, runtime probes or writes. One local GBK output decode failed; repeated UTF-8 source read succeeded, failed output unused. Exact remote roots remain in private session/task evidence.
- Relevant source SHA256 (resident1.5 -> target1.6.2): duplex.py `2606ea03a618fe6ebd503accfb1c02bcf3b27d5e45796e0b5b95e3acd28f1f06` -> `67dfa417f47e69eeba1855795df28f6aaee80e47a5ea91eaf8593f11b86690f8`; tools.py `978bd3e1aa135a8a32b0822c9bdac0e609ae019721b39bee767f9ce5232f954a` -> `74082442ed7847091fa8fa5367db033e1263f43052bca4331445bc715eee156f`. Transferred Live consumer hashes matched local sources. Source comparison is not resident sys.modules attestation.
- Windows-test / Windows11 / bound CPython3.12.16 executable checked exit0; required imports NumPy2.5.5/aiohttp3.14.5/websockets17.4 verified exit0. An initial overbroad optional httpx import probe failed exit1; httpx is absent, not required by the executed ingress test, no install attempted.
- Actual pre-edit strict baseline command: bound Windows-test executable `-B -m unittest discover -s live/tests -p test_s1_input_ingress.py`: **27PASS**, exit0. This is existing strict ingress evidence, NOT legacy compatibility acceptance or measured speech latency. One asyncio slow-task diagnostic was nonfatal.
- `git diff --check -- AGENTS.md .claude/workflows/sophon-workflow.md` exit0. Final five-file scoped diff check also exit0; Git LF/CRLF advisory warnings only.
- Private final-preservation checker exit0: **66 protected files unchanged**, **101 Live Python files byte-identical** to pre-batch snapshots, no Python additions/removals, README unchanged. All five policy/record edits are additive: removing only this batch's inserted sections restores exact pre-batch raw bytes, preserving earlier dirty work and other plans.
- Changed Python count **0**; py_compile is not applicable to this stopped documentation-only delta. New legacy fake-peer tests, legacy-vs-strict differential tests and current-source Linux tests **NOT RUN**; Live implementation was intentionally never started. No legacy CLI flag or ready live command exists. Planned acceptance incomplete; extension remains BLOCKED/category5, not DONE.
- No Tag/source uploads, installs/editable repoints, service/process actions, live model/ASR/browser sessions, prompt default switches, commits or pushes. Protected resident native/MPS/gateways untouched. Primary handoff only; no active child. Next action requires a user decision on the demonstrated additional compatibility semantics, not routine retry of this rejected latch-only approach.

## Final Linux CPU/source gate — PASS, 2026-12-09

The authorized source-transfer/CPU-verification/read-only-audit batch is COMPLETE. Primary accepted actual operator receipts and independently reconciled source pins, result bundle and script transport hashes. No active child remains. **The v3 offline CPU/source gate is cleared; the activation gate is NOT operationally cleared or authorized.** This is not a measured latency/full-duplex/model qualification.

### Transfer and current-source identity

Existing mandatory-exclusion source-sync helper; narrow **51-file** CPU dependency union, **15 uploaded = 8 additions +7 reconciled replacements**, 36 unchanged, zero unresolved conflicts. Preview explicitly selected all seven reviewed replacements; no force/fallback/whole-tree mirror. Always excluded root `.claude/`, `.worktree-policy.yaml`, `AGENTS.md`, `CLAUDE.md`, `doc/`, `book/` plus existing private/environment/generated/model exclusions. Showroom plan/fixtures/probe/tests/README were not selected. Three required checked-in synthetic WAVs already matched, so **zero WAV bytes uploaded**. `s1_browser_smoke.py` was a required source dependency, not launched as a diagnostic.

Approved manifest SHA-256: `5743f381dd386347df3ae6d750a3b133c57d1f58921b32c5d0c7c62d5065ac04`. All51 selected remote identities verified before tests, after tests and after audits. Parent independently matched every51 manifest entry to current local raw file bytes; no stale remote-source substitution. The CPU union is NOT a complete activation-package manifest.

### Environment, commands and actual outcomes

**linux-test / Linux / exact bound CPython3.12.16**; executable/version/prefix checked separately from required imports. NumPy2.3.5 differs from shared2.5.5, unchanged/disclosed; aiohttp3.14.5, websockets17.4, httpx0.29.0 observed. Windows control driver: registered `py -3.14`, CPython3.14.7. No installation or dependency repair.

Actual transfer commands (machine paths omitted, expanded argv retained privately):

```text
py -3.14 -I <private-operator>/operator.py preview
  --replace live/cases/s1b-tool-flow-v1/manifest.json
  --replace live/s1_browser_scenario.py
  --replace live/s1_browser_smoke.py
  --replace live/sophon_live/adapters.py
  --replace live/sophon_live/realtime.py
  --replace live/tests/test_realtime_vad_segmentation.py
  --replace tag/plugin/sophon_realtime/duplex.py
py -3.14 -I <private-operator>/operator.py upload
py -3.14 -I <private-operator>/operator.py verify
```

Each exited **0**. `operator.py` calls the existing source-sync preview/upload/verify APIs, not an alternate copier. Strict expected SSH identity/host keys, no forwarding/multiplexing, bounded commands. Linux commands execute with bound interpreter, source cwd and contained task environment via SSH stdin. Symbolic rendering of actual CPU invocation: `cd <remote_source_root> && env <contained task variables> <linux-test-python> -B -`, stdin=`cpu.py`. Exact argv/environment and transported UTF-8/LF script SHA are in `remote-operator/cpu.command.json`; script SHA `f0d1d47a5f2ccb0b192bb8c332c183054773d8efe040031c14450c0315ab709c`. This was an executed driver, not an unrun suggested `-m unittest` command.

Exact executed selection excerpt (native discovery first, no manual sys.path edit):

```python
patterns = ['test_s1b_native_correlation.py', 'test_s1b_native_roundtrip.py',
            'test_s1_input_ingress.py', 'test_s1b_direct_readonly.py',
            'test_s1_browser_annotations.py', 'test_realtime_vad_segmentation.py']
loader = unittest.TestLoader()
suite = unittest.TestSuite()
for pattern in patterns:
    suite.addTests(loader.discover('live/tests', pattern=pattern))
result = unittest.TextTestRunner(stream=log, verbosity=2).run(suite)
```

| CPU module | PASS |
| --- | ---: |
| Native correlation | 29 |
| Native producer roundtrip | 2 |
| Input ingress | 27 |
| Direct-readonly guards | 27 |
| Browser annotations | 18 |
| Adjacent pinned VAD segmentation | 4 |
| **Total** | **107** |

**107 tests, zero failures/errors/skips, exit0.** The first five requested modules account for103; four adjacent segmentation regressions verify the approved manifest-pin consumer. All10 v3 changed Python files compiled by the actual `py_compile.compile(source, cfile=<task>/pycache/<relative-file>.pyc, doraise=True)` loop, exit0. Source pins checked before and after. Interpreter, imports, compile, tests, audits A/B, final source verification and successful final collection each exit0; initial corrected driver/collector failures remain attributed below.

Compiled files:
- `live/sophon_live/adapters.py`
- `live/sophon_live/realtime.py`
- `tag/plugin/sophon_realtime/duplex.py`
- `live/s1_browser_scenario.py`
- `live/s1_browser_direct.py`
- `live/tests/test_s1_input_ingress.py`
- `live/tests/test_s1b_native_correlation.py`
- `live/tests/test_s1b_native_roundtrip.py`
- `live/tests/test_s1_browser_annotations.py`
- `live/tests/test_realtime_vad_segmentation.py`

Exact uploaded files (all other union entries unchanged):
- `live/cases/s1b-tool-flow-v1/manifest.json` — reviewed replacement
- `live/s1_browser_direct.py` — addition
- `live/s1_browser_latency.py` — addition
- `live/s1_browser_scenario.py` — reviewed replacement
- `live/s1_browser_smoke.py` — reviewed replacement
- `live/sophon_live/adapters.py` — reviewed replacement
- `live/sophon_live/realtime.py` — reviewed replacement
- `live/tests/test_diagnostic_viewer.py` — addition
- `live/tests/test_realtime_vad_segmentation.py` — reviewed replacement
- `live/tests/test_s1_browser_annotations.py` — addition
- `live/tests/test_s1_browser_latency.py` — addition
- `live/tests/test_s1_input_ingress.py` — addition
- `live/tests/test_s1b_native_correlation.py` — addition
- `live/tests/test_s1b_native_roundtrip.py` — addition
- `tag/plugin/sophon_realtime/duplex.py` — reviewed replacement

### Audit A — installed Tag and activation boundary

**ENV-CONFIRMED:** installed editable **sophon-realtime-tag1.5.0** maps to a different project root than the transferred **1.6.2** package. Distribution direct_url.json, editable finder and launcher agree. The transferred tree is NOT the installed import path. Exact machine paths/executable mapping remain privately in `remote-operator/audit-a.json` and `audit-a-activation-procedure.json`, not repository configuration. Resident in-memory implementation is UNVERIFIED; upload did not activate it.

Candidate next activation procedure, NOT executed:

1. Separately authorize mutation of the external serving editable binding and one controlled protected native restart. Establish the actual service owner and exact approved restart command first; neither was established by this audit.
2. Verify a COMPLETE target Tag package/deployment manifest, local build backend and rollback identity. The51-file CPU union alone is not full activation payload acceptance. pip26.3/setuptools80.10.2 observed; wheel distribution absent, which alone does not prove a required repair. No install/build/activation attempted.
3. Only under that approval, candidate offline editable-repoint command:

```text
<installed-native-python> -m pip install --no-index --no-deps --no-build-isolation -e <verified-transferred-tag-plugin>
```

Exact expanded argv is privately saved, not executed. Repointing changes editable metadata/disk, NOT resident imports; then the established owner must execute its separately approved controlled restart and fresh-process source identity verification. No honest exact service restart line is available yet; do not guess one. Replacing exact installed sources is an alternative requiring full reconciliation/restart/approval too; copying duplex.py would not turn metadata1.5.0 into1.6.2 evidence.

**Do not use tag/start.sh as an activation-only shortcut:** it can stop an old PID, start MPS/server, poll/warm up and invoke client_example.py, exceeding this CPU/audit grant. Native/ASR/model/browser testing remains separately gated after activation. No environment or service mutation occurred here.

### Audit B — actual tokenizer and native renderer branch

**CHECK-CONFIRMED** on real local **Qwen2Tokenizer**, not just standalone Jinja. Configured model mapping was traced through stage-0 thinker tokenizer into native session/plugin configuration. Local-only built-in tokenizer (`local_files_only=True`, `trust_remote_code=False`, HF/Transformers offline), no weights/model/ASR/inference/network. `thinker/tokenizer_config.json` contains a single-string implicit-default chat_template matching thinker/chat_template.jinja; no named default/tool_use selection.

Template SHA-256 `3636d0f0bd6bef02654cdffdc447b79cb2cef8ab02cc75267345946291a489e4`. Actual `apply_chat_template(messages, tools=normalized_tools, ...)` succeeded and emitted literal `<tools>` **AND both actual switch_script/mario_skill signatures and contract parameters**. No-tools control emitted neither tags nor signatures. Actual render SHA `e3227160acef5613317bc6bf5d1bd1ce544f649c96d568a4338cabb7dad2a533`.

AST-extracted installed `_render` (750–759) and transferred `_render` (1070–1079) each made **one tools-aware apply call, zero flatten calls**, matching rendered bytes. Fallback triggers on an exception OR successful output missing literal `<tools>`; **neither happened for the audited fixture**. This is not a claim that every possible history avoids fallback, that flatten causes observed slowness, or that the resident tokenizer/model/live effective prompt matches this disk audit.

### Concurrency audit disposition

Local source findings remain unchanged: bare RouteSession returns busy while active; direct application has one queued worker, cancels/fences old input and waits for cancellation cleanup, not parallel skills. A non-cooperative runner can prolong cleanup/next-tool admission. switch_script checks closed/generation/deadline, NOT live application input_item_id at mutation. No-await switch does not establish application-owner equivalence. No stale-switch interleaving/latency was executed or proved by that audit; no fix authorized or made. Linux direct-readonly checks add current-source evidence for existing cancellation/old-output witnesses, not universal scheduling guarantees.

### Containment, corrections and parent acceptance

All new remote logs/tmp/home/library caches/compiled outputs remained under the bound task-owned artifact directory; external venv untouched. Installed editable/config/template/source/launcher audit-target hashes unchanged. Final tmp/localappdata/source-sync staging empty. Only an exact empty task-owned TorchInductor scratch directory needed extra cleanup; no unrelated process killed/service signaled/data deleted. Test async/executor cleanup completed. Evidence retained.

Private import/GBK/quoting errors and collector scratch assertions were corrected without product/test/gate edits. Retained final_collect_v2/v3 receipts have exit1 for scratch detection; successful **final_collect.command.json exit0** independently agrees with its transported script SHA and all16 bundled JSON/log objects. Parent initially compared Windows CRLF script bytes with the stdin-transport hash (exit1); corrected checker verifies actual decoded UTF-8/LF stream, exit0. Raw repository source hashes were NOT normalized/weakened. Nonfatal Transformers rope warning/asyncio slow-task notice are not failures or latency measurements. Oversized local handoff staging commands also failed shell parsing before execution; split commands succeeded, no partial product writes.

Parent verified all51 current local manifest pins, exclusions/showroom nonselection,107PASS/compile10, successful receipts/script/bundle and containment. Final parent check exit0: all68 protected local source/showroom/WAV hashes and all51 current-source union pins unchanged, non-v3 CURRENT sections byte-identical, canonical paths/references/command excerpt valid, scoped three-record git diff --check exit0 (nonfatal newline warnings only). Evidence: final-parent-checks.json / final-canonical-diff.log. Private leaf `v3-linux-verification-20261209-tf380cxp`: operator `remote-operator/redacted-report.json`, manifest-approved.json, cpu-tests.log/results, command receipts, audit-a.json, audit-a-activation-procedure.json, audit-b-render.json, final_collect.command.json/stdout, containment-cleanup.json. Parent `parent-linux-handoff-validation.json`, parent-source-check.json, local-concurrency-audit.json. Exact expanded machine/SSH/activation values remain private.

### Next gate — CPU/source PASS; activation HOLD(category3)

Previous Linux current-source resource blocker RESOLVED; authorized verification/audit batch COMPLETE. Overall native activation held: separate editable/install/restart authority, complete activation-package/build verification and established protected-service owner/control command missing. Generated state/upload/CPU success is not authority. No model/ASR/session/service/browser-smoke operation, local product/showroom/prompt/schema/default edit or Git lifecycle. Targets800.000/1800.000 ms remain provisional and UNMEASURED.

Proposed exact NEXT approval line (NOT current approval or an executed command):

> Approve a bounded v3 activation-only gate: verify/sync the complete Tag 1.6.2 package with mandatory exclusions, confirm the serving build backend and protected-service owner/restart command, then repoint the editable package offline and perform one owner-approved native restart/reload. Verify fresh-process source identity. No ASR load, inference/test session, browser smoke, prompt/default change or unrelated service operation.

Exact editable candidate recorded above/private; an exact runnable restart command cannot honestly be supplied until owner/control binding exists. Preserve concurrency/mutation caveat; stronger application-owner guarding is a separate product correction. Later live diagnostic needs fresh bounded window/session authority/reserved capacity; no renewal of expired allowances or reconfirmation of approved targets/annotations/transport. Stop here.

## Linux CPU verification and read-only audits — actual approval 2026-12-09

Actual user decision: “Authorize bounded source transfer (with mandatory exclusions) to the configured linux-test environment (CPython 3.12.16) to run current-source CPU regression verification” for this v3 correlation/annotation delta. Also authorized read-only installed Tag reconciliation, configured tokenizer/chat-template versus flatten audit, and RouteSession barge-in/context-mutation concurrency audit. This supersedes only the prior transfer/CPU-test resource stop; previous offline acceptance and runtime limits remain intact.

No installation, activation/restart/live service/model/ASR session or s1_browser_smoke. No product/audit-target source edits. Transfer uses the existing mandatory-exclusion helper and selected private binding/artifact root, never another server. Showroom plan/files and unrelated work remain excluded/unchanged. Primary owns this plan/CHECK/CURRENT and local concurrency audit; one server operator owns remote transfer, focused CPU verification and installed-plugin/template reads; no overlapping writers or child delegation. Stop after verification, report exact next activation authority/procedure without executing it.

## Local read-only audit validation — 2026-12-09

`py -3.14 -I -` (standard-library source AST/hash/path/reference assertions), exit **0**. Windows-control actual interpreter/environment retained privately in `parent-control-environment.json`; no product/module execution. Confirmed busy branch, no application-input/epoch check in `_eligible/_apply`, and no await before synchronous switch mutation. Verified **68 protected local source/showroom/WAV hashes unchanged**, all non-v3 CURRENT sections byte-identical and canonical record paths/references contained/resolved. Private `parent-source-check.json` is source-check evidence, NOT concurrency/latency/runtime proof. Scoped `git diff --check` on the three canonical records also exited **0**, with nonfatal newline warnings only. Linux run and installed/template audit remain pending their operator handoff.

## Read-only RouteSession barge-in / context audit — 2026-12-09

**CODE-CONFIRMED, not a measured concurrency/latency run.** This audit changes no source and adds no tests:

- Bare `RouteSession.execute` rejects a distinct call/new input with `busy` while `_active` is set (`s1_routes.py:218–219`); it does not queue or run two skills concurrently. A matching duplicate shares its originating task (`203–211`). A passed deadline alone does not free admission; the old task must reach cleanup. The active check occurs before adopting a new input/generation (`234–243`).
- The actual direct application has ONE `execute_tools` worker and a bounded queue (`s1_application.py:202,427–448,544–565,626–628`). Barge-in speech updates `current_input`/epoch then `fence_results()` cancels the owned execution and invalidates pending delivery (`386–395,475–487`). New proposals queue behind old cancellation/join; the default application does NOT deliberately run concurrent skills or call a still-busy RouteSession from a second worker. Epoch/item are checked before execution and after completion (`548–550,578–585`).
- Cancellation of the awaited route call cancels and joins its claim (`s1_routes.py:246–253`); the worker resumes after cleanup, marking the old delivery stale (`s1_application.py:587–594`). This relies on cancellation-cooperative borrowed skill implementations. `asyncio.wait_for` may await cancellation cleanup: nominal timeout is not a hard cleanup/next-turn latency bound. No runtime/GPU/business cancellation completion or absence of head-of-line delay is proved.
- **`switch_script` does NOT explicitly re-verify the application's current `input_item_id` immediately before context mutation.** `_eligible` checks only closed state, route generation and deadline (`s1_routes.py:275–290`); admission checked the input earlier. The switch block has no await, so eligibility-to-switch is atomic with respect to ordinary cooperative event-loop scheduling, but it is not an application-owner callback or epoch equality check. `ScriptCore.switch` checks target/action and mutates context/revision, not current audio ownership (`s1_core.py:226–231`).
- Application barge-in changes app ownership before a later new call advances route generation. Therefore do not equate route generation or context.revision with immediately current audio ownership. A scheduling gap before cancellation is observed must not be called impossible from these source guards alone; an actual stale-switch interleaving was NOT executed/proved here. Result fencing does not roll back a context mutation. Preserve this as an explicit audit caveat for the activation/live gate, not an authorized product correction or a claim that GPU cancellation succeeded.

Existing source witnesses: direct-readonly `test_new_speech_cancels_owned_skill_and_fences_old_result` covers cooperative cancellation/old-output fencing; `test_s1_routes.py::test_concurrent_duplicate_shares_skill_and_busy_rejects_new_input` specifies the bare route busy branch. These were READ here, not rerun locally. Required selected-Linux direct-readonly checks remain with the sole server operator. Private bounded finding: `local-concurrency-audit.json` under this batch's evidence leaf.

## Historical Step2 local handoff — 2026-12-08 Windows offline PASS

Approved metadata transport AND approved annotation integration are implemented; no design/annotation reapproval is pending. Original category5 source-level blocker is resolved by the ordered, exact-buffer native adapter and immutable request snapshots, CHECK-CONFIRMED in Windows memory/AST tests. Native model/runtime activation is NOT confirmed. Current remaining boundary is category3: required current-source selected-Linux product verification cannot be performed under the retained no-upload limit. Do not promote old Linux/v2 tests or installed editable Tag1.5.0 into evidence for this local1.6.2-source delta. This blocks overall DONE/activation, not retention of the passing offline fix.

Final owners: all children finished; primary owns final source/check handoff and any targeted correction. Native owner handed core23PASS + existing6PASS to primary; primary completed metadata-only exact-state handler and genuine request-ID latch receipt, then integrated the actual producer roundtrip. Live owner handed169PASS before final receipt strengthening; annotation owner handed67PASS. These overlapping interim totals are NOT added together. Final assembled affected suite is272run/272PASS/0skips, exit0, Windows-test CPython3.12.16. Selected Linux current-source tests unrun; no upload/install/model/ASR/service/deployment occurred.

Exact changed scopes (pre-existing content retained):
- Product: live/sophon_live/realtime.py, live/sophon_live/adapters.py, tag/plugin/sophon_realtime/duplex.py.
- Annotation tooling/data: live/cases/s1b-tool-flow-v1/manifest.json, live/s1_browser_scenario.py, live/s1_browser_direct.py.
- Tests: new live/tests/test_s1_input_ingress.py, test_s1b_native_correlation.py, test_s1b_native_roundtrip.py, test_s1_browser_annotations.py; existing test_realtime_vad_segmentation.py ONLY approved manifest hash updated. Existing test_s1b_direct_readonly.py bytes unchanged; its guards/tests remain active.
- Usage docs: live/README.md, live/S1_BROWSER_TEST.md (readiness/annotation wording only); canonical plan/CHECK/CURRENT. No showroom plan, prompts, tool/protocol schema identifiers, dependency/install/config bindings, WAV bytes or unrelated files changed.

Metadata-only control latches exact state.audio_buffer after preceding append tail and updates only the owned metadata key, preserving unrelated metadata and the same native config/runtime/prompt/tools/policy objects/generation. It does not call the ordinary runtime rebuild. The native receipt echoes the exact update event_id only AFTER latch; Live requires BOTH this proof and matching owner, not generic metadata echo. Ordinary legacy updates delegate unchanged. Direct gateway buffers candidate onset until existing VAD allocates a real ID, preserving PCM/frame remainders/order and idle/trailing silence; the checked Live admission/policy methods are AST-identical to the dirty baseline.

Per-buffer voiced ownership survives preroll/remainder/merge/retry/follow-up/speculative release. Missing/mixed/retired/stale source is unbound/suppressed, never relabeled with current metadata. Independent review found a P1 in an intermediate quiet-remainder optimization: later zero fragments could dilute old voiced A and falsely select B. Primary reproduced RED, retained bounded per-sample provenance for <=319 remainder samples and added split/unsplit voiced-A and quiet-A regressions; GREEN29native tests. This was an ordinary in-scope correction, not an acceptance weakening. Genuine-latch proof also reproduced RED against a same-owner generic echo; strengthened receipt GREEN54Live/direct tests. Combined actual original Tag buffer/request/bridge -> adapter polling -> gateway -> application executes the real read-only fixture once; absent/mismatched/old tokens reject with zero operations, GREEN2tests. Intermediate fixture-only threshold/import-shadowing errors were corrected without changing VAD thresholds or production assertions.

Approved source endpoints now consumed by direct markers:14760/135840/78480 exclusive at24000Hz, user_approved_energy_estimate_v1, linguistic_ground_truth=false, pinned WAVs unchanged. Historical unannotated recordings remain incomplete. Provisional800.000/1800.000 ms diagnostic targets remain recorded, NOT offline gates or measured results. Target miss retains this fix and proceeds to same-run bottleneck diagnosis without model-attempt renewal.

Next: explicit source-only transfer/verification authority for selected-Linux CPU tests (mandatory sync exclusions unchanged), then separately authorize/reconcile activation of the actual installed plugin source and a NEW bounded diagnostic readiness window/attempt. Do not silently install/change editable roots or restart protected native services. No target/annotation reconfirmation is needed. Fresh receipt/unused allowance, one assistant diagnostic plus reserved human capacity and standard cleanup are still required; prior R12 URLs/receipts stay expired. Exact CLI/verification commands remain in CHECK. No latency/complete four-hop trace/physical-audibility or GPU-cancellation claim.

## Final Step2 commands and evidence (Windows offline only)

`<windows-test>` below is the exact `venv_python` from the private test-session binding, not a PATH alias. Role/OS/interpreter/import receipts are retained privately: Windows-test / Windows 11 / CPython 3.12.16. Private machine paths are intentionally not copied here.

Actual final combined invocation: `<windows-test> -B -c <program below>`, exit **0**, **272 tests PASS**, no skips. The program is copied verbatim from `combined-final-command.json`:

```python
import unittest,sys
loader=unittest.defaultTestLoader
suite=unittest.TestSuite([loader.discover('live/tests',pattern='test_s1b_native_*.py')])
for name in (
 'live.tests.test_s1_input_ingress','live.tests.test_s1b_direct_readonly',
 'live.tests.test_realtime_query_readiness','live.tests.test_realtime_terminal_status',
 'live.tests.test_realtime_timing','live.tests.test_ui_mode','live.tests.test_s1_adapter_acceptance',
 'live.tests.test_realtime_vad_segmentation','live.tests.test_s1_browser_annotations',
 'live.tests.test_s1_browser_direct.DirectSequenceTests','live.tests.test_s1_browser_direct.DirectRunnerTests',
 'live.tests.test_s1_browser_direct.DirectEvidenceTests','live.tests.test_s1_browser_latency',
 'live.tests.test_s1_recording_integration'):
 suite.addTests(loader.loadTestsFromName(name))
for test in loader.loadTestsFromName('live.tests.test_s1_browser_scenario.ScenarioTests'):
 if 'test_actual_chrome_' not in test.id():suite.addTest(test)
result=unittest.TextTestRunner(verbosity=1).run(suite)
sys.exit(not result.wasSuccessful())
```

Actual final compilation (private task-owned `PYTHONPYCACHEPREFIX`), exit **0**, all 10 files:

```bash
<windows-test> -B -m py_compile   live/sophon_live/adapters.py   live/sophon_live/realtime.py   tag/plugin/sophon_realtime/duplex.py   live/s1_browser_scenario.py   live/s1_browser_direct.py   live/tests/test_s1_browser_annotations.py   live/tests/test_s1b_native_correlation.py   live/tests/test_s1_input_ingress.py   live/tests/test_s1b_native_roundtrip.py   live/tests/test_realtime_vad_segmentation.py
```

Additional final preservation assertions, exit **0**: native runtime/prompt method ASTs and long prompt literals match the saved dirty baseline; Live `_guard`, `_queue_tool`, `_validate_tool_call`, `_sys` ASTs unchanged; existing direct-readonly test bytes unchanged; all three WAV hashes and approved endpoints/rate verified. Scoped `git diff --check`, exit **0**, emitted only non-fatal LF-to-CRLF warnings; no newline normalization performed. Final documentation acceptance also exited **0**: all four new untracked tests passed AST/whitespace checks; canonical state, embedded command syntax and affected document references passed; other CURRENT plan sections were preserved byte-for-byte. Receipt: `final-handoff-checks.json`. The final scoped `git diff --check` after handoff edits also exited **0**, with only the same non-fatal newline warnings.

Authoritative private evidence directory: `s1b-step2-parent-20261208-session1` under the user-local Sophon evidence root. Leaf files: `combined-final-command.json`, `combined-final.log`, `compile-final.log`, `final-source-checks.json`; targeted RED/GREEN logs: `fragment-provenance-*`, `latch-proof-*`, `native-handler-*`, `quiet-remnant-*`, `vad-pin-*`, plus `roundtrip-final.log`. Logs retain actual failures and subsequent corrections, not just passing summaries. Annotation/Live/native owner receipts remain supporting overlapping evidence, not additional independent test totals.

Selected-Linux current-source regression, real Chrome/native/model/GPU/ASR, real Silero inference, loaded-plugin activation, full trace correlation, measured latency and physical audibility: **UNRUN / UNVERIFIED** for this batch. Inert local HTTP acceptance fixtures do not qualify as product/model-service testing. Earlier installed-source reads and old Linux passes are not current-source activation/qualification evidence.

## Step2 actual user approval — metadata transport and annotation integration

Actual user approved: "Approve the existing `session.metadata.input_item_id` transport for bounded v3 ordered buffer/request correlation, retaining all ownership guards, frozen instructions/tools invariants, and offline-only limits." Also approved exclusive24000Hz endpoints turn1=14760,turn2=135840,turn3=78480 and manifest/consumer integration in this offline batch. No further annotation or transport approval is pending for that specified objective.

Implementation acceptance: metadata-only session.update must not mutate/reload/reset native instructions/tools/direct policy; only ordered identity latching before corresponding audio and immutable originating-request owner snapshots. No latest-session-metadata stamping at planning/publication. Missing/mixed/mismatched/stale owners fail closed. Preserve prompts/tool schemas/showroom plan, unrelated dirty content, legacy behavior and all Live guards. Approved annotation provenance is user-reviewed ENERGY ESTIMATE, not exact linguistic ground truth; keep WAV bytes/pins and historical evidence meaning unchanged. No live/models/services/ASR/deployment/install/upload authority follows.

Owners: primary correlation/Live test scope and canonical records; tooling owner manifest/direct-scenario/annotation consumer and focused tests only; server operator bounded read-only follow-up on installed update/state hooks to establish first-buffer latch before product correlation edits. No duplicate writer. Inspect actual installed control ordering/state creation; configuration transport alone does not prove buffer ownership. Continue unchanged authorized implementation/tests continuously; only a confirmed canonical material boundary stops affected work. Passing annotation work does not close correlation acceptance.

### Step2 concrete native adapter decision and ownership handoff

Installed-source follow-up (five bounded reads, exit0) proves no supported pre-audio state-aware plugin hook: prepare_runtime_config precedes create_session_state; runtime_config_for_update has no state; prepare_prompt_config is after PCM processing and may not run for early chunks. Evidence: installed plugin.py296-300,427-446; manager.py487-519; control.py262-289; runner.py972-1004; model_channel append path. Merely returning metadata in runtime config would violate acceptance.

In-scope implementation decision: reuse Tag's existing bounded framework-adapter pattern (_same_voice_patch/_fence_floor_patch) for a metadata-ONLY control interception with the exact session model_state.audio_buffer, waiting preceding append tail. Do not edit installed framework files or schema definitions. Only latch owned input identity and preserve/echo metadata; no native runtime/config-generation/prompt/tools/sampling reset/rebuild. Other control updates delegate unchanged. Version/API mismatch must fail closed for the negotiated correlation path, not fabricate ownership. Focused original-source AST tests must verify the exact-state/first-buffer and frozen-state invariant. This supplies the missing binding within the already approved Tag implementation objective; no new public control event or runtime operation is inferred.

One writer per scope: Native owner duplex.py + new Tag-focused test module; Live owner realtime.py/adapters.py/direct-readonly and focused ingress tests; tooling owner manifest/scenario/direct annotation consumers/tests; primary owns records and final combined producer->gateway->application join after writer handoffs. No overlapping source writers. Gateway must not forward onset PCM under the previous ID: bounded candidate buffering until actual VAD allocation, then ordered metadata latch before release, preserving remainders/order and idle/trailing silence. Mixed/ambiguous source ownership remains unbound, not borrowed. Parent verifies assembled behavior, not child status labels.

### Step2 annotation owner handoff and dependent-pin correction

Annotation implementation complete (correlation remains active): manifest now carries approved exclusive endpoints14760/135840/78480 at24000Hz with user_approved_energy_estimate_v1 provenance, linguistic_ground_truth=false and threshold-sensitivity-not-confidence-bounds. Manifest/scenario/direct consumer plus new test_s1_browser_annotations.py only; no WAV bytes or existing schema identifiers/tool text changed. Whole-manifest SHA256 is82fa72a1822f856bad802873c4d601ee569ab31dca52a1a222b338c2765137c1. Historical unannotated evidence stays incomplete; no retroactive annotation attachment.

Actual tooling-owner checks: initial RED18-test-development suite began with16 tests/exit1 for missing behavior, final Windows-control3.14.7 annotation suite18PASS/exit0. Combined Windows-test3.12.16 offline suite67PASS/exit0 (annotation, DirectSequence/Runner/Evidence, browser latency, recording integration and non-Chrome ScenarioTests); exact unittest loader script retained in private v3-approved-energy-annotations-20261208-session1/combined-offline-command.json. All3 changed Python files compiled on BOTH roles, exit0 each; safe control CLI help/stdout/empty-stderr and scoped diff whitespace check exit0. No browser/live fixture servers/models/remote operations.

Newly affected related support file, parent owns: live/tests/test_realtime_vad_segmentation.py separately pins manifest. Ran `<windows-test> -B -m unittest live.tests.test_realtime_vad_segmentation -v` RED exit1 (4 pin failures); changed ONLY the old whole-manifest hash to the approved new hash, retaining all assertions/audio pins; reran exact same command GREEN exit0,4PASS. This is ordinary consumer-pin alignment, not permission to weaken native lifecycle receipts or assertions. Parent evidence leaf s1b-step2-parent-20261208-session1 holds both logs/commands.json. Compile of parent-owned pin change and final combined checks pending other writer handoffs. Source versions after correlation edits require affected retest; do not add overlapping check counts as independent test totals.

### Combined acceptance seam — genuine latch receipt, not metadata echo

Installed old control already echoes preserved session metadata without latching a buffer. Therefore owner-value echo ALONE must not qualify native binding. The sender must distinguish the new state-aware latch acknowledgement (for example exact existing event_id request correlation emitted ONLY after successful native latch) from generic/old session.updated. Metadata requests must not manufacture their own receipt proof. Missing/stale/wrong/unbound acknowledgements, including same-owner generic echoes, must send no associated PCM. This adds no tool/schema definition or prompt change; it verifies the actual operation boundary required by approved ownership semantics. Parent combined roundtrip test owns the actual production Tag snapshot/publication -> Live gateway -> application join after Native/Live writer handoffs; hand-tokened fixtures alone are not acceptance.

## Latest v3 ingress authorization — current execution handoff

Actual user decision authorizes ordered gateway-to-native input_item_id ingress, bounded remote READ-ONLY installed native append-parser inspection, and conditional offline implementation in realtime.py/adapters.py/Tag duplex plus focused tests. Full decision is captured in plan. If parser strips/ignores/rejects append metadata, user explicitly requires STOP BEFORE product edits and smallest EXISTING supported alternative for one-line approval. Prior ingress-authority blocker below is historical and no longer awaiting that same approval.

Primary owns plan/CHECK/CURRENT and final classification; server operator owns installed-framework source-only inspection; waveform analyst independently proposes reviewed-candidate endpoints from three checked-in WAVs. No implementation child/writer yet. Private session2 baseline hashes capture current dirty source/records without reset/stash. No product edits, uploads, installs, protected probes, services/model/ASR calls or deployments. Existing prompt/schema/showroom/WAV/consumer files stay unchanged. Other active records preserved.

Current disposition: installed parser strips metadata; explicit Step1 STOP honored. Supported alternative below awaits one-line approval; waveform candidates await user signoff. Both analysis owners finished, no product writer/child active. Current approval is NOT permission to implement a stripped-field workaround. Provisional800.000/1800.000 ms targets already confirmed; no reconfirmation needed. Waveform proposals are unapproved annotations until user signs off.

### Installed-parser result — CODE-CONFIRMED, user-required STOP

ENV-CONFIRMED selected Linux CPython3.12.16; installed vllm-omni0.30.0/vllm0.30.0/duplexjev-vllm0.3.0; editable sophon-realtime-tag1.5.0. Installed plugin source is separate from uploaded tree (uploaded metadata1.6.2). Interpreter matches installed Tag startup selection and vllm shebang. No claim that a live process loaded either tree. No machine connection/reference paths in this record.

Actual chain: Realtime serving -> envelope/translate_realtime_command -> build_append_audio/decode_audio_append -> REALTIME_INPUT_HINT_KEYS selection -> AppendAudio.payload -> runner._on_append_audio payload reconstruction -> buffer.prepare_append. Top-level input_item_id and metadata.input_item_id are silently STRIPPED. Nested vad.input_item_id survives hint copying but final runner payload drops it. event_id becomes internal realtime_event_id, also absent from buffer payload. No parser error is needed to lose identity.

Distribution-relative installed source evidence (not checkout paths):

| Source | Lines | SHA256 |
| --- | --- | --- |
| `vllm_omni/entrypoints/duplex/serving.py` | 590-614,640-655 | `1a435e76f42364f075a5f63c52480c97d3fd45b6dcd3092addd50de9d18de16a` |
| `vllm_omni/engine/duplex/realtime_commands.py` | 117-138,210-211,294-345 | `3780c7e224a82d81373ae6f95b5a3be0ff8a5ccdac3b91378aad966eaa766765` |
| `vllm_omni/protocol/realtime/audio_input.py` | 55-71,163-166,225-271 | `d04a4170eb39a265785661a47ea6753024ada2e0acc285f5de986b93f246d2b7` |
| `vllm_omni/engine/duplex/commands.py` | 61-77,94-119 | `90601860622f8d4f16b0bd01d6bb5e10670c5c8284b252d6e6df1c481e1a13e8` |
| `vllm_omni/engine/duplex/session/runner.py` | 548-557,796-977; decisive878-895,972-977 | `b318b32fb65870688e603985c43c2178a78f6e64ec45d0c2cc4f2cc4868c4358` |
| `vllm_omni/engine/duplex/config.py` | 577-597 | `1c4c92f967b0adf5cc1ea62df88ecde38d1e616a16c3854b4f57a4e0a4991a33` |
| `vllm_omni/engine/duplex/session/control.py` | 200-265 | `8ae0f8b6c7e84d1c17bc80ee802673908926890b7415f0d9ff4aef6253d7feda` |
| Installed Tag `sophon_realtime/duplex.py` | 250,352-359,700-726 | `2606ea03a618fe6ebd503accfb1c02bcf3b27d5e45796e0b5b95e3acd28f1f06` |

Material category5 confirmed: direct append-field preservation assumption disproved. Explicit Step1 condition requires STOP BEFORE product edits, which is honored. The two later user "continue" instructions continue the inspection/report, not approval of an unpresented alternate channel. No product/test/guard/prompt/schema/WAV/manifest/consumer/showroom edits and no native fix claim. Source inspection proves installed disk behavior only, not activation or latency.

### Smallest existing supported alternative — pending one-line approval

Supported transport is session.update -> session.metadata.input_item_id -> UpdateSession.patch -> control.on_session_update -> DuplexSessionConfig.apply_realtime_update -> config.extra_body.realtime_metadata.input_item_id -> plugin.runtime_config_for_update(candidate_config,current). Installed config.py594-597 and control.py230-237,261-265 establish preservation/invocation; installed Tag hook is duplex.py716-726. Parent inspected current checkout counterpart `tag/plugin/sophon_realtime/duplex.py:949-960`: it also does NOT consume realtime_metadata. No assumption that configuration state already identifies an audio buffer.

Illustrative existing native message (NOT SENT):

```json
{
  "type": "session.update",
  "event_id": "<unique_update_event_id>",
  "session": {
    "metadata": {
      "input_item_id": "<gateway_owned_input_item_id>"
    }
  }
}
```

This confirms a supported transport ONLY TO THE PLUGIN CONFIG boundary. It is NOT already per-input correlation. Proposed implementation must preserve unrelated metadata/prompts/tools, serialize update/acceptance and corresponding audio on the same native connection, prove the correct buffer latches identity BEFORE audio/turn reset (including first turn, preroll, merging/remnants), and freeze each originating request. A later session update must never relabel an older request. Do not copy latest metadata during publication/planning and call it verified. Missing/mixed/stale/superseded ownership must still fail closed. Turn.signal.payload is not an equivalent: installed turn signaling changes turn state and does not forward arbitrary metadata to buffer. No framework-schema/new-control-protocol implementation is approved implicitly.

One-line proposed decision: "Approve the existing session.metadata.input_item_id transport for the bounded v3 ordered buffer/request correlation implementation, retaining current guards and offline-only limits." This alternative approval has NOT been received. Continue after actual approval; if existing hooks cannot establish ordered buffer latching, return that concrete gap rather than claiming configuration transport is sufficient.

### Step1 / waveform execution receipt and unrun Step2

- Strict selected SSH alias host/user/port resolution verified. Eight final bounded remote inspections exited0: selected native interpreter with `-I -B -` and stdlib importlib.metadata/Path/AST stdin scripts for distribution metadata and the source chain above. No framework/model imports, remote writes/uploads/install/tests/service/model/ASR/GPU/log/process inspection. Two initial local driver errors (SSH option-output parsing and Windows decoding) exited1 and were corrected without weakening identity/trust/forward/auth policy.
- Waveform `py -3.14 -I -` inline stdlib analysis exit0; registration/stdlib import verification exit0, CPython3.14.7 Windows-control. Candidates remain proposals, not signed-off annotations.
- Local product/test pre-gate baseline assertions `py -3.14 -I -` exit0. Temporary record checker initially exit1 because it looked for IN_PROGRESS in generic CURRENT title; corrected to the active S1B section and reran exit0, no document/acceptance weakening. Final `py -3.14 -I - <v3 STOP/alternative/candidate/local-link/product-baseline/WAV-pin assertions>` exit0: all3 canonical records agree,3 local links resolve,4 product/test baselines unchanged,3 WAV pins intact. Its first attempt exit1 matched only the wording stripped rather than CURRENT wording strips; corrected the checker lexical stem, with no record/runtime acceptance changes. Exact local outcomes retained in private session2/local-checks.json.
- Step2 code implementation, new producer/roundtrip tests and compilation NOT RUN because parser stripping invokes explicit stop. Existing27PASS tests are historical same-source guard evidence, not new native correlation acceptance. No live readiness or performance evidence.

### Waveform proposals completed — user review/signoff still pending

Read-only Windows-control CPython3.14.7 stdlib analysis, `py -3.14 -I -` inline wave/struct/math/hashlib program, exit0. Registration/import verification `py -0p && py -3.14 -I -c <sys/wave/struct/math/json/hashlib checks>` exit0. No listening/model/test execution or waveform/manifest/consumer edits. All file and PCM hashes/rates/counts match the existing pinned manifest.

Method: source mono PCM16 24000 Hz, nonoverlapping120-sample/5.000 ms RMS windows aligned at0; threshold -60 dBFS (RMS32.768 PCM16 units). Candidate is exclusive end of last qualifying window plus one120-sample/5.000 ms guard. File-relative timestamp_ms = sample*1000/24000; this is a source audio position, NOT wall/monotonic time or a timed trace. Review interval spans -45 through -65 dBFS thresholds with the same guard, NOT a confidence interval.

| Exact clip under `live/cases/s1b-tool-flow-v1/` | Proposed exclusive speech_end_sample | File-relative timestamp_ms | Below-threshold remaining tail | Threshold-sensitivity review interval |
| --- | --- | --- | --- | --- |
| `turn1.wav` | 14760 | 615.000 | 749.500 ms | 13800-14760 / 575.000-615.000 ms |
| `turn2.wav` | 135840 | 5660.000 | 789.500 ms | 135360-135960 / 5640.000-5665.000 ms |
| `turn3.wav` | 78480 | 3270.000 | 759.500 ms | 77760-78720 / 3240.000-3280.000 ms |

Near-boundary RMS evidence (half-open sample ranges, PCM16 units): turn1 last qualifying[14520,14640)=36.885, guard[14640,14760)=11.256; turn2 last qualifying[135600,135720)=40.926, guard[135720,135840)=29.924; turn3 last qualifying[78240,78360)=37.970, guard[78360,78480)=26.227. Nonzero decay remains after candidates; exact-zero tail is669.500/669.542/709.500 ms respectively. Energy drop is NOT linguistic truth. Candidates may classify quiet phonemes/synthesis decay as silence; user review is mandatory before treating them as annotations. Existing SHA256 pins below identify exact bytes; all candidates lie within their source sample bounds. Do not silently adopt, update fixture pins, or imply current consumer accepts annotations. Both waveform and native parser owners finished; no active child remains.

## v3 authoritative handoff — actual approval and confirmed P1 stop

Actual user approved preparing AND implementing the bounded v3 native-correlation extension without weakening Live ownership, and supplied provisional diagnostic targets. Exact decision is in governing v3 plan. Original bounded producer/test work is NOT awaiting approval. Primary owns records/Live tests; one native read-only analyst returned evidence, independently confirmed by primary. No active child/writer remains. Pre-existing dirty/untracked work retained with private baseline hashes. No product/test/prompt/schema/WAV/showroom-plan edits, uploads, installs, services or model/ASR sessions occurred.

### Direct evidence and smallest missing decision

Gateway `_user()` allocates the ID (`live/sophon_live/realtime.py:656-670`) but sends only audio (`389-401`). Real adapter serialization (`live/sophon_live/adapters.py:80-84`) emits only type/audio/format/sample_rate_hz. Tag preparation/payload (`tag/plugin/sophon_realtime/duplex.py:418-444,613-619`) cannot receive the gateway token; request info (`1368-1377`) has no verified mapping to freeze. `_announce()` (`1599-1630`) cannot invent it from session key/native generation/current buffer. Return polling already preserves supplied tokens (`adapters.py:356-366`). Live guards remain unchanged.

Parent OFFLINE actual-method witness: real VllmOmniAdapter with memory-only Wire, send_audio on320 zero float32 samples, assert exactly four existing JSON keys and absent input_item_id; exit0. This confirms missing ingress, not a fix. Native parser/caller is external vllm_omni, installer pin0.30.0, absent from selected Windows-test. Preservation of arbitrary append metadata is UNVERIFIED. No blind field/current-owner stamping/fixture-only success was implemented.

BLOCKED/category5 persists because verified identity transport is absent, NOT merely because related support filenames were omitted. The requested Tag-emitted positive integration cannot honestly qualify under producer-only propagation. Smallest next decision: extend bounded design to ordered gateway/adapter input association and Tag buffer/request freezing, plus authorize read-only inspection of selected installed native append parser/caller. If no existing metadata extension survives parsing, discuss the actual minimal protocol choice first; do not silently introduce a larger bridge binding protocol. Freeze owner BEFORE native turn reset; preserve it through speculative release/follow-up/resume, with mixed/unavailable ownership unbound.

### Actual commands/results, not native-fix qualification

| Check/command | Actual environment | Exit/result |
| --- | --- | --- |
| `py -3.14 -I -` read-only manifest/hash/RIFF/header inspection | Windows-control3.14.7 stdlib | 0; three pins match, no exact speech-end metadata |
| `<windows-test> -B -c <sys.version/platform/executable + find_spec check>` | Windows11 CPython3.12.16 | 0; vllm_omni absent; executable in private evidence only |
| `<windows-test> -B -c <separate numpy/aiohttp/websockets imports>` | same | 0; numpy2.5.5/aiohttp3.14.5/websockets17.4 |
| `<windows-test> -B -m unittest live.tests.test_s1b_direct_readonly -v` | same, memory transports | 0; 27 run,27 PASS,0 skips; controlled tokens NOT native proof |
| `<windows-test> -B -c <real send_audio + memory-Wire assertions>` | same | 0; input_item_id_forwarded=false; exact inline code in private checks.json |
| `py -3.14 -I - <canonical state/targets/local-link/baseline/WAV-pin assertions>` | Windows-control3.14.7 | 0; all3 records agree v3 BLOCKED, targets present,3 local links resolve, producer/test baseline hashes unchanged,3 WAV pins intact |

Private evidence leaf `s1b-native-correlation-v3-20261208-session1` under existing user-local evidence root: baseline.json, environment.json, imports.json, checks.json, existing-direct-guards.log, adapter-ingress-witness.log. Witness exposes no raw audio/transcript. Product compilation/new Tag integration RED-GREEN/selected-Linux v3 fix checks NOT RUN: no verified implementation made; old Linux/v2 results are not promoted. Required fix acceptance is incomplete.

### USER-CONFIRMED provisional targets and speech-end annotation request

Diagnostic durations: speech-end -> first acknowledgement source render <= 800.000 ms; speech-end -> first useful post-mario_skill source render <= 1800.000 ms. Reviewed integer source endpoint and actual first source render must share verified AudioContext origin/sample mapping. Useful output requires genuine skill result/receipt, not filler/completion. Targets do NOT gate offline correlation acceptance; a measured miss retains the fix and routes directly to that run's bottleneck diagnosis, never automatic new model attempts. Recorded targets are not runtime budget-parser/configuration changes or measured results.

All three exact clips lack speech_end_sample (mono PCM16,24000 Hz). Only fmt/data chunks and sample-count manifest, no annotation sidecars. Supply exclusive source sample index plus reviewer/method and matching hash:

| Clip under `live/cases/s1b-tool-flow-v1/` | Source samples / EOF (NOT speech end) | SHA-256 |
| --- | --- | --- |
| `turn1.wav` | 32748 / 1364.500 ms | `8e6583aabbd53ed616e62c000077c6c7528a8ea682b59690f92d093d79e1045a` |
| `turn2.wav` (tool-answer turn) | 154788 / 6449.500 ms | `9e6504f6af8114f4112a98284c2fa972b58cf85dd05f5f09c4e452a168256016` |
| `turn3.wav` | 96708 / 4029.500 ms | `1be1ee40f22b447b95a152d419ad35c57270c50b7a9b85ab43d724a59123a354` |

Annotation consumer/pins must be reconciled when marks arrive; no current recorder integration or fixture edit is claimed. Missing marks are separate from offline identity-fix acceptance; EOF/last nonzero/onended are not linguistic endpoints.

### Future live command / authority — NOT RUN or ready now

After verified correlation implementation/offline acceptance, annotated metric integration, authorized source upload/activation as actually needed, and a NEW bounded readiness receipt:

```text
py -3.14 -B -m live.s1_browser_smoke --receipt <fresh-private-readiness-receipt> --url <selected-url> --output <new-private-output> --ui-mode debug --scenario s1b-direct-tool-flow --record-sequence --observe-s 180 --timeout-s 240 --execute
```

No live go-ahead exists. Future explicit direction must authorize ONE assistant diagnostic attempt within this bound, one reserved human slot, and separately any needed source transfer/owned gateway/app/forward/ASR startup. Protected native restart/activation is never inferred. Collect application observations then verify offline with `--verify-recording <private-run-dir> --application-evidence <collected-private-JSONL>`; do not rerun a model to replace missing evidence. Do not ask to reconfirm the already recorded800.000/1800.000 ms targets. R12/other plans remain intact. State is BLOCKED, not DONE/native-ready.

## Retained v2 evidence (historical; v3 above governs)

## Historical request/version reconciliation (before recorded v2 approval)

Latest repeated pasted request is comparison/plan BEFORE runtime code: remove S1B ASR dependencies/forced switch chain, async tools/speech, preserve UI modes. Prior request requires same-clock offline metrics and no live before budget/go-ahead. Neither is approval of this unpresented v2. Initial instrumentation-only v1 draft was assistant-authored, unpresented/unapproved; retained verbatim in v2. No runtime partial edits followed it. CHECK/CURRENT now reconcile its previously missing records, not invent approval.

Mode-v1/R12 DONE and other S1A/RoboClient/showroom proposals remain unchanged. Pending showroom guard assumptions require reconciliation if resumed; no approval/edit here.

## Completed inspection and actual evidence

- Read root/canonical/Live-profile contracts and actual runtime callers/configuration/tests/requirements-test.txt, UI, worklet and recorder. No new product tests/py_compile/upload/activation.
- Locally re-read private R12 fresh-v4 result: check_pass=true, remote_command_exit_status=0, audit_exit_status=0, owned gateway/app/supervisor absent and groups/sessions empty, prior Windows tunnel/supervisor cleanup verified. No fresh remote audit/connection/signals/writes/models/WebSockets. Scoped task inventory, not whole-server proof.
- Single previous read-only reference owner completed selected-root collection through mario-reference/server-session. Private reference-ui-latency-20261208-session1/source-evidence.json retains excerpts/hashes. Successful reads0; two composite docs1 recovered with narrower reads; local UTF-8 evidence write corrected; revision128 unavailable. No reference runtime/log/service/model/test/upload/write or separate Mario-root traversal.
- Source confirms custom reference HTML; lightweight script state/direct skill dispatch without universal Script_4 gate; async tool jobs/audio reader; no independent-ASR gate in inspected native path. Reference timing excludes speech/VAD and does not measure render.
- Local gateway tool barrier and application transcript prerequisite both found. Audio pump already independent, ASR off-loop. Current app input binds after commit: remove dependencies only with explicit earlier input ownership. Core/prompt/verifier force extra two-tool chain.
- Historical R12 slow session had zero tools; cause remains unresolved. No measured fix or1000.000 ms promise.
- Inspection failures: assumed reference evidence dict instead of list (1), corrected bounded index read; absent live/requirements.txt (1), actual requirements-test.txt read, no install. Two oversized Bash heredoc attempts failed shell parsing (2) BEFORE execution; no partial writes from those. Split bounded writes succeeded. These are not product-test failures.

## Historical execution-entry acceptance state (superseded by final handoff below)

All implementation P1-P4, Windows/Linux/actual-Chrome tests and compilation PENDING, not passed. Changed files only plan/CHECK/CURRENT; prior source edits preserved. New acceptance explicitly removes mandatory two-call/ASR-before-tool choreography for new direct-readonly evidence, retaining strict legacy readers and safety witnesses.

Execution-entry transition: actual v2 approval was recorded; execute unchanged offline phases continuously. No live until offline acceptance AND user metric/budget confirmation AND explicit go-ahead. Child/generated statuses and UI selection never grant approval/resources.

## Execution entry

Real user approval recorded before implementation. Product owner receives realtime/gateway/core/routes/application/diagnostics and product tests; parent exclusively owns browser/recorder/integration tests/docs. Agree additive policy/input/result-schema seam before overlapping consumers. Required tests remain pending until run. Preserve pre-existing dirty files and all other plans.

## P1-P3 progress (not final acceptance)

- Product owner exclusively owns gateway/realtime/core/routes/application/diagnostics and product tests. Browser owner exclusively owns static JS, controlled-source/recording JS and playback browser harness. Parent owns recorder Python/consumer integration/docs. No duplicate writers/delegation by children.
- Parent added s1_browser_direct.py helper/new explicit s1b-direct-tool-flow scenario in EXISTING CLI, shared reducer knobs retaining legacy defaults, strict v2 sequence/v4 application selection, and s1_browser_latency.py pure integer-frame arithmetic. No new live driver/framework. ASR is optional for new direct-flow functional evidence; old schemas/order/revisions remain strict.
- Windows-control CPython3.14.7: direct-contract RED1 (module missing); latency RED1 (module missing); GREEN19run17pass2optional-Chrome-skips after parent changes. Existing recorder suites60run56pass4optional-Chrome-skips exit0. These are offline fixtures, not native proof. Later additions still require rerun/final compile.
- Preserved ordinary corrections: new fixture initially served capability JSON instead of asset bytes (served_source_hash_mismatch), corrected to existing asset-serving helper and original check passed. Evidence-builder method collided with fixture evidence Path, renamed; direct execution/receipt tests passed. No assertions weakened. CLI/legacy tests retain source/admission/claim/reserve guards.
- Seven changed parent control Python files compiled with py -3.14 and private pycache prefix exit0. Parent private log root s1b-direct-async-parent-20261208-session1. Source annotations not invented: existing WAVs have no reviewed linguistic speech endpoint; new timing must report unknown if unavailable, separately from exact source EOF/VAD/render clocks.
- Backend/browser owner results, actual new/legacy Chrome flows, real application-producer join, selected Linux CPU/source sync and final docs/compile/cleanup remain PENDING. No upload/live/model/service work performed yet.

Browser owner completed and transferred its files back to parent for consumer seam/ordinary corrections: actual bound Windows-test3.12.16 installed-Chrome suite16tests375assertions exit0, compile/diffcheck0; full integration still pending. Parent added same-browser performance-clock receive→render-REPORT-receipt duration from retained raw readings before rounding, not cross-clock subtraction. Affected browser retest required.

## Confirmed material boundary during acceptance review

Parent verified reviewer findings against actual callers/producers: Live adapters._poll projects only call_id/name/arguments; selected local Tag duplex producer publishes the same plus wall t, with NO input token/rid. Current direct queue default stamps current input on unscoped arrival. A delayed A proposal after B can therefore be misbound. Reference/native trace labels do not fix execution ownership; wall time cannot infer it.

Canonical category5 (foundational interface assumption disproved), with explicitly excluded Tag/protected-native changes needed for a true end-to-end correlation extension. Native/direct activation and overall DONE are stopped pending a revised user-approved boundary decision. Parent applied and tested the in-scope safety correction: reject unscoped direct proposals, preserve optional supplied input token through Live adapter, and retire stale pending deliveries without reexecution. No native/Tag edits or service operations authorized/performed. Read-only native source boundary check is not a Mario-runtime audit.

Independent Linux CPU/source work may finish its approved bounded checks/owned cleanup; source drift after review must be reconciled, never reported as matching stale source. Required actual native functionality cannot be claimed from memory-engine fixtures. Parent's real-producer consumer join and timing/documentation verification may finish independently, but neither resolves the native producer gap. Smallest next decision: revised plan permitting verified native call-to-input propagation (or explicitly revising this correlation contract for a session-scoped read-only demo); neither is assumed approved.

## Final offline handoff — 2026-12-08, overall BLOCKED/category 5

### Implemented behavior and actual safety correction

- Direct-only closed synthetic read-only skill executes from Script_1 without a
  compulsory switch/model round-trip. Optional allowlisted context selection
  remains. Both gateway and application ASR prerequisites are removed only for
  this policy; ASR stays enabled/asynchronous in both UI modes. S1A/other tool
  contracts and strict historical evidence retain their original requirements.
- Gateway opt-in --s1b-direct-readonly defaults off; application private JSON
  s1b_direct_readonly defaults true, explicit false selects legacy. Initial
  server-owned policy acknowledgment required; UI mode cannot choose policy.
  README/CLI/skills warn that these settings do NOT qualify native ownership.
- Parent verified local Tag duplex producer/Live adapter caller, not just a
  reviewer label. Native producer lacks input_item_id/rid; wall t and internal
  call_gen are not a verified source-input mapping. No Tag edit/upload occurred.
  Adapter preserves a supplied input_item_id but never invents it. Direct queue
  admission uses that original input record, rejects absent/stale tokens, and
  never borrows the current input. Positive memory fixtures explicitly supply
  their own controlled token and are labeled non-native qualification.
- New input retires stale pending output delivery without erasing call tombstones
  or unknown outcomes. A new independently owned input completes once; old calls
  are not replayed/reexecuted. Rejection and successor-progress regressions pass.
  Parent assumed related adapters.py/test scope after reading its producer/caller;
  ordinary in-scope safety correction, not Tag authorization/unrelated rewrite.
- Existing recorder/CLI gained explicit s1b-direct-tool-flow, sequence-v2 and
  application-v4/result-v2 joins; original s1b-tool-flow/legacy readers stay strict.
  Empty/failed/conflicting ASR is bounded optional observation, not a direct
  business prerequisite. Real application-producer failed-ASR join passed.
- Timing uses opt-in bounded private backend journal and payload-free bounded
  browser/source/worklet markers, raw monotonic or same-context integer frames.
  No cross-clock/UTC latency, native-ID/release fabrication or audibility claim.
  First supplied acknowledgment and final-after-tool output remain distinct.

### Actual final checks (not native/model performance results)

| Check | Selected actual environment | Actual result |
| --- | --- | --- |
| Product/runtime/real application join/playback-browser union | windows-test, Windows, CPython3.12.16 | 285 run, 284 pass, 1 expected symlink-privilege skip; exit0 |
| Final affected producer integration including new ASR-failure observation case | same bound windows-test | 6 run, 6 pass, 0 skips; exit0; rerun after 285 union, not added wholesale to its count |
| Recorder/legacy/direct/latency/mock-startup and actual isolated Chrome | windows-control, Windows, CPython3.14.7 | 88 run, 88 pass, 0 skips; exit0 |
| Required selected Linux CPU union | linux-test, Linux, CPython3.12.16 | 348 run, 346 pass, 2 expected Windows-only skips; failures/errors0, exit0 |
| Final changed Python compilation | exact windows-test / registered windows-control | 13 product/test +7 control/test files; py_compile exit0/0, private pycache |
| Selected-current Linux compilation | exact bound linux-test | 11 files, exit0 |
| Actual direct CLI dry run in debug and release | windows-control3.14.7 | both exit0, consumer-parsed one-line JSON stdout, empty stderr, no output/claim/network/browser |

Actual Windows commands, with private executable omitted here:

```text
<bound-windows-test> -B -m unittest live.tests.test_ui_mode live.tests.test_s1_core live.tests.test_s1_routes live.tests.test_s1_application live.tests.test_s1_diagnostics live.tests.test_s1b_direct_readonly live.tests.test_realtime_query_readiness live.tests.test_realtime_timing live.tests.test_s1_recording_integration live.tests.test_s1_adapter_acceptance live.tests.test_live_playback_browser -v
<bound-windows-test> -B -m unittest live.tests.test_s1_recording_integration -v
S1_BROWSER_OFFLINE_CHROME=1 py -3.14 -B -m unittest live.tests.test_s1_browser_smoke live.tests.test_s1_browser_scenario live.tests.test_s1_browser_direct live.tests.test_s1_browser_latency live.tests.test_live_startup_mode -v
<role-python> -m py_compile <explicit changed files recorded in private compile-scope-final.json>
```

Executable/import probes retained separately in private evidence. Actual Chrome
covers historical and direct three-turn debug/release flows; fixtures supply
native-shaped events, not actual native generation. Page/worklet checks retain
interpolation/reserve/fade/zero-PCM/underrun/sample-ledger assertions. Owned browser
profiles/fixture media/servers cleaned by their checked lifetimes. start_live.sh
unchanged; startup checks use isolated copied launcher/mocks only. No changed
shell script or new dependency/toolchain installation.

Private parent root: %LOCALAPPDATA%/Sophon/evidence/s1b-direct-async-parent-20261208-session1.
Authoritative final logs: windows-product-browser-final.log,
producer-asr-observation-final.log, tooling-chrome-final.log; final compilation
logs/scope and direct-cli-final.json retained there. Earlier RED/failures retained:
missing helpers, wrong asset fixture, evidence method collision, JS rounding tie,
initial release cleanup, absent owner token in one positive fixture. Corrected
focused checks passed without deleting assertions/reinterpreting old evidence.
One final oversized record-write Bash heredoc also failed shell parsing (exit2)
before execution; no partial write, replaced by bounded successful writes.

### Required Linux reviewed source sync and contained acceptance

- First r1 controller verified65baseline; reviewed62selected (48unchanged,
  11replacements/3additions), uploaded14 and verified68union/compiled10.
  Subsequent parent safety edits changed three identities. Canonical source guard
  correctly refused parity (source content/mode drift); r1 CPU tests UNRUN. No
  stale-source PASS or silent forced upload was accepted.
- Reused inspected strict controller in NEW private r2 leaf. Verified retained
  68baseline, reviewed same62selected with exactly3replacements/59unchanged:
  adapters.py, realtime.py, test_s1b_direct_readonly.py. Uploaded only these3;
  verified62current-selected and68union. Six deferred Windows-only baseline files
  remain remote unchanged, NOT claimed equal to current local tooling/integration
  sources. Local source remains authoritative; no full-tree mirror/deletion.
- Controller stages prepare/preview/upload with reviewed manifest/verify/
  interpreter/imports/compile/tests/cleanup/final all completed exit0. Final
  loaded source matched selected-current; post-test source unchanged. Strict SSH,
  selected target/pins, mandatory root .claude/,.worktree-policy.yaml,AGENTS.md,
  CLAUDE.md exclusions and Git/doc/book/private/generated/env/model exclusions
  retained. No Tag/reference/source-control material uploaded.
- Selected-current62 manifest SHA256:
  f300aac841d0bc20f0123f98e7f9b09550abccecf9234b0c9e39b32cccf22887.
  Final68union manifest SHA256:
  8583299c917739b336c957cf91387eec8bd0a472c7baaeb2fbbb9d6d0f772c0b.
- Linux imports: NumPy2.3.5/aiohttp3.14.5/websockets17.4/httpx0.29.0. NumPy differs
  from shared2.5.5 pin; disclosed, unchanged, no install. Exact bound external
  venv read-only. All new HOME/temp/cache/bytecode/log/output/children contained
  under bound task artifact root. Cleanup:16owned fixture listeners absent,
  owned process groups absent, scratch empty, source unchanged. Model requests0,
  activation false. This proves source/test state, not loaded native identity.
- Private receipts/controller: Sophon/evidence/s1b-direct-linux-20261208-session1-r1
  and -r2; r2 linux-tests-result.json, linux-cleanup-result.json,
  final-source-verification.json and final-union-verification-manifest.json own
  actual commands/containment/source identities. No new service/model session.

### Incomplete acceptance, stop and next owner

CODE-CONFIRMED: checked-in native producer lacks verified call-to-input ownership.
CHECK-CONFIRMED: unscoped calls fail closed and controlled direct fixtures pass.
Actual native direct execution is NOT qualified; passing memory/Chrome tests do
not resolve category5. Overall remains BLOCKED, not DONE. Smallest next decision
is revised approved scope for verified native propagation (or an explicit
correlation-contract change); neither is inferred approved. Parent owns that
future plan/decision, no implementation/remote operator remains active.

Actual reviewed linguistic speech-end annotation is still unavailable. Constructed
known-frame fixtures verify calculation; actual Chrome source-EOF-to-render is
available, but actual source-speech-end-to-render remains null/incomplete. Do not
replace it with EOF/last nonzero/onended. Budget unconfigured; no native latency
PASS, approximately1000.000 ms improvement, full four-hop correlation, physical
playback, model generation timing or deployment activation claim. P3 actual
annotated-speech-end evidence is not complete merely because tests passed.

R12 remains expired/owned-cleanup verified. New live window remains HOLD until
ownership/acceptance reconciled, actual target metric/budget confirmed AND
explicit user go-ahead. No native/Tag edit/upload/restart, ASR/GPU/model load,
protected/reference/planner service action, binding change, install/download,
private-audio/history inspection or Git delivery. Other plans/unrelated
pre-existing dirty work and historical claims preserved.

### Final documentation/CLI acceptance

Gateway/application/recorder --help each exit0, empty stderr, documented
policy/timing/config/diagnostics/scenario/UI options present; no service start.
Nine affected Markdown files:75local reference paths resolve. Native BLOCKED/hold
warning and canonical state assertions pass. Initial content check found the live
skill lacked an explicit BLOCKED/hold label despite describing the stop; added
the explicit disposition and reran the original check successfully. Scoped
read-only git diff --check exit0. Private docs-cli-final.json/help logs/diff log
retain results. No Git mutation. Final README/control/integration changes are
outside the Linux selected-current manifest; no stale current-local parity claim
is made for deferred Windows/documentation files. Canonical handoff remains this
CHECK; plan/CURRENT now agree BLOCKED/category5. No further authorized native step.
