# CHECK — Windows/Linux Python3.12 test alignment v1

- ID/version: `2026-12-01-python312-test-alignment` / **v1**.
- Plan: [alignment v1](../plan/2026-12-01-python312-test-alignment-v1.md).
- State: **DONE**. Approved P1–P4 complete: Windows3.12.16 and Ubuntu3.12.16 each logging33PASS/query29PASS/compile13PASS; exact23source files verified. Actual approval below remains the authority; no service/model/global/Git operation.
- Parent acting as sophon-plan owns canonical records; one future executor owns tooling/environment/docs and authorized transfer/tests. No background agent/product writer active.

## Actual discovery / authority

- User asked to align Windows with the selected server, then considered reinstalling Windows Python. Existing3.14.7 remains installed/unmodified. Selected Tag/Live installer/package/startup contracts read: server3.12 profile, package>=3.10, no universal environment.
- Existing external environment evidence reports serverPython3.12.16 and discoverable numpy2.5.5/aiohttp3.14.5/websockets17.4; application imports/tests remain unrun. Strict read-only SSH receipt inspection exit0 confirms Astral python-build-standalone release20261124 used for that server interpreter. No server environment mutation.
- `py list --online --format=json 3.12` metadata query exit0: PythonCore Windows manager offers3.12.10, not exact3.12.16. External evidence under user-local `environment-alignment-evidence/windows-runtime-index-v91z2owu`.
- Read-only PyPI version metadata HTTP200 for all three exact versions; Windows cp312 x64 wheels present. Each response retained in its own new external metadata directory, parsed using installed Python with -I; no package archive/install.
- Public GitHub release metadata HTTP200 identifies matching Windows3.12.16 x86_64 MSVC install-only stripped archive,22388338bytes,digest recorded in plan, SHA256SUMS available. Evidence `environment-alignment-evidence/matching-runtime-release-dkrrjov4`. No binary/checksum archive download/extraction/execution.
- One initial overlength plan-write command failed shell parsing exit2 before execution; dedicated Write created the proposed plan. No environment/source mutation or partial installer execution.

## Proposal-time execution and preservation (historical)

| Step | Actual outcome |
| --- | --- |
| Runtime archive download/verification/extraction/installation | NOT STARTED; awaiting approval |
| Windows3.12 test venv/packages/config | NOT STARTED |
| Shared requirements/docs changes for new environment | NOT STARTED; current prior rules remain facts, not future environment claims |
| Remote snapshot source-sync/tests | NOT STARTED; proposed exact23files, existing server interpreter unchanged |
| Required Windows/Linux logging/query acceptance | NOT RUN under this proposal |

No dependency/environment installed, no3.14 uninstall/PATH/global-package change, no remote upload/model/service/Git mutation. Existing approved logging source and actual local33PASS/compile13PASS remain preserved, not new alignment passes. Existing logging-v2 snapshot proposal is unapproved and must not execute separately; this proposal consolidates environment alignment and identical-source offline checks under one future approval. Historical qualified G0/S1/Qwen outcomes unchanged; other active work/todo files preserved.

Next: present alignment v1 including exact3.12.16 side-by-side setup, pinned CPU test packages and isolated server snapshot/tests. Record actual explicit user approval before P1; execute unchanged phases continuously. Canonical six correction boundaries/seven material categories only. Never infer approval from generated records.

## User clarification — explicit Windows/Ubuntu roles

- Actual user requires: keep3.14 for existing control tools and make project environment usage on Windows/Ubuntu explicit. This confirms the preservation/naming requirement; it is **not** approval of runtime download/install, package provisioning or source upload in alignment v1.
- Completed the separately direct-requested documentation change: profile map now lists windows-control(installed3.14.7), windows-test(proposed3.12.16), ubuntu-test(existing3.12.16; suites pending); Python product/tooling rules reference explicit roles, executables and once-per-session evidence. No machine connection values or executable paths committed. Names do not create environments or launcher aliases.
- `git diff --check` on the three guidance files exit0. No Python/runtime/package/server/source-transfer operation. Alignment P1 provisioning remains unstarted/AWAITING_USER_CONFIRMATION; proposed-environment facts remain explicitly planned rather than passed.

## Approved execution begins

Current orchestrator is sole executor (python-tooling locally, server-operator remotely) and canonical planner; no child/other writer active. Reconciled inherited rules/logging changes, planning files and unrelated todo HTML files; preserve all. P1 begins with safe task-owned artifact/controller roots. No provisioning/transfer/check under this version has run before this approval entry.

## Actual P1–P4 execution and acceptance — 2026-12-01

- Sole executor/current planner completed approved phases continuously; no new product algorithm edit, extra environment/profile or delegated writer. Earlier NOT STARTED/AWAITING entries are historical. User approval recorded before any provisioning/transfer.
- P1: downloaded approved Windows3.12.16 release artifact and SHA256SUMS into separate fresh task directories; actual SHA256 matched approved digest and release record. Rejected unsupported archive members before data-filtered extraction, copied verified runtime into a separate installation directory, confirmed3.12.16/x64/SSL/stdlib and created an isolated venv. Runtime receipt retained. Existing Windows3.14.7 remains registered/default; no uninstall, PATH/registry/global-package change.
- P2: created live/requirements-test.txt with exact numpy2.5.5/aiohttp3.14.5/websockets17.4 CPU test pins. Binary-only public-PyPI install succeeded only in the new Windows venv; all actual imports/versions matched. Declared transitive installation/report and freeze retained. New private python-test-session.json identifies explicit runtime/venv, roles and passed offline acceptance. Updated only approved rules/profile/README, no machine connection/executable values committed.
- P3: strict configured host/user/port/hostkeys and bound existing interpreter retained. Actual server imports/version checks succeeded, Python3.12.16, Ubuntu18.04. No server package install/upgrade. Created only fresh task test-snapshot parent/reports; source-sync unchanged API/worker filters previewed23additions/0replacements/0conflicts, uploaded23and verified23. Existing Sophon/Mario/reference/services untouched. Mandatory root .claude/,.worktree-policy.yaml,AGENTS.md,CLAUDE.md exclusions and other filters preserved; no whole-tree transfer.

| Actual check/role | Exit / outcome |
| --- | --- |
| windows-test3.12.16 unittest logging_* |0,33passed,0failures/errors/skips |
| windows-test3.12.16 unittest query contract |0,29passed,0failures/errors/skips |
| windows-test3.12.16 py_compile changed logging Python |0,13files |
| ubuntu-test3.12.16 unittest logging_* |0,33passed,0failures/errors/skips |
| ubuntu-test3.12.16 unittest query contract |0,29passed,0failures/errors/skips |
| ubuntu-test3.12.16 py_compile changed logging Python |0,13files |
| source-sync preview/upload/final verify |0,23add/0replace/0conflict,23verified |
| actual imported module origins on both platforms |0,intended checkout/snapshot only; canonical relative paths match |
| local controllers py_compile2 and --help2 |0; no product/model import for syntax/help |
| scoped git diff --check |0 |

Commands used explicit configured venv executables with unittest discover patterns test_logging_*.py and test_live_query_contract.py; isolated runners inserted only the intended source roots, no actual ASR/model/business network. Linux tests used -I/-B, compile output task-owned. Final Windows rerun was intentionally bound to frozen23file manifest before/after, not a substitute test or changed assertion. All query assertions unchanged. No comparable Windows installed dependency-version differences were found on the server; this does not equate all server packages/native binaries/OS behavior.

### Corrections, evidence, retention and final handoff

- Ordinary preview failure: unchanged source-sync helper initially invoked server system python3, which lacked Path.is_relative_to. It failed before source writes. External controller bound the same helper worker/protocol/filters/identity checks to the approved existing3.12 interpreter; no repository helper edit or safeguard bypass. Corrected preview/upload/verify passed. No retry-count blocker or environment install was introduced.
- Final module-origin diagnostic initially compared Windows versus POSIX path separators and asserted despite both containment checks passing. Corrected only the diagnostic to canonical POSIX relative paths; origin/source-hash checks passed, product/tests unchanged. Full evidence retained, no acceptance weakened.
- One authoritative current execution log: `%LOCALAPPDATA%/Sophon/environment-alignment/20261201-7tm7vsif/reports/validation.log`. Linked external reports: runtime-receipt.json, pip-report-*/install.json, windows-environment.json, windows-freeze.txt, ubuntu-environment.json, parity-summary.json, windows-results.json, ubuntu-results.json, source-manifest.json, source-origin-check.json, private remote-session.json. Prior logging RED/GREEN log remains historical; current cross-platform acceptance is owned here.
- Private test-session record state is offline_acceptance_passed; explicit runtime/venv paths and roles retained outside checkout. Registered/default windows-control still3.14.7, confirmed py -0p / py -3.14. No3.14 removal/registry/PATH/global-site change. Do not assume py -3.12 registration; use configured venv executable.
- All owned test commands finished synchronously; no background task/listener/service/model session was started. Downloads/runtime/venv/controllers/source snapshot/cache/reports intentionally retained under approved task roots for reproducibility. No unrelated deletion/cleanup/Git mutation. Mandatory excluded files were not uploaded; other dirty/untracked work and existing remote source preserved.
- P4 complete: rules/docs reflect actual roles; requirements define shared CPU test pins; source origins/hashes and both-platform acceptance checked. Link these results into logging CHECK for its required Linux acceptance. Original qualified G0/production block, S1=3/3 and Qwen=3/6 are unchanged.
- **DONE means aligned CPU test environments and offline logging/query acceptance only.** Windows11 and Ubuntu18.04 use different OS/compiler/native binaries; no Linux GPU/model service, deployment activation, performance/latency, native drain or device playback/barge-in behavior was exercised. No automatic next operation follows completion.
