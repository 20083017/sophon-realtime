# Sophon debug logging — v1 completed; acceptance via approved alignment v1

- ID: `2026-11-30-sophon-debug-logging`; approved implementation **v1** (2026-11-30); proposed completion amendment **v2** (2026-12-01).
- State: **DONE**, logging v1 scope only. Actual implementation approval and results remain in CHECK; approved alignment v1 supplied the required Windows/Ubuntu3.12 source-verified offline acceptance. Historical unapproved resource proposals below are superseded, not additional execution authority.
- Profiles: **Live gateway + selected Tag backend**, product Python. No diagnostic-helper redesign, other serving-profile migration, Mario checkout inspection/edit or model replacement.
- Goal: explain when a request/response occurred, which observed process/component/model boundary handled it, why a branch changed later work, and where barge-in/cancel/result delivery stopped. Improve logging first, not those strategies.

## 1. Source assessment and evidence limits

All source conclusions are **CODE-CONFIRMED**, not deployed/runtime proof. Discovery `git status --short` was clean; no existing source edits are attributed to this task. This is independent planned work, not a direct-to-planned escalation.

| Existing source | Useful coverage / gap |
| --- | --- |
| `live/sophon_live/gateway.py:332,434,735,763,976` | Session/delegation/post/query/close breadcrumbs exist. Barge VAD/local playback drop (740–763) lacks the full active-response/control/downstream chain. Pump (885–935) counts server delivery, not heard audio. |
| `live/sophon_live/gateway.py:796,841,881,1015,1100` | Raw recognized text/task/upstream errors can reach INFO; startup prints endpoints. INFO hardcoded; no scoped debug switch. |
| `live/sophon_live/realtime.py:315–329,470–541` | Non-interruptible say holds input before VAD. Silero and energy VAD exist; current start/end log coverage is not equivalent across both. |
| `live/sophon_live/realtime.py:354–397,836–942,1034–1083,1126–1236` | Default cancel invalidates local proposals; truncate ACK is not authoritative history trim. Opt-in control explicitly separates projection fencing from unsupported native guarantees. Guard/publication/routing have silent stale/drop/dedup returns; publication log lacks owner/call/response IDs. |
| `live/sophon_live/realtime.py:341,455,1094,1116,1236` | Item/say/task/result snippets and upstream errors are logged. Moving these to DEBUG would not make them safe. |
| `live/sophon_live/adapters.py:48–92,141–217,241–289` | Native session, update event, control, generation/owner, response and call identities exist at distinct boundaries. Control rejection often silent; bridge warnings interpolate raw exceptions. Successful legacy update ACK selects a pending future without proven echoed request identity: logs cannot invent exact ACK causality. |
| `tag/plugin/sophon_realtime/duplex.py:403–585,791–796,1313,1368,1412` | Turn probabilities/thresholds, speculation, merge/resume, estimated history cuts, request/output matching and first output timings exist, often without complete scoped context. Prefix matching is compatibility matching, not exact native identity. |
| `tag/plugin/sophon_realtime/duplex.py:1237,1283,1426–1459,1528,1562,1583` | Say/reply text and tool arguments/results reach INFO. `SOPHON_DEBUG_DIR` separately dumps full context/audio/replies; `SOPHON_DEBUG_WAV=1` enables input WAV capture (1198–1205,1460–1462,1633–1642). These are private captures, not safe debug logging. |
| `tag/plugin/sophon_realtime/bridge.py:93–94` | HTTP access logging deliberately disabled. Do not enable it wholesale: bridge paths contain a session key. |
| `live/sophon_live/backend.py:145–195` | Direct back-office HTTP attempts/steps/tools are visible locally; current logs omit decision/correlation detail and include raw exceptions. |
| `live/sophon_live/mario_bridge.py:269–355`; `mario_live_client.py:316–475`; `mario_vehicle_workflow.py:181–254` | Sophon-owned epochs/revisions, currentness, query authority, dedup, business-run/publication/ACK and fixture eligibility exist mainly as state/snapshots. One `library.run` is NOT one proved model request. |

**Assessment:** useful isolated breadcrumbs, **insufficient for reliable privacy-safe cross-boundary reconstruction**. Instrument selected boundaries, not every function/model stage.

Known external handoff + preserved legacy section33/v25: latest attempt refused TCP before WebSocket handshake; zero observed input/ASR/calls/results/responses/audio. No current runtime trace proves log sufficiency or diagnoses barge-in. Refusal is not a turn/model defect. S1 **3/3 used**, Qwen **3/6**, qualified G0 **BLOCKED/category7** remain unchanged; no session/ledger operation here.

## 2. Decisions — B internal diagnostic ownership; no C/public protocol change

1. **Existing logging/scoped level.** Add `SOPHON_LOG_LEVEL=INFO|DEBUG`, default INFO, inherited by current launch commands; validate invalid values explicitly. Configure only Sophon logger namespaces. Live retains current log destination; Tag retains `vllm.logger.init_logger`. Do not enable root/HTTP/WebSocket/vLLM-wide DEBUG or replace third-party formatters. Test inherited handler filtering; any needed level handling stays on selected Sophon loggers/owned handlers. No shell/startup-script edit or service operation.
2. **Tiny per-package boundary.** New dependency-free `logging_utils.py` in each separately installed package, same tested record contract. No Tag-to-Live import/new shared distribution/tracing framework/collector/queue. Free-text-only expansion fails correlation/redaction acceptance; global tracing/HTTP monkey patches expand scope unnecessarily.
3. **Only real links.** Explicit diagnostic context on existing session/response/buffer owners. Record gateway-to-native session handshake, actual Tag fence session/epoch/turn, planned request/output mapping and bridge call IDs where available. Control IDs/owner/generation link opt-in controls only. Label mapping `exact`, `prefix_compat`, `local_owner` or `unbound`. No added wire fields/headers, bridge keys/credential-derived hashes, universal turn ID or equation of Mario epoch with native generation. Missing links stay unknown; do not fix ACK/routing/cancel semantics incidentally.
4. **Metadata-only debug.** INFO safe lifecycle/outcome summaries; DEBUG request/response metadata and branch reasons, never content. Replace unsafe existing log sites in scope, not merely lower their level. Preserve explicitly configured private dump semantics; logging must never set/create `SOPHON_DEBUG_DIR`/`SOPHON_DEBUG_WAV`. Document their sensitive contents; warn safely if already enabled without logging paths. New private capture policy would require a separate decision.

## 3. Minimal event/payload contract

Single bounded structured record through current logger (stable JSON message; outer formatter may remain). Required: schema version, UTC timestamp, PID, thread, component, event, phase/outcome. Monotonic `elapsed_ms` only for a locally timed operation. Optional fixed-allowlist context: gateway/native session, input item/local turn, response/native request, call/delegation/control, epoch/revision/generation, operation/reason, counts/sizes/status. Bound/escape observed IDs; omit malformed/oversized values with fixed reason, not collision-producing truncation. UTC approximates cross-process ordering only; never subtract monotonic clocks across processes/hosts. PID/component alone does not prove a model stage.

| Boundary | Proposed events and useful detail |
| --- | --- |
| Session/config/transport | Effective product level, adapter/backend/VAD/control mode; open/update attempt/confirmed/rejected/timeout, connect/disconnect/close, cleanup complete/incomplete. Fixed code/exception type/phase/status, not raw errors/tracebacks. |
| Requests/responses | DEBUG operation/event type/direction/identity/attempt, fixed field-presence flags, safe lengths/counts, transport status/local elapsed. Direct back-office HTTP attempts/retries/exhaustion; configured model labelled configured, response model only if reported and safe. ASR role/configured model, not text. Tag role/stage only where observed by actual caller. Paths/unsafe model references withheld. No invented thinker/talker/flow spans. |
| Later-work decisions | Existing turn probability/threshold/reply-or-wait; speculative hold/release/drop; merge/resume/fallback/reservation rollback; guard reason/queue capacity; duplicate/conflicting/stale result; native acceptance vs receipt vs follow-up. No changed thresholds/retries/strategy, chain of thought or dynamic payload field names. |
| Barge/control | Real Sophon VAD start/stop for both detectors, detector/threshold/bounded speech-silence metadata, input held by non-interruptible say, active response, local cancel/invalidation, control request/validated receipt/unsupported/timeout, projection/stale drop/history-cut metadata. Tag positions `estimated`; caller truncate `client_claimed`; device playback `unknown`. Gateway discard is not native stop; accepted/fenced is not drain/history/playback. |
| Sophon-owned Mario/business | Submit/invalidate/business-run start/outcome with available session/delegation/turn/epoch/revision; missing/conflicting query, superseded/dedup, commentary sent vs ACK, stale delivery. Fixture policy branch, clarification vs evidence, duplicate in-flight, status/eligibility/stale context. Configured model role at owned boundary only; external model requests/scripts/actions remain unobserved, not zero or one. Keep pure parser unchanged; parser failure type/outcome at owned caller if available. |
| Audio/output | First text/first audio and terminal summary per observed response: counts/bytes/samples/rate/duration/completed/failed/cancelled/disconnected. Distinguish generation, successful gateway send and playback unknown. First output is not completion. Aggregate continuous silence/PCM/text deltas, no per-chunk log. |

Never serialize full payloads just to log/measure them. Exclude URLs/connection settings, auth/headers/keys, raw exception messages/causes, audio/base64, transcripts/history/instructions, tool arguments/results, private business/vehicle values and payload hashes at both levels. Replace payload-bearing logs in approved files. This does not promise redaction of external-framework logs.

Bound records to **4096 UTF-8 bytes**, fixed fields, diagnostic maps to existing owner caps or at most256 entries. Repeated stale/drop events: first reason plus terminal/session aggregate. Disabled DEBUG avoids expensive formatting; counters need no audio copies/encoding. No new blocking storage, logger threads/queues or unproved performance target.

## 4. Exact scope and one writer

Paths are checkout-relative; no implicit extra file/resource authority. One future **`sophon-python-dev` execution owner** owns product/tests/usage, possibly existing parent acting in that route; no child delegation required. Diagnostic tooling/shell helpers remain distinct.

| Scope | Authorized files |
| --- | --- |
| Live product | NEW `live/sophon_live/logging_utils.py`; `live/sophon_live/gateway.py`, `realtime.py`, `adapters.py`, `backend.py`, `mario_bridge.py`, `mario_live_client.py`, `mario_vehicle_workflow.py` |
| Tag product | NEW `tag/plugin/sophon_realtime/logging_utils.py`; `tag/plugin/sophon_realtime/duplex.py`, `bridge.py` |
| Offline tests | NEW `live/tests/test_logging_contract.py`, `live/tests/test_logging_boundaries.py`; `live/tests/test_live_query_contract.py` only for necessary logging assertions/fixtures, preserving behavioral assertions |
| Usage | `live/README.md`: enable/read/correlate with nonprivate examples; DEBUG vs private capture; delivery/playback limits |
| Canonical — `sophon-plan` only | This plan, its CHECK, `doc/check/CURRENT.md` |

Excluded: probes/replay/standalone gateway tooling/evidence formats; legacy `native_lifecycle_support.py` pins/ledgers/historical tests; Tag tools/model implementations/config/templates/start/install; pure `mario_reply.py`/`mario_runtime.py`; other profiles; `.claude/`/permissions/hooks; external Mario/library/resources/config/credentials/audio/history. Excluded source was read only for callers/compatibility. No dependency added.

## 5. Phases and acceptance — approved execution in progress

User approved v1 with “approve”; execute unchanged phases continuously without phase-by-phase reconfirmation. P1/P2/P3 complete: scoped review corrections and required logging/query/syntax acceptance passed on matching Windows/Ubuntu3.12.16 sources through approved alignment v1; actual evidence is linked in CHECK.

- **P1 — contract/config/privacy.** Focused RED tests, small helpers/scoped level, replace unsafe logs. Prove schema/size/redaction/config and no automatic private capture; no dump retention/activation or protocol error change.
- **P2 — boundary/decision events.** Instrument listed boundaries with existing owners; success/error/timeout/cancel/disconnect/stale/dedup tests and bounded summaries. No scheduler/control/strategy change.
- **P3 — offline acceptance/docs/review.** Focused tests, existing query regression, compile every changed Python file; review full scope for leaks/false causality/changed behavior; README and actual CHECK results/limits. Live/GPU checks not required for logging delivery.

Required acceptance for DONE of **logging v1 only**:
1. Same bounded schema in both packages; default/DEBUG/invalid-setting behavior tested without global/third-party verbosity. Concurrent sessions, reused/unbound IDs, gateway/native mappings and compatibility labels do not create false joins.
2. INFO **and** DEBUG/stdout/stderr omit fixture sentinels injected into audio/base64, transcript/history/instructions, tool arguments/results, URL/query/bridge key, auth and exception messages/causes. Fixed metadata allowlist, escaped controls/newlines, malformed/oversized inputs bounded. Explicit private dumps remain separate, not claimed redacted.
3. Standard-library `unittest`, capture handlers/async fakes and real changed methods; external resources mocked. Whole-original-method AST extraction where heavyweight imports load model dependencies; do not mock logic under test. New tests require no legacy native ledger/pin or Mario checkout/bindings. Bridge/workflow external dependencies use inert fakes.
4. Barge cases cover both VAD owners, hold reason, active response, default local-only cancel/truncate, opt-in accepted/unsupported control, stale output, estimated history cut, send failure/disconnect. Separate first output/terminal generation/send/playback unknown; no duplicate terminal events/timers on cleanup.
5. Reason/state for guard reject, late/dedup/conflicting result, native accepted/not accepted, turn wait/release/fallback/merge, stale Mario suppression. Back-office attempt/model labels never imply external internals. Frozen fake-wire sequences, ordering/IDs/arguments/retry and business counts match INFO vs DEBUG: no protocol/strategy mutation.
6. Many-chunk fixture proves bounded logs, not proportional to chunks; diagnostic state released with owner; disabled DEBUG does not encode/copy/dump payloads. Source review checks event-loop/lock placement and no new blocking sink/model call.
7. After approval run chosen interpreter `-m unittest discover -s live/tests -p 'test_logging_*.py' -v`, then `-m unittest discover -s live/tests -p test_live_query_contract.py -v`; `-m py_compile` every changed Python file (task-owned external cache output permitted); `git diff --check` and scoped review. Reuse selected Tag/Live environment: installer targets3.12, package >=3.10. Record actual interpreter/dependencies first; no install/silent substitution. Windows results are not Linux/GPU proof. Missing required checks stay pending; no native218/all-profile run or historical pin refresh as substitute.

Existing query tests mock transport/ASR and need no Mario checkout, but import numpy/aiohttp/websockets; availability is unverified. New tests remain low-dependency. At implementation handoff no implementation checks had run; current results belong in CHECK. Documentation enable/start examples are not commands to execute.

## 6. Preservation, limits and canonical handoff

Independent proposal, not legacy v26/resumption/reapproval. Preserve `2026-11-26-sophon-mario-native-harness-v11` section33/v25 and CHECK, historical approvals/failures, qualified G0 block, budgets and other plans. CURRENT retains that pointer/outcome. External handoff is historical evidence, not authority; its stale dirty-tree wording does not override clean discovery.

No SSH/upload/download/install/inference/listener/service/restart/activation, private-log fetching, extra session authorization/budget reset, Git commit/push/stash/reset/clean or Mario/HF substitute operation. Live barge reproduction/tuning, worker internals, private payload capture and deployment validation deferred; source/upload/unit success cannot prove activation or fix barge-in.

Canonical **six correction boundaries**: current approved phase, files/resources, scope/acceptance, safety boundary, no new high-risk operation, targeted correction. Ordinary scoped failures stay IN_PROGRESS. Only material categories1–7 stop affected work: scope/acceptance change; safety change; unapproved file/resource; new high-risk operation; foundational assumption disproved; possible data/environment damage; approach cannot reasonably meet acceptance. Record evidence/consequence/smallest correction/owner; preserve partial edits, never refresh historical baselines for green results.

Canonical handoff: plan + CHECK, **v1**, actual approval evidence (user “approve”, recorded in CHECK before implementation), current phase, exact scopes/profiles/offline acceptance/boundaries. Planner alone owns canonical state; reviewer/child labels do not approve/advance it. Next: user identifies an existing compatible environment or authorizes a separately scoped provisioning/validation amendment. Preserve completed source and actual results; required query regression remains pending, not waived. No renewed approval for unchanged implementation phases.

## 7. Superseded local v2 proposal — NOT APPROVED, DO NOT EXECUTE (2026-12-01)

**SUPERSEDED by the user-selected remote Python3.12 direction in section8. No local venv/package-install approval or operation.** The original v1 approval, implementation and tests remain valid; this amendment adds only the resource needed to finish unchanged offline acceptance. It does not waive the query suite or imply deployment/model compatibility.

### Reason and bounded resource

Required `test_live_query_contract.py` imports the actual Live gateway, whose imports require numpy, aiohttp and websockets. All three are absent from the installed Windows CPython3.14.7. The selected Tag installer/profile remains Python3.12, package>=3.10; Live borrows that selected backend at deployment. Actual import/install declarations were read; no separate Live lock or package pin was found for these three imports. This proposal is a Windows CPU offline-test environment only, not a new serving profile.

- Reuse **installed CPython3.14.7 (64-bit)**; no Python download/version replacement.
- Create one fresh, unique `query-test-env-*` virtual environment under the existing task-owned external evidence directory (the directory containing offline-check.log, recorded in CHECK). Resolve/validate its parent; do not reuse/delete an unrelated environment, modify global site-packages/PATH, or create a checkout environment.
- Authorize HTTPS package-index/wheel download and installation of **numpy, aiohttp, websockets and their declared transitive dependencies only** inside that virtual environment. Use public PyPI, normal certificate verification, isolated pip configuration, binary wheels only, bounded timeout/retries, and record actual resolved versions/install report in external task evidence. Do not add repository dependency files or arbitrary unpinned product requirements. Existing source has no exact versions for these imports; resolve compatible wheels for this interpreter and retain their versions as test-environment evidence, not a universal product lock.
- No source-package builds, GPU/CUDA/vLLM/ONNX/model packages, model downloads, external Mario inspection, credentials, private audio/log fetch, service/listener operations or unrelated process control, SSH, upload, live-model requests or session-budget use. No dependency workaround by stubbing the required query test's actual logic.

### Execution and acceptance, same owners and boundaries

1. Parent acting as sophon-plan records actual v2 approval before any environment creation/download. Sole current execution owner acting as sophon-python-dev provisions/tests this isolated environment; planner alone owns these canonical records.
2. Create the environment with the verified registered3.14 interpreter, bootstrap its bundled pip, and install only the listed packages/transitives using `--isolated --only-binary=:all:` with explicit public index and bounded command/pip timeout/retry settings. Keep downloaded/installed material and install reports separate from any authored scripts. Do not run interpreters/build tools from downloaded archives; use the checkout for repository tests, isolated Python for inspecting external reports, and explicit environment executable.
3. Verify environment executable/version, installed dependency versions and imports. Run full existing query suite and all logging tests in that same environment, then compile all13changed Python files and scoped whitespace checks. Preserve assertions; targeted source corrections stay within v1 files/acceptance and get affected reruns. No blanket all-profile/GPU/native/Mario suite.
4. DONE only after required query regression, logging tests, syntax/review/docs/owned cleanup acceptance all pass; Windows-only limits stay explicit. Retain the task-owned environment/install report/offline-check.log as reproducibility evidence; no process left running, no automatic broad cleanup or Git mutation.

If compatible binary wheels cannot be obtained or an additional non-transitive package/interpreter/remote resource is required, record direct evidence and the smallest material correction rather than silently changing this resource boundary. Existing six correction boundaries and seven material categories apply. An already-provisioned compatible environment explicitly selected by the user is an alternative resource decision; do not guess one.

**Approval requested:** v2's isolated Windows test environment and these minimal package downloads/installations, followed continuously by the unchanged offline acceptance. No new product feature, serving migration or service operation is proposed.

## 8. Current v2 resource direction — selected server / Python3.12

Actual user selected their configured development server and **Python3.12** for the remaining tests. Raw connection values remain in the human message/user-local bindings, not this repository. This direction does not approve the superseded local package-install proposal. Keep installed Windows3.14.7 for its documented control/compatible-offline role; the selected Linux3.12 environment is the intended regression environment, not a universal version migration.

- Current authorized next step is bounded read-only discovery: verify configured SSH target equals the exact user-selected server, strict SSH identity/hostkeys, bound dedicated Sophon source root, existing3.12 interpreter/dependency availability, and local-versus-remote relevant source hashes. No service/model operation, private runtime-log fetching, external Mario inspection or installation.
- Parent sophon-plan owns canonical records. One sophon-server-operator owns this read-only discovery/external evidence; no product writer is active and no overlapping discovery. Operator findings do not set plan/approval state.
- Source remains locally authoritative. Remote tests must exercise current local logging changes, not accidentally stale server code. Source transfer remains distinct: if needed, reconcile actual selected additions/replacements using sophon-source-sync, retain mandatory root exclusions (.claude/, .worktree-policy.yaml, AGENTS.md, CLAUDE.md), and obtain authorization for the concrete selected transfer before upload. Do not copy planning/connection/secret/cache/model content or start services.
- Existing v1 offline acceptance and correction boundaries stay unchanged. Discovery does not install, run inference, consume live session budgets or prove runtime/deployment activation. Final remote execution resource/transfer scope will be recorded from actual discovery; no local environment operation from section7 may proceed.

## 9. Proposed v2 execution — existing Linux3.12, isolated source snapshot

Read-only discovery confirmed the selected SSH identity, dedicated development-root lineage, existing Python3.12.16 and discoverable numpy2.5.5/aiohttp3.14.5/websockets17.4 metadata. No provisioning/repair is indicated; imports/tests remain unrun. Current remote logging scope has6missing/8different files; the8differences also differ from local HEAD, so provenance is not established. Preserve the existing source tree, not blind replacement.

**New authorization requested:** exact source-sync and offline validation in a fresh test-only snapshot. No install/upgrade/existing-source replacement/service operation. Section7 local installation remains superseded/unapproved. v1 source/acceptance is unchanged; only execution resources change.

- Destination: fresh unique `test-snapshots/logging-v2-<id>/sophon-realtime` below the configured development integration runtime root, separate from existing Sophon source, Mario/reference/assets and services. Resolve/validate parent, reject links/occupied destinations; private full path/identity remain in external config. Use the existing bound3.12 interpreter, not system/Windows Python.
- Exact22files (about639kB): `live/sophon_live/{__init__,adapters,backend,gateway,grounding,logging_utils,mario_bridge,mario_live_client,mario_reply,mario_runtime,mario_vehicle_workflow,realtime,vehicle_evidence}.py`; `tag/plugin/sophon_realtime/{logging_utils,duplex,bridge}.py`; `live/tests/{test_logging_contract,test_logging_boundaries,test_live_query_contract,test_mario_integration,test_mario_live_client}.py`; `live/README.md`. Supporting modules supply inert fixture classes only, not external integration-suite execution. Tag code is AST-extracted, not model-imported; no audio/model/corpus payload.
- Existing sophon-source-sync API build_entries/create_preview/upload/verify may select these exact files, avoiding CLI default all-tracked selection. Preserve all helper identity/atomic-write checks and mandatory exclusions `.claude/`, `.worktree-policy.yaml`, `AGENTS.md`, `CLAUDE.md`, plus planning/secret/cache/model exclusions. No helper modification or whole-directory SCP/archive. Config/manifests/reports stay outside checkout. Preview must show22additions/0replacements/0conflicts; unexpected content is not replacement authority.
- Once actual v2 approval is recorded: preview, upload, verify current local hashes, verify existing interpreter/imported dependency versions, then run full logging_* and query-contract suites against that snapshot, compile13changed Python files and reverify source hashes. Explicit snapshot CWD/import root, bounded SSH/tests/output, external cache/logs. No stale existing source or external Mario imports; no weakened/skipped assertions.
- Ownership: parent sophon-plan owns canonical records; one sophon-server-operator owns transfer/tests; existing product owner performs only scoped corrections without concurrent writes. Continue unchanged phases continuously. Required acceptance remains unchanged: no DONE until required suites/syntax/review/docs/source verification pass; Linux/GPU/model/activation/playback limits remain explicit.
- Retain task-owned snapshot/manifests/logs/cache as reproducibility evidence; leave no owned process/listener running. No unrelated cleanup/Git/service/model/session-budget operation. No source transfer or remote test has occurred before this approval checkpoint.

## Final acceptance closure — 2026-12-01

Approved Python3.12 alignment v1 supplied the authorized test resources and exact23file source snapshot, superseding historical unapproved local/remote proposals. Windows and Ubuntu each passed33logging tests,29existing query-contract tests and compile13. Actual imports originated in intended matching source roots and all23hashes verified after checks. Required query acceptance is no longer pending; no assertion/test requirement was waived. See the linked alignment CHECK for actual execution evidence/corrections/retention. This closes only logging v1, not original qualified G0/production/native/playback or deployment recovery.
