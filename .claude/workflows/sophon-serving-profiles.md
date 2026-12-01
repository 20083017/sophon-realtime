# Sophon serving profiles

Read the selected source files before choosing commands or versions. This is a routing map, not a new dependency lock. Do not merge environments across variants.

| Profile | Product roots | Environment and startup source | Validation selection |
| --- | --- | --- | --- |
| Tag | `tag/plugin/sophon_realtime/`, `tag/config/` | `tag/install.sh`, `tag/start.sh`, `tag/plugin/pyproject.toml`; install script selects Python 3.12 in `tag/.venv` | Syntax and affected offline tests first; `tag/client_example.py` requires a running chosen server |
| Flash | `flash/plugin/sophon_realtime/`, `flash/config/` | `flash/install.sh`, `flash/start.sh`, `flash/plugin/pyproject.toml`; separate `flash/.venv` | Benchmark helper changes: `python -m unittest discover -s flash/tests -p "test_*.py"`; its test dependencies must exist. Client smoke is remote/runtime evidence |
| E2E plugin | `e2e/plugin/sophon_realtime/`, `e2e/config/` | `e2e/install.sh`, `e2e/start.sh`, `e2e/plugin/pyproject.toml`; separate `e2e/.venv` | Affected syntax/unit checks; `e2e/client_example.py` is a server-dependent smoke |
| Native engine | `sophon_expressive/`, `scripts/` | `scripts/install.sh`, `scripts/start.sh`, `requirements-engine.txt`, `scripts/constraints-thinker.txt`, `scripts/constraints-engine.txt` | Respect `.venv-thinker` and `.venv-engine`; gateway/inference checks require selected services and GPU resources |
| Live gateway | `live/sophon_live/`, `live/` | `live/start_live.sh`, `live/README.md`; uses a selected Tag/Flash backend | `live/live_test.py` sends requests to a running service; never classify it as an offline unit test |

Root Python packaging metadata is not a universal environment definition. Plugin package metadata allows Python >=3.10 while current plugin installers select 3.12; native installation selects `PYTHON`/the available interpreter. Preserve these distinctions and re-read the selected files when they change.

## Explicit environment roles for the current Tag/Live work

Keep these roles distinct; **retain Python3.14 for existing Windows control
tools**. A role name is an execution/reporting label, not an installed launcher
alias, automatic environment switch, or proof that a pending environment exists.

| Role | OS | Python | Purpose | Current status |
| --- | --- | --- | --- | --- |
| `windows-control` | Windows x64 | 3.14.x (observed3.14.7) | SSH/source-sync drivers, standard-library diagnostics, maintenance and compatible preliminary checks | Installed; preserve it and existing launcher/PATH defaults |
| `windows-test` | Windows x64 | 3.12.16 | Shared Tag/Live CPU offline regression tests | Installed/verified2026-12-01; logging33PASS/query29PASS/compile13PASS |
| `ubuntu-test` | User-selected Ubuntu/Linux server | 3.12.16 | Required selected-profile server offline regressions | Verified2026-12-01 on isolated source: logging33PASS/query29PASS/compile13PASS; not service activation |

Select `windows-control` explicitly with `py -3.14` after verifying the
registration. Resolve the installed `windows-test` from user-local
`%LOCALAPPDATA%/Sophon/python-test-session.json` and use its exact venv executable;
do not assume `py -3.12` is registered or let plain `python` choose a runtime.
Resolve `ubuntu-test` through the existing private server/integration binding.
Connection values and machine-specific executable paths stay outside the repo.

For a validation session, record the role, actual OS/platform, `sys.version`,
`sys.executable` and relevant dependency versions once in its private evidence;
label the reported results with role and actual Python version. Never describe a
`windows-control` pass as a3.12 test or a Windows pass as Ubuntu/GPU/runtime
proof. Match shared test dependencies where approved, not Linux-only serving
packages. Keep planned targets separate from observed installations; update a
role's status only after real provisioning/check evidence.

## Current Sophon deployment target (separate from test environments)

The user-selected runtime role is **`sophon-deployment`**. Resolve its current
base URL and `live_ws_url` / `realtime_ws_url` from user-local
`%LOCALAPPDATA%/Sophon/sophon-deployment-session.json`, outside the checkout.
Do not embed connection values in source/rules, reuse superseded endpoints from
history, or switch to Hugging Face/another host on failure.

The Live path is `/v1/live/sessions` (plural): GPT-Live events such as
`session.start` and `session.input_audio.append`. The Realtime path is
`/v1/realtime`: OpenAI Realtime `session.update` and
`input_audio_buffer.append`. Use the endpoint for the actual client protocol;
changing a URL does not translate events. This selected gateway uses TLS/WSS.

Current evidence: Sophon Live page/health HTTP200 and both WebSocket paths
HTTP426/Upgrade:websocket. Those metadata checks used connection-local certificate bypass;
server identity was UNVERIFIED. The user subsequently made bypass the standing
policy for this selected **development** endpoint, restricted to nonsensitive,
credential-free fixtures/metadata. Apply it per connection/profile, not globally;
label encrypted transport as UNVERIFIED/no MITM protection. Do not ask for CA
confirmation again within this approved development scope. Production, other
endpoints, credentials/private data, generic helper defaults and SSH stay
verified/strict. TLS policy is not unlimited session or business authorization.

Gateway responsiveness/registered routes do not prove a loaded model, backend
readiness, current build/logging activation or production qualification. HTTP
headers report Python3.12, not an independently verified deployment patch/build.
The public gateway's SSH/process/forwarding owner is not established: do not
equate it with `ubuntu-test` or infer install/restart rights. The configured
Ubuntu3.12.16 environment is for development/offline tests; Windows3.14 controls
and Windows3.12 tests keep their existing roles.

A new target does not renew exhausted session budgets or override prior stops.
Live attempts still require bounded applicable authorization, preserving
historical counters/evidence. This binding selects a destination; it does not
activate code, alter caller configuration automatically, or grant service access.

## Shared Windows/Ubuntu CPU test contract

`live/requirements-test.txt` pins numpy2.5.5, aiohttp3.14.5 and websockets17.4
for the selected shared offline tests. Windows3.12.16 is a checksum-verified
Astral python-build-standalone release20261124 runtime with a separate test venv;
it does not replace or register over Windows3.14. Windows and Ubuntu have
separate OS/native/transitive builds; matching Python/direct pins is not binary
identity or GPU/serving qualification. Do not install these test pins into a
serving environment automatically.

For Windows product tests, resolve `venv_python` from user-local
`%LOCALAPPDATA%/Sophon/python-test-session.json`. `runtime_python` identifies
the dedicated base3.12 runtime; use the venv executable for tests/dependencies.
For control helpers continue using verified `py -3.14`. Recheck the selected
interpreter/imports after environment changes; do not fall back silently.
See `live/README.md` for PowerShell invocation examples. Keep machine paths,
connection values, install reports and environment receipts outside checkout.

## Selected Tag/Live server test environment

For the current Tag/Live product work, the user-selected **Linux server's
existing Python3.12 environment** is the default for required product regression
checks. Read-only discovery on **2026-12-01** confirmed **CPython3.12.16** and
discoverable numpy2.5.5, aiohttp3.14.5 and websockets17.4 distribution metadata.
Subsequent approved validation confirmed imports and passed logging33/query29
offline tests plus compile13 on an isolated current-source snapshot. This is not
production qualification, GPU/model evidence or deployment activation.

Resolve server identity and the existing interpreter through the user-local
session configuration (for the selected development integration,
`development_integration.python_interpreter`); never commit connection values
or hardcode a user-specific executable path. Verify the selected environment
before use, and reuse it rather than installing/upgrading Python or packages
without a demonstrated need and task authorization. Do not assume the system
`python3` or a different profile's environment is interchangeable.

Windows Python below remains appropriate for SSH/source-sync control,
standard-library maintenance/diagnostic tools, and compatible preliminary
syntax/unit checks. Such Windows checks do not replace required Linux3.12
Tag/Live regression evidence. This does not require a server/GPU check for an
independent local helper change, change other profiles' contracts, authorize
source upload/activation, or imply GPU/model/service execution for offline tests.

## Windows control/development interpreter

Last verified **2026-11-30** in this Windows workspace: **CPython 3.14.7, 64-bit**,
registered with the Python launcher as **3.14**. Reuse this installed interpreter
for standard-library tooling and compatible offline checks; do not propose
installing Python merely because a test dependency is missing. This is an
observed local environment, not a project-wide Python pin or a serving contract.

Before relying on this observation in a later session, check `py -0p`, then
`py -3.14 -I -c "import sys; print(sys.version); print(sys.executable)"` when that
registration exists. Resolve the current executable instead of hardcoding a
user-specific path. Interpreter availability and dependency availability are
separate: check imports in the exact interpreter that will run the test.
At the same verification, this interpreter lacked `numpy`, `aiohttp` and
`websockets`; recheck rather than treating that snapshot as permanent.

Tag's installer still selects **Python 3.12** in its own environment, and Live
uses the selected backend environment. Do not replace those environments with
3.14 or infer Linux/GPU/model compatibility from local offline success. Missing
dependencies do not authorize installs, environment creation, remote validation
or service operations; use the current task's scope.

Use `python -m py_compile <changed.py>` in the selected interpreter for syntax without importing the application. A local Windows syntax result is not Linux/GPU runtime evidence. Only run an existing formatter/type checker when the affected project config establishes it; do not add a toolchain merely to satisfy a generic checklist.

Shell modifications use `bash -n <changed.sh>` and available relevant checks. GPU selection, ports, model directories, environment creation/download and service actions require the task's explicit scope. Never run install/start scripts as discovery or use `--help` on an application module without first checking import/startup side effects.

`mac/`, `finetune/` and community deployments retain their own documented environments and are selected only by tasks touching them. They are not default regression targets for Linux serving changes. Profile absence of offline tests is an evidence gap to address with a focused test where behavior changes, not permission to claim validation.
