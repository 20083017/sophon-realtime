# Mario text runtime and isolated development integration

`live/sophon_live/mario_runtime.py` is a stdlib-only, transport-neutral **text**
runtime. Importing it does not import the gateway, Mario or models, start tasks,
or open connections. The gateway remains default OFF. Its explicit isolated-development adapter can
construct this runtime with the real Mario business library; there is no fake
production provider or implicit model/service startup.
Deterministic providers live only in the test files under `live/tests/`.

## Explicit Python injection

From the repository root, the import is `live.sophon_live.mario_runtime` (or
`sophon_live.mario_runtime` when `live/` is already on the caller's import path).
The caller supplies both async callables; the module supplies neither one.
This single-delegation example does not run on import or connect anything.

```python
from live.sophon_live.mario_runtime import (
    BusinessCallable, EventCallback, MarioRuntime,
)

async def one_synthetic_session(
    session_id: str,
    turn_id: str,
    event: dict[str, object],
    business: BusinessCallable,
    emit: EventCallback,
) -> None:
    runtime = MarioRuntime(session_id, business, emit)
    try:
        await runtime.handle(event, turn_id=turn_id)
    finally:
        await runtime.close()
```

Use one runtime per session on one asyncio event loop. Reuse it for that session's
later delegations; concurrent `handle` calls implement replacement, not a queue
of business responses. The caller owns and must await/cancel its `handle` tasks,
and must `await runtime.close()` on disconnect. Do not call lifecycle methods
from the runtime's own business/callback task; this raises a fixed `RuntimeError`
instead of deadlocking. Different runtimes share no registry or lifecycle state.

`business(request)` receives a frozen `MarioRequest` with `session_id`, `turn_id`,
`delegation_id`, monotonic `generation` (first accepted request is 1), and `task`.
Session ID comes from construction, turn ID from the Python argument, delegation
ID/task from the event. Generation is assigned locally, never a public field.
The business callable returns a **nonblank string**, not a Mario result object.
There is no authoritative native turn-commit/readiness signal in this interface.

Synthetic input and exact callback output (no added IDs/timestamps/receipts) are

```json
{"type":"session.delegation.created","offset_ms":0,"delegation":{"id":"item_test","type":"delegation","target":"client","task":"SYNTHETIC_TEST_ONLY"}}
```

```json
{"type":"session.commentary.append","delegation_id":"item_test","content":"SYNTHETIC_TEST_ONLY"}
```

Only consumed fields are validated. `offset_ms` and extra metadata are ignored,
not forwarded. IDs must be nonempty strings without whitespace or ASCII control
characters; task/result must be nonblank strings. Text is preserved, not coerced,
trimmed, normalized or parsed. No provider is called for malformed input.

## Errors and cancellation

- Invalid session ID: fixed `ValueError` at construction; noncallable injections
  or omitted required Python arguments: `TypeError`.
- Malformed event/turn/delegation/task or unusable business result: callback error
  with `invalid_value`; unsupported nonblank event type: `invalid_request_error`.
- Provider exception: exactly `{"type":"error","error":{"code":"server_error","message":"Business callable failed."}}`.
  Messages are fixed/bounded; exception/input contents are not echoed or logged.
- Callback failures propagate to the Python caller without retry, conversion to
  a provider error, or a second event: the callback may already have sent data.
  `CancelledError` is never converted to an error event.

A valid replacement invalidates the old frozen request/generation **before**
cancelling, and awaits its cleanup before starting another provider. A final
identity/generation/closed fence immediately precedes callback handoff; delayed
success/error, even after suppressed cancellation, cannot pass that fence.
Caller cancellation also invalidates then cancels/drains owned work before it
propagates. A superseded caller may get `CancelledError`, or return `None` if its
provider suppressed cancellation; neither outcome certifies delivery.

`close()` invalidates first, cancels/awaits owned work, releases callable/request/
task references and is idempotent. New handles then raise `RuntimeError`.
Cancellation during cleanup propagates after cleanup; cancellation while waiting
to acquire the lifecycle lock has not applied that operation. Callables must
cooperate with cancellation and finish cleanup: there is no forced termination
or hard timeout for arbitrarily uncooperative code. A timeout cancelling a caller
can therefore take longer than its deadline while cooperative cleanup finishes.

Rejected input does not replace valid active work. Its error callback is awaited
directly in the **caller** coroutine, not a new owned background task; the caller
must finish/cancel it even if the runtime closes after that error handoff.

## What this does not prove

A generated result is not callback handoff; handoff/completion is not transport
**sent**, and sent is not **played**. Once handed off, an event cannot be retracted
by this runtime. No fake receipts/history are produced. Existing gateway
`session.commentary.appended` is not a playback acknowledgment; an unknown
commentary delegation ID can currently acknowledge/no-op. See
[`sophon_live/gateway.py`](sophon_live/gateway.py) and [`README.md`](README.md).
Commentary is tool-result context which the model rephrases, **not exact speech**,
an exclusive output gate or native turn authority. These tests use callbacks,
not gateway dispatch, a live socket, audio or actual playback.

The standalone runtime still treats arbitrary JSON strings as opaque text; its
inert test provider does not apply actions or certify model results. Only the
explicit isolated adapter below adds real model transport, strict validation,
Mario prompt/state authority and validated internal script jumps. Neither path
initializes Skill Engine, Mario TTS, `/ws/mario`, BackOffice or robot/cloud tools.
No UID-priority or heard-history timing claims are made here.

## Strict completed-reply boundary

[`sophon_live/mario_reply.py`](sophon_live/mario_reply.py) adds the pure,
stdlib-only `parse_mario_reply` function. It does not change `MarioRuntime` or
construct a model client. The caller supplies completed content, its actual
`finish_reason`, allowed script IDs and the current script. API envelopes, SSE
chunks, reasoning prose, Markdown fences and recovered JSON fragments are not
accepted. Only `finish_reason="stop"` is supported; parseable `length` output is
still rejected. Never manufacture a completion reason to make validation pass.

This initial bounded contract requires exactly `response` (nonblank string)
and `actions` (zero or one item). It rejects duplicate keys at every depth,
nonfinite constants, extra fields, invalid Unicode and malformed/truncated JSON.
The sole action form is `{"skill":"script_jump","params":{"target_script":"..."}}`,
with its target in the caller-provided IDs. Unknown/external actions reject while
Skill Engine is excluded; they are not silently reported successful. Action-only
or multi-action replies are outside this version, not repaired or executed.

Results are frozen `MarioReply` / `ScriptJump` metadata. Each jump records
`source_script`, `target_script`, and `is_noop` for a same-script target. No state
changes, compression, dispatch or success receipt occurs, even when generated
response text claims a transition happened. Mario retains future state authority.
Errors are fixed `MarioReplyError` messages without raw payload or decoder details.
Text, sound tags, whitespace and Unicode bytes are preserved without normalization.

An inert synthetic callable can explicitly validate before returning text to the
unchanged runtime; it is not an installed provider or a real inference wrapper:

```python
from live.sophon_live.mario_reply import parse_mario_reply

async def synthetic_validated_business(request):
    reply = parse_mario_reply(
        '{"response":"SYNTHETIC_OK","actions":[]}',
        finish_reason="stop",
        allowed_scripts={"Script_1", "Script_4"},
        current_script="Script_1",
    )
    return reply.response
```

Only validated response text is returned here; real handling of action metadata
is performed only by the explicit isolated development integration below. A parser failure propagates to
the existing runtime's fixed provider-error envelope, never commentary success.
Validation does not prove semantic correctness, action application or playback.

## Protocol fixture boundaries

The new tests contain inert fixtures, not new transport implementations:

| Surface | Request/event shape | Audio distinction |
| --- | --- | --- |
| Native Tag/Flash Realtime | `session.update`, `input_audio_buffer.append` | Existing adapter sends base64 `pcm_f32le` at 16000 Hz |
| Live GPT gateway | `session.start`, `session.input_audio.append` | PCM16; 16000 Hz in these fixtures |
| Native HTTP | `POST /v1/chat/completions`, `modalities:["text","audio"]`, user `input_audio` plus the audio marker | Base64 WAV input; SSE audio chunks are WAV at 24000 Hz |

See [Tag API notes](../tag/README.md#api-notes), [Flash API](../flash/README.md#api),
[`adapters.py`](sophon_live/adapters.py), and the existing profile
[`client_example.py`](../tag/client_example.py) for the grounded shapes. The HTTP
client loads its profile's `config/system_prompt.json` and includes the text
marker `<|audio|>` in user content. It performs requests and
writes audio at module level, so do not import it or use `--help` as offline
validation. Tag documents stripped sound tags in HTTP text; Flash retains them.
The reply parser preserves whichever text it receives, rather than stripping tags.

Transport envelopes/SSE are rejected as Mario reply content. Fixtures distinguish
formats but do not prove either native backend, endpoint aliases, deployment or
full duplex. Native live tests still require an explicitly selected native base
URL/backend, scoped authentication/TLS handling and authorized audio input.
No private endpoint is derived from the Live URL, and no previous TLS exception
is made a default. No model, audio, Skill Engine or service request runs here.

## Offline checks

From the repository root, using the available local Python without extra packages

```sh
python -m unittest discover -s live/tests -p 'test_mario_runtime.py'
python -m unittest discover -s live/tests -p 'test_mario_reply.py'
python -m py_compile live/sophon_live/mario_runtime.py live/tests/test_mario_runtime.py
python -m py_compile live/sophon_live/mario_reply.py live/tests/test_mario_reply.py
```

The code uses Python >=3.10 syntax/APIs (current plugin installers select 3.12).
Local Windows Python 3.14 checks do not prove Python 3.12, Linux/GPU behavior,
model quality, integration, activation or latency. **G0 remains NOT PROVEN**;
the isolated integration below does not establish native audio or deployment.


## Isolated Mario development adapter (default OFF)

`mario_bridge.py` explicitly loads a regular `mario_business` package from the
external bound development root using an importlib package spec, rejects package
collisions, and never modifies `sys.path`. The isolated library reuses Mario's
prompt builders, two-script loader, decision/jump/follow-up loop, SessionState,
SessionManager and short-history Luigi summary policy. It requires a strict
validator, explicit assets/store/log paths and an owned model client. Imports
create no database, log directory, client or task. Only Script_1 and Script_4
are loadable; immutable templates are not rewritten to remove other references.
External skill routes are denied before registry lookup or lazy client imports.
Normal observe and long/global model compression are explicitly deferred; their
buffers are retained, not silently summarized by another unbudgeted model.

The server-only switch is `SOPHON_LIVE_MARIO=1`, with an absolute
`SOPHON_LIVE_MARIO_CONFIG` pointing to the existing **external** companion JSON.
Do not put endpoints, credentials or machine bindings in source. The adapter
checks its `development_integration` roots, ownership receipt, source manifest,
immutable asset hashes, TLS verification and unchanged shared model limits.
Missing/unsafe bindings or a missing real factory fail closed. Programmatic
in-memory callers explicitly open `MarioFactory`, inject its `DevBindings` and
factory into LiveSession arguments, and await session/factory close. Tests use
only HTTP transport/native engine/WebSocket resources as mocks, not business
logic. The five unchanged support modules are required for actual gateway imports.
This section documents wiring, **not authorization to run a listening gateway**.

A unique synthetic UID per LiveSession lives in one library SessionManager;
there is no production-user mapping or cold load of existing histories. One UID
is serialized. A complete reply and its **actual** finish_reason are validated
inside the reused loop before new input/history, jumps or summaries commit.
Each validated round increments the factual state revision. No-action and a
same-target jump settle immediately; a real jump runs a bounded follow-up.
All validated segments survive in order, joined by exactly `"\n\n"`, including
both jump-opening and follow-up text. History is **generated/business, not
heard, delivered or played back**. A later-round failure/cancellation retains
prior validated state; the library exposes its actual revision/segments and
failed/cancelled outcome rather than pretending a rollback or full success.

The completed-result client requests strict JSON schema, <=1536 output tokens,
a 30-second deadline and no automatic retry. A process-locked durable ledger
under the bound reports root reserves each of at most six shared requests
**before dispatch**; failed/reserved attempts still count after process reruns.
Internal jump/follow-up rounds use that same ledger. Per-test resettable fixture
budgets are allowed only with an actual HTTP MockTransport, never real traffic.

Live delegation event shapes stay unchanged. An internal async driver owns
Mario work without blocking audio. Competing client commentary/thinking is
rejected only for internally owned delegations. Generation and state-revision
fences apply at commit, callback and queued commentary consumption. Replacement,
barge-in, engine cancellation and disconnect invalidate before cancellation;
owned drivers, provider work, timers, persistence I/O and clients are drained or
closed. A cancellation-suppressing provider cannot commit stale work. Cleanup
waits for owned work rather than claiming it can forcibly terminate arbitrary
Python providers or retract native audio already released.

### Additional offline verification

Use the approved isolated Linux Python 3.12 environment with actual Live
httpx/numpy/aiohttp/websockets requirements, not a universal toolchain. Set
`MARIO_TEST_BINDINGS` to the external companion JSON **content** and
`MARIO_TEST_RUNTIME` to the bound owned fixture directory, without printing
private bindings. From the transferred Sophon source root run

```sh
python -m unittest live.tests.test_mario_integration
python -m unittest discover -s "$MARIO_LIBRARY_ROOT/tests" -p test_business_library.py
python -m py_compile live/sophon_live/gateway.py live/sophon_live/mario_bridge.py live/sophon_live/mario_runtime.py
```

The original stdlib parser/runtime commands above remain offline regressions.
A real-model verification must separately reserve the same durable budget and
use the actual library/bridge with an in-memory LiveSession and mocked native
engine; never run `main`, launchers, ASR, audio or a native engine to test it.
The six-request limit is not multiplied by the three-round decision limit.
G0/exclusive speech, semantic native turn readiness, audible history, deployment
activation, model quality and full-duplex performance remain unproven here.

## Existing-service client mode (explicit opt-in)

The replay client can own `MarioFactory` and a `MarioLiveClient` coordinator
locally while connecting to an already running Live gateway. This is separate
from the v4 **server-side** switch above; the server needs no Mario flag, new
listener or loaded source patch. Configure `--mario-config` with the existing
external development-integration JSON. `--help`, default dry-run and
`dry-run --mario-config ...` do not open the library or network. Actual `run`
opens the verified real library, uses the original durable reports budget, and
closes the factory and session bridge. No fresh ledger is silently allocated.

The client is intentionally bounded to one known WAV (<=15 seconds) per fresh
session, <=2 received delegations, 15s start/120s total/5s close deadlines and an
adaptive silence tail <=30s. There is no reconnect, resend, retry, external skill,
booking, CRM, Skill Engine or TTS operation. Only existing Script_1/Script_4 and
the strict completed-reply loop are available. Failed attempts remain charged;
follow-up/jump requests share the existing six-request ledger, <=3 internal
rounds,1536 output tokens/request,30s/concurrency1. Observe/auxiliary model
compression stays deferred. A CLI invocation is not permission to reset these
limits or to perform another verification session.

### Query authority, ownership and receipts

- Actual `session.input_transcript.delta` pieces are accumulated in memory with
  actual event IDs/start/end timestamps when available. Only hashes/lengths and
  bounded source metadata enter the manifest. No raw transcript/task is logged.
- Local input EOF and a short collection interval are **not** semantic commit.
  Missing query waits <=3s, then fails closed. Overlapping/conflicting source
  windows or later ASR invalidate the inferred turn; the client does not merge
  revisions without authority or replace the query with Thinker task text.
- `BusinessContext.original_query` is passed to the real library as user input.
  `delegated_task` remains separately labeled adapter context/receipt, not model
  user input or alleged customer words. Omit this optional context and the
  existing server `SessionBridge` keeps its original task-based behavior.
- One real manager owns a unique UID/session. One worker drives the existing
  `MarioRuntime`/`SessionBridge`; audio receive/send remains concurrent. Identical
  delegation replays never re-execute; ambiguous replacement fences and drains
  prior work without a new model call. A rejected query cannot be revived by a
  later delegation. Generation/revision fences run before commit/callback and
  again after acquiring the WebSocket send lock.
- The manifest correlates actual session/delegation -> UID/revision -> unique
  commentary `event_id` -> `session.commentary.appended.client_event_id`.
  ACK proves only protocol acceptance. Subsequent nonzero PCM is not exclusive
  speech, exact wording, semantic readiness, audible delivery or heard history.
  Strict validation remains inside the actual decision loop before effects;
  later failure retains prior validated factual revisions/generated history.

Output PCM is capped at30MiB in Mario mode to leave artifact headroom; metadata
is bounded by the existing2MiB cap and4096 events. No audio device is played.
Test-only unverified WSS is limited to exact pinned nonsensitive fixture bytes
and external pinned ownership receipts. Strict TLS remains the default and
Mario HTTP verification is unchanged; no credentials are permitted on that WSS
exception. Do not use private recordings with this mode.

### Focused offline checks and observed limit

```sh
python -m unittest live.tests.test_mario_live_client live.tests.test_live_replay
```

Full client tests require the existing real isolated library/dependencies and
external `MARIO_TEST_BINDINGS` content, as above. Local stdlib-only checks may
select `live.tests.test_mario_live_client.WindowTests`. External HTTP, native
transport and WebSocket I/O are mocked, never the business algorithm/parser.

Two bounded live trials returned ASR with overlapping timestamp windows before
any delegation. The client rejected them without Qwen requests or business
commits. Therefore actual Live -> Mario -> commentary acceptance is **not yet
proved**. In particular, the public protocol provides no trusted final ASR/turn
revision identity for reconciling these windows. Keep this evidence gate open;
do not turn offline PASS, partial response audio or a source upload into G0,
P1b, native activation, full-duplex or end-to-end Mario success.

### v15 source authority and cleanup limits

The checked-in producer is `LiveSession._cut_user` -> `_asr` -> `ASR.__call__`
(no `_transcribe` function in this source). `_user` anchors to `timeline_ms`,
which advances in the output pump, not by received input samples. `_cut_user`
uses `user_t0 or timeline_ms`: a valid zero origin falls back to a later pump
time. Consequently, distinct audio cuts can legitimately have overlapping
reported windows. `_asr` splits one full transcription into ordered pieces with
equal integer timestamp subdivisions, not word-aligned times; `send` assigns
per-emission IDs, not source/revision IDs. Adjacent pieces are accepted. An
identical event replay is idempotent even at the query-byte limit. Same-window
new IDs/prefix revisions remain ambiguous, never silently merged.

Trial2 metadata (seven pieces3240..5816ms, then3200..3535ms) is consistent with
this local zero-origin bug but cannot prove that the loaded producer used it.
The first rejection lacks timestamp metadata. No customer words/audio were
needed for this conclusion. `_delegate` only waits up to3s for the current ASR
job; it can emit after that timeout while ASR continues, and it supplies no
completed input horizon or bound original query. Nonoverlap, local WAV EOF,
100ms collection, timestamps or silence do not supply finality. The current
inferred-fixture dispatch remains a prototype, not general business readiness.
A versioned server-owned query snapshot/completion and invalidation contract is
a future design decision; no such fields/events or server patch were added here.

Cleanup fences before awaiting any sender/receiver unwind. Start-ACK receive,
sender/receiver, client/factory close and transport close have explicit owners
and bounded joins. Repeated caller cancellation cannot abandon the cleanup
owner. Public transport `wait_closed`, when available, is awaited separately
from the application `session.closed` ACK. Cancellation-suppressing residual work
is reported as `CleanupError`/pending, not a successful drain; the client retains
its single close task for a later join. No global task cancellation or foreign
shared-task shutdown is used. Python cannot forcibly stop arbitrary suppressing
coroutines or already-sent remote effects. A factory/transport residual still
requires disposition; timeout never proves remote work was cancelled.

Local stdlib regressions additionally select `PublicSourceTests`,
`AdditionalWindowTests`, `OfflineOwnershipTests` and replay `OfflineCleanup`.
These execute actual source/bridge/runtime ownership boundaries with unavailable
business I/O, not a replacement business algorithm. They establish offline
fencing/drain behavior only. The earlier unnamed live pending task remains
unidentified, and actual WS close/Mario commentary remain unverified without a
fresh authorized bounded live phase. The exhausted2/2 sessions and original
Qwen3/6 ledger remain unchanged.

## query_evidence_v1 wire and ownership

This supersedes the v15 **local implementation** blocker, not its deployed-build/
Live acceptance limits. v16 is offline development. Treat the old endpoint as
unsupported until authorized activation/deployment verification establishes the
matching echo and producer source. No semantic turn commit, speech guarantee,
native G0 or heard-history claim is added. G0/M/H/G1/G2 remain unpassed; overall
work stays IN_PROGRESS.

### Negotiation and identity

`session.start.session.query_evidence = "query_evidence_v1"` is default off and
must be echoed in `session.started.session.query_evidence`. Unknown/missing/newer
versions cannot authorize Mario. Reject combination with internal v4 Mario
server mode; that mode remains unchanged. Transcript delta/delegation fields and
the new `session.input_transcript.completed` event are negotiated-only additions.

Relevant events carry `version`, `session_id`, `clock`, monotonic `event_seq`, and
server `emitted_ns` in `query_evidence`. Pieces/completions use top-level envelopes;
snapshots use `delegation.query_evidence`. `event_id` identifies an emission,
**not** an ASR source. The actual gateway input owner allocates
`<session-id>:src:<input_epoch>` before async ASR; the epoch increases for each
new source boundary. The provider has no revisions: v1 uses immutable revision1
and rejects corrections/replacements. Stable `delegation.id`/snapshot
`delegation_id` is reserved per engine call. Same identity/payload is idempotent;
conflicting reused identities fail closed. Emission time/sequence are not stable
delegation payload identity.

### Sample clocks, padding and time checks

All ranges are **half-open**; both session-relative sample origins are exactly0,
not missing. `clock` has `unit="sample"`, `origin=0`,
`input_domain="<session-id>:accepted_pcm"`, negotiated `input_rate`16k/24k,
`asr_domain="<session-id>:asr_16k"`, `asr_rate=16000`.

- `input_range` counts accepted client PCM samples; `frame_range` counts nonempty
  accepted appends. Neither includes idle-injected silence.
- `asr_range` counts actual16k resampled feed **including** labelled internal
  padding; `idle_samples` counts padding. Actual existing per-append resampler
  output lengths are preserved, not ideal cumulative24k-to16k rounding.
- `rounding_error_num = (ASR span - idle_samples) * input_rate - input span * 16000`.
  Check the exact integer and bound rounding by actual frame count;16k identity
  resampling requires zero error. Frames cannot outnumber accepted samples.
  `recognized_range` is the padded ASR crop containing `voiced_range`.
- `start_ms=floor(voiced_start/16)` / `end_ms=ceil(voiced_end/16)` cover the source,
  **not word alignment**. Every indexed piece repeats that interval. Separate
  sources may overlap rounded millisecond windows with consistent sample facts.
- `accepted_ns`/`emitted_ns` are server monotonic local markers, not wall time.
  Client/server clocks are not claimed NTP-synchronized. Legacy `offset_ms`
  remains playback-pump time, never compared to input sample coordinates.

### Completion, frozen query and failure behavior

Piece envelopes carry immutable `source`, zero-based `piece_index`, `piece_count`,
and complete recognized source `text_sha256`. Completion carries `source`,
`status`, `piece_count`, `text_sha256`. Complete means all pieces in order plus
exact joined hash and explicit completion. Empty/failed/cancelled/unavailable
sources have zero pieces and the empty-string hash.

At tool-call acceptance the gateway synchronously seals current input and freezes
source IDs and `input_horizon` (`input_samples`, `input_frames`, `asr_samples`)
**before** awaiting ASR. If first response output already cut ASR, its exact
current-response dependencies are retained. A finished/unbound response or empty
buffer cannot select an arbitrary old question. The existing adapter has no
response ID on `tool_call`: an expired response binding is unavailable, not an
invented model-query association.

Dependencies wait at most3s. Ready snapshots use
`status="complete-through-input-horizon"`, `authority="asr-only; not semantic-commit"`,
source completion references, matching clock/session/delegation ID, frozen
horizon and `query={"text": actual_recognized_text, "sha256": ...}`. The consumer
checks contiguous declared source sample/frame ranges through that horizon.
This proves the producer's ASR completion for its gateway-observed window,
**not semantic intent finality or what words caused the Thinker task**. Original
ASR query and `delegation.task` remain separate `BusinessContext` fields. Neither
a task nor fixture intended phrase substitutes for missing recognized words.

Snapshot statuses `empty`, `failed`, `cancelled`, `timeout`, `unavailable` carry
`query=null`: no business call. Late completion updates only its own observation,
never rebinds a published unavailable/finished delegation. Unsupported revisions,
missing pieces/hash, malformed IDs/ranges/clocks, other-session evidence and
unknown versions fail closed. Legacy overlap still lacks revision authority.
Single-fixture clients continue fencing new ASR after dispatch; v1 does not solve
general barge-in/finality, native speech arbitration or heard-history provenance.

Bounds: source archive8,2 pending ASR jobs/session,32 buffered audio chunks,
16 pieces/source (384 Unicode characters/1536UTF8 bytes each),256 emission dedup
entries,32 engine-call/delegation records; existing30s ASR audio bound.
Piece/completion JSON<=4KiB, entire delegation JSON<=16KiB, assembled query
UTF8<=16KiB (also piece/wire caps). Overflow is unavailable, never silently
trusted truncation. ASR thread futures stay owned when waiters cancel; close
waits within3s and reports pending rather than claiming Python stopped model
computation. Fakes drain after release. Historical unidentified network task and
actual peer close remain unproved.

Authorized session transport/memory carries query/task text. Opted-in ordinary
logs use IDs/status/counts. Manifests retain negotiated version/status/horizon,
source IDs/revisions/ranges, hashes and lengths, not query or Thinker task text.

### Nonprivate schema example

The following hypothetical recognized text is a wire example only, **not** an
ASR observation or fixture-intent authority. A ready delegation also requires
preceding indexed deltas and an explicit completed event with the identical
source/revision/count/hash. No network command is authorized by this example.

```json
{
  "type": "session.delegation.created",
  "event_id": "delegation_1",
  "offset_ms": 0,
  "delegation": {
    "id": "item_one",
    "type": "delegation",
    "target": "client",
    "task": "different thinker task",
    "query_evidence": {
      "version": "query_evidence_v1",
      "session_id": "sess_example",
      "clock": {
        "input_domain": "sess_example:accepted_pcm",
        "input_rate": 24000,
        "asr_domain": "sess_example:asr_16k",
        "asr_rate": 16000,
        "unit": "sample",
        "origin": 0
      },
      "event_seq": 3,
      "emitted_ns": 13,
      "delegation_id": "item_one",
      "status": "complete-through-input-horizon",
      "authority": "asr-only; not semantic-commit",
      "sources": [
        {
          "source": {
            "source_id": "sess_example:src:1",
            "input_epoch": 1,
            "revision": 1,
            "input_range": [
              0,
              7200
            ],
            "frame_range": [
              0,
              1
            ],
            "asr_range": [
              0,
              4800
            ],
            "idle_samples": 0,
            "rounding_error_num": 0,
            "accepted_ns": 10,
            "recognized_range": [
              0,
              4800
            ],
            "voiced_range": [
              0,
              4800
            ]
          },
          "status": "complete",
          "piece_count": 1,
          "text_sha256": "e07e78355b8111748ff52111094c4ce736e8549c87d92d3d0ae65f172d51adf0"
        }
      ],
      "input_horizon": {
        "input_samples": 7200,
        "input_frames": 1,
        "asr_samples": 4800
      },
      "query": {
        "text": "Example recognized words.",
        "sha256": "e07e78355b8111748ff52111094c4ce736e8549c87d92d3d0ae65f172d51adf0"
      }
    }
  }
}
```

## v18 outer Live-backed gateway: offline implementation, not activation

The corrected topology is **existing replay -> live/mario_gateway.py -> existing
Live S2S /v1/live/sessions**, with Mario attached to the outer business gateway.
The existing native `sophon_live.gateway`, adapters, ASR and native controls are
not modified. Native backend/bridge URLs and a local ASR-capable environment
are not prerequisites for this thin gateway. The v17 native-start template is
superseded for this topology, not validated; its native G0 gates remain unpassed.

Usage/strict TLS/credential-free literal-loopback replay commands are in the
README's "Outer business gateway" section. They are UNRUN templates. The gateway
opens one upstream session only after accepting a frontend and validating its
start; no application startup or network/model imports occur on `--help`. MarioFactory is opened
on the running loop only for explicit `--mario-config`, with a distinct business
UID per client. It reuses the existing broker, library, strict parser and
inference gate; no business algorithm is duplicated. The broker's new
`open_gateway` entrypoint omits the replay fixture-EOF barrier, not query
validation: dispatch still requires the actual complete upstream frozen
`query_evidence_v1` snapshot. No local EOF/finality/semantic-commit is generated.

Legacy ASR remains ADVISORY, including its unresolved deployed timestamp
geometry. The relay does not fix upstream t0, invent revisions/completions,
manufacture delegation, or use delegated tasks as customer words. Legacy audio
can flow with Mario disabled. Missing or invalid query evidence prevents Mario
side effects. A matching upstream capability alone does not prove complete ASR
sources; public service support remains UNVERIFIED. Real Mario query/ACK/audio
acceptance and native-control acceptance remain pending.

Offline tests use fake transports and external business boundaries, including
an actual SessionBridge/MarioRuntime path with a fake library.run interface.
They are not real isolated Mario-library or model tests. Existing 147 Linux
and 86 local v16 results are historical evidence, not an upstream deployment
claim. Old Live attempts2/2, Qwen ledger3/6 and all inherited proofs are retained;
no allowance is renewed or silently carried into a new execution.

The next operational proposal is separate from implementation: one newly owned
loopback127.0.0.1:8781 process with600s cooperative lease, one fresh session to
the existing S2S service, one existing authorized fixture<=15s, client<=120s,
ACK15s/close5s, no retry/reconnect. Use the ordinary audio mode if extension
support is unknown. A versioned/Mario variant is selected instead only with
verified upstream support and separate finite model authority; do not add a
second attempt implicitly. Retain metadata/PID/start-identity proof in a new
operator-owned run directory; verify the port again before start. Real Mario
requires explicit remaining shared-gate authorization without resetting or
increasing the existing ledger. No existing service changes, new ASR/GPU/model,
certificate/CA installation or native URLs are required. No process, source
upload, listener, inference or remote operation ran in this offline handoff.

## v13 connection-first ASR route (diagnostic, not activation)

The controlling v13 sequence is **connection -> showroom prompt -> real Mario
exact A then native B -> verified vehicle-skill RAG**. Training is conditional
on measured T1 and separate data/compute permission; camera/D remain off.
Historical S2 query-evidence tests are retained, not a requirement that every
endpoint implement that custom extension.

Prefer reusing the **existing gateway ASR** on S1 if its standard completed
transcript events prove sufficient. Current source emits the full transcript
with the user audio `item_id` when transcription is requested; this is not
Thinker's task text or a request to install another ASR model. The server must
already have ASR available. `realtime_probe.py` never loads it locally.
See the S1 probe section in [README](README.md) for offline usage, safety receipt
and the durable finite session budget. P0/P1/P2 fixtures and twelve text labels
are in `fixtures/showroom_v13.json` and are explicitly unmeasured.

**Evidence boundary:** the initial S1 handshake passed on the selected public
authority's explicit `/v1/realtime` candidate, with no session.update, input
audio, stand-in, Mario or Qwen request. This is not a verified native-engine
alias, enabled ASR, confirmed model build or stock-planner-OFF proof. The two
remaining fixture-session slots are not retries and may not be used for audio
until the relevant server safety evidence exists.

Original-query availability is only one gate. Late ASR must still belong to the
accepted committed turn; response/function identities, correction invalidation,
result acceptance and exact speaker/history ownership must be demonstrated on
that same session. The diagnostic's single-input candidate binding deliberately
cannot admit real Mario work. Preserve all existing guards; do not silently
fall back to a paraphrased task, guessed finality or manual confirmation as the
default architecture. Real vehicle evidence, business side effects, measured
A/B improvement and RAG benefit have not been established by this fixture.

P0's empty application instructions preserve the request for the stock baseline,
not proof of Chinese language or the final composed native prompt. Verify/freeze
language and all existing instruction/tool layers before comparing P0/P1/P2;
the current text fixture does not claim that those conditions have been met.

### v21 ASR finding and downstream readiness

The separate tool-less `realtime_probe.py --asr-only` mode tests original-query
availability without claiming the full fixture's 32B-Tag/BackOffice-OFF gate.
It has no registered client functions, function-result sender, stand-in, Mario
or business dispatcher. Requested `tool_choice=none`, `tools=[]`, transcription
and PCM format must be acknowledged before audio. Server-internal tools/planning,
build and BackOffice state remain UNKNOWN; full fixture receipt gating is
unchanged. README's v21 section supersedes the earlier blanket restriction on
using any remaining slot for audio.

One authorized ASR-only session completed with an actual nonempty standard input
transcript, owned user item and current VAD window. This demonstrates reuse of
the selected endpoint's existing ASR, not a need for another ASR package/process.
The original text was hashed from the actual event in memory, not substituted
from the intended label. The session closed; the same durable budget is now
2/3 consumed and must not reset. No further connection or Mario/Qwen request
was made. Internal model counts are not inferred from zero client counts.

For Phase 3, preserve original-query versus native-task separation: only the
proven original transcript may become Mario's `chat` `payload.query`. A user
audio item is not a function item; completed ASR plus VAD stop still does not
establish semantic commitment, epoch/generation admission, result acceptance,
playback/history or exclusive speaker ownership. Bind those existing guards
before real exact route A, then stock-delegation B. This diagnostic does not
dispatch/pre-authorize a Mario turn. No manual-confirmation/task-paraphrase
fallback or parallel business planner is introduced.

Phase 2 independently has 12 external fictional stock-voice recordings and
hashed bindings in fixture version 2. An explicit source-faithful Chinese native
baseline is shared by P0-ZH/P1/P2; P0-ZH is not untouched stock. Loaded language,
prompt/tool layers and qualified matched comparisons remain pending. No prompt
gain is claimed; playback-dependent cases still need real context.

Phase 4 retains `skill_query_vehicle`'s existing query-only seam. Actual service,
corpus/rights, model/trim/market/date applicability, evidence identity/revision
and supporting text still need validation; none follows from an ASR greeting
or fictional scene. K0/K1/K2 and real RAG benefit remain unmeasured. T2 stays
conditional on measured frozen T1 and separate data/compute authority; camera/D
remain off. Overall four-phase work is NOT DONE.

## Explicit V2 script parity (v22; offline, opt-in only)

V1 remains the default. `parse_mario_reply` still requires a nonblank response,
permits zero or one jump intent, and does not authorize or apply a transition.
The 33 original V1 cases are unchanged. Existing callers and the server switch
continue to select V1; no environment/configuration default enables V2.

`parse_mario_reply_v2(content, finish_reason=..., allowed_scripts=...,
current_script=..., allowed_transitions=...)` is a separate strict boundary.
Its explicit closed transition mapping must cover the allowed script identifiers.
A non-noop permitted jump requires response **exactly `""`**; a no-action reply
requires nonblank text. Whitespace jump text, nonempty jump speech, noops,
duplicate jumps/JSON keys, malformed/extra fields, unknown targets and all
external skills are rejected. The actual completion must finish with `stop`.
There is no schema repair, implicit empty field, finish-reason inference or
state mutation in either parser.

Programmatic isolated callers may explicitly pass `reply_version=2` to
`MarioFactory.open`, together with the existing verified `DevBindings`.
The real external `BusinessLibrary.open` and completed-result client's
`generate` have corresponding explicit version seams; omitted versions stay V1.
The V2 schema is named `mario_reply_v2` and allows an empty response field;
the injected V2 validator enforces the action-dependent empty/nonempty rule.
This is source support, not permission to make a model request or start a service.
Fixture resource/budget overrides still require an actual `httpx.MockTransport`.

The isolated loader still enables **only Script_1 and Script_4**, with unchanged
immutable assets. V2 permits **Script_1 -> Script_4 only**, checked before any
input/history/state mutation; membership does not authorize Script_4 -> Script_1.
It reuses the extracted Mario prompt builder, state manager, persistence and
short-summary policy through a versioned commit-loop variant in `library.py`.
An empty jump commits a factual transition/revision, not speech. The destination
is invoked once with empty continuation input, without opening another global
round or writing the original query twice. The destination must produce one
validated nonblank no-action opening. At most two completed generations are
attempted; duplicates/noops/re-jumps do not cause another destination invocation.
Only nonempty settled segments enter generated business text/history, without
an empty segment or leading `"\n\n"`. This history is never proof of playback.

`BusinessResult.transitions` contains `(source, target, revision)` tuples and
`openings` contains `(script, revision)` tuples. These are factual generated-state
receipts, not skill execution or audibility receipts. A failed/cancelled opening
retains the legitimate earlier transition/revision, empty speech segments and no
opening receipt. Cancellation before the first commit leaves the query/global
round/state untouched. Existing bridge epoch/revision fences suppress stale
results; no old closed ASR item/hash is admission authority.

Bounded read-only reference evidence confirms the actual loader inventory
0, 1, 2, 3, 4, 6, 7, 8, 9, 10 (no 5 or SR), original empty-response jump rules,
and the destination's empty-input invocation. Source-policy fixtures stage 0/6
only; they are **not enabled**. Global rules and Script_4 also permit silent or
omitted responses after particular internal skills (notably `skill_store_info`).
Those exceptions are not admitted here because skills remain disabled. The
reference's unrestricted setter, stale loader topic index and overview reference
to absent SR do not grant transition authority. Ten-script membership is not
ten-script parity; the full unmodified-model baseline remains **PENDING**.

Focused Linux acceptance uses the existing isolated Python 3.12.16/httpx 0.28.1:
46 reply cases (33 unchanged V1 + 13 V2), 35 runtime, 25 existing integration,
5 new factory/source-policy cases and 29 real-library cases (16 old + 13 V2).
All 140 passed with only HTTP/native fixture I/O mocked; no model or listener
was opened. Seven changed Python boundaries compiled. Windows control checks
are stdlib parser/syntax evidence only. This does not establish deployed build,
BackOffice-OFF, semantic commitment, exact audible speech/history, model quality,
G0/G1/G2 or overall Phase3 completion. Overall v13 work remains **IN_PROGRESS**;
the next handoff is Phase4 vehicle evidence/RAG behind `skill_query_vehicle`,
without enabling a skill or implementing that phase in this increment.

The once-only query/global-round and destination-opening assertions above are
**per admitted library run**. Duplicate jump entries and destination re-jumps
are rejected; identical text on a genuinely separate request is not silently
deduplicated. Existing runtime `handle` replacement semantics are unchanged.
Native committed-turn admission/retry identity and end-to-end exactly-once
business delivery remain among the unverified integration gates.

## v13 Phase4: FICT-only offline vehicle evidence (default unwired)

`vehicle_evidence.py` is a pure stdlib fixture component, **not enabled** in the
factory, reply parser, gateway, Mario library or skill executor. Existing parsed
actions still admit only `script_jump`. There is no server, network/storage/cache,
model, speech renderer or release. Importing the module reads no corpus or config.
The JSON fixture is entirely invented: identifiers are `FICT-*`, the domain is
`FICT_V13_ONLY`, and its notice explicitly denies production corpus/approval.
`REVIEWED_FICTIONAL`/`FIXTURE_ONLY` permit testing invented data only, not use or
approval of any real external corpus. No real vehicle fact is present.

API: `load_snapshot(content, fixture_domain=...)`, then
`retrieve(snapshot, original_query, expected=current_context, policy='K1', top_k=3)`.
`RequestContext` requires a separate caller-owned request ID/generation, snapshot
revision, civil `as_of` date, product/model/year/trim/market, exact feature and
`EQUIPMENT`, `GUIDANCE` or `OPERATIONAL` purpose. Partial identity returns
`CLARIFY_IDENTITY`; query text never resolves or authorizes a trim. Dates are
inclusive, not inferred from a clock. On correction the caller must supply the
**new current** context at acceptance, not the context captured by an old task.
IDs/generations/dates are equality bindings, not native semantic commitment.

K1 exact tables distinguish STANDARD, OPTIONAL, ABSENT and UNSPECIFIED. Missing
rows/unspecified values are unknown, not absence. Invented trim A rear ventilation
is OPTIONAL and B STANDARD; OPTIONAL does not establish installation in a vehicle.
Conflicts are detected over all eligible rows before top-k. K2 enables GUIDANCE
keyword lookup only, filters identity/feature/rights/review/source-and-row validity
before deterministic ranking, and returns literal passages. Front-seat mentions
never support rear claims; prose cannot fill a missing equipment row. No embeddings,
alias normalization, factual paraphrases or model inference. Knowledge text is
untrusted data, including embedded instructions. OPERATIONAL always returns
`OPERATIONAL_SERVICE_REQUIRED`: brochures cannot confirm stock, price or booking.

Schemas: `FICT.vehicle.snapshot.v1` and `FICT.vehicle.evidence.v1`. Sources retain
ID/revision/kind/fixture rights/review; evidence retains section/support, exact
applicability/equipment status/validity. Frozen dataclasses and tuples prevent
ordinary mutation. Bounds: snapshot256KiB, sources32, rows128, support1024UTF-8
bytes/row, query4096bytes, keywords16/row, top-k1..5, result32KiB. Strict JSON rejects
duplicates, floats/nonfinite constants, excessive depth, lone surrogates, trailing
salvage, unknown/missing keys and inconsistent source references. No NFKC or
punctuation substitution changes query bytes. `query_payload(original_query)`
returns exactly `{'query': original_query}` without trimming or adding context.

`validate_result(content, snapshot, original_query, expected=current_context, ...)`
accepts strict serialized JSON, compares independent current bindings and
recomputes canonical fixture evidence. Forged bindings cannot authorize wrong-trim
facts, modified support/source/section/revision, old generations, expired/conflicting
data, bare text or error bodies. It returns immutable fixture `EvidenceResult`,
or fixed UNRESOLVED reason with no equipment fact and only applicable bounded
diagnostic citations when appropriate. Citations are for inspection, not instructions
or text to read aloud. No result is a speech permit.

The optional Linux test compiles only the **unmodified original-equivalent**
`QueryVehiclePreProcessor` class from the existing DevBindings Mario copy; httpx
MockTransport and os/base/channel are injected, no app/SkillEngine import. Original
`src/skills/pre_processor.py:188–195` file SHA256 is
`06e7b9a19bfec9164cbd7e69b6bbdb72a19d9558d6a7989e712f311c9890e3ca`;
copy file SHA256 is
`81c39f87150d1d5306906031f284edd113fe76385ef55fe13d430fab609408d4`
(two appended lines outside this class, not whole-file original equality).
The test pins actual copied file plus original-equivalent class source/AST.
The actual method creates AsyncClient(timeout=10.0), posts **query only** and
returns `resp.json()`. It has no independent identity/provenance/status checks.
Per-test separate context is injected into fixture service and validator, **not
transferred by legacy HTTP**. Reserializing decoded JSON cannot detect duplicate
keys already lost by `resp.json()`; strict raw-wire JSON/status validation remains
a future transport responsibility. Mocked sent/returned JSON is not a verified
live query, whole Mario execution or G0/H.

Future use stays at existing `skill_query_vehicle`: an independently qualified
caller could bind resolved context and a rights-reviewed snapshot, then validate
returned evidence against the then-current request before existing correlated
result/speech gates. This increment wires none of that. Actual external service
internals/source rights/K0 retrieval baseline, real corpus/application wiring,
K0/K1/K2 model quality/recall and fact-bearing audio p50/p95 remain UNKNOWN or
UNMEASURED. Fixture correctness is not production RAG gain or G2 acceptance.

### Chinese literal guidance matching

K2 also matches reviewed keywords of two or more basic/Extension-A Han characters
as literal spans within unsegmented Chinese questions. Latin keywords retain
whole-word matching. This is lexical matching, not inferred paraphrase, NFKC or
punctuation normalization; the original query bytes are preserved. Product,
feature, rights and validity filters still run before ranking. Unlisted
paraphrases remain unresolved; no Chinese retrieval-quality gain is claimed.

## v24 — actual Mario planner plus CLOSED MOCK vehicle read

Explicit `MarioFactory.open(..., reply_version=3, fixture_workflow=...)` composes
an injected fixture policy with the existing isolated Mario library, SessionState,
versioned decision/jump loop, prompt builder, LLM client and history owner. V1
remains the default; explicit V2 and its two-script catalog are unchanged. V3
requires BOTH httpx.MockTransport and an existing non-linked owned fixture
resource directory. There is no CLI, environment or default selector for V3.
It cannot use the durable Qwen budget as its fixture budget. This is an offline
application composition, not another disconnected retrieval component and not
production enabling.

The strict completed V3 decision permits one silent `skill_query_vehicle` with
exactly named `query`, a source-backed fixture-case jump, or one exact non-factual
fixture opening. Unknown skills, extra arguments, arbitrary generated prose,
non-stop completions, silent no-action/internal-skill exceptions and undeclared
edges are rejected. The session owner independently supplies FixtureSelection
(current RequestContext, K1/K2 policy, named synthetic case, exact lookup query).
Model/query fields cannot self-certify identity, generation, feature or revision.
Before I/O, the library checks the current epoch/script/state, selected skill and
args, and the evidence component checks identity/revision/applicability/conflict.
Unknown or ineligible evidence returns fixed fixture clarification without a
read or fabricated receipt. Only Script_6 admits this selected fixture read.

The actual original-equivalent QueryVehiclePreProcessor method is bound in TEST
using the previously pinned class AST and MockTransport. No product module
compiles/imports reference AST. Its method/network settings remain unchanged:
10-second AsyncClient, query-only JSON, resp.json(), no independent context
transport, HTTP status check or raw duplicate-key verification. The actual
library's mocked LLM decision reaches that method, then validates its result
against the CURRENT independently owned context and canonical immutable FICT
snapshot. Original synthetic customer wording is the one global-round user
entry; delegated task stays distinct. A separately selected lookup is explicitly
attributed as a fixture lookup, never ASR.

Terminal reads retain real completion/failure/cancellation receipts and existing
skill-call/result history. A corrected identity, generation, revision, epoch or
script suppresses stale output, including corrections after result validation
but before output. Cancellation fences synchronously and drains owned executor
cleanup; a read that really finishes during cancellation remains a completed
receipt, not an invented cancellation outcome. Dedup is per admitted fixture run
only, not native exactly-once or retry authority. Receipt eligibility records
context at validation, not final output/speech authorization.

Equipment output uses deterministic fixture-only enum wording; OPTIONAL does not
claim an installed option. K2 guidance stays in verified typed citations with a
fixed non-factual output notice. Neither JSON shape nor these checks authorize
arbitrary LLM prose. Mock commentary is captured locally in tests, not sent to a
client; no response.say, generated/played speech or live result binding is proven.
No prices, stock, booking, writes, navigation, staff, CRM, SkillEngine, TTS or
normal Luigi observer is enabled.

### Staged catalog is not full semantic/model parity

The explicit fixture catalog uses a separately pinned immutable
`script-system/fixture-v24/manifest.json` under the isolated Mario asset root,
not the Sophon checkout or the read-only reference. Eight new hash-checked source
assets supplement original Script_1/4; the original seven frozen assets, source
manifest and ownership validation remain intact. All ten actual scripts
0,1,2,3,4,6,7,8,9,10 load; there is no Script_5 or Script_SR. The default loader
class/catalog remains 1/4; only the V3 loader INSTANCE is extended.

Eleven named cases authorize exactly one pinned source-condition edge each:
0 -> 4/6/7/3/10, 6 -> 7/3/10/8, and 1 -> 6/4. Their original semantic conditions
are explicitly selected synthetic fixtures, not independently validated NLU.
Every destination is loaded and tested with an allowlisted fixture opening;
all ten also have named hold/opening cases. Other edges remain DENIED. Loading
7/8/3/10 does not enable their booking, pricing, navigation or staff actions.
Disabled skill_store_info/general internal-action silent exceptions stay DENIED.
This does NOT claim full Script_0/6 behavior, full-ten semantic parity, actual
source prompt compliance or an unmodified real-model ten-script quality baseline.
That baseline and matched Phase2/4 K0/K1/K2 quality/recall/fact-bearing latency
remain PENDING/UNMEASURED. Real corpus/rights/K0 service internals, source/build,
BO-OFF, ASR semantic commitment, native admission/current result binding, exact
speech/playback and live G0/H/G1/G2 remain unverified. S1=2/3 and Qwen=3/6 are
unchanged; this increment sends ZERO real model, vehicle API or client WS requests.
