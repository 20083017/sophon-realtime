# Windows/Linux Python 3.12 offline-test alignment — v1

- ID/version: `2026-12-01-python312-test-alignment` / **v1**, 2026-12-01.
- State: **DONE**. Approved P1–P4 completed with required Windows/Linux acceptance and verified source. Actual user approval on 2026-12-01: “Approve alignment v1—including the Windows setup and isolated server test snapshot”. Approval recorded before any provisioning/transfer.
- Canonical approval/results/handoff: [CHECK](../check/2026-12-01-python312-test-alignment-v1-CHECK.md). Parent acting as `sophon-plan` owns records; one executor owns tooling/environment/docs and authorized transfer/tests, with no concurrent product writer.
- Scope: selected Tag/Live **shared CPU/offline tests**, not a universal serving/GPU environment. Preserve the existing approved logging implementation and its pending Linux acceptance, other plans and unrelated work.

## Evidence and choice

Windows has CPython3.14.7 x64. The selected Linux environment reports CPython3.12.16 and numpy2.5.5/aiohttp3.14.5/websockets17.4 metadata; actual imports/tests remain unverified. Tag installer selects3.12, package metadata>=3.10; Live borrows its selected backend environment. No server reinstall/repair is indicated.

Windows manager's read-only index offers PythonCore3.12.10, not3.12.16. Public release metadata confirms an exact Windows3.12.16 build from **Astral python-build-standalone release20261124**, the same provider/release recorded in the server installation receipt. PyPI metadata confirms CPython3.12 Windows x64 wheels for all three dependency versions. No runtime/wheel archive has been downloaded or executed.

**Decision:** fresh side-by-side Windows3.12.16 runtime plus isolated test venv; keep3.14 installed and leave launcher/PATH defaults unchanged. Uninstalling3.14 risks existing tools without improving tests. Match the Python patch and three shared package versions, not OS/native binaries or GPU packages. Record transitive/platform differences honestly; this is not full binary-environment identity.

## Exact file ownership/scope

One executor, acting as `sophon-python-tooling` for local setup/docs and `sophon-server-operator` for approved SSH/transfer/tests:

- NEW `live/requirements-test.txt`: only numpy==2.5.5, aiohttp==3.14.5, websockets==17.4, clearly CPU/offline-test pins.
- `.claude/workflows/sophon-serving-profiles.md`, `.claude/rules/python-development.md`, `.claude/rules/python-tooling.md`, `live/README.md`: explain explicit new test interpreter/config, preserve3.14 control role, profile separation and evidence limits.
- No product algorithm edits under this plan. If acceptance reveals a logging defect, return it to the existing logging owner/approved file scope; do not weaken tests or expand unrelated changes.
- Parent `sophon-plan` only: this plan/CHECK/CURRENT and linked results in existing `2026-11-30-sophon-debug-logging-v1-CHECK.md`. Historical approvals/pins/budgets remain unchanged.

## Resources and phases

### P1 — verified runtime, side-by-side

Create one fresh resource/evidence root under `%LOCALAPPDATA%/Sophon/environment-alignment/20261201-<unique>`. Validate resolved paths and reject linked/occupied targets. Separate authored controllers, each downloaded artifact, extracted archive, runtime/venv and reports. Each download/extraction gets its own new empty directory; do not execute/build from downloaded data directories. Inspect downloaded metadata/archive using installed trusted Python with `-I` and a trusted CWD.

Use public `github.com/astral-sh/python-build-standalone/releases/download/20261124/`, artifact `cpython-3.12.16+20261124-x86_64-pc-windows-msvc-install_only_stripped.tar.gz` (metadata size22388338), approved SHA256 `96694b50dcfde13d56e40346ddaa552a9cd650290e9b933cecf83c1d82226960`. Download archive and SHA256SUMS to separate fresh directories, verify against this digest and the release checksum record **before execution**. Reject archive traversal/absolute paths, symlinks/hardlinks/devices; extract with safe data filtering. Do not execute archive-supplied scripts. Keep HTTPS certificate verification; no fallback provider/version/source build.

Run the verified interpreter explicitly from a trusted CWD to confirm3.12.16/x64/stdlib and create the isolated test venv using bundled venv/pip. No uninstall of3.14, global packages/PATH/registry/launcher changes, system toolchain installation or server mutation.

### P2 — shared test dependencies and routing

Create the three-pin requirements file. Install it only in the new Windows venv using public PyPI, isolated pip settings, binary wheels only, normal TLS, bounded timeouts/retries and install report. Declared transitives are allowed; no GPU/CUDA/vLLM/ONNX/model/source-build packages. Capture exact executable, Python/platform and installed/resolved package versions externally.

Create NEW user-local `%LOCALAPPDATA%/Sophon/python-test-session.json` with verified runtime/venv executables, Python version, purpose, requirements path and reference to the existing server binding. Refuse overwrite of an unrelated record. No private connection values in repository files. Update approved guidance to resolve this explicit test interpreter rather than local PATH; retain3.14 for standard-library/control helpers.

### P3 — identical source, Windows/Linux offline acceptance

Use existing strict user-selected SSH binding and existing server3.12 interpreter. Verify imports/versions without changing server packages or inspecting Mario. The existing server source differs from local with unknown provenance; do not overwrite it.

Create a fresh remote `test-snapshots/python312-alignment-<unique>/sophon-realtime` beneath the configured development runtime root, separate from existing source, Mario/reference/assets and services. Validate parent/root identity and refuse occupied/linked targets. Full paths/config/manifests/reports remain private outside checkout.

Exact **23-file** payload:

- `live/sophon_live/{__init__,adapters,backend,gateway,grounding,logging_utils,mario_bridge,mario_live_client,mario_reply,mario_runtime,mario_vehicle_workflow,realtime,vehicle_evidence}.py`
- `tag/plugin/sophon_realtime/{logging_utils,duplex,bridge}.py`
- `live/tests/{test_logging_contract,test_logging_boundaries,test_live_query_contract,test_mario_integration,test_mario_live_client}.py`
- `live/README.md`, `live/requirements-test.txt`.

Use existing `sophon-source-sync` build_entries/create_preview/upload/verify API for exact selection, preserving identity/hash/atomic-write checks and **mandatory root exclusions** `.claude/`, `.worktree-policy.yaml`, `AGENTS.md`, `CLAUDE.md`, plus planning/secret/cache/model exclusions. No whole-directory SCP/archive, helper modification or default all-tracked-tree transfer. Preview must show23additions/0replacements/0conflicts; unexpected content is not replacement permission. Approval of this plan explicitly includes this bounded transfer and offline test execution, not activation.

Verify selected local/remote hashes. Run complete `test_logging_*.py` and `test_live_query_contract.py` unittest suites in both Windows3.12 and Linux3.12 against those same sources, then compile all13 changed logging Python files. Use explicit snapshot CWD/import roots and external cache/log locations, avoiding stale existing source. Supporting fixture modules supply inert classes only; do not run their external-library integration suites. No actual ASR/model/business request, private fixture corpus or service is required.

### P4 — evidence and handoff

Record actual commands/exit statuses/counts/import and version results in CHECK, one bounded authoritative validation log with linked install/transfer evidence. Windows/Linux dependency and Python versions must match the declared parity target; record platform/transitive differences rather than calling environments identical. Update related logging CHECK with linked Linux acceptance evidence; do not duplicate consent or overwrite other history.

DONE requires all required tests/imports/syntax/source verification/docs and owned cleanup acceptance; no known pending required regression. Retain task-owned runtime/venv/source snapshots/manifests/reports for reproducibility, leave no background test/listener, and do not delete unrelated resources. Logging-plan completion is separately recorded only when its acceptance is actually met. Neither plan proves deployment activation, Linux GPU/model quality, latency, native stop/drain or client playback.

## Approval and boundaries

Await explicit approval of **alignment v1** before any runtime archive download/extraction/execution, package installation, config creation or remote source mutation/tests. Then execute unchanged phases continuously without phase-by-phase confirmation. Read-only discovery is evidence, not approval.

Use the existing six correction boundaries and seven material categories. Ordinary scoped errors receive targeted corrections/affected checks; do not stop on a failure count or optional missing tool. An unverifiable artifact, unavailable compatible binary, needed extra non-transitive package/interpreter/resource, unsafe target or required acceptance change returns evidence/consequence/smallest correction to the planner; no silent downgrade/force/fallback or test weakening.

Excluded: server package/Python upgrades, existing source replacement, external Mario inspection/migration, services/restarts, GPU/model downloads/inference/audio/benchmarks, SSH/firewall/permissions/hooks changes, global environment changes, Git commit/push/stash/reset/cleanup. Existing qualified G0 block and S1/Qwen ledgers remain separate and unchanged.

## Explicit environment identity requirement

User explicitly requires keeping3.14 available for existing Windows control tools and making Windows/Ubuntu environment usage identifiable. Confirmed role names: `windows-control` (installed3.14.7), `windows-test` (proposed3.12.16, not installed), `ubuntu-test` (selected server's existing3.12.16, current suites pending). Names are labels, not registered launch aliases. Resolve actual executables through existing bindings/new test-session record once provisioned; do not rely on plain PATH Python. Capture role/OS/sys.version/sys.executable/relevant dependencies once per validation session in private evidence and label final check results. No global default change or removal of3.14. This clarifies the existing side-by-side decision, not new installation authority.

## Completion — 2026-12-01

Windows-test and ubuntu-test both verified CPython3.12.16 with exact three pinned dependencies. Each passed33logging tests,29query-contract tests and compile13. Final Windows run was bound before/after to the same23file manifest verified on the server; actual gateway/realtime/client/runtime module origins were checked inside the intended respective source roots. Shared Windows installed dependency set showed no version differences against the selected server distributions; OS/native binaries remain different. Strict source-sync preview/upload/verify performed23additions/0replacements/0conflicts and final hashes matched. Existing source/server packages/services and Windows3.14 default remained untouched.

CHECK owns actual commands/evidence/corrections/limits. Task-owned runtimes/venv/snapshot/cache/downloads/reports are intentionally retained; no background tests/listeners or model sessions. Logging CHECK linked acceptance separately; historical qualified G0/session-budget blocks remain unchanged. Earlier proposal/approval instructions are historical, not pending work. No Git mutation or production activation follows completion.
