# TODO — S1_A automatic offline and live delegation tests

- Status: **DEFERRED / PAUSED by the user on 2026-12-08**.
- Actual direction: "we can skip this plan for now, please help me migrate this plan into todo, and leave me a redo prompt."
- Origin: [canonical plan](../plan/2026-12-03-sophon-mario-v21-phased-development-v1.md) / [CHECK](../check/2026-12-03-sophon-mario-v21-phased-development-v1-CHECK.md).
- Restart: [copyable redo prompt](2026-12-08-s1a-redo-prompt.md).

This is a backlog/design snapshot, **not a second approval ledger**. The canonical plan/CHECK retain history and own future approval. No automatic resumption, implementation, tests, uploads, services or model calls. V5 was never approved; its resources below were proposed only. Earlier accepted work is preserved.

## Resume checklist

- [ ] Reconcile CURRENT/canonical records and present source/callers/config/tests. Later S1B/product/diagnostics changes may invalidate retained findings, schemas or filenames; do not repeat stale fixes.
- [ ] Reproduce or dismiss the allowance read-before-lock race; fix only if still present. Preserve grant identities/counts/locks.
- [ ] Add/reuse focused A delegation/parser/lifecycle/result-receipt tests; preserve business lifetime versus speech cancellation and immutable native policy/tools.
- [ ] Reuse browser automation for explicit A route/scenario and truthful planner/executor/receipt evidence; preserve B defaults/historical consumers. Add A entrypoints without duplicate drivers.
- [ ] Verify focused Windows product/tooling, isolated installed Chrome and required selected-Linux checks under actual approved scope. Any source sync retains mandatory exclusions.
- [ ] Obtain actual bounded live/native/ASR/Mario approval after current ownership/budget reconciliation; no old READY/human allowance reuse.
- [ ] Record actual results/cleanup/limits in canonical CHECK; no retry/grant reset or native-history/fulltrace/physical sound inference.

## Retained unapproved v5 proposal

## Revision v5 PROPOSED — automatic S1_A offline and live delegation testing

Status: **DEFERRED / PAUSED; never approved**. Historical proposal only; resource numbers are not current authorization. Latest actual user: "I think we should do auto offline test and auto live test for s1_a solution too." This requests the objective, not approval of the concrete new design/resources below. V4 implementation and previous approvals remain preserved within unchanged scope. Only parent-owned record reconciliation has occurred in this continuation; no product/tool source edits. Obtain actual v5 approval before expanded implementation/live work.

### Objective and source findings

Give S1_A repeatable automatic offline/browser/live tests by reusing the S1B driver, pinned synthetic audio and existing application-owned delegation. Current A chain already implements native mario_request -> selected separate planner -> shared executor -> original-call output -> standard continuation. Earlier offline acceptance is retained; live A functionality remains unqualified.

Current browser CLI accepts only route=s1_b and Mario0/Afalse; its scenario requires two public switch/skill calls. A instead has one outer mario_request with internal planning steps. PlannerAllowance reads persisted state before acquiring its exclusive lock, permitting a process-handoff stale-count overwrite. README still describes superseded per-transition native-instructions ACKs. These are source findings, not executed regression or runtime evidence.

Non-goals: another provider/framework, Mario runtime migration, real business effects, native/Tag restart or upgrade, dependency/model installation, private audio/history inspection, architecture comparison, full trace/native KV/history/physical sound qualification, or renewal after failure. Preserve B defaults, historical evidence, other active plans and old grants/locks.

### Design decisions (B)

1. Extend the existing CLI with explicit --route s1_a and --scenario s1a-delegation-flow; default remains B. Reject mismatched route/scenario/URL/receipt before effects. Pin the exact selected page/socket/assets. A requires available A and an applicable positive bounded Mario allowance; B may also be advertised by the existing capability but is never selected as fallback. Preserve network/write-free dry-run, shared per-app-process durable claim across routes, one socket, cleanup and capacity reserve.
2. Reuse the three pinned fictional utterances: greeting; DEMO_CAR availability/seats; identifier follow-up. Require greeting zero business/planner requests; one genuine native mario_request for the business turn; guarded SWITCH Script_4 -> vehicle_query(DEMO_CAR) -> validated FINAL within three actual POSTs/two actions; original-call output and matching accepted echo/continuation; separate factual text/nonzero PCM/local render. Follow-up identifies DEMO_CAR without another planner POST. Unexpected calls/exhaustion fail without retry or assertions relaxed to fit output. Correct spoken facts alone cannot prove lookup.
3. Join actual browser session/input/call aliases to application-owned planner attempt/action outcomes, revisions, closed facts, original output receipt and continuation. Add bounded A evidence to the existing diagnostics sink using an explicit versioned projection if current v2 cannot express it; preserve strict historical v1/v2 and B verification. Test real producer plus consumer. Reject unknown/mismatched/missing/duplicate evidence. Reconcile persisted attempt-before-POST deltas with actual planner accounting, including unknown dispatch. No fabricated internal steps from proposals, HTTP200 or speech; full native identities/release remain explicitly unknown. Follow mandatory observability units/origins/clock isolation/integer samples; no new wire protocol.
4. Acquire allowance ownership before loading/initializing persisted state; clean only the newly acquired lock on initialization failure. Deterministic RED/GREEN covers a contender admitted after the previous owner spends/closes, invalid initialization and stale-lock refusal. Preserve grant/counts/no reset. Add an event-gated A supersession/close witness, preserving provisional VAD/audio cancellation as speech revocation, not inferred business cancellation/rollback. No speculative business-lifetime redesign; concrete contract changes return to the parent.

### Phases, sole owners and acceptance

- **A, product safety/evidence:** sophon-python-dev owns s1_application.py, s1_routes.py, s1_planner.py, s1_diagnostics.py as needed, direct product tests and relevant live/README.md paragraph. Ledger RED/GREEN, lifecycle witness, strict parser/no retry/dedup/fencing/cleanup; initial real config ACK, immutable native policy/tools, context in original-call output. Return actual bounded diagnostics schema/field contract and executed checks to parent before consumer work.
- **B, automatic A runner:** sophon-python-tooling owns existing s1_browser_smoke.py/s1_browser_scenario.py, tooling/scenario tests, test_s1_recording_integration.py, S1_BROWSER_TEST.md, new sophon-s1a-offline-test/live-test skill docs and necessary shared references. Reuse one driver; A dry-run/execute/offline verification; mocked external planner/native transport; real producer-consumer join; installed Chrome against NEW isolated A HTTP/WS fixture. Wrong route/receipt/budget, malformed/unknown replies, missing steps/receipts, cleanup and repeated-claim negatives. B compatibility stays passing. No overlapping writer.
- **C, selected Linux offline acceptance:** one sophon-server-operator owns private controllers/manifests/remote operations only. After Windows acceptance, preview/reconcile/upload/verify exact related source via sophon-source-sync, with mandatory root .claude/, .worktree-policy.yaml, AGENTS.md, CLAUDE.md, doc/ and book/ exclusions. Focused product regressions/compile on bound linux-test3.12; all outputs/temp/cache/children beneath task-owned remote_artifact_root, external venv read-only. No Linux browser requirement. Parent accepts source identities/commands/cleanup before D.
- **D, one automatic live qualification:** parent owns browser/final acceptance; one operator owns private runtime/forward/diagnostic collection. Only after A-C PASS and fresh bounded preflight. Prompt verified URL/deadline handoff; one isolated Chrome three-turn A session with synthetic input, private sequence, muted output/no physical mic. Collect actual app evidence; verify offline without another session. Report observed pass/failure/unknown; never retry.

Parent alone owns plan/CHECK/CURRENT, actual approval, schema/source handoff and phase advancement. Children do not delegate. Product-to-tooling handoff includes version/approval, schema with no private payloads, exclusive file ownership, actual checks and remaining acceptance. Necessary related support files use canonical six correction boundaries/seven material categories; no mandatory panel. Required unavailable checks remain pending, not DONE.

### Proposed finite live resources — ONLY effective on actual v5 approval

- Use selected Linux host/existing native voice service/private Mario planner binding and bound interpreter/existing ASR assets. Verify source/import/config/ports/ownership without inference. Historical READY/PIDs are not current ownership proof. Preserve other active-plan stacks; use free task ports or stop affected startup if ownership cannot be reconciled. No private runtime histories or broad log fetch.
- ONE fresh **20-minute** monotonic lease: one task-owned loopback gateway, one application relay, one Windows localhost-only SSH forward/watchdogs; at most **ONE GPU6 auxiliary ASR load plus startup warmup**. Reuse only an exact-owned compatible stack if safe without disruption/expiry extension. No protected native/bridge/planner/reference restart or signal, Tag upload, install/download, public ingress/TLS/global trust/firewall changes.
- **ONE assistant/native application session, at most four minutes total**, one concurrent, no retry/reconnect/fallback. Retain a second server capacity slot unused for a possible later human test; reservation is NOT permission for a human native/model attempt in this batch. Closed fictional/read-only actions only; no real business/robot/customer effects.
- **NEW separate assistant-only persisted grant, at most THREE additional Mario POST attempts TOTAL**, reserved durably before dispatch, max three planning steps. Historical exhausted2/2 assistant ledger and previous human grant/lock/three reported-unused requests remain untouched. New private grant identity/task-contained ledger only after actual approval. This explicitly requests new assistant attempts, not use/reset of human authority. Unknown/timeouts consume attempts; no extra inference probe, free replacement, retry or extension. API alias is not checkpoint/quality attestation.
- Preserve one private evidence set with source/fixture/config identities, safe operation/accounting outcomes, actual fixture/ASR/reply sequence and local render samples. Video is not required or started. No raw planner payloads/credentials in ordinary output. Cleanup exact-owned browser/profile/temp/runtime/forward by fixed lease; retain claims/ledgers/evidence. No unrelated cleanup or Git lifecycle.

### Verification and completion

Product: exact private windows-test3.12.16 supplementary checks and bound linux-test interpreter; tooling: registered windows-control3.14.7. Reverify selected executable/imports; no universal toolchain/install. Run original failing check first, focused affected core/route/planner/application/diagnostics/adapter and B compatibility tests, compile every changed Python file. Actual installed Chrome fixture test has no live/native/model connection. Skills/docs receive content/reference checks. Retain actual commands/exits/skips and bounded authoritative logs where needed.

V5 DONE requires A-C and authorized D observed delegation/planner/executor/result-receipt/factual-response/render/accounting/cleanup gates. Missing evidence or live failure is not PASS; diagnose/correct offline within scope but stop live work when the sole attempt/grant is spent. Code correction does not renew resources. A pass does not prove native KV/history, full four-hop trace, physical sound, real-business integration or comparative quality/latency.
