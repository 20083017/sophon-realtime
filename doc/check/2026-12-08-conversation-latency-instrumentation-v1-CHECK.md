# S1B minimal orchestration / async ASR / latency evidence — v3 CHECK

Plan: [canonical v3](../plan/2026-12-08-conversation-latency-instrumentation-v1.md).
State: APPROVED / IN_PROGRESS (ACK-FIX-GPU45-R1: product fix, offline tests, isolated GPU4/5 Tag 1.6.2 deploy, Gate1 + Gate2 Round1).
Phase: P1 (ownership ACK fix + local offline RED/GREEN regression) starting.
Owner: primary sophon-plan. V3 approval below governs; following v2 approval is historical. Actual v2 approval: user said "approve and please continue help me optimze the s1_b process" after v2 presentation. Offline P1-P4/resources approved; live remains HOLD.

## ACK-FIX-GPU45-R1 - APPROVED / IN_PROGRESS (2026-12-09)

Actual user approval recorded: user directed fixing the CODE-CONFIRMED ownership ACK bug, deploying isolated Tag 1.6.2 on verified idle GPU 4/5, and continuing offline + automated live tests ("continue"). Starting P1 (RED/GREEN product fix + local Windows-test 3.12.16 regression) -> P2 (mandatory-exclusion source sync + Linux-test 3.12.16 real `vllm_omni` projection regression) -> P3 (target-only GPU 4/5 check, isolated 16K deployment + Gate 1 fresh-process identity/readiness) -> P4 (bounded Gate 2 Round 1 live test, keep-alive + validated-not-run stop command). Protected resident Tag 1.5.0/8780/8781/MPS/other GPUs strictly untouched.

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
