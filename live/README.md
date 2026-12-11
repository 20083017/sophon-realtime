# Live mode: a drop-in for the OpenAI GPT-Live API

`sophon_live` is a gateway that speaks the **OpenAI GPT-Live protocol** (`/v1/live/sessions`, client delegation) and runs a Sophon-Realtime engine (Tag or Flash) behind it. Clients written for GPT-Live connect by changing only the URL and key.

Sophon keeps the voice: it listens, decides when it's its turn, and talks. When a request needs a lookup or an action (time, weather, memory, news, device control), it says a short line such as "Let me check that", hands a task to **your** backend through `session.delegation.created`, and speaks the result in its own words when your backend answers with `session.commentary.append`.

```
GPT-Live client ──GPT-Live protocol──▶ sophon_live.gateway ──▶ Tag / Flash engine (/v1/realtime + tool bridge)
                 ◀── delegation.created ──┘        ▲
your backend ─── commentary.append / thinking.append ┘
```

## Run

Live mode is not a separate install: it is a small gateway that runs next to a Tag or Flash engine started with the one-command scripts, in the same Python environment. The engine's `start.sh` already opens the tool bridge the gateway needs (on `PORT + 700`, 127.0.0.1 only).

```bash
# 1. start the engine as usual (Tag here; Flash works the same way)
cd sophon-realtime/tag && GPU=0 PORT=8000 bash start.sh

# 2. start Live mode next to it
cd ../live && SOPHON_LIVE_MODE=debug BUILD=tag PORT=8000 LIVE_PORT=8780 bash start_live.sh
```

GPT-Live clients connect to `ws://HOST:8780/v1/live/sessions`; `http://HOST:8780/?mode=debug` is the explicit-debug browser test page (microphone, delegation cards, a demo backend and the protocol event log). Stop with `LIVE_PORT=8780 bash stop_live.sh`.

The gateway loads a small ASR model for the user transcript (`Qwen/Qwen3-ASR-0.6B-hf`, about 2 GB of GPU memory). In mainland China, download it from ModelScope first: `modelscope download --model Qwen/Qwen3-ASR-0.6B-hf --local_dir ./asr`, then `SOPHON_LIVE_ASR=./asr bash start_live.sh`.

### Debug/release frontend presentation

`SOPHON_LIVE_MODE=debug|release` selects the gateway's default frontend
presentation; omission means `debug`. The launcher passes it as gateway
`--mode debug|release`. An explicitly empty or unsupported value exits 2 on
stderr **before** creating logs, probing health, stopping or spawning anything.
Valid modes retain the launcher's existing startup/stop behavior; this is not a
service-ownership change or authority to run it against an existing deployment.
For an explicitly authorized release launch, use the same selected backend and
other environment values with `SOPHON_LIVE_MODE=release` instead of `debug`:

```bash
# From live/, only under actual service-start authority; not an offline check.
SOPHON_LIVE_MODE=release BUILD=tag PORT=8000 LIVE_PORT=8780 bash start_live.sh
```

The S1 application's optional private JSON `ui_mode` also defaults to `debug`;
its `--mode debug|release` CLI override wins over that configuration. A page URL
`?route=s1_b&mode=debug` or `?route=s1_b&mode=release` overrides the configured
presentation for that connection; without a URL override, configuration then
`debug` supplies the default. Invalid, empty or repeated explicit selections
reject. This is presentation, not S1/S2 route selection or a log-level switch.
The page sends the override in initial `session.update` (S1) or `session.start`
(S2) metadata, **not** the WebSocket query. Handshakes acknowledge
`session.ui_mode` and boolean `session.ui_asr_enabled`.

Release disables frontend **INPUT-ASR** caption/diagnostic/log DOM handlers
before inspecting or retaining transcript text; captions are intentionally
marked disabled. Assistant text/audio, backend ASR, barge-in and tools remain
enabled. Tool readiness follows the server-owned execution contract, not UI mode.
Optimized S1B read-only tools do not wait for auxiliary ASR; late/missing ASR is
reported separately from execution/result/render proof. Historical recording
schemas retain their strict ASR and two-tool requirements. Release is **not redaction**: opt-in private sequence files
can retain actual ASR. Ordinary tests/manual tests explicitly select `debug`;
release/demo runs explicitly select `release` (recorder `--ui-mode release`).
See [S1_BROWSER_TEST.md](S1_BROWSER_TEST.md) for mode-qualified recorder commands,
source/socket guards and versioned direct/legacy evidence requirements. Selecting a
mode or uploading source does not activate code, grant a live window, reset a
claim or couple to `--dev-ignore-session-allowance`.

### Direct S1B execution and current native-readiness limit

The gateway's explicit `--s1b-direct-readonly` flag (default off) enables only the
exact closed synthetic tool contract. The application's private JSON
`s1b_direct_readonly` defaults to `true`; explicit `false` retains historical
behavior. The server requests/acknowledges `tool_execution_policy` equal to
`s1b_direct_readonly_v1`; UI mode cannot select or override it. In-memory fixture
callers explicitly use `RouteSession(..., s1b_direct_readonly=True)`.

**Native activation remains on hold.** The v3 source uses ordered native
`session.metadata.input_item_id` updates, not append metadata (the installed
0.30 append path strips it). A scoped Tag metadata-only adapter latches the exact
input buffer without rebuilding frozen instructions/tools/runtime settings. Live
requires its request-correlated latch receipt before associated PCM; a generic
metadata echo is insufficient. Tag snapshots the originating voiced-input owner
and publishes that token only; missing/mixed/stale proposals still fail closed.
The actual source producer-to-gateway/application path passes offline memory
transport tests, not model/runtime qualification. Current-source Linux checks,
explicit activation of the selected installed plugin, and a fresh bounded live
authorization remain separate. Do not treat HTTP readiness, the flag or upload
as capability or activation proof. See the [v3 handoff](../doc/check/2026-12-08-conversation-latency-instrumentation-v1-CHECK.md).

Opt-in backend timing uses paired `--timing-artifact-root <private-task-root>`
and `--timing-file <new-private-jsonl>`; both omitted means off. It reuses the
bounded private diagnostic writer, schema `sophon.gateway.timing.v1`, recording
actual endpoint/ASR stages/first successful public send in one backend clock.
It does not modify shared Tag logging or measure native generation/audibility.
See [S1_BROWSER_TEST.md](S1_BROWSER_TEST.md) for direct vs historical scenarios.
All service/model operations still require separate actual authorization.

### Energy-VAD endpoint and ASR lifetime

For the energy detector, `SOPHON_LIVE_VAD_E_STOP_MS` defaults to `900` and
accepts integer milliseconds from `20` through `10000`. Decisions occur on
20 ms input frames, so other configured values round up to the next frame.
This is separate from Silero's existing `SOPHON_LIVE_VAD_STOP_MS` setting.
A natural speech restart still fences stale tool proposals, but lets bounded
pending/in-flight ASR finish and publish against its **original input item**.
It does not merge input IDs, carry old query authority into a new turn, or retry
business operations. Explicit cancellation and disconnect still cancel/settle
owned tasks; a running executor retains its ASR lock until the resource returns.
Configuration/source edits are not activation of an existing gateway process.

## Privacy-safe product logging (Live + Tag)

`SOPHON_LOG_LEVEL=INFO|DEBUG` selects **Sophon-owned loggers only**. The default
is `INFO`; any other value fails with a fixed validation error. Set it in each
process's environment before its existing launch command, for example
`SOPHON_LOG_LEVEL=DEBUG BUILD=tag bash start_live.sh` from the Live directory,
and `SOPHON_LOG_LEVEL=DEBUG bash start.sh` from the Tag directory when that
process is separately authorized to start. These are usage examples, not a
request to restart either service. No dependency, wire field, model setting,
turn threshold, retry count or native-control opt-in is changed by this switch.
It does not enable root, WebSocket, HTTP or vLLM-wide DEBUG.

Live keeps its current logger destination (`logs/live_<port>.log` with the
existing launcher); Tag keeps `vllm.logger.init_logger` and its existing
formatters/destinations. A JSON message sits inside that outer formatter.
`schema="sophon.log.v1"`, UTC `timestamp`, `pid`, numeric `thread`, `component`,
`event`, `phase` and `outcome` identify each bounded record. Messages are at
most **4096 UTF-8 bytes**, with a fixed metadata allowlist. Malformed/oversized
IDs are omitted, never truncated into colliding identities; `metadata_omitted`
marks omissions. Repeated drops/stale observations log the first reason and
an owner-close `diagnostic_summary.suppressed` total. Audio/text chunks are
counted, not individually logged. DEBUG adds request field-presence/counts,
model labels when safe, observed mappings and decision detail, not content.

Correlate within a process/session first, then follow **explicit** mappings:

- `session_open` links `gateway_session` and the actual `native_session` received
  in the handshake. Tag records the actual fence session, `epoch` and `turn`;
  no universal turn ID or equality with a Mario epoch is implied.
- `planned_request` to observed `native_request` is `exact` or `prefix_compat`.
  The latter is legacy prefix matching, not proof of native identity. A
  `response_binding` joins a local `response_id` only where actually bound.
  `local_owner` is local attribution; `unbound` must not be joined by timing.
- `call_id`, `delegation_id`, `control_id`, `owner_id`, `generation` and
  business `epoch`/`revision` appear only at their existing owned boundaries.
  A successful legacy session-update ACK remains `mapping="unbound"` because
  the native success event does not prove which pending update it answers.
- `business_run` observes one library invocation and labels external model
  internals `external_unobserved`, not zero requests or one request. Business
  publication `forwarded` means handed to an owned callback, not sent to a
  device. Client `commentary` events distinguish `sent` from `acknowledged`.

For example, nonprivate metadata may contain
`{"event":"output_mapping","planned_request":"req_example","native_request":"req_example_stage_2","mapping":"prefix_compat"}`.
Use the complete surrounding schema/session fields for a real join; this
fragment alone is not a globally unique identity. UTC only approximates ordering
across processes/hosts. `elapsed_ms` is a local monotonic interval, never a
cross-host subtraction or a device latency measurement.

For direct back-office HTTP calls, `model_request` completion records receipt
of the response envelope, not validation of its message or successful business
work. A malformed message is a separate `model_step` failure with
`reason="malformed"`; logging does not add retries or consume another model
request. Cancellation remains propagated, not converted into a retry.

`first_audio` / `first_text` are not completion. `output_terminal` aggregates
observed output with `operation="generation"` at the adapter/Tag boundary or
`operation="gateway_send"` after successful gateway sends. Mixed-response audio
frames retain diagnostic contribution counts without changing the legacy
playback clock. Silence padding is not attributed to a model response. `audio_bytes` counts
decoded PCM16 at the native adapter, observed float32 at Tag, and PCM/G.711
audio bytes at the gateway, not base64/transport overhead. A successful send is **not** device playback; `playback="unknown"` remains so.
Native `done`, local cancellation/projection fencing and disconnect cleanup
are distinct. Strict direct-input cancellation also performs the ordered Native
input cancellation/owner-clear described below; other legacy local-only paths
retain their behavior. Truncate is `client_claimed`, not authoritative native
history trim. Opt-in control
receipts do not establish native stop/drain or playback. Tag history cuts use
`position_source="estimated"`, not a heard-audio measurement. Energy and Silero
VAD transitions and non-interruptible-say input holds are separately observable.

Neither INFO nor DEBUG logs audio/base64, recognized/generated text, histories,
instructions, tool arguments/results, business/vehicle values, payload hashes,
URLs, bridge keys, auth, or upstream exception messages/causes. Safe model labels
exclude paths/URLs/repository references. This promise covers the selected
Sophon-owned sites, **not** external-framework logs or public protocol payloads.

**Private capture is separate and sensitive.** Explicit `SOPHON_DEBUG_DIR`
retains the existing Tag full-context/audio/reply dumps; with that directory,
`SOPHON_DEBUG_WAV=1` also captures input WAVs. These are not redacted safe logs.
A fixed warning reports enabled capture switches without exposing their paths.
Changing `SOPHON_LOG_LEVEL` never sets these switches, creates capture files or
changes existing capture semantics. Leave private capture unset unless its
contents/storage are separately authorized. Offline logging tests and source
inspection do not prove deployment activation, real barge-in, audio quality or
Linux/GPU behavior.

## Explicit Windows/Ubuntu offline-test environments

Keep environment roles separate:

- **`windows-control` — Python3.14:** existing SSH/source-sync and standard-library
  control tools; keep installed and do not change global launcher/PATH defaults.
- **`windows-test` — Python3.12.16:** dedicated runtime and isolated test venv,
  resolved through user-local `%LOCALAPPDATA%/Sophon/python-test-session.json`.
- **`ubuntu-test` — existing server Python3.12.16:** resolve the configured
  development interpreter through private session bindings, not system Python.

The shared CPU test dependencies are pinned in `requirements-test.txt`. Matching
Python/direct package versions does not make Windows/Linux native builds or
transitives identical and does not provision vLLM/CUDA/ASR/model serving. Do not
install these pins into the server/other serving profiles automatically.

From the repository root in **PowerShell**, use the explicitly configured
Windows test interpreter (the role name itself is not a command):

```powershell
$testConfig = Join-Path $env:LOCALAPPDATA 'Sophon/python-test-session.json'
$testEnv = Get-Content -LiteralPath $testConfig -Raw | ConvertFrom-Json
& $testEnv.venv_python -c "import sys; print(sys.version); print(sys.executable)"
& $testEnv.venv_python -m unittest discover -s live/tests -p 'test_logging_*.py' -v
& $testEnv.venv_python -m unittest discover -s live/tests -p 'test_live_query_contract.py' -v
# Control helpers still select their existing interpreter explicitly:
py -3.14 --version
```

Ubuntu offline validation uses the **existing bound3.12 interpreter** and a
verified source snapshot, not whichever `python3` is on PATH. Source transfer,
installation, service activation and model requests remain separate authorized
operations. Test results identify role, actual OS/Python/executable and relevant
dependency versions; receipts/connection details stay outside checkout. These
suites fake external transports/ASR; they do not start services or prove deployed
barge-in, native generation stop, heard audio, Linux GPU compatibility or latency.

## Protocol coverage

- Client events: `session.start` (instructions, voice, `delegation: {type: client}`, `input` history), `session.input_audio.append`, `session.commentary.append` (spoken result), `session.thinking.append` (background context, not read out), `session.instructions.append`, `session.close`.
- Server events: `session.started`, `session.output_audio.delta` (continuous ~100 ms frames, silence when idle), `session.output_transcript.delta` (paced with playback), `session.input_transcript.delta`, `session.delegation.created` (adds an extra `task` field with what Sophon handed over), `session.commentary.appended`, `session.usage.updated`, `session.closed`, `error`.
- Barge-in is handled server-side: when the user talks over Sophon, playback stops.
- Optional settings: `SOPHON_LIVE_API_KEYS` (comma-separated bearer keys), `SOPHON_LIVE_ALLOW_ORIGINS` (browser origins allowed; other `Origin` headers are rejected, as in GPT-Live), `SOPHON_LIVE_VOICE`.

## OpenAI Realtime face: LiveKit and Pipecat

The same gateway also serves an **OpenAI Realtime** compatible endpoint at `ws://HOST:8780/v1/realtime` (GA event names, function calling, barge-in truncation, PCM16 and G.711). Voice-agent frameworks that support OpenAI Realtime work by changing the base URL, no new plugin needed:

| Framework | What to change | Example | Tested |
|---|---|---|---|
| LiveKit Agents | `openai.realtime.RealtimeModel(base_url="http://HOST:8780/v1", ...)` | [examples/livekit_agent.py](examples/livekit_agent.py) | livekit-agents 1.8.11 |
| Pipecat | `OpenAIRealtimeLLMService(base_url="ws://HOST:8780/v1/realtime", ...)` | [examples/pipecat_bot.py](examples/pipecat_bot.py) | pipecat-ai 1.15.0 |

Both frameworks add no noticeable latency: Pipecat measured the same as a direct WebSocket client, LiveKit within about 0.1 s.

Set `SOPHON_LIVE_REALTIME_KEYS_FILE` (one key per line) to require a bearer key on `/v1/realtime`.

**Speaking a given sentence (`say`, an extension).** Fixed text that your application owns (a recording notice, a read-back before saving, a confirmation) can be spoken in the session voice with

```json
{"type": "response.create", "response": {"say": "This call is recorded for quality purposes.", "interruptible": true}}
```

It is spoken verbatim as the next reply once the caller is silent, streams as a normal response (audio and transcript), and joins the conversation history, so the model knows it was said. With `"interruptible": false` the caller's audio is held back until it has been spoken (no barge-in) and delivered right after. Needs the Flash / Tag / E2E plugin 1.6.0 or later; agent frameworks can use it to implement `say()`.

**Changing instructions and tools mid-call.** `session.update` with new `instructions` and `tools` takes effect from the next reply, also after the model has spoken. The voice cannot change once audio has started; if the engine refuses an update, you get an `error` event instead of `session.updated`.

## Front + back office (optional)

Set `SOPHON_LIVE_BACKEND=<model>` with an OpenAI-compatible endpoint (`SOPHON_LIVE_BACKEND_URL`, `SOPHON_LIVE_BACKEND_KEY`) and the gateway answers delegations itself with a larger model: Sophon stays on the line, the back office reasons and calls tools. With DeepSeek V4 Pro as the back office, Big Bench Audio rises from 81.2 to about 83.

## Isolated Mario development (default OFF)

The GPT-Live face can explicitly route its own delegations through the isolated
real Mario business library. This is not the optional back office above, a
Mario WebSocket service or a public protocol change. With the switch unset,
client delegation is unchanged and no Mario package or resource is created.
Enabling requires the external safe development bindings and a real factory;
there is no fallback provider. See [Mario text runtime and development adapter](MARIO_OFFLINE.md)
for configuration, lifecycle, strict validation, durable shared model limits and
offline tests. This does not authorize service startup or prove native speech,
G0, audibility, full duplex or deployed activation.

## Test

`python live_test.py --url ws://127.0.0.1:8780/v1/live/sessions` plays the 14 recorded questions in `cases/` (7 that should be delegated, 7 that should not) with a mock backend and prints whether each one was delegated, the transcript and the time to first audio.

Measured on one H100 (mock backend, 14 recorded questions):

| Engine | Lookups delegated and answered | Answered directly when it should | First audio, direct / delegated |
|---|---|---|---|
| Tag | 7 / 7 | 6 / 7 ("tell me a joke" was delegated) | about 0.4–0.6 s / 0.6–0.8 s |
| Flash | 7 / 7 | 5 / 7 ("tell me a joke" and "why is the sky blue?" were delegated) | about 0.33 s / 0.7 s |

## Limits

- Sometimes delegates a question it could answer itself, or says a filler line without delegating.
- The first session right after the engine starts may not respond; run one warm-up session (`client_example.py` does this).
- Sound tags appear in the output transcript (for example `[laughter]`), the way GPT-Live shows acoustic events.

## Focused WAV replay (offline by default)

`replay.py` is an import-safe, single-file client for the **Live** endpoint, not
`/v1/realtime` or a native-control test. Offline commands use Python 3's standard
library only. Explicit network `run` lazily uses `websockets` from your existing
Live client environment; it does not install packages or start a model/service.
Run these commands from the repository root (replace paths with your own).

```bash
# Default is dry-run: validate/hash one selected project fixture; no network.
python live/replay.py --case zh_chat1 --out /path/to/replay-output
# Or select your own explicitly authorized recording.
python live/replay.py dry-run --wav /path/to/input.wav --out /path/to/replay-output

# Only explicit run opens ONE fresh session; HOST is your chosen Live gateway.
python live/replay.py run --case zh_chat1 --out /path/to/replay-output \
  --url wss://HOST:8780/v1/live/sessions
# If required by your gateway, add --token-env LIVE_TOKEN and/or --ca-file /path/to/trusted-ca.pem.
# Set the real token outside the command/history; no default/test key is sent.

# Offline only: check saved metadata, response hash, byte count and WAV header.
python live/replay.py inspect --run-dir /path/to/replay-output/run-UUID
python live/replay.py --help
```

`--case` accepts exact IDs in `live/cases/cases.json`; `--wav` selects one other
file. Input must be a complete mono PCM16 little-endian RIFF WAV at **16000 or
24000 Hz**. The existing 24 kHz fixtures retain their exact samples: no
resampling or NumPy dependency. The client requests `gpt-live-1`, `audio/pcm` at
that rate, voice `marin`, client delegation and `store: false`; it checks the
`session.started` model/format/voice echo before sending PCM or saving a response.
An unknown protocol version, mismatched format, server error or missing
acknowledgement fails explicitly. Strict certificate and hostname verification
are the default; a trusted CA file is optional and keeps both checks enabled.

For an explicitly authorized, **non-sensitive test only**, `run` offers
`--insecure-test-tls`. It creates a connection-local TLS context that skips
certificate and hostname verification: encryption is requested over WSS, but the
server identity is **UNVERIFIED**, with **no MITM protection**. It does not change
global trust, SSL defaults, environment or gateway authentication. Never use this
for production, credentials or private customer audio. It rejects `--token-env`,
`--ca-file`, URL credentials, non-WSS URLs and arbitrary recordings. Only the exact
unchanged repository `cases/zh_chat1.wav` (path and pinned hash) is accepted;
`--case zh_chat1` also selects that fixture. No custom auth-header option exists.
The flag is rejected by dry-run/default and inspect; there is no automatic
fallback after strict TLS failure and no retry. For that one explicit test:

```bash
python live/replay.py run --case zh_chat1 --out /path/to/replay-test-output \
  --url wss://HOST:8780/v1/live/sessions --insecure-test-tls
```

Network manifests and summaries label strict versus test TLS policy and identity
verification state; TLS version/cipher are recorded only when observed from the
connection, not inferred from the URL. A failed strict handshake is not labelled
verified. Older manifests without TLS metadata remain inspectable offline; absent
metadata is not upgraded into verification evidence. Inspect never resends audio.

Each invocation creates a **new exclusive `run-UUID/`** under `--out`, never
reusing/overwriting another run. `manifest.json` contains input/header/PCM SHA256,
rate/sample count/duration, pacing settings, counts and monotonic event metadata.
A negotiated network session also saves `response.wav` (possibly empty/partial
on failure) at the verified rate for a player you open yourself. Failed/cancelled
sessions keep a failure status, not a successful result. No player, microphone
or audio device is opened. `inspect` validates only the fixed contained artifact
paths, sizes, hashes and format, with bounded JSON; it never connects or replays.
Hashes detect local corruption, not authenticity or deterministic model output.

Input is paced in <=100 ms chunks, followed by `--tail` seconds of silence
(default 5, maximum 15), then `session.close` / bounded `session.closed` and
awaited owned cleanup. Bounds: input <=60 s / 8 MiB, start ACK <=15 s, session
<=120 s plus transport cleanup <=5 s, close ACK <=5 s, response PCM <=32 MiB,
WebSocket message <=1 MiB, metadata <=2048 events / 2 MiB. There is **no automatic
retry**: replay means a fresh inference session on each explicit invocation,
not reproducing a model's earlier response or re-executing uncertain business work.

Delegations are **record-only** (type/time/count, no task payload). The client
never sends fake success, commentary, Mario/back-office/CRM/tool actions or native
speech controls. A server already configured with its own backend may still act
on audio; choose an appropriate endpoint/fixture and understand that server's
configuration before a live run. This helper does not disable server-side actions.

Transcripts are not saved or printed: only lengths/types/counts are retained.
Raw base64 audio, session/delegation payloads, URL, auth headers and tokens are
excluded from the manifest. Response audio is an explicit artifact and may be
private; recordings are **not automatically synthetic**. Use authorized inputs,
keep output outside the checkout, and handle audio/metadata under your retention
policy. `store: false` does **not** disable gateway/model logging. Input EOF to
first received nonsilent PCM (absolute sample >600) measures only client-observed
arrival after file EOF, not actual speech-end, user-heard latency or playback.
Playback remains **unknown**; sent samples are not proof of played samples.

Offline verification does not prove certificate trust at a deployment, activation
of local code, native control/drain/device support or Mario-integrated voice/control.

### Explicit Mario client (existing Live service, no server activation)

`replay.py --mario-config EXTERNAL_JSON` opts into the real isolated Mario
business library through the **existing** `/v1/live/sessions` client protocol.
It does not require `SOPHON_LIVE_MARIO` on the server, start a Mario WebSocket,
patch the gateway, restart services, or enable external business actions.
Default replay stays offline/record-only and TLS peer verification stays strict.

```sh
python live/replay.py dry-run --wav "$OWNED_WAV" --out "$OUTPUT" \
  --mario-config "$MARIO_CONFIG" --tail 30
python live/replay.py run --wav "$OWNED_WAV" --out "$OUTPUT" \
  --url "$LIVE_URL" --mario-config "$MARIO_CONFIG" --tail 30
```

Use the existing selected Linux environment and external isolated bindings, not
new packages or a reset budget. Input is one fresh session/one WAV, <=15 seconds;
Mario mode paces silence for at most `--tail` (<=30 seconds), stopping earlier
only after correlated commentary acceptance and subsequent nonzero audio settles.
`--insecure-test-tls --test-fixture-receipt "$OWNED_RECEIPT"` is test-only:
only the explicitly pinned stock-voice fixtures and exact external receipts are
accepted (legacy `zh_chat1` remains supported); no credentials/private payload.
These flags do not change Mario HTTP TLS or global trust.

Original ASR and delegated task stay separate. The public protocol lacks trusted
ASR finality; this bounded mode labels its window **inferred**, rejects overlap
or replacement, and never substitutes the task for customer words. Commentary
ACK is not proof of verbatim speech, playback or heard history. Offline tests
cover the real library; the two bounded existing-service trials stopped on
conflicting ASR windows before delegation, so real-live Mario acceptance remains
**unverified**, not a reported success. See [MARIO_OFFLINE.md](MARIO_OFFLINE.md).


### Offline query/close follow-up (v15)

Overlapping ASR timestamps are **unresolved source evidence**, not proof of a
conflicting revision. The local gateway divides each ASR result into ordered
pieces, adds an event ID per emission, and uses the playback-pump clock rather
than input sample coordinates. Its zero-origin fallback can also shift the
first cut forward. This is source evidence, not proof of the deployed build.
There is no public ASR source/revision/completion identity or delegation-bound
original-query snapshot. EOF and the short collection delay do not establish
readiness; the existing inferred-fixture path is not safe general query finality.
Overlap remains fail-closed pending that contract; no task/fixture phrase is
substituted for actual ASR. No further live trial is implicit.

Client cleanup now fences before protocol unwind, protects bounded owned-task
joins from repeated caller cancellation, and awaits transport `wait_closed`
when available. A timeout is an incomplete cleanup, not proof of remote model
cancellation. One known unresolved original ASR piece is retained only in bounded
memory, separate from the accepted prefix/task; receipts contain metadata/hash
only. New offline fakes do not identify or prove removal of the unnamed task
counted at the end of the two earlier live trials.

## Offline-developed original-query evidence v1 (default off)

The v16 source adds an **opt-in** `query_evidence_v1` contract. This supersedes
only the preceding client-only query-readiness limitation; it is not evidence
that any deployed endpoint loaded this code. No deployment, restart, new Live
session, ASR model request or Qwen request was performed for this slice. The two
Live attempts remain exhausted. These examples authorize no new network test.

Request `session.query_evidence: "query_evidence_v1"` in `session.start`. The
server must echo that exact field/value in `session.started` before input is sent.
Unknown versions reject before engine construction. Clients omitting the field
retain their wire shape/flow (apart from the zero-origin bug fix). Existing
internal Mario server mode is not combined with this capability. New Mario
clients never execute business work with legacy/inferred ASR. Standalone legacy
replay remains record-only.

Offline CLI examples, substituting absolute trusted-checkout/output paths

```bash
python -I /absolute/checkout/live/replay.py --help
python -I /absolute/checkout/live/replay.py dry-run --case zh_chat1 \
  --out /absolute/owned-output --query-evidence-v1
python -I /absolute/checkout/live/replay.py dry-run --case zh_chat1 \
  --out /absolute/owned-output --query-evidence-v1 \
  --mario-config /absolute/user-local/development-integration-session.json --tail 30
```

Dry-run opens neither bindings nor network/model resources. `run` mode takes the
same explicit `--query-evidence-v1` switch; `--mario-config` without it rejects.
An old server merely accepting Live connections is **not** compatible with new
business execution. Missing/mismatched echo fails before audio upload. No URL/run
command here authorizes activation or another Live attempt.

See [MARIO_OFFLINE.md](MARIO_OFFLINE.md#query_evidence_v1-wire-and-ownership)
for schema/sample domains/readiness/proof limits. The added
`session.input_transcript.completed` event is allowed only after opt-in, not via
a wildcard. Artifacts retain hashes/lengths/source IDs/ranges/status/horizon,
not original ASR query or Thinker task text.

## Outer business gateway over an existing Live service

`live/mario_gateway.py` is a **separate thin business gateway**, not another
instance of `sophon_live.gateway` described above. Its topology is:

```
existing replay/test client -> mario_gateway -> existing Live S2S service
                                   |
                          existing MarioFactory/MarioLiveClient
```

Both WebSocket hops use `/v1/live/sessions` (plural). The upstream is an
operator-selected `wss://HOST[:PORT]/v1/live/sessions`, never supplied by a
frontend message. The new process does not load ASR, torch, transformers, a
native model or a native/tool bridge. It uses the existing Live client's
Python 3.12 environment and installed `websockets`; Mario opt-in also reuses
its existing isolated `httpx` library bindings. No installation/start script
for the native gateway is involved. Import and `--help` do not open anything.

### Unrun operational templates, not activation instructions

These commands have **not been run**. `$PY_CLIENT`, `$DEV_SOPHON`, `$OWNED_RUN`,
`$FIXTURE`, `$EXTERNAL_MARIO_CONFIG` must be verified absolute operator paths.
`$OWNED_RUN` must already exist and belong to this test. `HOST` is a placeholder
for the existing service, not a host inferred from another address.

```bash
# Future process: loopback-only, one concurrent session, <=600s lease.
"$PY_CLIENT" -I -B "$DEV_SOPHON/live/mario_gateway.py" \
  --upstream-url 'wss://HOST/v1/live/sessions' \
  --host 127.0.0.1 --port 8781 --concurrency 1 --lease-seconds 600 \
  --log "$OWNED_RUN/gateway.jsonl" --pid-file "$OWNED_RUN/gateway.pid.json"

# Existing client; no frontend Mario owner, no credential on plaintext loopback.
"$PY_CLIENT" -I -B "$DEV_SOPHON/live/replay.py" run \
  --url 'ws://127.0.0.1:8781/v1/live/sessions' --allow-loopback-ws \
  --wav "$FIXTURE" --out "$OWNED_RUN/client" --tail 5
```

Upstream certificate and hostname verification are the default; specify
`--upstream-ca-file "$VERIFIED_CA_BUNDLE"` if the existing service uses a trusted
private CA. An optional **real** credential can be read using
`--upstream-token-env REAL_UPSTREAM_TOKEN_ENV`; frontend headers are never
forwarded. No automatic proxy, redirect, reconnect or retry is exposed.

For an explicitly authorized **transport-only nonsensitive test**, the gateway
also accepts all three flags together: `--upstream-insecure-test-tls
--nonsensitive-test --upstream-test-wav "$FIXTURE"`. This is default OFF and
forbids token-env, CA files and Mario mode. The fixture must be the exact
repository `live/cases/zh_chat1.wav` with its pinned file and PCM hashes. Only
its unchanged 24 kHz PCM followed by at most five seconds of zero silence may
be forwarded; history, instructions and query extensions are rejected. The
listener remains literal loopback, concurrency must be one, the process lease
is at most600s, and **only one accepted frontend session** is allowed over its
whole lifetime, even after a failed handshake/cleanup. This is not an arbitrary
insecure upstream proxy. WSS is still encrypted, but **upstream server identity
is UNVERIFIED**; the gateway receipt records observed TLS version/cipher
separately from the plaintext downstream loopback transport. No global TLS or
environment override is used. These flags do not themselves authorize starting
a listener or sending a request. Logs are bounded metadata only, not audio/transcripts,
credentials or private URLs. Existing output files are never overwritten.

`--allow-loopback-ws` is a new explicit **client test transport** accepting only
literal `127.0.0.1` or `[::1]`, not `localhost`/other hosts. It forbids credentials,
CA and insecure-TLS flags; normal WSS remains the default. Its saved manifest is
labeled `loopback-test`/`ws-loopback-only`, not verified TLS. Inspection still
validates this distinction. It does not authorize port forwarding, certificates,
service changes or any network request by itself.

### Mario and query authority

To select Mario ownership, add `--mario-config "$EXTERNAL_MARIO_CONFIG"` to the
**gateway**, not the replay client. The client must request
`--query-evidence-v1` for versioned business work. Only the same upstream
capability echo plus complete, validated source/completion/delegation evidence
can enter the reused Mario coordinator. The gateway preserves actual session,
source, delegation and commentary IDs; its separate `relay_id` has transport
meaning only. The existing single-fixture coordinator runs at most one business
turn/session; this is not a new multi-turn planner. Business history is not
client playback evidence.

A legacy upstream can still provide plain audio through the gateway using the
first command pair. Legacy transcripts are **ADVISORY**, and Mario is not
invoked. Missing/inconsistent evidence fails closed for business while audio
continues; no timeout, EOF, delegation task or locally generated source ID is
substituted for the original query. A strict replay requesting the extension
will itself reject a missing echo; use the ordinary audio command for legacy
transport, not a fabricated capability. Existing public service extension
support is still unverified. Frontend commentary/thinking results are rejected
in both record-only and Mario modes; use the gateway as the sole business owner.
Unknown/stale ACK IDs cannot establish Mario acceptance.

Resource bounds: concurrency1 (2 only explicit), session120s/handshake15s/close5s,
queues32, WebSocket message1MiB, PCM32MiB/direction, metadata2MiB/session, gateway
log3MiB. Overflow closes the affected session without replaying business work.
A pending cleanup is reported as pending, not falsely successful. PID receipt
and log are retained for operator identity verification; stop only the newly
owned process after checking its PID/start identity, never an existing service.
The process lease is a cooperative application bound, not proof that an
uncooperative external library has been killed.

Offline coverage is in `live/tests/test_mario_gateway.py`: fake WebSockets and
external business interface, real relay/Mario coordinator/bridge/runtime. It
proves neither deployed TLS/dependencies nor real Mario-library/model behavior,
upstream ASR authority, native controls, audio playback or service activation.

## v13 S1 connection and existing ASR probe

`realtime_probe.py` is a separate **diagnostic client**, not a replacement for
`replay.py`, the outer Mario gateway or the native runtime. It targets the
Live gateway's `/v1/realtime` face explicitly; the same path on a native engine
is not an interchangeable endpoint. No local ASR/model process is created.

```bash
# Offline, stdlib only; neither command opens a socket.
python -I live/realtime_probe.py --help
python -I live/realtime_probe.py --out "$PROBE_OUTPUT" --wav live/cases/zh_chat1.wav
# One explicitly authorized capability-only attempt; no session.update/audio.
python -I live/realtime_probe.py --out "$PROBE_OUTPUT" --connect --url "$S1_CANDIDATE_URL"
```

Use the **same task output directory** across network attempts. It reserves a
maximum of three sessions durably before connecting, rejects concurrent or
uncertain runs, and never retries. A new directory does not renew authorization.
Strict TLS is default. Only for a selected, nonsensitive test endpoint,
`--insecure-test-tls --nonsensitive-test` disables identity checks on this one
connection; encryption is still requested but the server identity is UNVERIFIED.
There is no token/header option, global TLS change or credential-bearing URL.

A qualified fixture audio turn additionally needs `--wav` from the explicit hash allowlist and
`--server-receipt` from an operator's independently verified server evidence:
schema `sophon-s1-fixture-server-v1`, selected URL SHA256, `build=32B-Tag`,
`stock_backoffice_enabled=false`, `fixture_only_tools=true`, and evidence SHA256.
The receipt is external, not self-generated approval or runtime attestation.
Without it the client refuses audio **before** reserving a network session.
`--variant P0|P1|P2` selects the versioned instructions in
`fixtures/showroom_v13.json`; all variants have the same fixture-only function.
That pack contains 12 labeled **text** cases, not recorded/model-scored audio.

The existing server ASR can emit
`conversation.item.input_audio_transcription.completed` when transcription is
requested in `session.update.audio.input`. Its `item_id` is a **user audio item**;
function `item_id` is a different identity. The probe keeps the original query
and proposed task separate, waits for a late completed transcript, rejects
conflicting revisions, and returns the fictional stand-in once under `call_id`,
then sends `response.create`. A second user item makes the fixture association
ambiguous instead of guessing. Transcript completion and VAD stop do **not**
prove semantic commitment, result-history binding, business authorization or
exclusive audible ownership. No real Mario/tool action is dispatched.

Metadata contains event identities/times, hashes/lengths, audio byte counts and
requested-versus-acknowledged configuration comparison, not raw customer text,
audio or endpoint values. Session/WS close is not playback or inference-stop
proof. Initial bounded S1 capability trial observed `session.created` and clean
transport close with zero client messages/audio; deployed ASR availability,
32B Tag identity and stock BackOffice state remain unverified. Full Phase 1
round-trip/exact-speech and Phase 2 matched prompt measurements remain pending.

Prompt comparison has an additional freeze requirement: P0 deliberately sends
empty application instructions, not a guessed copy of the effective stock
prompt. The gateway source can then infer English unless its existing language
override is fixed; P1/P2 contain Chinese. Record the actual effective language,
server/native/tool prompt layers and runtime flags, and hold them fixed before
claiming a matched P0/P1/P2 comparison. No environment change is made by this
client, and an echoed application config is not the full composed prompt.

### v21: independent ASR-only diagnostic and prepared Chinese fixtures

This section supersedes the v20 restrictions/empty-P0 description above where
explicitly noted. Full fixture qualification is **not** relaxed.

```bash
# Offline preview, no socket or durable network-budget reservation.
python -I live/realtime_probe.py --out "$PROBE_OUTPUT" --asr-only --wav live/cases/zh_chat1.wav
# Only with a specifically authorized remaining session in the SAME task budget.
python -I live/realtime_probe.py --out "$PROBE_BUDGET" --connect --url "$S1_CANDIDATE_URL" \
  --asr-only --wav live/cases/zh_chat1.wav
# Offline per-case prompt preview; does not send or score the prepared audio.
python -I live/realtime_probe.py --out "$PROBE_OUTPUT" --variant P2 --case-id ambiguous_rear
```

`--asr-only` requires an allowlisted WAV and rejects `--server-receipt`,
`--variant` and `--case-id`. It requests existing input transcription with
PCM16 mono 24 kHz, `tool_choice=none` and `tools=[]`. Only `session.update` and
`input_audio_buffer.append` can leave this mode. There is no function result,
`response.create`, `response.say`, stand-in, Mario or business dispatcher.
Unexpected function events are rejected metadata, never executed or answered.
Ignored/changed requested fields, generation mismatch or protocol errors stop
the run; unacknowledged configuration means no input audio. Default is offline;
strict TLS remains the network default.

This mode does **not** need the full fixture server receipt because it claims
neither build identity, BackOffice-OFF, one planner nor business admission.
Accepted empty client tools are not proof of internal tool registration.
Configured source can still add BackOffice delegation internally or advisory
instructions; server-internal planner/model request counts remain UNKNOWN.
Full fixture `--wav` without `--asr-only` still requires the independent
32B-Tag/BackOffice-OFF receipt and existing input allowlist before reserving
a session. No server configuration, native code or service is changed.

The sole v21 wire attempt observed one nonempty standard completed-ASR event
with its user item, VAD start/stop window and accepted transcription settings.
It sent no client business/function results, closed cleanly and consumed the
second slot of the same three-session budget. The remaining slot is conditional,
not a retry allowance. Existing ASR is usable at this selected candidate; this
is not full Phase 1 qualification. Only hashes/lengths/IDs/times are retained,
not recognized text. Single-fixture association is not a committed semantic turn
or authority to dispatch Mario.

Fixture version 2 prepares a **P0-ZH explicit native-default baseline**, not
untouched stock-effective P0. Its Chinese text is copied exactly from the hashed
`tag/config/system_prompt.json` `zh` entry. P1 shares that baseline and adds the
showroom layer. P2 adds only the confirmed scene for the selected case; unresolved
vehicles never inherit a resolved scene merely because P2 was chosen. Omitting
`--case-id` retains the fixed resolved-scene preview. Tools, description and
fictional result are identical across variants. The existing language override
and composed Live/native/tool layers still need runtime verification/freezing;
no unsupported `session.language` or environment control is introduced. Empty
v20 P0 is not comparable with Chinese P1/P2 under default source inference.

All 12 fictional text cases have actual WAV/PCM SHA256 bindings to **external
owned** offline Windows System.Speech stock-voice files: one descriptor hash,
24 kHz mono PCM16, 100 ms chunks, 300/500 ms leading/trailing silence. All variants
reuse identical per-case audio; duplicate utterances reuse the same PCM. The
external owner-manifest hash is in the fixture. The voice hash identifies its
stock descriptor and actual System.Speech assembly hash, not private samples or
model-weight attestation. No microphone/cloning/cloud TTS/new ASR/model run was
used. New files are **not** in the network allowlist; a network case label cannot
relabel a different WAV. `backchannel`/`stop` need actual active playback; isolated
WAVs cannot prove that context. Measurements remain UNMEASURED; prepared audio
is neither recognized-text ground truth nor proof of better model behavior.


### Opt-in showroom policy preview (offline P2/P3)

`fixtures/showroom_prompt_upgrade_v1.json` is a separate fictional candidate
pack. Nothing selects it by default. `--candidate` is **composition only** in
this existing probe, not a new live path, tool dispatcher or deployment option.

| Candidate | `--candidate-route` | Exact control / supported preview |
| --- | --- | --- |
| C0 | `fixture` (default) | Unchanged case-appropriate P1/P2 `session.update`, including the historical `mario_request(task)` tool. |
| C1 | `fixture` | Compact capability-first common policy plus fixture delegation module; same baseline, tools, audio settings and conditional scene as fixture C0. |
| C0 | `s1b-direct` | Actual `RouteSession` direct-readonly policy, prefixed by the same explicit Chinese native-default baseline as direct C1; exact flat `direct_tools()` including descriptions. Not the legacy Mario prompt. |
| C1 | `s1b-direct` | Compact common policy plus closed direct module; same baseline, tools and initial context as direct C0. |
| C2 | either | INACTIVE scaffold, empty examples; selection is rejected. No activation option. |

```bash
# Existing probe, no socket or network-budget reservation.
"$WINDOWS_TEST_PYTHON" -I -B live/realtime_probe.py --out "$PREVIEW_OUT" \
  --candidate C1 --case-id resolved_rear
# Separate route: explicit operator-supplied snapshot label, not a runtime ID.
"$WINDOWS_TEST_PYTHON" -I -B live/realtime_probe.py --out "$DIRECT_PREVIEW_OUT" \
  --candidate C0 --candidate-route s1b-direct --preview-session-id "$PREVIEW_SESSION_LABEL"
```

Fixture previews accept the 12 historical `--case-id` labels. A confirmed
`fixture-scene-1` selects P2 for C0; other cases select P1. Omitting the case
retains the historical fixed resolved-scene preview. C1 includes exactly the
same conditional scene, never treating identity as configuration evidence.
Direct previews reject historical case labels (their vehicle is not DEMO_CAR)
and require `--preview-session-id` matching `[A-Za-z0-9_-]{1,128}`. It labels only
an operator-supplied, unbound **initial Script_1 snapshot**; no runtime identity,
turn, tool result, playback or Script_4 execution is synthesized.

Direct capability is only `mario_skill` with `skill=vehicle_query` and
`params={vehicle_id: DEMO_CAR}`. Both in-memory scripts permit that read-only
synthetic available/seats query directly; neither requires a preceding switch.
`switch_script` remains optional context selection for a real authorized change,
not a new capability. No price, configuration, booking or navigation is added.
Application route, script and executable skill are distinct. These Realtime
function definitions are **flat**, not Tag Chat-Completions `function` wrappers;
no normalization, schema change or cross-route quality comparison is implied.
C1 retains the native short pre-call acknowledgement (one neutral phrase of at
most four Chinese characters); no silent-switch guarantee. Compact admission
rejections may omit context, so retain prior validated context. Post-admission
`invalid_skill_result` may include validated context but supplies no facts or
success. No automatic retries. Revision tracks context mutation, not utterance
currency; runtime fences old results. Application-owned timeout/unknown outcomes
are withheld from the model; prompting cannot inspect hidden envelopes or
implement cancellation.

Candidates reject `--connect`, URL/TLS options, WAV, ASR/black-box modes, receipts,
proof-output, historical `--variant` and explicit `--tail` **before** reading
those inputs or creating output/budget artifacts. Candidate route/snapshot flags
without `--candidate` also fail. `run_probe` independently rejects C0/C1/C2 even
for handshake-only calls. Errors use stderr and exit 2, with no partial preview.
Successful stdout remains one run-directory path; its JSON `manifest.json`
contains the composed update, route, source/control labels, zero network
sessions and layer hashes. Pure `candidate_preview(...)` returns this manifest
without output writes; `candidate_pack(path)` exposes the bounded strict parser.

Hashes cover the explicit Chinese baseline, canonical tools, conditional scene,
showroom layer, composed client instructions and canonical candidate pack; direct
previews also hash actual direct source files. `native_tool_rule_source_sha256`
is the **whole local native tools source file**, not an extracted/effective
server rule. Canonical JSON hashes use sorted keys, compact separators and UTF-8.
These freeze local source only, not runtime composition, build, language override,
BackOffice, activation or server acceptance. Sizes are characters/UTF-8 bytes;
`token_count` is null, not an invented estimate. No tokenizer is installed.
Historical P0/P1/P2/defaults, audio bindings and existing network gates remain
unchanged. Offline checks do not measure prompt quality, latency, ASR or speech.

### Direct black-box fictional fixture diagnostic

`realtime_probe.py --black-box-fixture --case-id resolved_rear --variant P2
--wav "$OWNED_RESOLVED_REAR_WAV" --out "$EXISTING_S1_BUDGET"` is offline by
default. Add explicit `--connect --url "$S1_CANDIDATE_URL" --tail 10` only for
an authorized single session; optional `--proof-out "$DIAGNOSTIC_PROOF"` separates
proof from the **same existing** durable budget, never renews it. This mode
rejects `--asr-only`/`--server-receipt` and accepts only the checked-in fictional
resolved_rear WAV+PCM binding (24k mono PCM16, <=15s), not a greeting relabeled
as a business question. It permits at most one valid owned `mario_request`
STANDIN output and one `response.create` flush; no real Mario/business dispatch.
Config echo is checked before audio. A call, sent result and later response are
observational only: build, BackOffice, internal requests/planner counts remain
UNKNOWN; no native causality, G0/H, exact-speech or playback proof. No call or
clarification is a legitimate outcome, not model unavailability or permission
to retry. Qualified fixture receipt validation and ASR-only safety are unchanged.

## Windows model-wiring diagnostic process (v30)

`mario_model_process.py` is a **model-API diagnostic**, not the external Mario
business library, local model inference, or production business admission. It
uses Realtime `/v1/realtime`, not Live `/v1/live/sessions`; it neither invents
`query_evidence_v1` nor changes the existing STANDIN probe. Its own prompt/tool
explicitly disclaims business execution. No script, booking or device operation
is implemented. A completed original ASR and one stopped, unambiguous user
candidate are required; multiple input candidates fail closed rather than picking
the latest ASR. A generated `task` never replaces the original ASR.

Use the installed **windows-test / Windows / Python3.12.16** venv. Import,
`--help`, and the no-argument default are offline and start no listener:

```powershell
$testSession = Get-Content (Join-Path $env:LOCALAPPDATA 'Sophon/python-test-session.json') -Raw | ConvertFrom-Json
$testPython = $testSession.venv_python
$entry = Join-Path (Resolve-Path .).Path 'live/mario_model_process.py'
& $testPython -I $entry --help
& $testPython -I $entry
```

### Private configuration and explicit execution

Only `--serve --config PRIVATE_JSON --out NEW_PRIVATE_DIRECTORY` starts a
listener. Both config and output must resolve outside the checkout, without
symlink/junction ancestors; output must not already exist. Read-only audio may
be in the checkout or its existing private fixture owner directory. Config
rejects unknown/duplicate keys. Required fields:

| Key | Contract |
| --- | --- |
| `realtime_url` | Selected private `sophon-deployment` Realtime URL; credential-free WSS, exact `/v1/realtime`, no query/fragment |
| `mario_base_url` | Explicit credential-free HTTPS OpenAI base ending `/v1`; Mario certificate verification remains strict |
| `mario_model` | Explicit model ID, not inferred from Sophon or a historical command |
| `fixture_wav` | Existing pinned nonsensitive <=15s, 24kHz mono PCM16 WAV; no conversion or generation |

Optional fields: `mario_mode` (`auto` default, `real`, or `mock`),
`fixture_receipt` (existing pinned external receipt for replay's short fixtures),
`case_id` (`resolved_rear` for the existing fictional showroom WAV/PCM binding,
otherwise null), `nonsensitive_test` (must be true, default true), and
`insecure_test_tls` (default false). Explicit true permits only connection-local
Sophon development-fixture TLS bypass, reported **UNVERIFIED**. It does not
weaken Mario TLS or global trust. Endpoints/paths come from caller-selected
private bindings; none is baked into this tool. A selected endpoint/config is
not execution authority.

The separate Mario binding may explicitly select a credential-free HTTP API.
That is rejected by default. For an approved nonsensitive diagnostic against
that exact binding only, set `allow_nonsensitive_model_http=true`; the receipt
labels cleartext HTTP (no encryption/server authentication). This does not
rewrite the endpoint scheme, bypass HTTPS certificate checks, accept URL
credentials, or change global trust. Do not use it with private/customer data.

Time bounds/defaults in seconds: `lease_s=180` (max180), `session_s=120`
(max120, plus >5s lease margin), `tail_s=5` (0..10), `post_wait_s=35`
(.05..40 after fixture+tail), `model_timeout_s=30` (.01..30), and
`availability_timeout_s=5` (.01..5). Sophon open/close are15s/5s; one connection,
no redirects/reconnect. Messages are <=1MiB and aggregate inbound wire/output
is <=32MiB. There is one diagnostic turn/reserved call, concurrency1, no retry
or autonomous delegation loop; a second conflicting call fails, while an exact
duplicate is counted without re-execution. These are diagnostic lifetime bounds,
not a new provider request budget; historical ledgers are never read/reset.

After the parent/caller has separately authorized that execution, start in one
terminal (variables designate the private files chosen by that caller):

```powershell
& $testPython -I $entry --serve --config $privateConfig --out $newPrivateOutput
```

Startup validates the fixture, allocates only `127.0.0.1` on an OS-selected port,
and exclusively writes `ready.json` with PID, parent PID, port and lease. It
makes **zero upstream requests** until the single control request. Windows venv
launchers may own a child Python PID; readiness identifies the actual resource
owner, not necessarily the launcher's PID. In another terminal, after readiness
JSON is complete, use the following control API:

```powershell
$ready = Get-Content (Join-Path $newPrivateOutput 'ready.json') -Raw | ConvertFrom-Json
$result = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:$($ready.port)/run" `
    -ContentType 'application/json' -Body '{"type":"run"}' -TimeoutSec 150
$result
```

`POST /run`, body exactly `{"type":"run"}`, triggers the fixture once and
returns a sanitized JSON result (also exclusive `result.json`). Invalid bodies
return400; browser Origin headers return403; a concurrently repeated valid run
returns409. No other control route is implemented. Control-client disconnect
cancels owned work. Idle lease expiry or completion closes listeners and owned
HTTP/WebSocket tasks, removes `ready.json`, and retains `claim.json` (if run),
`result.json` (if run) and `closed.json`. These are evidence, **not grants**.
Do not overwrite/reuse the directory to obtain another live attempt.

### Model mode, results and offline tests

- `auto`: exactly one credential-free `GET /models` (<=5s, no redirect).
  A matching model ID selects real HTTP completion. DNS/refusal/availability
  timeout before the completion POST selects **labelled mock**, with reason.
  Auth/HTTP/TLS/schema/model-ID failures remain failures, not fallback success.
  Do not add a separate availability probe before an auto run if only one was
  authorized; `real`/`mock` perform no availability GET.
- `real`: one aiohttp `POST /chat/completions` for the reserved call, timeout
  <=30s, `max_tokens=1536`, no stream/retry. Original ASR and generated task are
  distinct user-JSON fields. The existing strict Mario parser uses the explicit
  `diagnostic` script context, requires `finish_reason=stop` and `actions=[]`.
  No action metadata is executed. Auth, invalid JSON/finish/actions, POST timeout
  or uncertain send never turn into mock success.
- `mock`: zero requests to the configured Mario destination. A task-owned
  **real loopback HTTP listener** serves the same OpenAI envelope; the actual
  HTTP client, strict parser and coordinator still run. The tool output includes
  `mode=mock`/`mock=true` and explicitly mock speech. Forced mock does not fake
  Sophon: a non-test execution still needs its authorized real Realtime call.

An original genuine call ID is reserved once, then receives
`conversation.item.create(function_call_output)` followed by `response.create`.
New ASR, cancellation, conflicts and disconnect fence stale model completions
while Sophon events continue draining. Success requires a subsequent distinct
response's creation with the exact diagnostic metadata echo and matching completed event.
Unrelated automatic responses cannot satisfy this correlation. `completed-mock` and
`completed-real-model-api` describe separate Mario modes; `test_loopback=true`
means **synthetic local peers, never real inference**, even for a mode labelled
real HTTP adapter. `no-call`, `missing-original-asr`, `ambiguous-original-asr`, `incomplete-roundtrip`,
`failed` and `cancelled` are not successful roundtrips or permission to retry.
The receipt includes counts (POST attempts, not provider execution receipts),
separate ASR/task/ID hashes, TLS identity labels, resource closure and cleanup.
It does not retain raw audio, transcripts, model speech, URLs or credentials.
Exit0 means the listener lifecycle ended normally, **not** that model wiring
succeeded; inspect `result.json`. Startup/config errors exit1, argparse errors
exit2, and keyboard interruption exits130.

`test_loopback=true` is an explicit offline-only switch: the upstream must be
literal `ws://127.0.0.1` or `ws://[::1]` at `/v1/realtime`, and the configured
model must be literal loopback HTTP at `/v1`. Only this switch also accepts the
fixed SHA256-bound100ms silent WAV used by the tests; that exception can never
send silence to a real upstream. Otherwise the existing showroom binding or
replay fixture+receipt validators apply, including with strict TLS.

```powershell
& $testPython -m py_compile live/mario_model_process.py live/tests/test_mario_model_process.py
& $testPython -m unittest discover -s live/tests -p test_mario_model_process.py -v
```

Tests use actual local HTTP/WebSocket peers, include the real coordinator,
strict parser, private files and Windows subprocess lifecycle, and run the
owned-process mock smoke twice. They do not load an external Mario package,
probe real endpoints, infer models, or replace the parent's separately authorized
real diagnostic. Optional `SOPHON_MODEL_TEST_EVIDENCE` names an existing private
output directory for retaining sanitized subprocess readiness/result/closure
receipts; default tests clean their own temporary fixtures. This diagnostic
neither proves deployment model/build identity, native semantic commit,
production business authorization nor audible playback.

### Explicit S2 Live transport diagnostic (HTMLv18)

`mario_s2_process.py` is a separate, explicit **Live** entrypoint. It does not
change the S1 default, `mario_request` function, Realtime CLI, or business gates.
It reuses the v30 owned listener, ModelClient, strict reply parser and cleanup.
Default invocation and `--help` are offline. Starting `--serve` creates only a
loopback control listener; its one valid `POST /run` opens one upstream session.
Do not run it against a deployment without the parent's separately authorized
fresh-session scope. Source upload or these tests do not grant that scope.

The private JSON config has required `live_url` and `fixture_wav`, plus
`fixture_receipt` for stock-voice audio. Resolve `live_url` from the selected
user-local `Sophon/sophon-deployment-session.json` **live_ws_url** binding, not
from the test-host or a Realtime URL. Its path must be `/v1/live/sessions`.
No connection values belong in this checkout. Optional config fields are:

| Field | Default / constraint |
| --- | --- |
| `protocol` | `live` only |
| `mario_mode` | `mock` only; no real Mario GET/POST or fallback |
| `mario_model` | fixed `s2-fixture-mock` |
| `mario_base_url` | fixed unused `http://127.0.0.1:1/v1`; an ephemeral owned HTTP mock listener replaces it |
| `nonsensitive_test` | `true` required |
| `insecure_test_tls` | `false`; selected-development connection-local policy may set `true`, with identity UNVERIFIED |
| `test_loopback` | `false`; `true` permits only literal loopback `ws` Live peers, never remote silence |
| `lease_s` / `session_s` | 180 / 120 maximum; lease must exceed session+5 |
| `tail_s` / `post_wait_s` / `model_timeout_s` | 5 / 35 / 30; maxima 10 / 40 / 30 |

Unknown config fields are rejected. All config, WAV, receipt and output paths
must be private, outside the checkout and free of symlinks/junctions. The
output directory must not already exist. The checked-in source contract is
fixed to `fixtures/s2_vehicle_transport_v18.json` and its SHA256; changing it
requires an intentional code/test pin update, not a caller-supplied override.
The front instructions contain confirmed fictional identity/context and
non-forcing diagnostic lookup instructions, **not** the mock answer or fact.

The stock-voice receipt schema is `sophon-s2-owned-fixture-v18`, with
`owner="html-v18-windows-s2"`, `nonsensitive=true`, `contract_sha256` equal to
the pinned source bytes, and `utterance_sha256` equal to SHA256 of the source
question's UTF-8 bytes. `origin` must contain
`method="Windows System.Speech stock voice"`, a nonblank installed `voice`,
`cloud=false`, and `human_recording=false`. `audio` must exactly match
`replay.load_wav(...).info`, binding WAV/PCM hashes, bytes, samples, rate,
channels, sample width and duration. Only mono24k PCM16 WAV <=15s is admitted.
The receipt asserts owned provenance; the helper cannot acoustically prove
what the stock voice said. Intended fixture text is never substituted for ASR.
The existing pinned100ms silence exception remains **loopback-only** and does
not weaken the S1 audio pins or business admission.

```powershell
# $testPython is the exact windows-test venv executable from the private binding.
# $privateS2Config contains the fields above; $newPrivateS2Out must not exist.
& $testPython -I live/mario_s2_process.py --help
& $testPython -I live/mario_s2_process.py --serve --config $privateS2Config --out $newPrivateS2Out
```

Control semantics and files remain `ready.json`, `claim.json`, `result.json`
and `closed.json`, under schema `sophon-s2-model-diagnostic-v18`. Origin headers
are rejected, invalid bodies return400, and a second claimed run returns409.
Exit0 proves listener lifecycle only; inspect the **private** result. The local
control response also contains that private result: do not dump it to ordinary
stdout or paste it wholesale into reports. It intentionally retains bounded
`observed_asr` and `observed_tasks` (with validation dispositions), distinct
validated `original_asr` / `proposed_task`, hashes and source clocks. No PCM,
credentials, remote URLs or arbitrary raw payloads are logged.

S2 sends `session.start` and requires matching `session.started`, active Live
session, audio/delegation/model/store and `query_evidence_v1` capability **before
any PCM**. Input is monotonic-paced `session.input_audio.append`. Genuine
`session.delegation.created` is validated by the existing QueryEvidence
version/session/clock/delta/completion/snapshot/horizon/hash implementation.
ASR is not the delegated task; timestamps and `offset_ms` are not semantic
commit. Missing capability/query evidence fails closed. Identical delegations
are deduplicated; conflicts, new ASR, cancellation and disconnect fence replies
while the receiver continues during the single real local HTTP mock POST.
A validated empty completion from a new source wholly after both the bound query
horizon and the exact fixture PCM end is recorded as zero-tail evidence without
invalidating the reserved query. This diagnostic-only exception requires all
input/frame/ASR coordinates to be outside the bound snapshot; it does not exempt
new transcript text, changed bound sources, failed ASR, or input inside the fixture.

There is exactly one final `session.commentary.append`, containing only
`type`, the **original public** `delegation_id`, strict validated reply
`content`, and unique `event_id`. No progress messages, invented terminal flag,
Realtime function output or response-create event is sent. A matching
`session.commentary.appended.client_event_id` records **gateway ACK only**:
source sends that ACK before delegation lookup/native attachment. Native
attachment remains UNVERIFIED. Subsequent fact-bearing transcript observation
is separately recorded only after that matched ACK and a conservative affirmative
fixture statement; merely repeating optional/standard choices or expressing
uncertainty is not accepted as the known fact. Audio delivery never proves
device playback. `observed-mock-roundtrip` is diagnostic, not full T0 or
remote business success. No public delegation leaves native proposal generation
unknown; it does not establish that the Thinker made no proposal.

Private evidence includes a bounded, redacted incoming/outgoing raw-type timeline
captured before selection (including unknown types), monotonic elapsed times,
public IDs, source clocks/timestamps, filter dispositions, handshake/contract
hashes, `last_public_event` and `first_unverified_boundary`. Actual selected
handshake fields are retained even when negotiation fails, without filling a
missing capability from the request. Bounded original ASR, proposed task and
post-ACK answer transcript remain separate private evidence. Local-inspected
native-tool shape is not deployment identity proof. Bounds are4096 total
events,3MiB metadata,32MiB delivered audio, session<=120s, open15s, close5s,
lease<=180s; no retry or redirect is automatic.

```powershell
& $testPython -I -m py_compile live/mario_model_process.py live/mario_s2_process.py live/tests/test_mario_s2_process.py
& $testPython -I -m unittest discover -s live/tests -p 'test_mario_*process.py' -v
```

These focused tests preserve31 S1 tests and exercise S2 selection, actual local
HTTP/WebSocket peers, malformed/false ACKs, stale query/conflict/cancellation,
receipt/path/resource bounds and twice-run Windows subprocess smoke. Optional
`SOPHON_S2_TEST_EVIDENCE` retains subprocess receipts in an existing private
directory. They do not contact real endpoints, load models or establish actual
ASR, native attachment, playback, deployment identity or full Mario behavior.

### Separate Windows diagnostic client and application gateway (S1 + S2)

`mario_diagnostic_gateway.py` and `mario_diagnostic_client.py` are independent
CLI processes. They reuse the diagnostic engines above; they do **not** use or
replace `mario_gateway.py`, start an inference service, or port the Mario engine.
Defaults and `--help` are offline. The gateway alone owns the actual ephemeral
`127.0.0.1` HTTP mock and the sole upstream WebSocket. The client owns no model
connection, tool dispatch, function output, response-create or commentary logic.
No availability GET or real Mario POST is permitted: `mario_mode="mock"` is
required, not an auto-fallback choice. Strict reply parsing still requires
`actions=[]`. Source/local synthetic success is not deployed success.

| Selection | Frontend route | Upstream protocol/route | Gateway-only completion |
| --- | --- | --- | --- |
| `--protocol s1` | `/v1/realtime` | Realtime `/v1/realtime` | Original `call_id` function output and exact metadata-correlated continuation |
| `--protocol s2` | `/v1/live/sessions` | Live `/v1/live/sessions` | Original public `delegation_id` commentary, matched `client_event_id` ACK |

There is no URL-based protocol translation or fallback. The local frontend is
an explicitly diagnostic framing protocol, **not** a production Realtime/Live
client API. S2 still requires actual `query_evidence_v1` capability echo before
PCM and the existing real QueryEvidence validator before dispatch. No public
ASR, delegation, commit, capability or tool event is invented. S1 original
recognized ASR is not replaced by the proposed task. Native attachment, semantic
commit and playback remain UNVERIFIED for both paths.

#### Private inputs and explicit launch

Reuse the existing S1 v30 or S2 v18 JSON config described above. Unknown fields
remain errors. Both gateway and client load and validate the same approved WAV
and existing receipt/pins. S1 does **not** accept the S2 stock-voice fixture by
merely changing its config: supply its existing v30-approved fixture/receipt.
S2 uses its unchanged v18 owned stock-voice receipt. The sole synthetic shortcut
is the already pinned100ms silence with explicit `test_loopback=true`; it never
permits silence to a remote endpoint. No arbitrary PCM, microphone, file upload,
model URL, or caller-generated tool event is accepted through the frontend.

Only the gateway additionally requires `--deployment-session` for a nonloopback
upstream. This is the private selected `sophon-deployment-session.json`; its
`role` and exact `realtime_ws_url` or `live_ws_url` must match the config.
Connection-local `insecure_test_tls=true` is limited to the selected nonsensitive,
credential-free development target and reports identity **UNVERIFIED**. This is
not global trust modification, production/SSH authority, or session-budget
renewal. Explicit `test_loopback=true` instead permits only literal loopback
`ws` and is mutually exclusive with unverified TLS.

In two Windows terminals, with absolute private paths and the exact
`venv_python` from `%LOCALAPPDATA%/Sophon/python-test-session.json`, run the
following commands. `$gatewayOut` and `$clientOut` must be **different new**
private directories outside the checkout. Start the client only after
`$gatewayOut/ready.json` exists. For S2, change **both** protocol arguments to
`s2` and supply the S2 config; do not change a URL alone. Gateway startup itself
opens no upstream; claiming its one frontend WebSocket starts the bounded run.

```powershell
# Terminal A; $repo is the absolute trusted checkout path.
& $testPython -I "$repo/live/mario_diagnostic_gateway.py" --serve --protocol s1 --config $privateConfig --deployment-session $privateDeploymentBinding --out $gatewayOut
# Terminal B; this process connects only to the gateway ready.json literal loopback address.
& $testPython -I "$repo/live/mario_diagnostic_client.py" --connect --protocol s1 --config $privateConfig --ready "$gatewayOut/ready.json" --out $clientOut
```

Omit `--deployment-session` only for explicitly synthetic-loopback tests. No
runtime request is authorized by these example commands alone. Existing actual
session authorization/budgets remain the caller's responsibility. Do not retry
a missing deployed S2 capability by inventing an echo or bypassing the gate.

#### Local message and evidence contracts

Schema is `sophon-dual-path-diagnostic-v1`. The gateway binds `127.0.0.1`, port0,
one explicit route, at most one frontend/one upstream. Origin, Authorization,
Cookie and query strings are rejected; wrong routes are404, repeated frontend
claims409. The literal-loopback client is **not authenticated** against other
local processes; keep it a bounded diagnostic, not a general gateway.

1. Gateway -> client text `diagnostic.event` contains an `event` summary of an
   actual incoming/outgoing type, public IDs, available timestamps, elapsed time
   and pre-selection disposition. It contains no PCM, tool payload or transcript.
2. Only after actual validated upstream handshake, gateway -> client text
   `diagnostic.ready` contains `protocol`, `fixture` (exact WAV/PCM metadata),
   `tail_chunks`, `handshake_validated=true`, `gateway_pid` and `identity`.
   The client checks these against its own validated input and ready receipt.
3. Client -> gateway binary frames are the exact WAV PCM in ordered chunks of
   at most4800bytes (100ms, mono24k PCM16LE), then exactly
   `int(tail_s*10)`4800byte zero frames. Both ends pace input; the engine also
   independently checks the optional input stream against the configured bytes.
   Pre-handshake, modified, truncated, extra or reordered PCM fails closed.
4. After every expected frame, client -> gateway text
   `{"type":"diagnostic.eof"}` is mandatory and accepted once. No other client
   text events are supported. EOF does not invent an upstream commit event.
5. Gateway -> client text `diagnostic.result` contains `protocol`, `status`,
   `error`, `gateway_pid`, `diagnostic_only=true`. Private recognized ASR/tasks
   are **not** returned in this public diagnostic envelope. The socket closes.

Gateway artifacts are `ready.json` (actual executing `pid`, `parent_pid`, host,
port, route, protocol, lease, zero startup upstreams), `claim.json`, private
`result.json`, and `closed.json`. Its own unchanged ready receipt is removed
on closure. Client artifacts are `started.json`, `gateway-ready.json` (snapshot),
private `result.json`, `closed.json`. On Windows a venv redirector launcher PID
may differ from executing Python PID: verify ready/started **and their parent
PIDs**, not just the OS launcher handle. Neither process spawns services or
other child workers. The parent that starts the two CLIs owns their OS handles.

The gateway private result retains the engine's actual outcome/counters/cleanup,
bounded raw-type `transport_timeline`, `observed_handshakes` even on rejection,
separate `recognized_synthetic_transcripts` and `proposed_tasks`, S1
`continuation_metadata` and `returned_continuation_metadata`. S2 additionally
retains its existing validated query/source/clock timeline and actual handshake.
Incoming observation happens before engine selection/output-audio filtering;
unknown/rejected types are not silently hidden. Client results retain event
summaries, sent-byte/EOF counters, `tool_dispatches=0`, actual PIDs and cleanup.
Do not paste private transcript-bearing results into ordinary reports.

Gateway exit0 means listener lifecycle only; read its private result. Client
exit0 requires `completed-mock` (S1) or `observed-mock-roundtrip` (S2); incomplete,
rejected or transport-failed runs exit1. Argument errors exit2 and interruption
exits130. Neither success status proves deployed model identity, business
admission, native attachment, semantic commit, full-duplex quality or playback.

Existing config bounds remain session<=120s, lease<=180s with session+5<lease,
open15/close5, tail<=10s and bounded post-wait. The idle lease closes an unclaimed
listener without opening any upstream. Disconnect, cancellation, invalid PCM,
transport failure and session timeout cancel/fence the owning engine and await
its mock HTTP/listener/WebSocket cleanup. Additional bounded cleanup waits may
follow the lease. Metadata is bounded to3MiB/4096timeline entries and upstream
output PCM to32MiB; no PCM/credentials/URLs are written to diagnostic timelines.

Focused offline verification (no inference, installs or deployed endpoints)

```powershell
& $testPython -I -m py_compile "$repo/live/mario_model_process.py" "$repo/live/mario_s2_process.py" "$repo/live/mario_diagnostic_gateway.py" "$repo/live/mario_diagnostic_client.py" "$repo/live/tests/test_mario_diagnostic_transport.py"
& $testPython -I -m unittest discover -s "$repo/live/tests" -p test_mario_model_process.py -v
& $testPython -I -m unittest discover -s "$repo/live/tests" -p test_mario_s2_process.py -v
& $testPython -I -m unittest discover -s "$repo/live/tests" -p test_mario_diagnostic_transport.py -v
```

The new transport tests use real local manifest/receipt/PCM selection, diagnostic
coordinators, HTTP mock and loopback WebSockets. Only delayed HTTP transport is
substituted for cancellation checks. Independent subprocess smokes run twice per
protocol and verify actual executing Windows PIDs, launcher-parent relations,
original IDs, one mock POST, EOF, exited processes and closed listeners. Set
`SOPHON_DUAL_PATH_TEST_EVIDENCE` to an existing private directory to retain their
configs/logs/ready snapshots/results and `process-evidence.json`; otherwise they
use temporary directories. These are explicitly **synthetic-upstream** runs,
never actual deployed generation/ASR or remote activation evidence.

## Passive local diagnostic evidence viewer

Open `live/diagnostic_viewer.html` directly as a **local file** in installed
Edge/Chrome; no server is needed. Explicitly select one or two authorized UTF-8
JSON reports. This is separate from the active Live console: it neither connects
to gateways nor invokes Mario, models, business actions, microphone or playback.
It does not discover reports automatically. Do not import unrelated private data.

Supported existing source contracts (not a new negotiated wire schema):

- `sophon-model-diagnostic-v30`: S1 process summaries, including no-timeline cases.
- `sophon-s2-model-diagnostic-v18`: S2 process summaries and `timeline`.
- `sophon-dual-path-diagnostic-v1`: `transport_schema` on gateway results (alongside
  the actual engine schema), or frontend `schema` with relayed `events`.
  Gateway failures retaining only `transport_schema`/`transport_timeline` remain
  readable with the missing engine schema explicit. Transport summaries without
  a recorded protocol retain an **unknown** route, never a guessed one.

The ordered handshake → input/query → public call/delegation → mock execution →
result send/receipt → native attachment → answer observation → device playback
chain separates **observed as reported**, **reported negative**, **missing**, and
**conflicting/divergent** evidence. Stage buttons select supporting source events.
Missing telemetry does not establish a stall or dropped event. The source's
reported first-unverified boundary is separate from the viewer's source-local
hint. Business and speech tracks stay independent. ACK, `completed-mock`, a fact
transcript, received audio and cleanup do not qualify attachment or playback.

“Current report alignment” shows supported source versions, missing fields,
metadata type errors, source-shape deviations and unknown safe field names, never
unknown values. Validation is bounded metadata inspection, not a full private
payload validator. Malformed arrays/unsupported versions/contradictory routes are
rejected visibly. “v21 integration evidence gaps” separately attributes missing
input/turn commitment, native/public mapping, operation/revisions, output
owner/generation and consumed playback ranges to the repository's Integration
v21 §2–4 and Protocol v21 join/output/extension/acceptance sections. These are
**candidate evidence requirements**, not an existing formal JSON schema, an
implemented protocol extension, or an automatic upgrade of legacy reports.
Historical blocked text in the targets is not a verdict on later v44/v44R runs.

IDs, flags, counts and hashes remain source claims. Unknown native IDs, operation
keys, revisions and generation are not substituted with public IDs or inferred
from event order. Imports are never merged across files. Exact duplicate source
entry serializations have visible counts; conflicting identity reuse remains
visible. Original arrival indices and separate source clocks are retained.
Intervals require successful-send and ACK endpoints with matching public
identities, valid same-array elapsed seconds and matching clock metadata; real
reports without these endpoints show “unavailable”. Frontend event times are
relayed gateway-origin times, not the frontend report-duration clock. Comparison
warns on missing/mismatched fixture/contract/model/backend/build/configuration;
there is no cross-clock subtraction, fabricated percentile, factual-audio
latency or route winner.

Limits: at most **2 files**, **8 MiB each**, **4096 entries per known event array**,
**8192 combined gateway entries**, **100 source rows per array/page**. Metadata
IDs/labels are safe tokens up to 128 characters; oversized/unsafe identities are
omitted, not truncated into colliding IDs. Schema issues show at most 100 items
with an explicit remaining count. Raw ASR, proposals, arguments/results, audio,
URLs and credentials are not displayed. No external assets, persistence,
exports or page network APIs exist; CSP denies connections/media/objects/forms/
base changes. Clear releases prior data/DOM/input; new selections fence and abort
superseded FileReaders. File selection remains the user's authorization boundary.

### Focused Windows offline checks (no packages or browser installation)

Use the **exact windows-test** interpreter from the private registration; do not
replace installed control Python 3.14. The harness uses one installed isolated
headless Edge/Chrome batch, normal sandbox, task-owned fresh profile, background
network suppression and page-request interception. Only the test driver's
loopback DevTools transport listens; the viewer has no listener or transport.
Unexpected page requests, policy violations and uncaught errors fail the check.
The browser has a 50-second watchdog (below 60 seconds/invocation). The focused
run is bounded below five minutes. All generated artifacts must stay under the
local `Sophon/diagnostic-viewer` root; linked escapes are rejected. Temporary
browser profiles and the real junction-escape fixture are removed by the tests.
Set `DIAGNOSTIC_VIEWER_BROWSER` only to an already installed Edge/Chrome executable
if default discovery is unsuitable. No Node, Playwright, downloads or live proof.

From PowerShell, with `$repo` set to the checkout's absolute path:

```powershell
$binding = Get-Content "$env:LOCALAPPDATA/Sophon/python-test-session.json" -Raw | ConvertFrom-Json
$testPython = $binding.venv_python
$run = Join-Path $env:LOCALAPPDATA ("Sophon/diagnostic-viewer/manual-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $run | Out-Null
$names = 'TEMP','TMP','TMPDIR','PYTHONDONTWRITEBYTECODE','PYTHONPYCACHEPREFIX','DIAGNOSTIC_VIEWER_ARTIFACT_ROOT'
$saved = @{}
foreach ($name in $names) { $saved[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }
try {
    $env:TEMP = $run; $env:TMP = $run; $env:TMPDIR = $run
    $env:PYTHONDONTWRITEBYTECODE = '1'
    $env:PYTHONPYCACHEPREFIX = Join-Path $run 'pycache'
    $env:DIAGNOSTIC_VIEWER_ARTIFACT_ROOT = $run
    & $testPython -B -c 'import sys,platform; print(sys.executable, sys.version, platform.platform())' 2>&1 |
        Tee-Object -FilePath "$run/validation.log" -Append
    & $testPython -m unittest discover -s "$repo/live/tests" -p test_diagnostic_viewer.py -v 2>&1 |
        Tee-Object -FilePath "$run/validation.log" -Append
    $testExit = $LASTEXITCODE
    & $testPython -X "pycache_prefix=$run/pycache" -m py_compile "$repo/live/tests/test_diagnostic_viewer.py" 2>&1 |
        Tee-Object -FilePath "$run/validation.log" -Append
    $compileExit = $LASTEXITCODE
    "unittest exit=$testExit; py_compile exit=$compileExit" | Add-Content "$run/validation.log"
    if ($testExit -ne 0 -or $compileExit -ne 0) { throw 'Diagnostic viewer acceptance failed; inspect the task log.' }
} finally {
    foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name, $saved[$name], 'Process') }
}
```

The tests exercise the actual page's FileReader/parser/rendering with authored
metadata-only browser File objects, not private reports or mocked viewer logic.
Windows browser/unit/syntax success is **not** deployment activation, model
performance, native attachment, device playback or T0/T1/T2 qualification.

## v46 private two-input / closed mock diagnostic (new producer)

`mario_multiturn_process.py` is separate from the pinned one-shot S1/S2 runners.
It accepts **hello then get_car as distinct inputs in one WebSocket**, not a
concatenated file or two one-shot sessions. Import, default invocation, `--help`,
and `--config CONFIG` are offline. No provider/model is imported or loaded, no
packages/services are installed or started, and there is no business network.
Existing one-shot fixtures, admission defaults and display sections are unchanged.

The shared `sophon_live.mario_mock.MockMario` owns only fictional
`MOCK_GREETING -> MOCK_VEHICLE_QUERY` state. A valid second-input proposal drives
one internal silent V2 `script_jump`, parsed by the existing strict validator,
then atomically stores one revision/application receipt. Only one labelled
**terminal mock response** occupies the original public result slot; the jump
is never sent as a provisional terminal. Identical scoped operations reuse the
receipt; conflicts, wrong session/turn/revision, additional operations and
unauthorized/noop jumps reject. Equal words in a new utterance are not a duplicate.
The CLI reserves its report before connection and writes the stored operation
receipt after owned cleanup even when cancellation propagates; this is not
crash-durable business storage. Receipt, result delivery,
answer observation, native commitment and physical playback remain separate.

### Private audio and configuration contract

Use the parent-owned `prepare_multiturn_audio.py` converter for the selected
private originals; this runner does not decode M4A, synthesize provenance, or
mark user recordings nonsensitive. Manifest schema is
`sophon-multiturn-audio-v1`, origin `user-provided-private`, with resolved absolute
`artifact_root` and exactly ordered `hello/greeting`, `get_car/vehicle-query`
turns. Each turn has only `turn_id`, `role`, `source`, `wav`, `audio`; `source`
has basename `name`, `sha256`, `file_bytes`; `audio` must exactly equal the
existing `replay.load_wav` information including both file/PCM hashes and types.
Both WAVs must be distinct, contained mono24k PCM16 artifacts, each at most15s.
The hash-pinned converter manifest supplies original-media provenance; the runner
verifies derived WAV bytes, not a new receipt for unopened original M4As.

Private runner JSON uses schema `sophon-mario-multiturn-config-v1`. Required
fields are `protocol` (`s1` or `s2`), `ws_url`, `artifact_root`, `audio_manifest`,
`audio_manifest_sha256`, `deployment_binding`, `deployment_binding_sha256`.
Optional bounded values/defaults are `session_s=120`, `first_wait_s=30`,
`tail_s=5` (0..10 in100ms steps), `post_wait_s=40`. Unknown fields reject;
configuration/manifest/binding JSON is capped at64KiB, duplicate/nonfinite JSON
rejects. Private artifacts stay outside checkout, beneath the configured root;
linked paths/junctions and escapes reject. Binding role must be
`sophon-deployment` and its selected `realtime_ws_url`/`live_ws_url` must exactly
match `ws_url`. Only credential-free literal loopback `ws` URLs with an explicit
port and the selected protocol path are accepted. No TLS bypass, proxy,
redirect/fallback host, real Mario/Qwen endpoint or retry is supported. These
URLs are Linux-server-local, not Windows deployment addresses.

Explicit execution is `mario_multiturn_process.py --config CONFIG --run --report
NEW_PRIVATE_REPORT`. CLI execution requires Linux, and the operator owns claims
and gateway startup before any actual connection; selecting a config is not
budget authority. Reports are exclusive-create, contained and metadata-only
(schema `sophon-mario-multiturn-v1`, producer_version2). They contain hashes,
ranges, counts and fixed status codes, never raw recordings/ASR/tasks/answers.
They are **not** an existing diagnostic-viewer schema. Overall session timeout
is at most120s, with bounded sender/receiver cancellation and socket cleanup;
there are no reconnects or extra capability probes.

### Implemented S1 / opt-in internal S2 observation boundary

S1 retains its public transcription/tool config, immutable per-input VAD items,
response IDs and exact echoed continuation metadata. It waits for greeting ASR,
observed text and `response.done` before the second input. This conservative
serialized-input-window association is not native semantic commitment.

S2 public events are **unchanged**: output transcript is still only
`type/delta/start_ms/end_ms/event_id`; no response/source/capability fields or
public `response.done` were added. Instead, the actual `LiveSession` producer
optionally writes a task-private metadata journal. It records the real local
response owner and immutable source snapshot at the existing input cut, native
`done` (including observed status), successfully sent public text event IDs and
character counts, exact public ACK IDs, and local output drain at the existing
response retirement point. Failed sends are not text observations. No raw text,
audio, histories, delegated tasks or result payloads enter this journal.

The runner joins journal session/public-event IDs to the events it actually
received, and source IDs/full metadata to completed `QueryEvidence` observations.
It does not select latest ASR or infer ownership from output timestamps. Greeting
ASR/text plus native-done and local-drained witnesses are required before sending
get_car on the **same** WS. Greeting text cannot enter the business query. Delayed
empty sources are accepted only within exact owned generated-zero tail ranges;
a cut may include the previous zero tail as a prefix of the next input, but
never previous user-media samples. New text after admission still fences.

A genuine second-input delegation selects the shared mock once. Earlier output
must drain before its one labelled terminal is sent through the original
`delegation_id`. The exact `client_event_id` ACK and its public-event journal
witness are required, then a **different, post-ACK opened local response** and its
actual sent/received text are observed separately. This is a conservative
serialized **post-ACK observation, not native result attachment**. Native done,
local drain, source snapshot, ACK and physical playback are distinct; none is a
semantic-commit attestation. Cancellation, unknown/late/conflicting identities,
known noncompleted native status or missing/partial/corrupt evidence fail closed.

### Private journal configuration and operator startup

No flag means OFF: the gateway creates no journal/file/network effect for this
feature, and existing one-shot behavior is unchanged. The server owner supplies
`--observation-config OBS_CONFIG` to the **already authorized task-owned gateway
launcher**. Before any ASR/model startup, it validates this explicit private JSON
and exclusively creates the journal/header. No startup script was changed.

The observation config has exactly four keys:

```json
{
  "schema": "sophon-live-observation-config-v1",
  "artifact_root": "<resolved selected artifact root>",
  "journal_path": "<new absolute task-owned path beneath that root>",
  "task_id": "<unique bounded task identifier>"
}
```

Keep this config itself inside that root for the runner. Add only these two S2
runner config fields: `observation_config` (the absolute config path) and
`observation_config_sha256` (SHA256 of its exact bytes). Its artifact root must
exactly match the runner's selected root. Both processes must see the same
private local filesystem. The parent/operator supplies real paths, endpoint,
claims and launch arguments; these examples grant no service/model authority.

Startup order: create the contained private config; add the flag to the one
approved gateway launch; after its normal readiness, prepare/offline-validate the
pinned S2 runner config; then use its existing `--run --report NEW_REPORT` command
once within the approved budget. The journal permits one query-evidence Live
session. Realtime/S1 traffic does not consume it, so a sequential S1 then S2 can
share that authorized gateway. A new reader requires the **header only**, before
the S2 socket opens; stale journals cannot be reused, truncated or auto-reset.

Schema/producer are `sophon-live-observation-v1` / `sophon_live.gateway` version1;
runner report producer_version is2. Limits:8MiB total,4096 rows including header,
32KiB per row; config<=4KiB. Canonical absolute nonlinked paths, containment,
regular files, single links, stable file identity and append-only bytes (including
partial tails) are checked. Exclusive creation never overwrites an existing file.
Partial final rows stay pending, never become a turn boundary. Capacity exhaustion
fails rather than truncating evidence. I/O workers are joined on cancellation;
the gateway process owns the journal lifetime and the runner owns bounded polling.
The journal is not a crash-durable business transaction log.

S2 without a fresh usable pinned witness writes a `supported-gap` report, exits2
and opens **zero connections** (`s2-required-internal-witness-unavailable`). Offline
`--config` reports `runtime_supported=false` when that witness is unavailable;
it does not probe/start a service. No extra endpoint or capability probe exists.

The diagnostic remains conservative: unsupported source cuts/orderings, additional
nonempty sources, reused response IDs, dropped output, or missing text/done/drain
stay failures/pending, not synthesized finality. The existing eight-source query
limit remains. Native model/session acceptance and private-audio behavior require
the parent's selected-Linux/native checks; local fake WS success is not activation,
model quality, native attachment, factual audio or playback evidence.

### Focused preliminary and selected Linux checks

Use the exact selected Python3.12 test executable, not control Python3.14 or
plain PATH Python. Tests author independent synthetic media/interface packets;
they do not claim to reproduce the private user recordings. After the server owner selects a contained task cwd and routes HOME/temp/cache
outputs into task storage, the minimal offline commands are:

```sh
"$TEST_PYTHON" -I -B - "$SOURCE_ROOT" <<'PYTEST'
import sys, unittest
sys.path.insert(0, sys.argv[1])  # Exact trusted uploaded source root only.
suite = unittest.defaultTestLoader.loadTestsFromNames([
    'live.tests.test_mario_mock', 'live.tests.test_mario_multiturn_process',
    'live.tests.test_live_observation', 'live.tests.test_mario_multiturn_observation',
    'live.tests.test_live_query_contract'])
result = unittest.TextTestRunner(verbosity=2).run(suite)
raise SystemExit(not result.wasSuccessful())
PYTEST
"$TEST_PYTHON" -I -X "pycache_prefix=$TASK_ARTIFACT_ROOT/pycache" -m py_compile \
  "$SOURCE_ROOT/live/mario_multiturn_process.py" \
  "$SOURCE_ROOT/live/sophon_live/mario_mock.py" \
  "$SOURCE_ROOT/live/tests/test_mario_mock.py" \
  "$SOURCE_ROOT/live/tests/test_mario_multiturn_process.py" \n  "$SOURCE_ROOT/live/sophon_live/gateway.py" \n  "$SOURCE_ROOT/live/sophon_live/observation.py" \n  "$SOURCE_ROOT/live/tests/test_live_observation.py" \n  "$SOURCE_ROOT/live/tests/test_mario_multiturn_observation.py"
"$TEST_PYTHON" -I -B "$SOURCE_ROOT/live/mario_multiturn_process.py" --help
"$TEST_PYTHON" -I -B "$SOURCE_ROOT/live/mario_multiturn_process.py"
```

For Linux, the server owner resolves exact executables/roots from private
bindings and verifies containment before these commands. The isolated test
loader adds **only the trusted source root**; no installed environment is changed. Windows fake-peer/unit/
syntax success is supplementary only. Selected Linux checks and actual native
S1/S2 sessions, source activation, private-audio ASR content, native attachment,
semantic finality and playback remain unverified by this implementation.

Programmatic ownership is explicit: `Config.from_file(path).prepare()` performs
bounded synchronous pin/manifest/WAV validation and returns `PreparedRun`.
`await run(prepared, event_observer=...)` owns only the bounded async transport
and its tasks, checking in-memory PCM/budget bounds before opening. The observer
receives safe stage metadata (`ready`, `event`, `mock-applied`, `closed`); the
closed snapshot contains metadata-only outcome/receipt fields. Synchronous
`execute(config, report_path, event_observer=...)` reserves the report, prepares
input outside the event loop, owns `asyncio.run`, then persists the closed
snapshot even when cancellation propagates. It is not callable from an already
running event loop; async callers use `run` and own their persistence boundary.

### Opt-in pending MOCK lifetime and independent filler (offline v21 batch)

The two-input diagnostic accepts the optional private config key
`"pending_mock": true` (strict boolean; default `false`). This composes
`sophon_live.mario_pending.PendingMockOperation` with the **same** `MockMario`,
input guards, S1 serializer and S2 QueryEvidence/private-witness joins. It does
not change `MarioRuntime.handle`'s valid-request replacement/cancellation
contract, one-shot clients, gateway events, or the v46 default route. Default
multi-turn reports remain producer_version2; opted-in reports use
`producer=mario_multiturn_process`, producer_version3, and add the metadata-only
`pending_operation` snapshot (`sophon-mario-pending-v1`, producer
`sophon_live.mario_pending` version1). The passive viewer is unchanged.

One session admits at most one operation, identified by its immutable admission:
session, input hash/source IDs, generation, operation/public owner, original
query, delegated task and expected script revision. Identical admission retries
reuse that operation; identical words under a new operation ID do **not** dedupe.
The shared strict mock validator is reused before dispatch and by atomic
execution. The synchronous closed script jump stores one immutable receipt;
speech invalidation cannot roll it back. This remains in-memory mock exactly-once
application, not durable/provider exactly-once execution or restart recovery.

Operation outcome and speech eligibility are independent. `user_speaking`
provisionally yields speech and retires current delivery tokens, not business
work. Only an explicitly injected trusted `Disposition` can establish verified
backchannel, committed correction, audio cancellation or business-cancellation
intent. No words, filenames, ASR fragments or audio-energy measurements classify
intent: even a single “嗯” can be a business confirmation. Unknown intent holds
speech. Verified backchannel can restore still-relevant pending work; correction
before dispatch executes nothing, and correction after dispatch/commit prevents
old delivery without inventing cancellation or losing the receipt. Audio cancel
never becomes business cancel. Business cancel is intent, not a provider receipt;
an already dispatched closed mock can still finish. Pending/unknown/cancel intent
never produces a fabricated terminal result.

Dispatch arms exactly one monotonic timer for `t + 0.600` seconds. Expiry checks
pending/nonterminal outcome, current admitted input/output context, revision,
deadline, speech eligibility and an independent qualified sink. Early terminal
cancels it. Provisional speech before expiry does not shift/rearm that deadline;
verified backchannel may regain eligibility before the original expiry. A timer
that expires while speech is held does not release later or rearm on resume.
Filler and terminal have separate session-scoped delivery IDs/audio generations.
Filler is flushed at mock commit, before terminal handoff, on user speech,
correction/audio cancellation and close; late callbacks/ACKs cannot resurrect a
retired lease. In-flight terminal callbacks are fenced, cancelled and joined on
speech interruption or close, with no blind resend after a partial handoff.

There is **no native speech sink** in this batch. Only explicitly injected
`ClosedSpeechSink` instances simulate an independent audible owner; they emit no
text/audio/network messages. Without that qualified closed capability, expiry
reports `filler=unavailable` and does not use `response.say`, cached/private audio,
`function_call_output`, commentary or another primary result slot as fallback.
Only the strict terminal receipt can use the original S1 call ID (with exact
metadata continuation) or original S2 delegation (with exact ACK/private witness).
Transport handoff, ACK, separate output text, native attachment, semantic commit
and device playback remain different claims.

#### Injection and operator handoff

Prepare/pin inputs with the existing `Config.from_file(...).prepare()` boundary.
The explicit synthetic injection seam is:

```python
await run(prepared, pending_hooks=PendingHooks(
    work=delayed_closed_mock, clock=controlled_monotonic_clock,
    speech_sink=closed_fake_sink, on_stage=trusted_synthetic_stage))
```

`prepared.config.pending_mock` must be true before injection, or the call is
rejected before opening a connection. `PendingHooks` is programmatic only: no
callback, disposition, source-guard bypass or inferred semantic intent can be
specified in JSON/wire text. `work(admission, commit)` is async and can coordinate
synthetic gates, but `commit()` applies only the admitted closed mock and returns
its immutable receipt. Returning `None`, a conflicting/foreign result or raising
does not manufacture a native terminal. Stages `admitted`, `dispatched` and
`terminal` run in the diagnostic owner while its receiver continues; trusted
synthetic stages can call `await owner.user_speaking(owner.admission)` and
`await owner.finalize(token, Disposition.BACKCHANNEL)` (or another explicit enum).
Injected callbacks must not launch unowned tasks. Delayed fake speech callbacks
must check their supplied eligibility predicate at their simulated effect
boundary; their return/ACK never grants speech rights.

Reports label supplied hooks `synthetic_injection=true` and
`disposition_source=explicit-synthetic-injection`; absence is `false`/`none`.
The existing two-input source restrictions remain: this seam is not a third-turn
client or a real native intent/VAD attachment. With no hooks, opt-in uses the
normal immediate closed mock and no independent speech capability. Synchronous
`execute(..., pending_hooks=...)` also supports the seam, persists only the closed
metadata snapshot, and propagates cancellation after joined cleanup. CLI remains
`--config ...` / offline by default; `--run` retains all existing Linux, private
artifact, loopback, witness and external authorization requirements. This feature
is not permission to start a service or spend a native/model-session allowance.

Distinct non-roundtrip statuses are `mock-not-started`, `held-mock-operation`
(unknown/unverified terminal; original slot unresolved), and `held-mock-delivery`
(known receipt but no eligible terminal handoff). `business_outcome`, immutable
receipt metadata, finalized disposition, pre-close speech decision, terminal
handoff decision and cleanup status remain separately visible. A cancelled run
can retain a committed receipt with zero terminal writes. No native business
failure/cancellation is synthesized to make these reports look complete.

The owner retains and joins work, timer, retirement and terminal tasks. Close
fences before cancellation and drains even if its caller is cancelled again.
There is no safe forced termination of an indefinitely uncooperative injected
callback: callbacks must eventually complete after cancellation. The outer
session/transport budgets remain bounded, but are not a claim that arbitrary
Python callback effects can be killed at a deadline.

Focused offline additions are `live.tests.test_mario_pending` and
`live.tests.test_mario_pending_process`; retain the existing runtime/mock,
multi-turn, observation and query regressions above. Synthetic tests use gates
and a controlled monotonic clock (including both exact-deadline orderings), real
loopback fake peers, actual S1 parser/serializer and actual S2 producer journal.
They verify zero interim slot writes, one application/eligible terminal, speech
flush/hold/resume, foreign/conflicting/duplicate events, disconnect and joined
cancellation. They prove no real native say/stop, model attachment, history/KV,
player consumption, GPU performance or device behavior. Selected-Linux execution
and exact source synchronization remain the server owner's separate acceptance.

## Normal S2 page: negotiated render evidence

The existing `/` / `/index.html` client still speaks Live events over
`/v1/live/sessions`. It requests `session.playback_evidence =
"playback_evidence_v1"`; the server echoes that string in `session.started`.
This is independent of the input-ASR `query_evidence_v1` capability. Omitted
capability preserves legacy anonymous, continuous 100 ms output, including its
existing mixing/padding. Unknown versions are rejected. The normal page disables
anonymous output and visibly labels the limitation if the echo is missing; it
does not invent generation boundaries from silence, transcripts or commentary.

All new output/control events carry a `playback` object with `version`,
`session_id`, `delivery_id`, `audio_generation_id`. Both IDs are unique within
the session, including replays. Their sample namespace is **transmitted mono
PCM16LE**, after gateway resampling, not native model PCM or wall time.

- `session.output_audio.started` adds `format: "pcm16le"`, `rate` (16000 or
  24000), `start_sample: 0`, `deadline_ms: 120000`,
  `reorder_timeout_ms: 1000`. Replay additionally supplies `replay_of` with the
  original `delivery_id` and `audio_generation_id` (same session).
- `session.output_audio.delta` retains canonical base64 `delta` and adds
  zero-based `sequence`, `start_sample`, `end_sample`, `format`, `rate` in
  `playback`. Ranges are half-open and exact for the decoded bytes. Negotiated
  chunks never mix owners and contain **no synthetic padding/idle silence**.
  Genuine generated silence is still source PCM, not an interruption signal.
- `session.output_audio.done` supplies `end_sample`: natural generation ended,
  but queued tails must still render. Scoped `.stop` / `.discard` instead carry
  `control_id` and revoke that owner's unplayed output. Retired owner tombstones
  remain until session close; delayed native chunks cannot recreate them.
  Scoped native completion/cancellation before the first text/audio also retains
  a terminal-only native-ID tombstone, without creating a public generation.
  Existing natural-completion owners still drain their already-queued tails.
- The page's output worklet maps render frames to source coordinates using
  integer phase / sample-hold resampling. Only fully traversed source samples
  advance the contiguous prefix. Underrun, queueing, elapsed time and done do
  not advance consumption. Capture continues independently during output stop.
- `session.playback.report` carries identity, `report_id`, cumulative
  `start_sample` / `end_sample`, and `status`: `rendering`, `complete`,
  `stopped`, `discarded`, `gap`, `deadline`, or `disconnected`. Targeted stopped /
  discarded reports bind `control_id`. Repeated reports are idempotent;
  conflicting IDs, regressing prefixes, gaps and unsent coordinates are rejected.
  `session.playback.ack` echoes these fields with
  `meaning: "recorded-client-render-only"`. It records a client assertion,
  **not** physical playback, native truncation or semantic commitment.
- `session.playback.stop` / `.discard` request scoped controls. The page flushes
  locally immediately, before waiting for the server echo. A separate
  `session.playback.control_ack` binds `control_id` to its final `report_id`,
  with `outcome: "flushed"` or `"already-retired"`. The server replies
  `session.playback.control_acknowledged`, with
  `meaning: "recorded-client-render-control-only"`. Old/duplicate controls do
  not rewrite consumption or clear a new owner.
- `session.playback.replay` references a closed source identity. The server
  re-delivers only its retained **transmitted** PCM under new delivery/generation
  IDs and explicit `replay_of`; it does not run a tool/business operation again.
  Reports, controls and metrics remain separate. No business receipt or native
  history binding is fabricated by this audio-only gateway. The synthetic test
  history owner maps replay to one canonical content turn and retains one
  immutable business receipt; this is a seam test, not a native implementation.

Limits are session-scoped: 256 owners/terminal-only native tombstones combined,
16 MiB total accepted/archived PCM, 4096 chunks/reports per owner, 32 controls
and a 32-sequence reorder window. Lifetime records are never evicted; exhaustion
blocks new output IDs until reconnect, including terminal IDs that could not fit.
Of the 4096 report slots, progress may use at most 4095: one is reserved for the
immutable terminal prefix, which all control receipts reference without extra
report slots. The worklet reports progress no faster than every 50 ms of device
render frames, independent of device rate (at most 2400 progress reports within
the 120 s deadline, plus one terminal report). This cadence changes no source
consumption, rate mapping or stop/flush semantics.
A missing range gets at most 1000 ms; a generation gets 120 s from start receipt.
Only contiguous accepted PCM reaches the worklet. Stop/discard/gap/deadline
flush decoded and render queues; metadata tombstones prevent resurrection.
Replay archives are separately bounded server storage, never active render queues.
Native events without an explicit output owner fail closed in this opt-in path.
In particular the existing adapter's unscoped `audio.cancelled` cannot honestly
identify a target: the gateway reports `unscoped_native_cancel`, rather than
misapplying an old cancellation to a new delivery. Scoped page controls and
provisional gateway-VAD audio stops remain available; neither is business intent.
Native target qualification remains a later integration requirement.

The page fences socket, startup, capture, output callbacks and demo-backend work
by session lease. Backend fetches abort on close and have a 10 s deadline;
owned delay timers are cancelled. Output shutdown awaits its worklet barrier
with a 500 ms cleanup bound, then closes/disconnects the owned context. A timeout
is not consumption proof. No native history/KV or physical-device claim follows.

Offline checks use the exact configured Windows-test Python (3.12.16), with no
browser/dependency install. `test_live_playback_browser` reuses the existing
bounded installed Edge/Chrome debugging harness and executes the actual page,
player and output worklet with synthetic WebSocket/capture/backend/render
boundaries. Its eight groups cover packet gaps/conflicts, retirement, zero
consumption, exact prefix/flush, replay/history separation, joined cleanup and
90 s of 96 kHz output in ordinary 128-frame render quanta. The sustained trace's
reports pass through the actual Python ledger, including its exact final prefix;
no wall-time-derived consumption or physical-device claim is involved.
An actual Python gateway trace is fed through the page, and returned reports
are validated by the real producer ledger. Private bounded results and owned
browser artifacts use `%LOCALAPPDATA%/Sophon/phase4`; temporary browser profiles
are removed. No microphone hardware, model or native service is used.

```powershell
& $TestPython -B -m unittest live.tests.test_live_playback
& $TestPython -B -m unittest live.tests.test_live_playback_browser
```

Windows browser render simulations are not Linux activation, DAC/acoustic
playback, native sample/text alignment, consumed-only native history or KV
invalidation/rebuild evidence. Actual device and native follow-up qualification
remain Phase 5 work; the passive diagnostic viewer is unchanged.

Existing output transcripts remain send-timed display text, not exact PCM/text
alignment and not heard-history authority. Render reports never derive text
prefixes from their timestamps or character counts. Tests supply their own
explicit synthetic sample/text spans; missing/partial spans remain unknown.


### Scoped native audio-cancel projection (offline-qualified)

The adapter preserves a bounded response identity only when `audio.cancelled`
actually supplies `response_id` or `response.id`. The negotiated Live playback
path stops only that delivery, retains terminal-only tombstones, and never
attributes a missing/malformed native target to the latest response. Unscoped
cancellation remains explicitly unsupported in this path; legacy clients retain
their existing behavior. This is local output fencing, not proof of native stop,
drain, physical playback, business cancellation, or consumed-only native KV.
Focused synthetic regressions are in `tests/test_live_cancel_scope.py`.

### Strict direct-input cancel and fresh-owner handover (offline-qualified)

On `response.cancel`, the strict direct-input gateway fences delivery before
transport awaits, closes any active VAD segment and discards the old input tail.
The adapter serializes supported Native `input.cancel` before a metadata-only
`input_item_id: null` update. Its exact metadata receipt is an ordered-dispatch
barrier, not a separate cancellation-success receipt. Rejection, timeout or
caller cancellation fails closed; no new PCM is sent under unconfirmed ownership.

The next input needs a genuine VAD `speech_started`, a fresh input item and its
own matching Native ownership ACK. Receive-generation snapshots and alias
retirement prevent queued old output from acquiring that new generation. Native
projection separately checks the request's frozen input owner before framework
alias allocation; an alias or the latest gateway input is not source-owner proof.
No artificial endpoint-silence wait is added to the driver.

Focused regressions are `tests/test_cancel_input_lifecycle.py` and
`tests/test_cancel_native_projection.py`. Their stateful framework substitute is
not deployment activation, measured latency, complete four-hop correlation,
Native GPU stop/drain, heard-history correctness or physical playback proof.
`native_stop` remains unsupported; real Stage0 completion and capture persistence
must still be observed separately.

### Explicit closed Mario reference diagnostic

`mario_closed_process.py` is an offline-by-default diagnostic caller, not the
normal gateway's Mario provider and not a production Mario application. With the
selected interpreter in `PY`, its configuration shape can be inspected without
reference imports or network access:

```bash
"$PY" -I -B mario_closed_process.py --example-config
```

Explicit execution requires `--run --config "$PRIVATE_CONFIG" --request
"$PRIVATE_REQUEST"`. Configuration/request JSON and selected reference/planner
bindings remain outside the checkout, with all generated files in the configured
artifact root. `source_kind=reference` uses reviewed pinned Mario state/loader/
prompt bytes in an owned worker; scripts and templates are synthetic closed
fixtures. No observer, TTS, skills, persistence manager or real provider effect is
started. This is not an arbitrary-Python sandbox.

The new explicit config selects `mario_mode=real` or `mock`; real mode uses the
private selected planner service and never retries or silently falls back.
Forced mock removes `planner_binding_file` and supplies a strict V2 `mock_reply`.
Neither import, help, default invocation nor example generation sends a request.
Caller approval and a retained cross-run request allowance are still required;
per-harness limits do not reset an exhausted or stopped qualification.

Metadata-only receipts include a bounded `planner_diagnostic` snapshot (stage,
HTTP status, categorical content type, response length and allowlisted finish
reason where observed). Exceptions during HTTP POST/response handling also record
one fixed `failure_category`: `timeout`, `cancelled`, `tls_error`,
`connection_error`, `payload_error`, `client_error` or `unexpected_error`.
Timeouts from the operation deadline are distinguished from caller cancellation;
worker preparation and reply-validation errors are not labelled as HTTP failures.
These buckets identify the observed exception family, not a root cause or proof
of server receipt/model execution. HTTP rejections retain their stage/status
without a failure category. No prompt, completion, exception message/class name,
URL, raw error or transcript is included. Status, attempt counts, no-retry/no-fallback
behavior and cleanup are unchanged. An old receipt without those fields cannot
retrospectively establish why it was rejected or unknown. Lifetime deduplication
is not durable recovery or provider exactly-once
proof. This caller does not activate the public S1/S2 delegation path, native
speech, physical playback or consumed-only native history/KV reconciliation.

## S1 application routes and Windows Chrome client

The normal `sophon_live/static/index.html` page now has three explicit choices:

- **s1_b**: Sophon's native Thinker calls `switch_script` / `mario_skill` directly.
  Deterministic code owns script state and the synthetic read-only skill; this
  route makes **no separate Mario planner request**.
- **s1_a**: Sophon calls `mario_request`; a separate explicitly selected Mario
  planner returns strict FINAL / SWITCH / SKILL intents. The same deterministic
  state/authorization/receipt owner applies them, then returns a final result to
  Sophon. At most three planning steps and two actions per input, no retry or
  fallback. Existing Mario V2/closed-diagnostic semantics are unchanged.
- **S2 legacy demo**: the existing Live demonstration branch, unchanged by
  selecting either S1 strategy. Route choice is locked until disconnect.

The source is adapted from the `s2s_sophon` direct-tool strategy, not a copy of
its browser protocol, external vehicle/staff/robot adapters or private scripts.
Both S1 routes initially use fictional Script_1/Script_4 and DEMO_CAR facts (four
seats), not real inventory/actions. Reconnect starts a fresh in-memory script
session. Durable/provider exactly-once recovery is not implemented.

### Server-side application owner

`live/s1_app.py --config /absolute/private/application.json` is an explicit
loopback application relay over an existing loopback S1 gateway. Import/help
never opens a model/native connection. The gateway still owns native transport,
ASR/grounding and native call/result mapping; the application owns scripts,
planning and execution. Browser JavaScript never receives private model URLs,
credentials or planner bindings and cannot replace application tool/policy
instructions or forge function-call outputs.

Configuration is strict JSON outside the checkout, using ApplicationConfig's
fields: `upstream_url`, `allowed_origins`, optional loopback `host`/`port`,
`session_timeout_s`, `session_limit`, `service_lifetime_s`, optional `ui_mode`
(`debug` by default, CLI `--mode` override), and optional
`planner_binding_file`, `mario_request_limit`, `mario_grant_id`,
`mario_ledger_file`, `artifact_root`. Supply actual selected values privately;
there is no checked-in connection configuration. Default manual limits are one
concurrent session, two total sessions, five minutes per session and thirty
minutes per service instance. Exceeding a limit rejects, never auto-restarts.

The upstream must actually run with `SOPHON_LIVE_BACKEND` empty/unset and
`SOPHON_LIVE_MARIO=0`; `SOPHON_LIVE_BACKEND=0` incorrectly enables BackOffice.
For the Chinese client, select `SOPHON_LIVE_LANG=zh` explicitly rather than
relying on language inference from mixed-language script instructions. Do not
run `start_live.sh` unchanged to deploy this: it can inspect/stop another PID,
uses wildcard defaults and loads ASR. Activation must use the selected existing
native/bridge resources and an explicitly authorized task-owned gateway/ASR
startup, not restart the native or Mario model service.

Separate Mario inference defaults **OFF** (`mario_request_limit=0`), so s1_a is
rejected before a browser/native session when no new allowance exists. Enabling
it requires an explicit finite new grant, a private selected `mario-planner`
binding and a contained new grant ledger. The persisted attempted count survives
restart; concurrent/stale ledger locks reject rather than reset automatically.
This is not the exhausted historical two-attempt qualification ledger. No
assistant or human allowance is renewed just by selecting the route. No model
metadata request, redirection, automatic retry, model discovery or fallback.

Native instructions and tool schemas remain immutable on both S1 routes.
Only initial/browser configuration waits for `session.updated`; tool results do
not send a mid-result `session.update` or await a configuration ACK. Each exact
`function_call_output` carries the authoritative result/context before one
standard continuation, and its matching created-item receipt proves only gateway
acceptance. Outcome-unknown/stale results are withheld, not interpreted as success
or rollback. Queued superseded calls are retired before execution; already-started
effects are not inferred cancelled or rolled back.

A `mario_skill` proposal rejected with `unauthorized_skill` in Script_1 keeps
`sophon.s1.result.v1`, `status=rejected` and the original error string. Its
additive `recovery` is a detached trusted-state snapshot: `current_script=Script_1`,
`required_script=Script_4`, and `next_action={"name":"switch_script","arguments":
{"target_script":"Script_4"}}`. This is guidance only, never an automatic switch
or an additional allowed transition. Successful result envelopes are unchanged.

The gateway starts its 2500.000ms original-input ASR/readiness wait only after that
input's endpoint. Readiness includes successful transcript publication when
configured. A natural restart retains prior read-only ASR but fences the old
proposal; no newer transcript is borrowed. The existing 15-second total proposal
work cap also bounds a stuck endpoint. Deadline notices are fixed, best-effort
writes with at most one additional second for cleanup, never a new work budget.

Opt-in `diagnostics_file` under private `artifact_root` now produces
`sophon.s1.application-observation.v3`, not a reinterpretation of historical
v1/v2. Every envelope adds nullable `failure_category`. `session_failure` is emitted
once at first recognition, with that non-null bounded category and otherwise
null operation/result/context fields; `application_session_closed` retains it.
Other events have a null category. Categories are centrally defined in
`sophon_live/s1_failures.py`; raw errors, URLs, transcripts and native identities
are not inferred or copied. Existing process-monotonic milliseconds/UTC clock
metadata, explicitly unknown native IDs and incomplete-trace markers remain.
A clean browser stop can remain diagnostically complete; premature upstream EOF,
abnormal client disconnect, deadline, rejection and cancellation cannot. HTTP
admission denials allocate no diagnostic session/native ID; local allowance
denials expose only fixed `X-Sophon-Failure-Category` metadata. Disabled diagnostics
still acquire no writer. Exact receipts, writer limits and reserved terminals are
unchanged. Source/offline evidence is not runtime activation or answer quality.

### Windows Chrome manual testing

The **browser, microphone and speaker are on Windows**; the gateway, script
execution and models remain on Linux. Use the current private deployment handoff
for the selected, explicitly authorized localhost-only SSH forward or owned
HTTPS/WSS reverse proxy; do not assume either is running. The application,
gateway and model endpoints remain server-local. Open the selected browser
origin's `/index.html?route=s1_b&mode=debug` for ordinary manual testing;
explicit release/demo uses `/index.html?route=s1_b&mode=release`. Preserve same-origin static assets,
`/s1-capabilities` and WebSocket Upgrade routing for `/v1/realtime`. Select an
actually available loopback application port rather than assuming its default
is free. Configure the exact browser origin in `allowed_origins`. An ingress
must preserve authentication; if backend bearer keys are enabled, provide the
authorized proxy credential mapping, not a browser URL token.

A public-IP HTTP page may load but is not normally a Chrome microphone secure
context. Direct access requires an actually trusted HTTPS certificate covering
the selected hostname or IP; a server listener or development metadata TLS
exception is not that proof. Do not weaken browser trust, origin or authentication
controls. An explicitly authorized localhost-only SSH forward provides a local
microphone secure context without granting public ingress changes. Do not open the file
with `file://`, expose model ports, replace unowned listeners or assume an ingress
exists. Use the private deployment handoff for actual ports/resources/lifetime;
no machine-specific connection values are stored here.

After the operator has actually activated and verified the served source:

1. Select **s1_b**, click Start and allow Chrome's microphone. Say "你好";
   expect an ordinary answer and no business tool execution.
2. Say "请进入演示车辆查询流程，查一下演示车辆有几个座位。" Expect an
   internal switch/query and an answer explicitly identifying the fictional
   four-seat example. No real vehicle query or device action occurs.
3. Test local Stop/Discard and end the conversation. Native stop/history and
   physical device stop remain unqualified; local flush alone is not proof.
4. Only if the new Mario allowance is enabled, choose **s1_a** in a new clean
   session and repeat the same two inputs. Otherwise its disabled/error state is
   intentional—do not claim the route has passed or silently substitute a mock.

The normal `index.html` page is a required test and diagnostic surface, not
just a static readiness check. Its **S1 recent-connection observations** show the
latest session, input, transcription, tool-proposal, reply, audio-transport,
local-render and error observation in eight fixed slots. Input/call/response IDs
are copied only from bounded valid event IDs; payload text and arguments are not
copied into this view. An empty transcript is not labelled usable query evidence.
In release, the INPUT-ASR slot/captions are intentionally disabled, not evidence
of missing backend ASR; all non-ASR observations remain. Ordinary diagnostic
checks use explicit debug. S1 mode hides the unrelated S2 weather/device instructions.

These slots are not a correlated business timeline: different rows can belong
to different inputs/responses, and an absent event does not prove nothing
happened. Tool proposal does not prove guard acceptance or execution; generation
completion does not prove audio playback. Guard decisions, script/skill results,
native continuation acceptance and native history remain unknown without
matching server evidence. Connection replacement clears the view, and retired
callbacks cannot update it. Controlled-browser tests exercise this actual page;
they do not replace the authorized native/manual voice checks above.

S1 uses real Realtime `session.update`, `input_audio_buffer.append` and
response/audio events, not S2 messages with a changed URL. The existing worklet
provides explicitly **client-local** S1 render evidence; it does not fabricate
server capability negotiation and sends no S2 playback reports upstream. S1
Replay is disabled. Missing native turn/generation/release mappings are marked
unknown/incomplete; physical playback and consumed-only native history/KV are
not established. New trace output uses monotonic millisecond clock domains and
UTC only for human correlation; audio positions remain integer samples with
explicit rates. A browser-received render report is not a first-render timestamp
or cross-clock latency. Use nonsensitive fictional speech during qualification.
