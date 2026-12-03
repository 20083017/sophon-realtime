# Target-driven diagnostic display migration — v2

- Stable plan ID: `2026-12-03-live-console-display-migration`; current version **v2**, 2026-12-03. Filename retained as the canonical record. v1 was proposed only, never approved or implemented.
- State: **DONE**. Explicitly approved v2 P1-P3 complete; parent acceptance recorded in CHECK. Synthetic Windows-browser/tooling scope only, not live integration or performance qualification. [Canonical CHECK](../check/2026-12-03-live-console-display-migration-v1-CHECK.md) owns approval/results/handoff. Parent acting as `sophon-plan` owns plan/CHECK/CURRENT.
- Objective: reuse only display ideas that shorten T0/T1 diagnosis or prepare trustworthy comparison/replay. Deliver a passive view of existing diagnostic evidence, not another execution path or cosmetic console migration.

## 1. Target and actual evidence

User clarification: consider the two v21 HTML documents and migrate only what helps later development/debugging, performance or system-design optimization. This revises the proposed scope, not approval of implementation.

Read target specifications:

- [Integration v21](../todo/Sophon_Mario_Integration_Plan_v21_T0-T2.html): topology/ownership and route comparison (lines139–202), input/result identities and async work (213–242), independent business/speech tracks and receipt versus attachment/playback (247–289), T0/T1/T2 measurement/fault acceptance (323–353).
- [Protocol v21](../todo/Sophon_Mario_v21_Protocol_Guide_zh-CN.html): S1/S2 joins and evidence (237–337), output/interruption/replay separation (385–465), troubleshooting and matched measurements (469–517).

They target Windows protocol/business ownership, selected remote native inference, Mario authority and one admitted business task per T0 session. They do not justify a new browser executor/planner. Their December2 historical relay/blocked status does not override later section44/v44R CHECK/profile evidence. Preserve later scoped results, stopped processes, consumed budgets and unqualified attachment/playback. Do not edit these specifications or resume the integration plan here.

**CODE-CONFIRMED:** the existing Live page is an active S2 demo with browser-local demo/manual dispatch, not a shared passive S1/S2 diagnostic frontend. Its events do not provide full business/native/playback evidence. Expanding that page alone favors S2 prematurely and adds presentation around the wrong execution boundary.

Existing producers inspected:

- `live/mario_model_process.py`: schema `sophon-model-diagnostic-v30`; S1 summary/counts/correlation/cleanup, potentially no timeline.
- `live/mario_s2_process.py`: `sophon-s2-model-diagnostic-v18`; bounded timeline, handshake/query/mock/result/ACK flags, first-unverified-boundary, separate UNVERIFIED native attachment/semantic commitment/device playback.
- `live/mario_diagnostic_gateway.py`: transport schema `sophon-dual-path-diagnostic-v1`; protocol s1/s2, transport_timeline, metadata-only summaries, direction/disposition/elapsed_s and explicit diagnostic-only boundaries.
- `live/mario_diagnostic_client.py`: same transport schema, frontend events and completion/cleanup; a distinct source, not equivalent gateway evidence.

Reuse their existing structures read-only. No producer changes, runtime imports, duplicated authority checks or new telemetry framework. Prior remote source comparison establishes useful card/timing ideas, not protocol compatibility. No additional remote discovery or Mario reference/runtime inspection needed.

## 2. What to migrate

| Remote idea | Decision | Target value / limit |
| --- | --- | --- |
| Task/stage cards | KEEP as evidence-bound cards/timeline | Locate first missing T0 boundary across S1/S2 |
| Function/result details | ADAPT to metadata/identity inspection | Actual IDs and binding flags; missing evidence unknown, no raw private payload dump |
| Per-task timing | KEEP only source-supported intervals | T1 diagnostic preparation, not invented acoustic/playback latency |
| Duplicate/stale handling | KEEP for report import/rendering | Conflicts visible; no cross-run association or stale imports |
| Bounded retention/rendering | KEEP in diagnostic tooling | Predictable parsing/DOM/memory cost outside the audio path |
| Visual redesign, persistent IDs, end-sentence control | DROP | No demonstrated v21 benefit; unrelated UX/protocol changes |
| Browser demo/business planner/direct tool execution | DROP | Would duplicate gateway/Mario execution authority |
| Microphone polish/audio-decode epoch code | DEFER | Passive viewer has no capture/player/decoder; no witnessed need to refactor active console |
| New stage events/native hooks/playout receipts | DEFER | Separate demonstrated gap, version negotiation and approval |

This slice claims debugging utility and bounded diagnostic overhead, NOT faster Thinker/ASR/TTFT or completed T0 qualification. T1 prompt/context/RAG, Path D, parallel reads, BackOffice selection and T2 LoRA remain separate measured decisions. Do not import a remote design on presumed speed benefit.

## 3. Design — B internal tooling state; no product/wire change

### D1. Standalone passive viewer

NEW `live/diagnostic_viewer.html`, opened locally. Explicit user file selection of one or two authorized JSON reports. No WebSocket/fetch/XHR/listener, microphone/audio, external assets, storage, upload, business/retry/cancel/replay actions or server-route change. CSP denies connections/media/objects/forms/base changes while allowing necessary inline script/style. Native file input/FileReader/DOM only; no framework/install. Never search for private reports/audio automatically.

Accept only known producer formats above, with field/type/size checks; reject unsupported schemas and contradictory protocol/source combinations, not guessed upgrades. Treat imported reports as untrusted data. Use textContent and metadata allowlists; no executable markup/URLs/code or arbitrary object rendering. Exclude raw ASR, proposals, arguments/results, credentials and endpoint values. Report flags/provenance are claims from the source report, not independent attestation.

### D2. Independent evidence tracks and identity inspection

Show source/route and handshake; input/query binding; public call/delegation; recorded mock execution; result send/receipt; native attachment; answer observation; device consumption as separate observations. Distinguish observed-as-reported, negative-as-reported, missing/unsupported and conflicting. Mock/synthetic mode is prominent. `completed-mock`, a commentary ACK or a fact-bearing transcript never becomes production success/native attachment/playback.

Show safe available session/call/delegation/event IDs, fixture/contract hashes and existing correlation hashes. Native mapping, operation key, input/state revision, output generation, build/checkpoint and consumed ranges remain unknown when absent. Do not recover originals from hashes, substitute call ID for operation key, or join by response order/time proximity.

Separate the reported first-unverified-boundary from any viewer-derived diagnostic hint; hints name their source/evidence and never update qualification/CHECK state. Group by source file and actual identity. Two imported reports do not merge sessions automatically. Collapse exact duplicates only with visible counts; conflicting reuse stays visible. Multiple history cards do not authorize parallel business admission. Business outcomes and speech evidence never collapse; no browser action modifies either.

### D3. Truthful timing and matched comparison

Use source elapsed_s or explicitly documented timestamp/sample units only within that source clock and proven identity mapping. Send-attempt differs from successful send/ACK; audio received differs from audio consumed. Preserve sequence for ties/ambiguous ordering. No subtraction across gateway/frontend/process clocks or inference of voiced-end/first-factual/playback timestamps from bytes/transcript arrival.

Two-report comparison shows declared route/mode, fixture/schema/contract provenance, counts, cleanup and evidence gaps. Warn on missing/mismatched fixture/backend/build/configuration; do not rank a winner. Intervals require known endpoints, units and source. No fabricated p50/p95 from one run, unlike-for-unlike pooling or production-route selection. Live collection/benchmarking and actual playback remain outside this scope.

### D4. Bounded work and import lifetime

At most2 reports, each <=8MiB. Each known timeline/events array <=4096 entries, at most8192 across a gateway report's two distinct timelines. Reject excess before rendering; cap displayed strings; paginate at most100 rows/cards. Preserve separate array/clock provenance, not one concatenated authoritative timeline.

Import selection owns a generation. Abort/ignore superseded FileReaders so late A cannot replace B; clear releases prior data/DOM. No persistent session maps/unbounded accumulation. These are local-tool responsiveness constraints, not engine speed claims. No audio scheduling/decoder refactor.

### Approval emphasis: trace clarity and protocol-gap visibility

User explicitly approved v2 and emphasized these existing acceptance goals. Make the handshake-to-playback flow visually obvious, with distinct observed-negative/stalled-as-reported, missing/unobserved and conflicting/divergent states. Do not infer a dropped/stalled operation from missing telemetry alone.

Add an explicit schema/alignment panel: recognized producer version/source and field/type deviations versus its current shape, separately from v21 integration evidence gaps. Show missing input/turn commitment, native/public call mapping, operation/revision, output generation and consumed playback ranges as applicable gaps, not silently ignored fields or a claim that v21 publishes a new negotiated wire schema. Target checklist entries cite the two v21 documents; unsupported or unnegotiated extensions remain labelled candidate requirements. Unknown report versions fail visibly; known historical versions remain readable without fabricated upgrade/conformance. Tests must assert the visible end-to-end layout and each gap category as well as safe passive behavior.

## 4. Ownership, profile and file scope

One implementation owner (`sophon-python-tooling` responsibility, current executor or one explicitly handed-off child) owns HTML/tests/fixtures/README. No child delegation/parallel writers. Parent alone owns plan/CHECK/CURRENT.

- NEW `live/diagnostic_viewer.html` — passive viewer, inline assets.
- NEW `live/tests/test_diagnostic_viewer.py` — stdlib unittest browser driver exercising actual viewer logic.
- Optional NEW `live/tests/fixtures/diagnostic_viewer_cases.json` — synthetic metadata-only cases, never private reports.
- `live/README.md` — local usage, supported provenance, testing/privacy/limits.
- Existing canonical records only for planner. No active-console, gateway, diagnostic-producer, model/plugin, business-executor or v21-document edits.

Profile: **Live diagnostics spanning S1/S2**. Python is test/control tooling, not product runtime. Use exact windows-test3.12 executable from private binding after verification and existing installed Edge/Chrome headless; retain control3.14. Local browser/stdlib checks suffice; no Linux/GPU requirement. No installation, remote writes/upload/service/model attempt, real recording or private-data discovery.

Later source sync, if requested, still needs authorized preview/upload/verify and mandatory root exclusions `.claude/`, `.worktree-policy.yaml`, `AGENTS.md`, `CLAUDE.md`; upload is not activation. No runtime allowance is renewed.

## 5. Phases — approved P1–P3 completed; execution specification below

### P1. Synthetic contracts and meaningful RED evidence

After actual v2 approval, verify current ownership and private Python/browser identity; preserve unrelated edits. Build synthetic reports using known shapes, not private receipts. Use unittest and bounded stdlib subprocess argument lists to execute actual HTML/script in installed headless browser. RED demonstrates missing behavior, not environment/bootstrap failures.

### P2. Implement useful diagnostics only

Implement D1–D4 with native browser APIs, no live connections. Preserve report semantics, no fake correlation or automatic format upgrades. Reuse bounded metadata conventions; no framework/telemetry layer. No substantial remote copying; if needed later, verify particular file identity/licensing read-only first.

### P3. Acceptance, docs and handoff

Required offline cases:

1. Known S1/S2, dual-path gateway/frontend, summary-only/no-timeline reports; unsupported formats and schema/source/route disagreement.
2. Matching/nonmatching ACK IDs, ACK without attachment/playback, audio bytes without playback, mock completion and absent flags remain truthful. Business and delivery tracks stay separate.
3. Duplicate/conflicting/out-of-order records, missing/wrong IDs and absent revision/operation/native evidence; no cross-session/file joins.
4. Supported same-clock intervals, missing/mixed-clock/invalid values; comparison mismatch warnings; no unsupported p95/playback/winner claims.
5. Inert HTML-looking metadata, private/disallowed fields omitted, malformed/oversize input, entry/string bounds and pagination. Clear/reimport/rapid A-to-B isolation; bounded data/DOM.
6. Offline/no-network/no-storage/no audio/business controls. Actual browser loads/executes without uncaught errors; harness fails unexpected page transport. Fresh owned profile, normal sandbox retained, supported background-network suppression.
7. Changed/new Python compiles; focused unittest and whitespace checks pass; README explains boundaries.

Expected commands: `<private-windows-test-python> -m unittest discover -s live/tests -p test_diagnostic_viewer.py -v`, py_compile of that test, and `git diff --check`. Record actual executable/OS/Python/browser, commands/exits/counts. No full product/integration suite because producers/product code remain unchanged.

Generated synthetic artifacts/profiles/logs stay beneath fresh user-local `Sophon/diagnostic-viewer/<task-id>/`. <=60s/browser invocation, <=5min focused run, no unbounded retries. Terminate only owned children; remove only verified owned temporary profiles/fixtures after exit; retain one bounded authoritative log/summary. Missing browser/failed required check remains pending, not skipped-pass/install permission. DONE requires assertions/docs/checks/owned cleanup, not deployment/performance/qualification.

## 6. History, approval and correction boundaries

v1 (unapproved) proposed active S2-console/microphone/session work. User's v21 clarification exposed the S2-only/execution-boundary mismatch. v2 replaces that pending scope with passive cross-route diagnostics, dropping cosmetics and deferring unrelated console changes. No v1 implementation to revert. Preserve the unrelated untracked state-machine HTML observed during reconciliation, without reading/editing it.

Actual v2 approval, including trace clarity and schema-gap priorities, was recorded in CHECK before P1. P1–P3 completed continuously; CHECK owns commands/exits/corrections and final parent acceptance. Earlier planning requests alone were not approval. Related support files may adjust after inspection/ownership coordination under canonical boundaries; omitted filenames alone are not material.

Six correction boundaries: approved phase, task-related files/authorized resources, unchanged scope/acceptance, unchanged safety boundary, no new high-risk operation, targeted correction. Seven material categories only: scope/acceptance change; safety change; genuinely unauthorized/conflicting resource; new high-risk operation; foundational assumption disproved; possible data/environment damage; approach cannot reasonably meet acceptance inside boundaries. Record evidence/consequence/smallest decision/owner/next transition; no reset/stash/clean, mandatory panel or child-label state change.

CHECK is the single canonical approval/outcome/handoff record; CURRENT only points to it. Preserve other plans/history and consumed budgets. Actual model speed, native attachment, exact speech, device playback, Windows deployment topology, real Mario integration and T0/T1/T2 qualification remain outside this helper's acceptance.
