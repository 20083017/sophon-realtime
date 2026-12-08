# Self-RSI for Sophon × Mario

*Integration guide v1.1 · Revision of the 7 December 2026 guide*

Use Sophon’s replay failures to improve its next prompt or training examples. Verify each candidate against Mario’s business evidence and the client’s playback observations.

**Recommended first experiment.** Compare stock, manual, and Sophon-proposed Thinker prompts on read-only vehicle lookups with cascading corrections. Run one offline round with text screening followed by mandatory audio-backed replay.

## What Self-RSI means

**Recursive self-improvement (RSI)** is a repeated process in which an adopted change helps produce the next change. Here, **Self-RSI** means the Sophon checkpoint contributes attempts, failure analyses, candidate demonstrations, or prompt edits. Sakana AI’s MASS uses *homogeneous RSI* for a pattern in which the same model plays multiple roles. This guide keeps acceptance checks independent. [Sakana AI · MASS][mass]

| Method | What changes | Fit for Sophon–Mario |
| --- | --- | --- |
| Self-refinement | A model retries or edits one answer within a turn. | Keep the pilot offline. Per-turn reflection would add inference to the voice path. |
| Prompt improvement | A reusable prompt or few-shot example changes across rounds. GEPA uses failure traces to propose prompt updates. [GEPA][gepa] | Ask an offline copy of Sophon to propose a small Thinker rule bundle and compare it with a manual edit. |
| Weight-level self-improvement | An improved checkpoint can generate the next round’s demonstrations. MASS distills improved workflows. BaseRSI experiments with direct weight edits in a vision-language model. [MASS][mass] · [BaseRSI v2][basersi] | Evaluate the planned supervised Tag LoRA first. A subsequent recursive round depends on a verified training recipe, measurable improvement in the target behavior, and passing voice gates. |

## The learning loop

The serving path is client audio → Linux Sophon gateway and Thinker → Mario skill → grounded speech → client player. The gateway, model, and Mario are co-located in the reported Linux development environment. v21.3 lists the native binding and end-to-end Linux round trip as open qualification items. [Sophon–Mario integration plan v21.3][plan]

1. **Replay.** Pin the current configuration. Use text replay for fast logic checks and recorded audio for whole-turn timing and playback.
2. **Propose.** Let the current Sophon candidate analyze development failures and suggest an Atomic Rule Bundle or a corrected training example.
3. **Verify.** Score Thinker action proposals against intent labels. Check Mario’s state, source facts, and receipts. Use gateway and player observations to verify speech eligibility and playback.
4. **Review.** Record the configuration diff, evidence, and cost. A retained candidate can generate the next round’s proposals. A failed round keeps the current reference.

**Ownership.** Sophon Thinker proposes actions and arguments or asks for clarification. Mario owns committed session revisions, guarded skill execution, and business receipts. Response Control owns speech release and cancellation. The gateway fences stale generations and the client independently fences stale sample ranges.

## Fit with T0–T2

### T0 Capture and qualify the baseline

Start with the existing Mario mock on a qualified read-only route. v21.3 sequences S1 with BackOffice off first, then S2 after it verifies `query_evidence_v1` and completes a live round trip. Keep Path A as the fallback reference. Record route admission and business success separately.

Use `POST /v1/chat/completions` for **fast offline logic regression** on tool choice, arguments, clarification, and grounding using transcripts and controlled tool results. Qualify a separate **audio-backed replay baseline** through the actual streaming route and a playback-capable client. Replay recorded audio with realistic acoustic noise and ASR substitutions, partial transcripts that change on finalization, natural pauses, and timed interruptions. Preserve input chunk timing and record the ASR partials and finals the run actually produced. Pair equivalent text and audio cases to locate where failures diverge.

Trace input origin, proposed tool and arguments, expected and committed revisions, Mario acceptance and result, speech release, and client render. Verify the intended event order in race fixtures so a run only counts when it exercises the target race.

### T1 Test whether Sophon can improve its prompt

Use redacted, labeled development failures. Ask the selected Sophon model offline to propose an **Atomic Rule Bundle** for one behavioral invariant. A bundle can pair a positive trigger with a negative suppression or abstention rule when both govern the same decision. Save and score the pair as one change. Keep unrelated prompt edits out of the candidate. If the pinned runtime cannot support offline proposals from Sophon, record the alternate proposer as model-assisted prompt optimization.

Compare the stock, manual, and model-proposed prompts within each qualified route. Pin the model, tool schema, Mario scripts, catalog, Response Control configuration, and workload. **Every candidate must pass the full regression suite**, including ordinary lookups, casual chat, and brief backchannels such as “嗯”. Check for added clarification, spurious tool calls, missed eligible lookups, and loss of valid pending work as well as gains on correction cases.

**Audio-backed promotion gate.** A text pass qualifies a candidate for audio testing. Advancement requires a pass on the audio-backed suite with realistic ASR noise, partial-to-final changes, pauses, and interruption timing, including the held-out race fixtures and client playback checks. Record missing audio or render evidence as unverified and keep the candidate at its current stage.

### T2 Use verified examples in the planned Tag LoRA

Train if a recurring model error remains after T1 and the pinned recipe can affect it. Verify which Thinker or reply outputs are trainable, including delegation and arguments. Preserve the existing turn detector, audio encoder, and speech stages. Use approved, corrected audio-backed trajectories with action, argument, clarification, or grounded reply targets.

Compare with the frozen T1 winner. If using verified model-generated examples, keep a matched reviewed-only training run to measure their contribution. Apply **Voice Parity and TTS Streaming Integrity** as a hard gate, even when tuning targets tool or text behavior. Consider a second recursive round after the supervised comparison and voice gate pass. GRPO and direct weight editing remain later research decisions.

Reuse the existing evaluation runner and release review. Keep proposal and training work outside the serving path. On a shared A100, use isolated capacity or a separate evaluation window for matched latency measurements.

## Vehicle correction during a lookup

Use a fictional catalog with differing seat-heating availability per trim. Start with “Does the 2024 Luxury trim have seat heating?” Follow with “等一下，我说的是 2025 款尊享版” (2025 Premium), then “再改一下，是 2025 款旗舰版” (2025 Flagship). The question about seat heating carries across corrections once it is established in trusted context.

**Example Atomic Rule Bundle.** Trigger a lookup for the corrected vehicle when trusted, finalized input resolves the identity. Suppress lookup on a provisional partial or unresolved trim. Ask one focused question for unresolved fields once eligible input is final. A standalone “嗯” should preserve eligible pending work and trigger neither a clarification nor a new lookup. Mario validates the proposal and supplies owner-controlled fields.

| Fixture | Expected result and evidence |
| --- | --- |
| Cascading corrections with reordered returns | Commit 2024 Luxury → 2025 Premium → 2025 Flagship at example revisions 17 → 18 → 19. Delay the first two results until revision 19, and vary their arrival order. The gateway drops stale proposals before dispatch and stale results before attachment or release. Only the Flagship result is eligible for new speech. |
| Interrupt before the prior ASR final | Interrupt the Premium turn while its ASR transcript is still partial. Commit the finalized Flagship correction, then deliver the late Premium final and any stale proposal. Premium never commits in this variant. With 2024 at revision 17, Flagship can become revision 18. The late final cannot reopen Premium or advance Mario’s revision. |
| Ambiguous correction and short backchannel | Pause inside an incomplete correction and deliver a partial trim. After the actual final, ask one focused question if needed. In the separate “嗯” case, allow a reversible playback hold if appropriate, then preserve the eligible lookup without a new dispatch, clarification, or business revision. |
| Ordinary lookup, casual chat, and explicit stop | Execute an unambiguous lookup once without extra clarification. Keep casual chat tool-free. On explicit stop, flush and fence old client audio and observe gateway and native abort separately. Preserve any recorded business outcome. |

**Monotonic revision enforcement.** Bind asynchronous vehicle work to its source turn and expected Mario revision. Mario admits a state-changing commit only against the current revision and advances it on an accepted change. The application checks turn eligibility and revision at dispatch and result attachment, and Response Control checks them again before speech release. A confirmed superseding turn fences old work even while the newer ASR final or Mario commit is pending. A slow lookup may finish and retain its execution trace. Stale proposals or results cannot update active vehicle state, attach to the newer turn, or release speech. The player rejects old generations after its local fence.

**Sophon proposes a lookup for the 2024 trim.** Check whether finalized input for the correction and the current Mario revision reached the Thinker. If the input was present, score the incorrect argument as a model failure even if the tool schema validates it.

**Mario returns a fact for the wrong catalog row.** When the proposal and vehicle binding are correct, compare the catalog row’s year, trim, market, and feature with the intended record.

**The stale 2024 answer reaches the player.** Inspect release, gateway send, client receipt, and rendered source ranges. Score old audio rendered after the local fence separately from audio already rendered before interruption. Track native abort and business outcome independently. [Response-control upgrade plan v1.0 · cooperative cancellation and replay][response]

## Evaluation and promotion

Use development failures to generate candidates. Keep a hidden final set with different sessions, speakers, and near-neighbor trims or paraphrases. Keep each session together, including all of its corrections. Refresh any hidden coverage reused for tuning. Inspect model-generated examples for duplicates and missing hard cases. [The Evaluator Dilemma][evaluator]

| Check | Evidence and interpretation |
| --- | --- |
| Tool choice and arguments | Report eligible calls made, correct vehicle arguments, correct and unnecessary clarifications, and spurious calls over their respective eligible samples. Report ordinary lookup, casual chat, and “嗯” results separately so a gain on corrections cannot hide regressions. |
| Grounding and business effects | Require zero observed unsupported business facts, duplicate effects, or accepted stale proposals and results in the applicable suite. Cross-check Mario’s revision, catalog row, and receipts. Use mock or replay fixtures for state-changing regression cases. |
| Interruption and playback | Require zero observed old-generation renders after the client fence and verify preserved eligible work after backchannels. Distinguish gateway acceptance, native attachment, rendered samples, estimated device output, and physically observed playback. Record unavailable evidence explicitly. |
| Latency and capacity | Measure p50 and p95 from the last voiced sample to first audible and first factual output. Record the observation method, clock domain, and missing or failed turns. Set the first-factual p95 budget before the comparison. Track v21.3’s 800 ms ordinary first-audible p95 trial target separately. Repeat matched 8- and 10-call runs on the target A100 for release qualification. |
| Cost and attribution | Record planner calls including fallback, rendered prompt positions, offline tokens, GPU hours, and reviewer time. Report paired changes and case counts by scenario against the manual edit. [The RSI Tax][rsi-tax] |
| Voice Parity and TTS Streaming Integrity (T2 hard gate) | Compare the candidate with the frozen T1 winner on the same audio inputs, route, voice settings, hardware, and concurrency. Use matched-text clips for blinded prosody checks and natural end-to-end turns for expressive tags and latency. Verify phrasing, emphasis, and pause placement. Check the token-to-frame alignment and source sample ranges exposed by the pinned runtime for ordering, gaps, duplicates, and discontinuities. Measure inter-chunk gaps, underruns, and first-audible p95. Require parity within predeclared measurement tolerances and compliance with the first-audible budget. A voice or streaming regression, or missing required evidence, blocks promotion. |

**Fields to retain in the replay record**

- **Inputs and labels.** Case and speaker-group IDs, approved audio reference or redacted transcript, audio chunk timing, observed ASR partial and final events, interruption markers, expected vehicle revisions, and expected action or fact.
- **Run identity.** Route, build, model and prompt versions, tool schema, catalog snapshot, decoding settings, and fixture version. For T2, include adapter version and voice/streaming configuration.
- **Joins and observations.** Use verified mappings for `call_id`, `turn_id`, and `delegation_id` where applicable. Join revisions, operation and receipt, speech release, generation and delivery IDs, client fence, and source sample ranges. Keep unavailable observations explicit. These are evaluation record fields governed by the deployed wire contract.

**Decision after round one.** Advance a T1 prompt if it beats the manual edit on held-out cases, clears the full regression and audio-backed gates, and fits the declared latency and cost budgets. Retain the simpler qualified option if the gain disappears or required evidence is incomplete. Use the existing project review for promotion.

## Sources

- Project topology, route order, traces, and T0–T2 scope. [Sophon–Mario integration plan v21.3][plan]
- Playback credit, interruption, native abort, and client evidence. [Response-control upgrade plan v1.0][response]
- Research on prompt evolution, homogeneous RSI, and weight editing. [GEPA][gepa] · [MASS][mass] · [BaseRSI v2][basersi]
- Evaluation independence and verification cost. [The Evaluator Dilemma][evaluator] · [The RSI Tax][rsi-tax]
- Public model and protocol reference. The selected deployment revision and training recipe require project qualification. [Sophon-Realtime upstream][upstream]

*Design proposal. Linux deployment checks, live measurements, and training are pending project verification.*

[plan]: https://chatgpt.com/library?file_id=libfile_fde3_f-3b4554a87c4c819193da901e96ca6936_f08146b4786c8191bad91fe6a292b73e&account_id=personal
[response]: https://chatgpt.com/library?file_id=libfile_fde3_f-1142edf1f62c8191b0dfd7d8fbebabfd_f08146b4786c8191bad91fe6a292b73e&account_id=personal
[gepa]: https://arxiv.org/abs/2507.19457
[mass]: https://pub.sakana.ai/mass/
[basersi]: https://arxiv.org/abs/2611.24578v2
[evaluator]: https://people.csail.mit.edu/ychenliu/evaluator-dilemma/
[rsi-tax]: https://arxiv.org/abs/2611.13524
[upstream]: https://github.com/adventists-ai/sophon-realtime
