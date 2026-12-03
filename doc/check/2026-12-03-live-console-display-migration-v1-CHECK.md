# CHECK — Target-driven diagnostic display migration v2

- ID/version: `2026-12-03-live-console-display-migration` / **v2**; stable filenames retained.
- Plan: [migration v2](../plan/2026-12-03-live-console-display-migration-v1.md).
- State: **DONE**. Approved v2 P1-P3 complete; parent acceptance below. Broader integration/qualification remains separate.
- Current step: Completed P3 / offline acceptance, docs and owned cleanup. v1 never implemented.
- Owner: parent acting as `sophon-plan` owns records/acceptance; sole tooling owner finished viewer/tests/README. No active writer/child remains.

## Final v2 outcome / canonical handoff — DONE

P1-P3 offline acceptance completed. Parent accepted source/README/test review and retained command evidence; child completion alone was not approval/acceptance.

### Delivered scope

- NEW live/diagnostic_viewer.html (361lines): nine ordered handshake-to-playback stages; distinct observed-as-reported, negative, missing and conflicting states; independent business/speech tracks; supporting-event buttons and source-local hints. No inferred drop/stall from missing telemetry.
- Separate current-format version/source/type/unknown-field alignment and document-attributed v21 evidence gaps (commitment, native mapping, operation/revisions, output generation, consumed ranges). No negotiated target schema, fake upgrade/joins/metrics or attachment/playback promotion.
- Safe metadata-only text rendering, one/two explicit local file imports, comparison warnings, preserved clocks/order, visible duplicate/conflicts, supported identity-backed timing, bounds/pagination and generation-fenced FileReaders. No viewer network/storage/audio/business actions.
- NEW live/tests/test_diagnostic_viewer.py (535lines): stdlib actual-browser tests with synthetic File objects and real containment/junction fixture. Test-driver-only owned loopback DevTools instrumentation; viewer has no listener/client transport.
- live/README.md:112line focused usage/source/limit/test addition. No optional fixture needed. No producer/gateway/active console/model/business/target-document/rule edits. Unrelated untracked process/thread and state-machine guides observed at completion were not inspected/edited or attributed to this task.

### Actual verification

Role windows-test; CPython3.12.16; Windows11 build26100; installed Edge158.0.4370.45, normal sandbox. Exact private executable/arguments in authoritative log; control3.14.7 preserved.

| Check | Actual command/outcome |
| --- | --- |
| P1 functional RED | Exact registered interpreter -m unittest discover -s live/tests -p test_diagnostic_viewer.py -v: exit1,9tests/8failures; real browser loaded, missing behavior not bootstrap failure |
| P3 focused acceptance | Same command: exit0,10tests PASS /113browser assertions,8.337s; browser batch6.44s/browser exit0 |
| Syntax | Exact interpreter -X pycache_prefix=<owned-external-cache> -m py_compile <repo>/live/tests/test_diagnostic_viewer.py: exit0 |
| Tracked whitespace | git diff --check exit0, including parent review; line-ending notices only |
| New-file whitespace | git diff --no-index --check /dev/null for HTML/test: exit1 for additions, no whitespace-error diagnostics; owned3-file scan exit0 |

Targeted corrections retained assertions: malformed/foreign flags, genuine offline/transport-only variants, slash-containing boundary, consistent A-to-B fixture. Intermediate Windows readiness-file PermissionError retained; bounded10s polling corrected temporary sharing lock within50s watchdog, final original check reran PASS. No permission bypass/assertion weakening. Browser health/interception observed no unexpected page requests, CSP violations or uncaught errors.

Authoritative evidence: user-local Sophon/diagnostic-viewer/v2-20261203-a81e/validation.log. Parent inspected bounded RED/final windows with actual exits and verified it is the sole retained task file. Profiles/junction fixture/bytecode/temp/bootstrap artifacts removed; browser close/exit checked. No remaining owned process reported. One parent long record-update command failed shell parsing exit2 before execution; shorter separate commands completed records, no product effect.

Parent read parser/source variants, ACK/clock handling, ordered trace/layout, separate gap/alignment panels, bounds/import guards, actual browser assertions/cleanup and README. Passing evidence reused for unchanged source; no redundant browser rerun or mandatory panel.

### Limits / next action

Synthetic metadata/Edge/Windows only; Chrome/other platforms, human visual acceptance and private reports untested. Bounded metadata inspection, not full private-payload validation or formal conformance. No deployment, model speed, checkpoint/native attachment, factual audio, consumed playback or T0/T1/T2 proof. No install/upload/remote/service/model action/real recording/new session allowance/Git lifecycle.

No required acceptance pending in this helper. User may open local viewer and explicitly select authorized reports. New live evidence/producer/protocol/performance work needs applicable scope/authority. Preserve all other plans, historical outcomes and consumed budgets.

## Actual v2 approval and execution handoff — 2026-12-03

Actual user approval: "Approved for v2, with a specific emphasis on trace clarity and protocol-gap visibility. Please proceed through the three phases, keeping these two priorities front and center:"

1. "End-to-End Trace Display: Ensure the timeline layout makes the entire process flow visually obvious from handshake to playback, clearly highlighting where a trace stalls, drops, or diverges."
2. "Protocol Gap & Schema Alignment: In addition to inspecting IDs and missing boundaries, explicitly surface protocol gaps or version mismatches between our current S1/S2 report formats and our target integration schema. Any missing fields or schema deviations needed for later integration should be flagged clearly rather than silently ignored."

User also reaffirmed read-only behavior and no fabricated metrics. This is real approval of v2 P1-P3, recorded BEFORE implementation. Emphases refine existing trace/gap acceptance without authorizing producer/wire/backend changes. Earlier awaiting-approval entries below are historical. No live/remote/model/install authority or renewed budgets.

Canonical handoff: one sophon-python-tooling owner, local viewer/new test/optional synthetic fixture/README only; windows-test exact3.12 plus installed isolated browser, metadata-only synthetic input and bounded task-owned external artifacts. Parent alone writes these records. Start P1, implement P2, run/correct P3 continuously. Use source-attributed current-schema deviations and v21 evidence/candidate-extension gaps; never invent a formally negotiated target schema, drop inference, native attachment or playback.

Approval-time phases: P1 IN_PROGRESS; P2/P3 PENDING (historical; outcomes above). Required trace-layout and schema-gap assertions added explicitly to plan. No implementation/browser/test execution has occurred at the time of this approval entry. Existing unrelated untracked HTML and historical native-harness records remain untouched.

## Historical v2 proposal / pre-approval authority — 2026-12-03

Actual user clarification: "Sophon_Mario_Integration_Plan_v21_T0-T2.html Sophon_Mario_v21_Protocol_Guide_zh-CN.html please consider our target, and only migrate what's useful for our later development or debug or will give us better performance or is a optimization of the system design."

This directs reassessment/planning, NOT approval of the unseen v2. **Approval NOT RECEIVED; AWAITING_USER_CONFIRMATION.** Current v2 replaces the unapproved v1 implementation/acceptance proposal below; historical discovery/approval absence remains preserved.

- Read both target documents' architecture/protocol, state/recovery, output/interruption and T0/T1/T2 acceptance sections. Their December2 historical runtime blockers are not today's verdict; preserve later v44/v44R CHECK/profile evidence and consumed allowances.
- Inspected existing S1/S2 process reports, dual-path gateway/client metadata/timing producers, logging allowlists and focused transport tests. No Mario reference/runtime inspection, remote access, private report/audio read or product execution.
- Decision: passive local JSON diagnostic viewer covering known S1/S2 report sources; metadata identities, independent evidence chain, supported timing and matched-comparison warnings. No active business/microphone/player transport or producer change. Goal is useful debugging and bounded overhead, not proven model speedup or T0 qualification.
- v1 active S2-console cards/microphone/audio changes are NOT to execute. Cosmetic redesign, custom remote transport, persistent IDs and browser executor dropped; actual native hooks/playout/accounting and system optimizations deferred to demonstrated gaps/matched measurements under separate scope.
- Initial v2 scope: new live/diagnostic_viewer.html, live/tests/test_diagnostic_viewer.py, optional synthetic JSON fixture and Live README. Single tooling implementation owner after approval; parent owns these same canonical records. No new duplicate ledger.
- Baseline retains prior three proposal record edits plus newly observed unrelated untracked state-machine HTML. The unrelated HTML was not read/edited. No v1 partial product implementation exists to revert.
- Discovery commands completed exit0 except initial text extraction exit1 (Windows GBK stdout could not encode a Unicode arrow); explicit UTF-8 reruns succeeded. Initial long v2 Bash heredoc failed parsing exit2; dedicated Write updated the plan because the long shell command could not execute. No product edit resulted.

### Canonical v2 phases and pending acceptance

| Phase | State / next outcome |
| --- | --- |
| P1 synthetic contracts/regression harness | NOT STARTED; actual approval, exact Python/browser identity, meaningful RED |
| P2 passive diagnostic viewer | NOT STARTED; known producer formats, truthful evidence/identity/timing, bounded import/rendering |
| P3 offline acceptance/docs/cleanup | NOT RUN; actual viewer browser checks, Python compile, diff check and owned cleanup |

Required: distinguish known S1/S2/gateway/frontend formats; no fake joins or ACK-to-attachment/playback promotion; business/speech separate; safe allowlisted metadata, duplicate/conflict/missing evidence cases, same-clock intervals, fair comparison warnings, input/DOM bounds and superseded-import isolation; no network/storage/audio/business actions. Synthetic tests only, no private receipts. Full acceptance is in plan v2; v1 acceptance below is historical and not an additional requirement.

Proposal validation: tracked `git diff --check` exit0. Each untracked record's `git diff --no-index --check /dev/null <record>` returned1 for file additions with no whitespace-error diagnostics (line-ending notices only); these are not product-test failures or test passes. An initial chained reference check did not execute after the expected diff exit1; separate isolated Python reference/containment check then ran exit0. Status contains only the three canonical proposal records plus the preserved unrelated untracked HTML. Product/browser/unit/runtime checks NOT RUN; v2 implementation remains unapproved.

Next: present v2, obtain real approval, record quote/version, then continuously execute unchanged P1-P3. No runtime allowance/install/upload/deployment implied. Actual speed/native attachment/playback/production remain unverified/out of scope.

## Historical v1 proposal — never approved or implemented

## Actual user direction / approval

User: "please give me a migration plan, and then we'll start migration."

This requests a plan, not approval of an unseen version. **Approval NOT RECEIVED.** Generated records/background events are not consent. No product edit, browser/test run, installation, upload, service or model request has started under this proposal.

## Read-only discovery / reconciliation

- Read current workflow/profiles/CURRENT, prior record conventions, Live page, gateway event producers/consumers/static route, startup script, README, requirements and unittest patterns. No nested AGENTS/CLAUDE found under live/doc.
- Baseline HEAD `1390ac6` (`migrate_mario`); status exit0 empty before proposal records. Earlier dirty snapshots/old comparison revision are historical. Preserve prior plan/check history, qualification limits and consumed budgets; no resumption/reapproval implied.
- Earlier authorized remote comparison supplies reference evidence; no new SSH or Mario/runtime inspection for this proposal.
- Actual Live events support delegation creation and limited commentary receipt ACK, not full remote task stages/function results. ACK precedes the registered-delegation check and does not prove completion/consumption/speech. v1 keeps gateway unchanged.
- Installed Edge/Chrome executable files found; no PATH Node/browser entry or frontend framework found in bounded discovery. No browser launched/version verified.
- `py -0p` exit0: registered control3.14. Private windows-test binding read with isolated control Python: expected fields and configured executable exist. Actual windows-test version/imports remain PENDING. No private paths/connection values copied here.
- Overlarge combined source reads were subsequently replaced by bounded reads. One rg probe supplied nonexistent path patterns and reported errors; concrete reads supplied evidence. These are not test results.
- Initial long Bash record-creation command failed parsing exit2. Follow-up exit0 confirmed neither proposed record existed and workspace remained clean. Dedicated Write created the plan because the long Bash heredoc could not execute; no partial product edit was made.

## Phase status / required acceptance

| Phase | Owner | Status |
| --- | --- | --- |
| P1 harness and event/display mapping | One implementation owner | NOT STARTED; approval then actual Python/browser identity and behavioral RED evidence |
| P2 UI and lifetime safety | Same owner | NOT STARTED; no protocol/backend change |
| P3 verification/docs/handoff | Same owner; parent records | NOT RUN; actual-page synthetic checks, Python compile, whitespace check and owned cleanup |

Required, all pending: preserve Live/session/PCM/conversation behavior; safe independent bounded task cards/details; truthful timings/ACK semantics; demo/manual paths; malformed/duplicate/concurrent cases; microphone failure guidance; session-generation cleanup/stale callback isolation; installed-browser execution of actual page; changed Python compiles; docs and owned cleanup.

Initial implementation files: Live static index, new console unittest/optional fixture, Live README. Parent alone owns plan/CHECK/CURRENT. No actual model/service/weather request or real microphone recording. Expected tests use exact private windows-test3.12 executable and installed isolated browser, not a universal toolchain or Linux/GPU run.

## Canonical next action / handoff

Present **v1**, wait for explicit user approval, record quote/version BEFORE P1, then continue unchanged P1-P3 without repeated confirmation. Record commands/exits/counts/actual OS/Python/browser, file changes, cleanup and limitations in this CHECK. Preserve other plans and historical live budgets. Deployment/live visual behavior is not claimed by offline acceptance.

Approval: **NOT RECEIVED**. Implementation/checks: **NOT STARTED / NOT RUN**.

## Proposal-only validation

- `git diff --check`: exit0; Git emitted a line-ending notice, not a content/check failure.
- Isolated control-Python path/reference/containment check: exit0; plan/CHECK/CURRENT and existing source/documentation references exist inside the workspace.
- `git diff --numstat`: CURRENT has7insertions/0deletions, preserving prior pointer/history body. Status contains only these three proposal records; product files unchanged.
- Product/browser/unit checks remain NOT RUN and approval remains NOT RECEIVED. Documentation checks do not qualify runtime behavior.
