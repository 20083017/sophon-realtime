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
| `ubuntu-test` | Previous Ubuntu/Linux test server | 3.12.16 | Historical regression evidence; not the current default | Preserve2026-12-01 results without attributing them to the new server |
| `linux-test` | Newly selected Linux server | CPython3.12.16; exact venv verified2026-12-03 | Default Tag/Live regressions and subsequent authorized integration tests | Interpreter verified2026-12-03;110focused offline tests passed with observed dependencies, not exact shared pins; native/runtime acceptance pending |

Select `windows-control` explicitly with `py -3.14` after verifying the
registration. Resolve the installed `windows-test` from user-local
`%LOCALAPPDATA%/Sophon/python-test-session.json` and use its exact venv executable;
do not assume `py -3.12` is registered or let plain `python` choose a runtime.
Resolve `linux-test` from user-local `%LOCALAPPDATA%/Sophon/linux-test-session.json`;
its SSH alias, dedicated `remote_source_root` and
`development_integration.python_interpreter` select the Linux environment.
The same record supplies the actual `mario_reference_root` and mandatory
`remote_artifact_root`; apply the canonical artifact-containment rule to every
new Linux test run, including its logs, temporary files and library caches.
Reuse the supplied external venv read-only; test-generated files stay inside the
artifact root. Machine-specific roots remain in private configuration only.
Keep the old `ubuntu-test` binding for historical evidence only; never fall back
to it on failure. Connection values and executable paths stay outside the repo.

For a validation session, record the role, actual OS/platform, `sys.version`,
`sys.executable` and relevant dependency versions once in its private evidence;
label the reported results with role and actual Python version. Never describe a
`windows-control` pass as a3.12 test or a Windows pass as Ubuntu/GPU/runtime
proof. Match shared test dependencies where approved, not Linux-only serving
packages. Keep planned targets separate from observed installations; update a
role's status only after real provisioning/check evidence.

## Current Sophon deployment target (separate runtime/test bindings)

The newly selected model-port candidate is recorded in `model_endpoint` in the
private `linux-test` binding above. It is user-supplied, not runtime-confirmed.
Establish its transport, native routes and tool bridge before selecting client
URLs; a model port is not automatically a public S1/S2 gateway. Do not reuse the
previous public gateway merely because the new model port is unverified.

The runtime URL role remains **`sophon-deployment`**. After protocol discovery,
reconcile its private binding before a new runtime test. Resolve client
base URL and `live_ws_url` / `realtime_ws_url` from user-local
`%LOCALAPPDATA%/Sophon/sophon-deployment-session.json`, outside the checkout.
Do not embed connection values in source/rules, reuse superseded endpoints from
history, or switch to Hugging Face/another host on failure.

The Live path is `/v1/live/sessions` (plural): GPT-Live events such as
`session.start` and `session.input_audio.append`. The Realtime path is
`/v1/realtime`: OpenAI Realtime `session.update` and
`input_audio_buffer.append`. Use the endpoint for the actual client protocol;
changing a URL does not translate events. The previous public gateway used
TLS/WSS; do not infer the new native-port transport or TLS policy from it.

Historical public-gateway evidence: Sophon Live page/health HTTP200 and both WebSocket paths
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
Historical gateway headers report Python3.12, not a verified new-server patch/build.
The previous public gateway process/forwarding owner was not established.
The new Linux SSH selection does not verify that process, model identity or
service-control authority. Historical Ubuntu3.12.16 evidence does not qualify
the new Linux environment; Windows control/test roles remain available.

A new target does not renew exhausted session budgets or override prior stops.
Live attempts still require bounded applicable authorization, preserving
historical counters/evidence. This binding selects a destination; it does not
activate code, alter caller configuration automatically, or grant service access.

## Selected Linux model and deployment resource inventory

Evidence snapshot2026-12-03, not a desired-state declaration or permission to
provision. Agents use this inventory with the private selected-session bindings;
update it only from actual evidence. Detailed receipts and outcomes remain in
sections43-46 of the existing native-harness plan/CHECK, not duplicated here.
Machine paths, hosts, ports and device selections stay outside repository rules.

| Resource | Observed state | Remaining boundary |
| --- | --- | --- |
| Main Sophon voice model | Endpoint advertised Sophon-Realtime-32B-Tag; v44/v44R exercised3native sessions/3accepted bridge results; v46 added2native sessions/2accepted results, each same-WS hello/get_car with mock jump and separate answer | Checkpoint/in-memory source identity, native attachment/semantic commitment and playback remain unattested. Original S2 failure preserved; corrected S2 passed one authorized live retest |
| Native Tag plugin | Editable metadata1.5.0 versus uploaded1.6.2; authorized bounded external source/process/route/bridge mapping inspected | Loaded in-memory implementation remains unverified; no native edit/reinstall/restart performed or implied |
| Live protocol gateway | Uploaded gateway exercised both paths; v46 startup13.620s/health200 and both multi-turn mock arms passed. Historical startup12.012s(v44)/11.266s(v44R) retained | Task-owned gateway/test processes subsequently stopped, listener absent. Private binding marks stopped-after-v46-tests, not an active public deployment; old diagnostic relay was not used |
| Auxiliary gateway ASR | Existing Qwen3-ASR-0.6B-hf loaded/warmed once per authorized v44/v44R run and produced genuine query evidence; exact directory/device private | No download/install was needed. Capacity was run-specific; another load requires applicable runtime authority. Separate1.7B candidate was not selected |
| Test fixtures | Exact approved S1/S2 synthetic WAV/provenance pairs transferred unchanged, hash-verified and admitted by existing consumers under artifact-root task storage | Source-only payload still does not imply arbitrary binary/model deployment; no new speech generation or private-audio substitution |
| User-selected multi-turn audio | v46 fully decoded both privately hash-pinned AAC/stereo48kHz originals with installed PyAV19.0.2 into contained mono24kPCM16 WAVs:48128/97280samples, about2.005s/4.053s. Derived bytes match replay metadata; originals unchanged | v46 completed ASR for both inputs and scoped native diagnostics passed. User-provided-private origin preserved; not fictional/stockvoice or nonsensitive provenance. No decoder installation or media transfer |
| v46 mock multi-turn development | Selected Linux3.12.16:audio-tooling12PASS, stable mock6PASS, runner/query/witness78PASS and4default gateway regressions PASS; focused compile/default/help checks passed. Internal journal opt-in; public/native events unchanged | v46 native S1/S2 PASS:one WS/two inputs each,greeting0mock,business1jump/1terminal, separate answers; owned cleanup complete/product pending0. Native attachment/semantic commit/playback/resident pending unverified; no real Mario/Qwen inference |
| Selected Mario planner for authorized real-model work | User-reported upgrade2026-12-08: `Qwen4-35B-A3B-FP8` at the existing s1_a planner endpoint on the selected Linux server. Historical2026-12-04 GET /v1/models returned HTTP200, advertising API alias `qwen`. Private mario-planner binding owns the server-local endpoint/model ID | Upgrade is user-reported; historical metadata does not verify the upgraded model, current API alias, structured responses or model quality. No inference made; three human-triggered Mario requests reported unused. Reuse existing service; preserve explicit mock mode and actual authorization/budgets. Selection grants no new model attempts |
| Selected Python/dependencies | CPython3.12.16; original110offline passes, then S2 correction28/query29PASS and compile2PASS; numpy2.3.5/aiohttp3.14.5/websockets17.4, torch2.13.0/transformers5.14.1; actual ASR/runtime exercised | NumPy differs from shared2.5.5 pin. Corrected S2 also passed scoped v44R live retest; not full serving/production qualification. v44/v44R and v46 allowances consumed. Scoped v46 DONE in current section46; this inventory grants no new runtime attempt |

Sophon-Realtime-32B-Tag is the main full-duplex voice/tool model;
Qwen/Qwen3-ASR-0.6B-hf is a separate auxiliary dependency of the existing Live
gateway for original-user transcripts/query evidence. Native listening ability
or a transformers/models/qwen3_asr directory does not establish downloaded ASR
weights. Check an actual model directory or resolved cache snapshot for model
configuration and weight/index files before claiming availability; file presence
alone still does not prove a complete, compatible model or successful load.

Locate/reuse authorized existing weights first. If provisioning is needed,
obtain actual download authorization and an explicit task-owned destination
under the configured artifact root; contain downloader temp/cache/output there
and verify the resulting resource before loading. A model ID, this inventory,
a source upload or a successful directory search does not authorize download,
package installation, GPU model load, service startup/restart or inference.
Do not silently provision an alternate ASR model or weaken query-evidence gates.

## Mario planner model selection

User-selected default for **authorized real Mario-planner work** is the already
running planner API registered for `s1_a` on the selected Linux server,
upgraded to `Qwen4-35B-A3B-FP8` per the user (2026-12-08). Reuse that service;
do not download the weights again, provision another model instance, install a
serving stack, or start/restart services merely because an integration task
mentions Mario. Do not silently substitute a cloud endpoint or another model
when the selected service is unavailable.

Resolve endpoint and model_id from user-local
`%LOCALAPPDATA%/Sophon/mario-planner-session.json` (role `mario-planner`), outside
the checkout. It references the selected Linux server binding and retained API
metadata receipt. URLs are server-local loopback: Windows control helpers must
not interpret them as a Windows service. Never copy current connection values
into repository rules/templates. Keep this role separate from
`sophon-deployment` (voice/native transport), ASR weights and SSH/test interpreter
selection; a planner choice does not replace the Sophon voice model.

The historical user-supplied receipt (2026-12-04) reports one `GET /v1/models`
returning HTTP200 and advertising `qwen`; no inference requests were made. The
served model_id is an API alias, not checkpoint attestation. That receipt does
not verify the upgraded `Qwen4-35B-A3B-FP8` model or its current API alias;
structured responses, model quality, Mario
JSON/action validation, tool behavior and workload capacity remain unqualified.
The three human-triggered Mario requests are reported unused; this rules update
neither consumes them nor grants new attempts. Use the existing strict reply
validators and an applicable bounded authorized model check when real-planner
work calls for it. Selection alone grants no inference or business action and
does not reset historical request/token/concurrency/timeout/retry limits. Keep
missing or failed required evidence explicit; no automatic inference probe or
repeated metadata baseline solely to refresh this inventory.

Explicit mock-only development/tests stay mocked. Do not replace forced-mock
sentinels, deterministic replies or mock transports with this endpoint without
the actual task/approved-plan scope changing. The deployed model also does not
supply Mario scripts, state, authorization, receipts or the guarded provider API;
those remain separate integration contracts. Offline helper/rules maintenance
requires no model/GPU/service run.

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

For the current Tag/Live work, **`linux-test` is the default server**. Use the
existing interpreter specified by its private binding, not the previous Ubuntu
server or plain PATH Python. Strict SSH inspection on2026-12-03 confirmed
Linux and CPython3.12.16 in the supplied venv; dependency compatibility and model
identity remain **unverified**. The 2026-12-01
Python3.12.16/logging33/query29/compile13 results belong to the previous server,
not this selection.

Invoke the configured venv executable explicitly for Linux tests and use that
same executable with `-m pip` for authorized package operations. Merely changing
into `.venv/bin` does not activate it: plain `python3` can still resolve to the
system interpreter. Check `sys.version`, `sys.executable` and `sys.prefix` on the
configured executable; a system Python3.10 result is not evidence that the venv
needs downgrading or repair. Keep the verified3.12 venv and system Python separate.

Tag selects **Python3.12** in `tag/install.sh`; package metadata's >=3.10 does not
replace that serving contract. Verify the supplied executable first. The user
permits repair if its Python version is incompatible: provision a separate
project-local 3.12 environment without replacing system Python, changing global
defaults or mutating an environment used by a running service. Reuse a compatible
environment; a missing import alone is not a version mismatch. Dependency
installation and service actions remain separately scoped.

Source upload targets the binding's dedicated `sophon-realtime` directory beneath
the user-selected parent, never the parent tree itself. Use existing
`sophon-source-sync` preview/upload/verify and all mandatory exclusions; reconcile
remote conflicts first. Verify the helper's same-server reference-root prerequisite
without borrowing another host's path or bypassing safeguards. Upload does not
activate source or start services. Later tests select each feature's actual
profile and run offline checks before authorized integration; selecting this
server does not prove all features or authorize an unbounded run.

Windows Python below remains appropriate for SSH/source-sync control,
standard-library maintenance/diagnostic tools, and compatible preliminary
syntax/unit checks. Such Windows checks do not replace required selected Linux3.12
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
