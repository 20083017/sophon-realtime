# Time, latency and observability

These mandatory standards apply to new or changed timing, latency, logging and
reporting in product Python, diagnostic tooling and browser clients. Follow the
canonical workflow and selected serving profile. Reuse existing logger, context,
metric and resource owners; do not introduce an unrelated observability framework.

## Millisecond reporting and boundary names

- Retain high-resolution clocks internally, such as `time.monotonic_ns()`.
  Convert at the logging/reporting boundary with
  `round(time.monotonic_ns() / 1_000_000, 3)`. Compute durations from the original
  high-resolution readings before converting, not from rounded timestamps.
- Every numeric timestamp or duration field in observability output MUST end in
  `_ms`. Round reported milliseconds to three decimal places; format textual
  millisecond values with three fractional digits. Precision is not an accuracy
  guarantee. Internal clock readings and integer audio positions are not subject
  to this reporting-unit conversion.
- Reject vague names such as `latency` and unanchored `elapsed_ms`. Use explicit
  boundaries, such as `adapter_queue_delay_ms` (enqueue to dequeue),
  `first_audio_gen_ms` (documented generation start to first generated audio),
  and `worklet_first_render_ms` (first source-sample render timestamp).
  Document whether each field is a timestamp or duration, its origin, start/end
  boundaries, and whether observation occurs before or after the operation.
- Shared envelope timestamps `mono_ms` and `render_clock_ms` are permitted when
  the event name identifies the boundary and the clock origin is explicit.

## Clock-domain isolation and dual-clock records

- Timed trace records MUST include `ts_utc` and the appropriate monotonic `_ms`
  event timestamp with its `clock_domain`.
- Never compute durations or latencies with wall-clock functions such as
  `time.time()`, `Date.now()` or UTC log timestamps. Use monotonic readings.
- Keep ISO-8601 UTC `ts_utc` strictly for human log correlation. This human-readable
  field is the explicit exception to the numeric `_ms` naming rule; it MUST NOT
  be a latency operand or an authoritative trace-ordering clock.
- Record explicit `clock_domain` alongside timestamps: `backend_monotonic`,
  `browser_perf_now` or `browser_audiocontext`, according to the clock actually
  sampled. Use `mono_ms` for backend/browser performance-clock readings and
  `render_clock_ms` for AudioContext/worklet readings. Identify the clock
  instance/origin as well, including process/boot or AudioContext lifetime where
  needed; a domain label alone does not establish a shared origin.
- HARD PROHIBITION: never subtract timestamps across different clock domains
  without explicit, documented clock-offset calibration. The calibration must
  identify both clock instances, offset convention, validity interval and
  uncertainty. Different origins within one domain also require a verified
  mapping; equal units, a shared host or similar wall times are not proof.
- Use monotonic millisecond timestamps for latency metrics and trace ordering
  within verified clock origins. Preserve sequence/sample order to resolve ties
  from rounding. Do not subtract unrelated per-span elapsed values or report a
  global ordering across uncalibrated clocks.

## Integer audio-position contract

- Never replace integer sample coordinates with milliseconds for playback state,
  chunk alignment, stop/discard, truncation or replay.
- Audio-position telemetry MUST report integer `sample_start`, `sample_end` and
  `consumed_samples`, paired with `sample_rate_hz`. Define ranges as half-open
  `[sample_start, sample_end)` and identify their source/delivery sample domain.
  Distinguish source sample rate from the device/render sample rate.
- Derive durations only for reporting:
  `round(consumed_samples * 1000 / sample_rate_hz, 3)`, under a boundary-specific
  `_ms` name. Sample position is not a wall/monotonic timestamp and does not
  establish audibility. Queued, transmitted and render-consumed samples are
  different observations; underrun silence must not advance source consumption.

## Four-hop correlation and speculative release

- Full four-hop traces MUST propagate `session_id`, `turn_id`, `generation_id`
  and `delivery_id` from client input through gateway and engine to client
  render. Preserve distinct observations for engine audio ready, adapter
  receipt/enqueue, gateway serialization/successful send and client first render.
  Capture the actual boundary, not a nearby scheduling or logging callback.
- Give each identity an explicit producer/owner and lifetime. When existing
  subsystems use scoped aliases such as `request_id`, `response_id` or
  `audio_generation_id`, retain verified mappings rather than assuming equality.
  Replay must retain its source mapping and distinct delivery/generation identity.
- If an identity is not yet allocated or a mapping is unavailable, explicitly
  mark it unbound/unknown and report the trace incomplete. Never fabricate an ID,
  infer correlation by timing, or reuse a business epoch as a native turn ID.
- Engine first-audio events MUST include `speculative_release`, captured from
  the owning request state at that observation. Distinguish unreleased/held,
  released and non-speculative output, and dropped/fenced state where applicable;
  preserve unknown state explicitly. Do not infer release from the first chunk.
  Generated audio, release/commit-to-speak, successful send, render consumption
  and physical playback are separate boundaries, not interchangeable receipts.
- Treat native speculative release state separately from similarly named fields
  such as gateway transcript-character release counts. Do not equate a first
  chunk with completed work, client rendering with device audibility, or local
  invalidation with confirmed cancellation of native GPU work.

## Compatibility, privacy and verification

- These are mandatory acceptance criteria for affected observability changes,
  not a declaration that existing instrumentation already complies. Preserve
  existing public wire fields and capability negotiation; use explicit mappings
  for aliases such as `start_sample`/`end_sample` and `sample_start`/`sample_end`.
  Do not silently rename legacy fields or change their meaning to satisfy a rule.
- Inspect structured-log allowlists, schemas, consumers and persistence before
  adding telemetry. Ensure required IDs, clock metadata and state snapshots are
  actually emitted, not silently omitted; keep strict/versioned schemas and
  backward compatibility explicit. A guideline edit does not authorize runtime
  code migration, protocol changes, service operations or benchmark attempts.
- Keep labels and diagnostic output bounded. Avoid duplicate terminal events and
  timers; account for failure, cancellation and disconnect cleanup. Logs are not
  automatically synthetic: exclude credentials, raw private audio and unnecessary
  transcript/history payloads from routine output.
- Use focused existing tests or bounded authorized traces to verify units,
  timestamp origins, ID mappings, speculative snapshots and success/failure
  boundaries, including the negotiated playback branch. Documentation-only edits
  need content/reference checks, not GPU or live-service tests. Source inspection
  proves instrumentation intent, not measured latency, deployment activation,
  complete trace correlation or physical playback.
