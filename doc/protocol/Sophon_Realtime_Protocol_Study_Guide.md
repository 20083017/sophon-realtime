# Sophon-Realtime protocol study guide

**Follow one question from the microphone to the model and back to the speaker.** The running example is “这款车后排能通风吗？” (“Does this trim have ventilated rear seats?”). First trace an ordinary voice turn. Then follow the branch that needs a product lookup.

**Scope.** This guide follows the self-hosted Live gateway with the 32B Tag engine at commit `e187202824738290d76dde27adb748fe3c14da6e`. The Tag plugin declares version 1.6.2. Its installer pins vLLM and vLLM-Omni to 0.30.0. Examples are reconstructed from source. Times are configuration values or explicitly illustrative examples. This guide does not report a live microphone, GPU, or deployment benchmark. [Repository snapshot][repo] · [Tag package][pkg] · [Installer][install] · [Client/server inference diagram][diagram]

## 1. Which protocol am I looking at?

| Boundary | Endpoint in the example deployment | What crosses it |
|---|---|---|
| Showroom device ↔ Live gateway | WebSocket `ws://HOST:8780/v1/realtime` | JSON session events, base64 microphone chunks, streamed reply audio and transcript, function calls and results. This is the main client protocol below. |
| Live gateway ↔ native engine | WebSocket `ws://127.0.0.1:8000/v1/realtime` | A **second session**, created by the adapter. The adapter sends normalized 16 kHz audio, engine settings, and receives engine audio, text and lifecycle events. A direct engine client must speak this native contract. |
| Tag controller ↔ inference stages | Internal model requests; the active turn classifier also uses `POST /v1/chat/completions` | The controller packages buffered audio either as a one-token turn question or as a reply-generation request. Only a reply needs the speech-generation stages. |
| Live gateway ↔ native tool bridge | Loopback HTTP. Example port `8700` for engine port `8000` | The gateway polls for model-proposed calls, posts tool results, and queues exact speech. Audio continues on the WebSockets. |
| GPT-Live application ↔ Live gateway | WebSocket `ws://HOST:8780/v1/live/sessions` | Alternative client protocol with `session.start`, `session.input_audio.append`, and delegation IDs. The checked-in gateway browser demo uses this route. |
| File-based S2S client ↔ engine | HTTP `POST /v1/chat/completions` | The Tag example uploads a complete WAV and streams text/audio back in server-sent events. It is a convenient way to study a single reply. |

**Read the listening process and port before interpreting a trace.** Both WebSockets in the first two rows are named `/v1/realtime`. The ports above are example defaults. The project also documents a hosted API and other model builds. The detailed VAD timings and stage handoffs below apply to the selected self-hosted Tag path. [Gateway launcher][launcher] · [Gateway routes][gateway] · [Engine adapter][adapter] · [HTTP example][http]

## 2. Follow one turn on the client connection

The device owns microphone capture and speaker playback. The Live gateway owns the public WebSocket session. Tag owns the decision to answer. The following shows a typical audio-only exchange. ASR, audio, and tools run asynchronously, so their events can interleave.

```mermaid
sequenceDiagram
    participant C as Showroom client
    participant G as Live gateway
    participant T as Tag engine
    G-->>C: session.created
    C->>G: session.update
    G->>T: Native session.update
    T-->>G: session.created
    G-->>C: session.updated
    loop While microphone is open
        C->>G: input_audio_buffer.append
        G->>T: 16 kHz float32 audio append
    end
    T->>T: Draft and check the accumulated turn
    T-->>G: Released audio and text
    G-->>C: response.output_audio.delta
    G-->>C: response.done
```

**1 · Configure the session.** After opening the gateway socket, receive `session.created`. Send a `session.update` and wait for `session.updated` or `error`. On this gateway, the first update initializes the native engine session. An illustrative client request is:

```json
{
  "type": "session.update",
  "event_id": "evt_setup_01",
  "session": {
    "instructions": "你是展厅语音助手。用简短、自然的中文回答。",
    "audio": {
      "input": {"format": {"type": "audio/pcm", "rate": 24000}},
      "output": {"format": {"type": "audio/pcm", "rate": 24000}}
    }
  }
}
```

**2 · Send microphone audio continuously.** The default gateway PCM format is mono, signed little-endian PCM16 at 24 kHz. G.711 μ-law and A-law at 8 kHz are also supported. Each append carries base64 audio bytes. The gateway decodes the negotiated format and resamples to 16 kHz. In normal listening mode it runs local VAD and also forwards the audio, including quiet samples. A non-interruptible exact-speech turn has separate buffering behavior.

| Same 20 ms of audio | On the device → gateway connection | On the gateway → engine connection |
|---|---|---|
| Samples and bytes before base64 | 480 samples × 2 bytes = **960 bytes** at 24 kHz PCM16 | 320 samples × 4 bytes = **1,280 bytes** at 16 kHz float32 |
| Message shape | `{"type":"input_audio_buffer.append","audio":"<base64 PCM16>"}` | `{"type":"input_audio_buffer.append","audio":"<base64 float32>","format":"pcm_f32le","sample_rate_hz":16000}` |

The angle-bracket strings describe binary payloads to supply. Twenty milliseconds is Tag’s **analysis window**. A client can batch samples into larger packets. If 100 ms arrives in one append, the engine only sees its five windows after that append arrives. [Gateway decoder and formats][formats] · [Audio input handlers][input] · [Native adapter wire format][adapter]

**3 · Read the response while keeping the microphone open.** Use this table to decode a client log:

| Gateway → client event | What the application does with it |
|---|---|
| `input_audio_buffer.speech_started` | Identify the user item. A playback client can stop queued assistant audio on a real interruption. |
| `input_audio_buffer.speech_stopped`, `input_audio_buffer.committed` | Mark the gateway’s acoustic segment boundary. ASR can then transcribe the segment. Tag can reach its own turn decision earlier. |
| `conversation.item.input_audio_transcription.completed` | Receive the customer transcript if ASR is available and input transcription is enabled. The Thinker already receives the customer’s audio directly. |
| `response.created`, `response.output_item.added`, `response.content_part.added` | Start tracking the assistant response and its content. |
| `response.output_audio.delta`, `response.output_audio_transcript.delta` | Decode each audio `delta` using the negotiated output format and enqueue it for playback. Append transcript text separately. |
| `response.output_audio.done`, `response.output_item.done`, `response.done` | Finish the stream/item and inspect `response.status`. Device playback may still have buffered audio. |
| `error` | Inspect `error.code`, `message`, and the originating `event_id` when present. Closing the public WebSocket tears down this Realtime session. |

Keep `session.id`, `response_id`, `item_id`, and `call_id` separate. They identify a conversation, a generation, an item, and a tool invocation respectively. A gateway response ID and a native engine response ID may differ. [Gateway event construction][events] · [Adapter event translation][adapter]

## 3. When does speech-to-speech inference begin?

The 32B model has two jobs during a pause. **A reply request asks what to say. A turn check asks whether to speak yet.** Both can use the same buffered customer audio. Their prompts, outputs, and downstream costs differ.

| Operation | Trigger on the default path | Actual input | Output |
|---|---|---|---|
| Monitor and buffer | Audio arrives | The server analyzes frames. Tag reads normalized 16 kHz mono float32 in 20 ms windows and retains the start of the utterance with pre-roll. | A growing utterance and a silence counter. Ordinary continuous speech can be buffered without launching a reply for each packet. |
| Ordinary silent draft | At least **300 ms of speech** and **50 ms of accumulated quiet**, when scheduling allows | Current utterance audio, including its pause so far; system instructions, retained history, and enabled tool schemas. A supported native visual route can also supply one eligible image. | Stage 0 drafts the reply. Speech stages can already generate audio. Output is held pending the turn decision. |
| Turn check | First eligible at **200 ms of accumulated quiet**, then later checkpoints if needed | A **fresh snapshot of the entire current utterance**, encoded internally as a 16 kHz PCM16 WAV, plus a four-choice question and, when available, the recent assistant wording. The internal HTTP request asks for one text token with log probabilities. | Scores for finished, unfinished, backchannel, and hesitation/wait. The controller uses the finished and backchannel scores. This check produces no spoken answer. |
| Release or generate afresh | Finish score reaches the applicable threshold, or fallback becomes eligible | A still-releasable draft can be reused directly. If it cannot be released, a fresh reply uses the accumulated audio and normal reply context. | Released audio and transcript stream toward the client. |
| Customer resumes or interrupts | Voiced audio returns during a pause or overlaps playback | Continuing speech extends the utterance and changes its generation counter. A genuine correction becomes input for the revised answer. A recognized backchannel can instead resume an interrupted reply using the earlier user audio and assistant prefix. | Obsolete checks and unreleased drafts are discarded. During playback, interruption can cut the voice before the next answer. |

**What each speech stage receives.** Stage 0, the **Thinker**, consumes the assembled prompt and audio and generates reply text, expressive tags, or a tool proposal. The handoff removes tool markup from spoken content and retokenizes the text for stage 1. Stage 1, the **Talker**, turns that text into speech tokens using voice information. Stage 2, **Code2Wav**, converts speech tokens and voice conditioning to waveform chunks. The adapter decodes engine PCM16 output and the gateway converts it to the device’s selected output format. [Turn checker and request builder][duplex] · [Three-stage pipeline][pipeline] · [Stage handoffs][proc]

### The payload changes at the model boundary

At the **200 ms check**, the server constructs an internal HTTP request. The following is a shortened request shape. The prompt builder supplies the full instructions and shuffled letter choices, and the server substitutes actual WAV bytes and the loaded model ID.

```json
{
  "model": "<loaded model ID>",
  "modalities": ["text"],
  "max_tokens": 1,
  "logprobs": true,
  "messages": [{
    "role": "user",
    "content": [
      {"type": "text", "text": "<turn question and four labeled choices>"},
      {"type": "input_audio", "input_audio": {"format": "wav", "data": "<base64 of the current utterance including its pause>"}}
    ]
  }]
}
```

Here `modalities:["text"]` selects the **output**. The request still contains **audio input**. For an ordinary draft, the plugin instead prepares an in-process model request with a rendered chat prompt, `multi_modal_data["audio"]` containing audio arrays paired with their sample rate, and voice/language information. Prior turns can contribute earlier audio, assistant text or audio, and tool results. The newest audio entry is the current customer utterance. A released, reusable draft continues toward playback without an extra turn-check prompt being used to generate speech. [Internal check request][modelcheck] · [Ordinary reply builder][modelreply]

### A worked pause with actual request boundaries

Suppose “这款车后排能通风吗？” takes one second to say. Assume aligned 20 ms packets keep arriving and the controller is free to schedule. The scores below are illustrative.

| Quiet audio received | What can happen |
|---|---|
| **20, 40, 60 ms** | At 60 ms the 50 ms draft threshold has been crossed. One reply can start silently. With one 100 ms packet, the same opportunity first appears when that packet arrives. |
| **200 ms** | A new check receives the whole question plus roughly 200 ms of trailing quiet. An illustrative score of 0.80 falls below 0.95. The draft remains held. |
| **350 ms checkpoint** | A subsequent check gets the whole question with its longer pause. A score of 0.88 clears 0.85. The first eligible observation may be later than 350 ms because packets, 20 ms windows and request scheduling are discrete. |
| **If the customer instead adds “我说的是另一款” before release** | Invalidate the old draft and stale checks. A later request includes the correction. |
| **If the customer stays silent after a reply is accepted** | The turn buffer and timers reset. The same utterance produces no new fallback every two seconds. |

| Configured pause checkpoint | 0.20 s | 0.35 s | 0.50 s | 0.80 s | 1.30 s | 2.00 s |
|---|---|---|---|---|---|---|
| Minimum finished score | 0.95 | 0.85 | 0.70 | 0.50 | 0.35 | 0.25 |

The last checkpoint shares its 2.0 s mark with fallback. An eligible pending turn can be released without waiting for a successful last check. Backchannel resumption and optional short-sound suppression have separate conditions. These values describe scheduling; they do not predict first audible latency or indicate consent to a business action. [Buffer, checks and fallback][duplex]

### Three VAD decisions and one idle feed

| Owner | Decision | Defaults or settings in the traced route |
|---|---|---|
| Live gateway | Tell the device when speech started/stopped and segment audio for ASR | Default energy detector uses 20 ms frames, 300 ms of voiced evidence to start, 500 ms of quiet to stop. The gateway can instead use its optional Silero detector. |
| vLLM-Omni engine | Interrupt an active generation when new speech overlaps | The Live adapter requests native `server_vad`, threshold 0.50, 250 ms minimum speech, 500 ms silence, and 300 ms prefix padding. The Tag deployment supplies the Silero model. |
| Tag plugin | Measure the user’s pause for drafting and turn checks | A separate adaptive energy detector opens a segment after five consecutive voiced 20 ms windows. Quiet windows advance the pause clock. Ordinary turn checks require at least 120 ms of accumulated speech; the speculative draft has the higher 300 ms requirement. |
| Live gateway idle input feed | Keep the native engine receiving audio if the client stops sending packets | While the session is open, check about every 100 ms. After **more than 300 ms without a client packet**, send **1,600 zero samples** straight to the engine. Each block supplies 100 ms of input. This path bypasses the gateway’s local VAD. |

**Quiet packets and missing packets produce different traces.** With quiet microphone packets, both gateway and engine see samples. If packets stop immediately after speech, the first zero block contributes 100 ms of engine silence and the second brings it to 200 ms. The first block does not credit the preceding packet gap. A queued tool follow-up can run during quiet input. When there is neither an utterance nor pending work, quiet input by itself produces no spoken turn. The gateway’s 500 ms stop event is independent of Tag’s 200 ms first check. [Gateway VAD and idle feed][vad] · [Native session setup][adapter] · [Tag controller][duplex]

## 4. A vehicle question that needs a tool

For the direct-function example, assume BackOffice delegation is disabled and the application has registered an illustrative `lookup_vehicle_feature` function in `session.update.tools`. The name, trim ID and sample result are fixtures. Mario can implement the lookup behind the client’s tool handler.

| Step | What crosses the boundary |
|---|---|
| 1. Sophon proposes the lookup | Tag publishes a call on the native bridge. The gateway polls `GET /bridge/{key}/events?wait=20` and exposes `response.function_call_arguments.done` with the call ID, name and JSON-encoded **string** of arguments. |
| 2. Application handles the request | Parse `arguments`, resolve the correct trim, and perform the approved lookup. A missing trim can lead to a clarification. A booking or other write needs the application’s own authorization and execution receipt. |
| 3. Application supplies the result | Send a `function_call_output` item using the original `call_id` and a string `output`. Then send `response.create` to flush pending direct outputs. |
| 4. Sophon voices the answer | The gateway posts `call_id`, `output`, and `speak` to `/bridge/{key}/result`. For a batch of pending results, it requests speech for the last. Tag builds a follow-up from history and the tool result. The customer need not repeat the question. |

Illustrative messages in order, one JSON object per WebSocket message. The first is a representative server event with tracing fields shortened.

```jsonl
{"type":"response.function_call_arguments.done","response_id":"resp_1","item_id":"item_1","output_index":0,"call_id":"call_7","name":"lookup_vehicle_feature","arguments":"{\"trim_id\":\"demo_A\",\"feature\":\"rear_seat_ventilation\"}"}
{"type":"conversation.item.create","item":{"type":"function_call_output","call_id":"call_7","output":"{\"status\":\"found\",\"supported\":true,\"source\":\"demo_spec_A\"}"}}
{"type":"response.create"}
```

**A correction can race a lookup.** Tag can publish a proposed tool call before speculative speech is released. In this revision the plugin result handler accepts a `call_id` but appends the result to the **latest history entry**, and the ordinary gateway flush does not test the adapter’s Boolean return. For a Mario integration, associate the original utterance, session, turn generation, call and operation receipt before allowing a state change or spoken result. If the user changes vehicles, suppress the old fact. [Gateway function handler][events] · [Native bridge][bridge] · [Tag announcement and result binding][binding]

## 5. Control messages that are easy to misread

| Public Realtime input | What the inspected gateway actually does |
|---|---|
| `input_audio_buffer.commit` | Returns `input_audio_buffer.committed`. The handler does not issue a native commit or force an immediate model reply. |
| `input_audio_buffer.clear` | Clears the gateway’s local user audio buffer and acknowledges. Tag maintains its own utterance and history. |
| Plain `conversation.item.create` with text | Can return `conversation.item.created` while ignoring the text as speech input. The implemented result path handles `function_call_output`. |
| Plain `response.create` | Tracks a response and flushes pending tool outputs. With no pending outputs, ordinary speech still follows native turn detection. |
| `response.cancel` / `conversation.item.truncate` | Explicit cancel has an empty handler. Truncate is acknowledged. Actual acoustic barge-in and stopping audio already queued on the device are separate operations. |
| `response.create` with `response.say` | Queues application-supplied words in the session voice. Tag constrains the Thinker to the specified text. With `interruptible:false`, the gateway holds caller audio and replays it after the exact speech. Queueing exact text alone does not suppress a competing automatic reply. |

For example, Mario could request a confirmed read-back with `{"type":"response.create","response":{"say":"已收到您的试驾预约。","interruptible":true}}` **after** receiving a successful booking receipt. Treat “accepted by the gateway”, “attached to engine history”, “audio streamed” and “heard on the device” as separate observations in your trace. [Public control handlers][input] · [Exact speech handler][say]

## 6. Other routes and camera input

**GPT-Live delegation.** Connect to `/v1/live/sessions`, send `session.start` with `session.delegation.type="client"`, and wait for `session.started`. Send base64 PCM16 in `session.input_audio.append`; the gateway accepts 16 or 24 kHz. Receive `session.output_audio.delta` and transcript events. The gateway emits a roughly 100 ms continuous output stream that can contain silence while idle. This is a different direction from the **idle input feed**. For delegated tasks, read `session.delegation.created.delegation.id` and return `session.commentary.append` with a top-level `delegation_id` and `content`. Use `session.thinking.append` for background context and `session.close` to end the session. In this code, a commentary acknowledgment may precede validation of the delegation ID. [GPT-Live handler][gateway] · [Browser client][browser]

**Native multimodal input.** On a vision-enabled Tag deployment, the native engine’s `input_audio_buffer.append` can carry `video_frames` alongside the required audio. Tag caches the first eligible frame and can attach a recent image to an ordinary reply; the default freshness window is under three seconds. The turn classifier remains audio-based. The inspected Live adapter constructs a fresh audio-only native append, so adding a camera field to a public gateway message does not deliver that image to Tag. This matters for “这个按钮是做什么的？” where the audio alone leaves the button unidentified. [Adapter audio sender][adapter] · [Tag frame handling][duplex]

**One-shot HTTP S2S.** From an existing Tag checkout with its engine running, `python tag/client_example.py --wav tag/examples/hello_zh.wav --out reply.wav` exercises file-based inference. The example gets a model ID from `/v1/models`, sends a complete base64 WAV in an `input_audio` message and requests `stream:true` with text and audio modalities. It reads `data:` events, accumulates text and decodes each audio payload with a sound-file reader, then writes a 24 kHz WAV. Use this example to study model I/O. Use the WebSocket trace to study pause handling, interruption and continuous microphone input. [Reference client][http]

## 7. Read the source in this order

1. **One client message.** Open `live/sophon_live/realtime.py`, find `on_event`, and follow `input_audio_buffer.append` through decode, resample, VAD and `engine.send_audio`. Then find `_idle_feed` and compare where its zeros go. [Public gateway][input]
2. **One backend message.** In `adapters.py`, compare `start`, `send_audio`, `_recv`, and `_poll`. Identify the two WebSocket sessions and the out-of-band HTTP bridge. [Adapter][adapter]
3. **One model decision.** In `duplex.py`, follow `prepare_append` → `_start_check` / `turn_prob_http` for “may I speak?” and `_payload` → `plan_append` for “what should I say?”. Find `_accept_reply` to see why indefinite silence does not keep restarting fallback. [Turn controller][duplex]
4. **One audible reply.** Read `pipeline.py` for the three stages and `proc.py` for their actual data handoffs. Return to the gateway’s `_engine_events` and `_finish` to see how the device gets audio deltas and a terminal status. [Pipeline][pipeline] · [Stage handoffs][proc] · [Output events][events]

**Review exercise.** For “我想试驾……不，先看看配置”, mark four moments in a trace: the speculative draft, any turn check, the resumed speech, and the first released audio. A correct implementation can show model work before the correction while the customer hears only the answer to the corrected request. If a tool was involved, also locate its `call_id`, the history entry that received the result, and the business receipt before attributing an action to the turn.

[repo]: https://github.com/adventists-ai/sophon-realtime/tree/e187202824738290d76dde27adb748fe3c14da6e
[diagram]: https://chatgpt.com/library?file_id=libfile_fde3_f-57652ed417188191b48d28d3c9642bb5_f08146b4786c8191bad91fe6a292b73e&account_id=personal
[pkg]: https://github.com/adventists-ai/sophon-realtime/blob/e187202824738290d76dde27adb748fe3c14da6e/tag/plugin/pyproject.toml#L5
[install]: https://github.com/adventists-ai/sophon-realtime/blob/e187202824738290d76dde27adb748fe3c14da6e/tag/install.sh#L16
[launcher]: https://github.com/adventists-ai/sophon-realtime/blob/e187202824738290d76dde27adb748fe3c14da6e/live/start_live.sh#L15
[gateway]: https://github.com/adventists-ai/sophon-realtime/blob/e187202824738290d76dde27adb748fe3c14da6e/live/sophon_live/gateway.py#L185
[adapter]: https://github.com/adventists-ai/sophon-realtime/blob/e187202824738290d76dde27adb748fe3c14da6e/live/sophon_live/adapters.py#L33
[http]: https://github.com/adventists-ai/sophon-realtime/blob/e187202824738290d76dde27adb748fe3c14da6e/tag/client_example.py#L9
[formats]: https://github.com/adventists-ai/sophon-realtime/blob/e187202824738290d76dde27adb748fe3c14da6e/live/sophon_live/realtime.py#L118
[input]: https://github.com/adventists-ai/sophon-realtime/blob/e187202824738290d76dde27adb748fe3c14da6e/live/sophon_live/realtime.py#L283
[events]: https://github.com/adventists-ai/sophon-realtime/blob/e187202824738290d76dde27adb748fe3c14da6e/live/sophon_live/realtime.py#L491
[duplex]: https://github.com/adventists-ai/sophon-realtime/blob/e187202824738290d76dde27adb748fe3c14da6e/tag/plugin/sophon_realtime/duplex.py#L362
[pipeline]: https://github.com/adventists-ai/sophon-realtime/blob/e187202824738290d76dde27adb748fe3c14da6e/tag/plugin/sophon_realtime/pipeline.py#L13
[proc]: https://github.com/adventists-ai/sophon-realtime/blob/e187202824738290d76dde27adb748fe3c14da6e/tag/plugin/sophon_realtime/proc.py#L131
[vad]: https://github.com/adventists-ai/sophon-realtime/blob/e187202824738290d76dde27adb748fe3c14da6e/live/sophon_live/realtime.py#L377
[bridge]: https://github.com/adventists-ai/sophon-realtime/blob/e187202824738290d76dde27adb748fe3c14da6e/tag/plugin/sophon_realtime/bridge.py#L1
[binding]: https://github.com/adventists-ai/sophon-realtime/blob/e187202824738290d76dde27adb748fe3c14da6e/tag/plugin/sophon_realtime/duplex.py#L1098
[say]: https://github.com/adventists-ai/sophon-realtime/blob/e187202824738290d76dde27adb748fe3c14da6e/live/sophon_live/realtime.py#L350
[browser]: https://github.com/adventists-ai/sophon-realtime/blob/e187202824738290d76dde27adb748fe3c14da6e/live/sophon_live/static/index.html#L112
[modelcheck]: https://github.com/adventists-ai/sophon-realtime/blob/e187202824738290d76dde27adb748fe3c14da6e/tag/plugin/sophon_realtime/duplex.py#L197
[modelreply]: https://github.com/adventists-ai/sophon-realtime/blob/e187202824738290d76dde27adb748fe3c14da6e/tag/plugin/sophon_realtime/duplex.py#L912
