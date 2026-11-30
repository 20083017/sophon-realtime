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
cd ../live && BUILD=tag PORT=8000 LIVE_PORT=8780 bash start_live.sh
```

GPT-Live clients connect to `ws://HOST:8780/v1/live/sessions`; `http://HOST:8780/` is a browser test page (microphone, delegation cards, a demo backend and the protocol event log). Stop with `LIVE_PORT=8780 bash stop_live.sh`.

The gateway loads a small ASR model for the user transcript (`Qwen/Qwen3-ASR-0.6B-hf`, about 2 GB of GPU memory). In mainland China, download it from ModelScope first: `modelscope download --model Qwen/Qwen3-ASR-0.6B-hf --local_dir ./asr`, then `SOPHON_LIVE_ASR=./asr bash start_live.sh`.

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
