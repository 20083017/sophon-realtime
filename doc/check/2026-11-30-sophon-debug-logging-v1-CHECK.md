# CHECK — Sophon debug logging v1

- ID/version: `2026-11-30-sophon-debug-logging` / **v1 approved; v2 remote-test resource selection in progress**.
- Plan: [2026-11-30-sophon-debug-logging-v1.md](../plan/2026-11-30-sophon-debug-logging-v1.md).
- State: **DONE**, logging v1 only. Required query acceptance resolved by approved alignment v1: Windows/Ubuntu3.12.16 each logging33PASS/query29PASS/compile13PASS, source23verified. Historical qualification/production block and budgets unchanged.
- Actual user approval of v1: user replied **“approve”** on 2026-11-30 to the explicit question “Do you approve logging v1 as scoped?” Approval covers the unchanged P1–P3 file/resource/acceptance scope and targeted corrections, with no live-service/model operations. Recorded before product implementation. State transition: AWAITING_USER_CONFIRMATION -> APPROVED -> IN_PROGRESS.
- Record owner: sole `sophon-plan`; no delegation. Future product/tests/docs writer: one `sophon-python-dev` owner after approval. Canonical handoff is plan + this CHECK, not another report/ledger.

## Actual discovery and preservation

- Read canonical workflow/profiles/AGENTS/product rules; selected Live/Tag startup/install/package/Tag stage config, actual callers and offline test patterns; external continuation handoff and preserved legacy section33/v25. No Mario checkout/runtime inspection or fetching private runtime logs.
- Read-only `git -C D:/project/sophon-realtime status --short` returned empty/exit0 before record changes. No product edits or claimed authorship of existing source, no direct-to-planned partial work.
- Source identity/control/turn/ASR/business/log sites are **CODE-CONFIRMED** only; specific references in plan section1. Existing payload-bearing logs and separate raw dump switches confirmed.
- `realpath -e` for workspace/doc/plan/doc/check succeeded/exit0; linked-parent Bash guards did not trigger. Chosen new record names were absent. All record paths inside workspace; no external connection/config values copied into new records.
- Historical evidence preserved, not rerun: refused connection before handshake/zero observed protocol activity; S1 3/3, Qwen3/6 unchanged. Prior requested fixture diagnostic finished; broader G0 remains BLOCKED/category7. Legacy plan/CHECK untouched.
- Two oversized canonical-artifact shell writes failed at Bash parsing (`unexpected EOF`, exit2), before execution. No product/resource operation or partial write from those failed calls. Corrected by smaller bounded heredoc writes, within record-only scope; no test/approval bypass.

## Proposal-time execution/check ledger (historical)

| Item | Actual outcome |
| --- | --- |
| Product/helpers/config/README implementation | NOT STARTED; awaiting explicit v1 approval |
| New RED/GREEN/syntax checks | NOT RUN; no execution approval |
| Existing query/native/Mario/model tests | NOT RUN; historical checks are not current passes |
| SSH/upload/service/inference/audio/live session | NOT PERFORMED; outside proposal |
| Canonical content/reference review | Plan/check/CURRENT authored using resolved workspace paths; final diff check recorded below when run |

Planned acceptance/commands in plan section5 are not executed commands. No Python interpreter was invoked or environment selected by assumption. No runtime log sufficiency, Linux/GPU behavior, activation, end-to-end causality, latency or actual barge-in repair is verified.

## Proposal-time next action (superseded by approval below)

- Independent logging proposal, not legacy v26 or resumption of blocked qualification. Keep historical records/pins/receipts/budgets and other plans unchanged; CURRENT preserves previous pointer/outcome.
- Changed files are only this plan/CHECK and CURRENT. No process/resource created; no cleanup needed.
- Present findings and ask whether user approves **logging v1 as scoped**. Wait. Before implementation, planner records actual approval quote/message, version, scope, phase and owner, then APPROVED -> IN_PROGRESS. Continue unchanged phases without repeated confirmations.
- Use plan section6/canonical six correction boundaries and seven material categories only. Proposal remains AWAITING_USER_CONFIRMATION, not an implementation BLOCKED finding or inferred approval.

## Final record-only verification

- `git -C D:/project/sophon-realtime diff --check`: exit0, no whitespace error. `git diff --no-index --check /dev/null <new-plan>` and same for new CHECK: exit1 (new-file differences), no whitespace diagnostics. Git emitted only LF-to-CRLF working-copy warnings. These are artifact checks, not Python/product validation.
- Final status showed the intended CURRENT modification and two new canonical records. Two additional untracked files appeared after clean discovery: `doc/todo/Sophon_Mario_Integration_Plan_v15_T0-T2.html` and `doc/todo/Sophon_Realtime_Tool_Calling_Dataflow.html`. Provenance is outside this task/unknown; neither was created, read, edited or removed by this logging planner. Preserve them and do not attribute them to this change.
- State unchanged: **AWAITING_USER_CONFIRMATION**; all product/tests/service work unstarted. Only canonical planning artifacts authored here.

## Approved execution — 2026-11-30

- Canonical record owner: current orchestrator acting as `sophon-plan`; one implementation/test/documentation writer: `sophon-python-dev`. No overlap in file ownership.
- P1 active: implement the approved logging contract/configuration/privacy; P2 boundary instrumentation and P3 offline acceptance/docs follow continuously. Earlier proposal-time entries above remain historical, not current execution state.
- Reconciled working tree: only the three known planning records and two unrelated untracked `doc/todo` HTML files were present. Preserve both unrelated files; no product edits predated execution.
- No implementation checks have run yet; no live/network/service operations authorized.

- Implementation handoff dispatched to sole `sophon-python-dev` writer for approved P1–P3. Parent retains canonical-record ownership and will review the final delta/evidence. This dispatch is not a completed phase or test result.

## P1–P3 implementation evidence — pending final review/required regression

- Approved implementation returned: P1/P2 source, focused tests and README authored within the exact scope. Parent verified changed-file inventory and final check-log excerpt. No external product/source owner overlaps. Independent read-only correctness/privacy review is active; findings are not presumed resolved or approval.
- Current state remains **IN_PROGRESS**, P3 acceptance/review; **NOT DONE**. Required query regression is pending, not waived or replaced by extracted-method logging tests.
- Actual Windows interpreter: Python **3.14.7**. Installer contract remains Tag3.12/package>=3.10; no claim of selected Linux runtime validation. No packages installed. Parent confirmed numpy/aiohttp/websockets unavailable via isolated import-spec lookup, only3.14 registered via `py -0p`, no checkout `.venv`/Tag/Flash/Live/native environments and no active VIRTUAL_ENV/CONDA_PREFIX. No existing compatible environment found in these bounded checks; no broad machine scan.

| Actual check | Outcome |
| --- | --- |
| `python -m unittest discover -s live/tests -p 'test_logging_*.py' -v` | exit0, **28 passed**, no skips; authoritative log final run 10.909s |
| `python -m unittest discover -s live/tests -p test_live_query_contract.py -v` | exit1,29 tests:11 passed,18 setup errors (missing numpy); required acceptance remains pending |
| `python -m py_compile` all13 changed Python files | exit0; local syntax only |
| `git diff --check` | exit0 |
| New helper/test no-index whitespace checks | exit1 for additions; no whitespace diagnostics |
| Live/Tag helper byte parity | exit0, identical |

- One authoritative offline log: `C:/Users/TINNOVE/AppData/Local/Temp/sophon-logging-v1-20261130-492ee34b/offline-check.log` (implementation reported160787bytes before parent environment note). RED/GREEN and targeted correction evidence retained. Generated inputs/caches retained in that task-owned external directory; no broad cleanup.
- Product/test/doc changes: new per-package logging_utils; selected Live gateway/realtime/adapter/backend/Sophon-owned Mario boundaries; Tag duplex/bridge; two new logging test files; Live README. Existing query test unchanged. Canonical records remain separately planner-owned; unrelated todo files untouched.
- No SSH/network/audio/model/inference/upload/service/restart/install/Git mutation; S1/Qwen budgets and prior qualified G0 block unchanged. No deployment activation, actual NumPy/Silero/model runtime, Linux/GPU latency or live barge-in proof.
- Next: resolve any scoped review findings and rerun affected checks. Required query regression needs an already-provisioned compatible environment or separately authorized provisioning; current approval excludes installs/remote operations. Do not mark DONE while pending.

## Scoped review correction — ordinary IN_PROGRESS work

Read-only review returned three source-confirmed issues, not a material stop: (1) handler/filter/emission exceptions can interfere with product cleanup/control receipt recording; (2) Tag prefix-compatible outputs retain an exact span mapping; (3) normal completed checks and locally discarded pending replies can retire without diagnostic terminal records. Smallest corrections remain within approved helper/Tag/test scope, preserve scheduling/wire behavior and require no new resource.

The previous implementation writer is finished. Exclusive correction ownership transfers to the current orchestrator acting as `sophon-python-dev` for both logging_utils copies, Tag duplex, and the two logging test files; no other writer active. Canonical records remain owned by the same orchestrator acting as `sophon-plan`. Add focused RED tests, correct ordinary Exception isolation (not BaseException/cancellation or invalid configuration), update actual mappings at both projection paths, and finish diagnostic spans before existing retirement. Rerun affected offline acceptance. P3 remains IN_PROGRESS; query regression still pending, no waiver/install/remote operation.

## Final scoped corrections and current material boundary

- Corrected review1: both helpers guard record construction/emission against ordinary Exception; inherited-handler forwarding isolates failed sinks. Deliberate configure() validation and BaseException/cancellation remain propagating. Actual RealtimeSession send/disconnect/close regression with a raising handler proves logging cannot prevent the disconnect fence/cleanup.
- Corrected review2: both Tag projection paths update the output span mapping and observed native request together. Original-method tests project prefix-compatible outputs through first text and completion in both legacy and negotiated paths; records retain planned vs observed IDs and prefix_compat.
- Corrected review3: existing completed-check retirement and muted/unreleased pending-reply retirement finish diagnostic spans before removal, completed vs locally interrupted respectively. Scheduling/history/retirement behavior unchanged; interruption records retain native_stop=unverified/playback=unknown.
- RED: new tests reproduced the findings, exit1,32tests with3failures/3errors (includes helper-package and projection subtests). One initial overlength shell command failed parsing (exit2) before any write; split bounded commands applied the tests. GREEN: `python -m unittest discover -s live/tests -p 'test_logging_*.py' -v` exit0, **32passed**, no skips,12.674s. New tests preserve previous assertions and execute original product methods, not replacement logic.
- Final corrected `python -m py_compile` all13changed Python files exit0; helper copies identical exit0; tracked `git diff --check` exit0. Same authoritative external offline-check.log retains RED/GREEN and final syntax/parity/whitespace results. No redundant query rerun: dependencies remain unavailable, and that previous required test result is not a pass.
- Parent reviewed exact correction paths and tested the failure/correlation/retirement invariants. Independent review was read-only and did not approve execution or set state. No additional review panel/retry limit is required.

**Material blocker classification (planner): category7 — required acceptance cannot complete within the current authorized environment/operations.** Direct evidence: the existing query suite ran29tests with11passes/18setup errors from missing numpy; parent isolated checks also found aiohttp/websockets missing. Only Python3.14 is registered, no selected checkout environment/active virtualenv was found in bounded local checks. Approved scope explicitly excludes package installs and remote operations. This is a required acceptance dependency, not an optional tool or failure-count stop, and not proof of a product regression.

- Consequence: logging source and focused acceptance are implemented/verified, but required query acceptance remains **PENDING**; logging v1 is **NOT DONE**. Stop affected pending environment-dependent validation; no service/model operation follows.
- Smallest correction/next user decision: identify an existing compatible environment for the required offline query test, or authorize a separately scoped isolated test-environment provisioning/validation amendment. Planner owns that scope/resource decision; current owner preserves all edits/evidence. No dependency installation or remote use is inferred from v1 approval.
- Prior qualified G0 block, S1=3/3 and Qwen=3/6 are independent and unchanged. No activation, live barge-in fix, native stop/drain/device playback or Linux/GPU validation is claimed. No process is running; no task cleanup is needed beyond retained external test/cache evidence.

## Requested continuation — 2026-12-01

- Actual user direction: **“continue log checking”**. Resume unchanged v1 P3 bounded local logging review/revalidation; this is not authority for installs, remote execution, deployment, inference or new acceptance.
- Reconciled current source/planning/rules changes and unrelated untracked todo files; preserve all. No other writer/agent is active. Current orchestrator owns canonical records and any necessary targeted correction within approved file scope.
- Rechecked registered Python: **3.14.7**,64-bit. numpy/aiohttp/websockets still missing. The query regression's environment blocker persists; no redundant full query rerun merely to reproduce the same missing-import result. Proceed with runnable focused logging and syntax/privacy checks; retain their limits.

## Continuous execution direction and retry-path correction — 2026-12-01

- Actual user direction: **“continue to develop current plan until done.”** Continue unchanged approved phases and targeted corrections; no repeated phase approval. This does not authorize the plan-excluded dependency installation or remote/service/model operations.
- Current parent is sole writer for the approved backend.py/test_logging_boundaries.py correction and canonical records; no background agents/other writers active. Retain all previous changes/unrelated files.
- Additional source-confirmed issue: back-office success metadata evaluates message/tool-call shape inside the HTTP retry try-block, although original evaluation was outside it. Malformed message values can therefore trigger extra HTTP attempts solely because of logging. This violates no-retry-change acceptance.
- Smallest correction: keep successful transport metadata independent of message shape; evaluate the original tool-count expression outside the retry block and log its malformed-result error before re-raising the original error. Add original-method INFO/DEBUG malformed-response/cancellation regression proving exactly one request/no business work and no swallowed cancellation. This stays IN_PROGRESS, within existing files/scope/resources.
- Requested revalidation already executed32logging tests, exit0,16.523s; same authoritative external offline-check.log. Required query dependency blocker persists.

## Final v1 continuation results / v2 approval checkpoint — 2026-12-01

- Retained the user direction to continue until done without routine phase pauses. Completed the targeted backend retry correction rather than stopping at its first failure. No scope extension was executed.
- RED: new original-method malformed-message INFO/DEBUG regression failed as expected (exit1,1test,4subtest failures); cancellation subcases retained. GREEN/full: `py -3.14 -m unittest discover -s live/tests -p 'test_logging_*.py' -v` **exit0,33passed,no skips,13.295s**.
- Backend transport success metadata no longer evaluates message tool-call shape inside the HTTP retry block. The legacy tool-count expression stays outside retries; malformed shape is logged as a separate model_step failure then its original AttributeError/TypeError re-raised. Exact one-request/zero-business behavior and cancellation propagation are verified. Valid transport retry/model/business-count regression still passes. README explains response-envelope completion versus malformed-message failure.
- Final `py -3.14 -I` py_compile all13changed Python files **exit0**, helpers identical **exit0**, `git diff --check` **exit0**. Same authoritative offline-check.log contains current RED/GREEN/syntax/parity/whitespace evidence. Existing query test has not been rerun into the known missing-import condition and is still required/pending, not waived.
- Code changes this continuation: only approved backend.py, test_logging_boundaries.py and Live README. Rules/current unrelated todo work preserved. No private trace fetched; no model/network/session/service/install/Git mutation performed.

**v2 proposed, actual user approval: NONE.** Plan section7 records the smallest additional resource required: a new isolated task-owned test venv using installed CPython3.14.7, public-index binary-wheel installation of numpy/aiohttp/websockets plus declared transitives, then full required query/logging acceptance in that environment. This is not permission to install another Python, provision the model-serving toolchain, alter global packages, restart services, operate remotely, or open inference/audio sessions. Resolved versions and install report stay external; no new repository dependency file.

- Why another decision is necessary: v1 explicitly excluded all installs/remote operations, and user direction named the current plan rather than authorizing this new resource. The blocker is required acceptance unavailable within those boundaries, not an optional-tool/review-count gate. Completed source is preserved. User approval of v2 or selection of an already-provisioned compatible environment resolves only this resource boundary; original qualification/budgets remain separate.
- Next action: present the narrow v2 amendment and wait for explicit approval. Record actual approval before provisioning; then execute all unchanged remaining steps continuously and mark DONE only upon actual required acceptance.

## User-selected remote regression environment — 2026-12-01

- Actual human direction selects the configured server and Python3.12 for our tests; the full message including connection value stays in conversation/user-local records. This supersedes the **unapproved** local-v2 venv/install proposal. No local environment creation/download/install occurred or is authorized by that proposal.
- Reuse the selected serving-profile contract (Tag installer3.12; Live backend environment). Parent read server-session/source-sync skills and located existing private bindings outside checkout without dumping credentials/config values.
- Dispatched one sophon-server-operator for bounded read-only identity/root/interpreter/dependency/source-hash discovery only. No tests/uploads/install/inference/service operations authorized in that discovery handoff. Parent owns canonical records; product writing paused; no duplicated remote discovery.
- Await actual findings, then reconcile exact current local source versus selected remote test tree. Do not infer source transfer or production activation from target selection; preserve budgets/other plans. Required regression remains pending until actually executed against verified current source.

## Remote discovery complete / environment policy — 2026-12-01

- ENV-CONFIRMED: configured alias hostname/user/port match the selected server, no fallback. Python3.12.16 venv executable/prefix inside configured development runtime, no system site-packages. numpy2.5.5/aiohttp3.14.5/websockets17.4 discoverable by spec/distribution metadata; imports/tests not run. Parent verified evidence JSON exit0/version. No environment repair/install indicated.
- Implementation scope14files:6missing/8different/0identical; seven checked supporting files identical; Tag metadata absent from this subset. Eight differences also differ from local HEAD: unknown provenance is not replacement authority. Source freshness is the obstacle, not missing server Python.
- External evidence: user-local operator-evidence/logging-readonly-20261201-100426-d89fe53e/{path-validation-utf8,environment-hashes,comparison}.json. Initial UTF-8 transport failure exit2 corrected with explicit byte transport; successful discovery exit0 with unchanged SSH security. No upload/test/application import/runtime-log/service or external Mario inspection.
- User asked to standardize server environment and when Windows Python is used. Small direct rules/profile update records Linux3.12 as default for selected Tag/Live required regressions and Windows3.14 for control/stdlib/preliminary checks, without requiring remote/GPU tests for independent helpers. Documentation whitespace checks passed; no environment mutation/source-transfer authority inferred.
- Proposed v2 section9: exact22file source closure into a fresh test-only snapshot, existing3.12 interpreter, source-sync preview/upload/verify with mandatory exclusions, only logging/query/syntax acceptance. Parent checked local import/resource closure; about639kB, no raw audio/models/private fixtures. Existing helper API supports exact selection without broad tracked-tree upload. No blind replacement or source-tree modification.
- Actual v2 snapshot/transfer approval: **NONE**. User selected server/interpreter, not these newly proposed transfer resources. Await explicit concrete operation authorization; no installs/services/inference/budget reset, no waived acceptance. All existing source/work/history preserved.
- One overlength record-update command failed parsing before execution (exit2); split bounded writes corrected it. No partial remote or product operation resulted.

## Alignment request / canonical dependency — 2026-12-01

User now requests Windows/server Python alignment and considers a Windows reinstall. Independent proposed `2026-12-01-python312-test-alignment` v1 consolidates a fresh exact Windows3.12.16 test environment and the previously unapproved isolated server-snapshot/offline checks. No alignment approval/installation/transfer exists yet. Preserve approved logging implementation/local33PASS/compile13PASS and pending Linux acceptance; do not run duplicate snapshot operations under both proposals. On future actual approved validation, link its source/interpreter/test evidence here before logging DONE. Other historical state/approvals/budgets remain unchanged.

## Alignment execution authorized

Actual user approved alignment v1 including Windows setup and isolated server snapshot on 2026-12-01. Its canonical CHECK owns provisioning/transfer/test execution; link real acceptance here upon completion. Existing logging approval/source/history and qualified G0/session budgets unchanged. No duplicate source operation under old proposed v2.

## Required acceptance resolved / DONE — 2026-12-01

- Actual approval/resource/execution authority: [Python3.12 alignment v1 CHECK](2026-12-01-python312-test-alignment-v1-CHECK.md), whose real user approval covered Windows setup and isolated server source snapshot. No generated state or old unapproved v2 proposal treated as consent; no duplicate transfer operation.
- Both windows-test and ubuntu-test use Python3.12.16, numpy2.5.5/aiohttp3.14.5/websockets17.4 with actual imports verified. Each complete logging suite33PASS, existing query suite29PASS (0skips/failures/errors), compile13PASS. Final Windows checks bound to the same23file manifest verified before/after Ubuntu execution; actual module origins in intended source trees. Existing query file/assertions unchanged.
- Category7 environment blocker for logging acceptance is resolved, not waived. P1/P2/P3, review corrections, docs and appropriate offline verification complete; log/file retention linked to alignment evidence. No product algorithm edits during alignment; serving/private capture/control semantics unchanged.
- Logging v1 **DONE**. Source upload is a separate test snapshot, not activation. No live model/audio/session/service/GPU proof or operation; original qualified G0/production/native causality/exact speech/history/playback remains separately blocked/unverified with budgets preserved.
