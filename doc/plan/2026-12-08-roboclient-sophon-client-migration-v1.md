# RoboClient to Sophon thin audio-client integration

- ID / stable record family: `2026-12-08-roboclient-sophon-client-migration-v1`
- Proposal revision: **v2**, 2026-12-08. Stable artifact names retained; this supersedes v1 design choices, not another active plan.
- State: `AWAITING_USER_CONFIRMATION` for implementation.
- Owner: primary planner (`sophon-plan` responsibility).
- Detailed deliverable: [HTML v2, current/target/sequence SVG diagrams](../protocol/RoboClient_Sophon_Migration_Plan_v1.html).
- Current-process baseline, user-designated and unchanged: [RoboClient v2 call chain and dataflow](../protocol/RoboClient_v2_调用链路与数据流.html).
- Evidence, requirements confirmation and implementation approval status: [CHECK](../check/2026-12-08-roboclient-sophon-client-migration-v1-CHECK.md).

## Confirmed objective and requirements

The user explicitly confirmed:

1. Replace the runner at `live/live_test.py`, keeping all automated offline/regression suites intact.
2. Play Sophon response audio directly in the gateway's output format; do not retain legacy external text-to-TTS.
3. Gateway owns all tool definitions, execution and conversational completion. RoboClient is audio/UI only and handles existing session/diagnostic events; no duplicated business logic.
4. Bypass client VAD and continuously stream PCM; gateway/upstream owns VAD/barge-in. Investigate robot hardware/software AEC and prioritize continuous-stream/interruption regressions rather than legacy VAD-drain bugs.
5. Use `doc/protocol/RoboClient_v2_调用链路与数据流.html` as the current RoboClient process and update the integration plan accordingly.

The requests to continue/update authorize this planning revision and source inspection, not implementation, product tests, native/device/model/network/service actions or installs. Requirements confirmation is recorded as actual user direction, not inferred implementation approval.

## Changes from v1

- Exact replacement filename and direct audio/gateway-only ownership are settled, not open questions.
- Primary compatibility face is Live `/v1/live/sessions`, matching `live_test.py`; remove default S1B/Realtime adapter. Actual selected sophon-mario endpoint must be verified privately; no implicit endpoint/protocol fallback or direct native access.
- Replace all three Python application gate layers plus verify native callback continuity. One VAD flag or permanently setting LISTEN is insufficient.
- Wake does not gate PCM or send robot actions; UI/transport controls session lifetime. Replace legacy session timeout/VAD/text-reset coupling.
- Remove external TTS/RBTCM/intent/goodbye paths and old runner's canned `RESULTS`/commentary responder from new wiring.
- Legacy VAD drain/command mismatch observations remain historical findings, not repair phases or acceptance requirements for bypassed code.
- Add explicit AEC/reference, continuous native source and gateway playback-control compatibility gates.

## Current-to-target mapping

User baseline sections 1-3: retain App composition, subscriber-first startup/reverse owned cleanup, serial EventBus, native child with worker/callbacks and two IPC directions where needed. Baseline sections 4-5/10: bypass LISTEN-only manager audio, wake suppression, `_vad_open`, wake/session audio gate and CloudClient trace prerequisites. Native backend must emit every processed source frame, not only VAD segments.

Baseline sections 6-8/11: replace text-to-body-TTS with gateway PCM player; remove local VAD-triggered stop-all, NLU/semantic-end-to-body actions and synthesized goodbye. Gateway event controls local playback; client does not decide business completion. Baseline sections 2/9: do not wire dormant LifecycleController or outbound-only RBTCM into thin-client default. Baseline GUI hold-to-talk becomes connected continuous capture, not press/release segmentation.

Detailed module/event map and three updated dataflow diagrams are in HTML sections 03-05. Preserve original process HTML and sibling source unchanged.

## Source findings and unresolved contracts

### AEC / continuous processed source

CODE-CONFIRMED, source only: vendor resource configurations set `aec_on=true`, level 5, FFT 512. Four-mic variant expects two references/three outputs; one-mic variant and runtime-looking artifact expect one reference/one output. Top-level config selects `cae_mode="mmsp"`; VTN templates can be dynamically modified. No verified active chain, hardware DSP enable/readback or loaded resource identity.

Native callback is interpreted int16 -> float32; its `channel` is not selected/deinterleaved. Python does no AEC. Current external text-to-TTS gives no proof that new direct PCM playback reaches reference channels. GUI sounddevice input has no explicit AEC/reference configuration.

P0 needs SDK/header/native bridge contract for `avvtn_python_init` audio signal stage, channel/rate, reference routing and continuous emission including silence/playback-only. If callback is natively segmented, obtain existing continuous processed-output API or propose a scoped native change. Python cannot reconstruct omitted frames; do not substitute raw mic and claim post-AEC.

Actual device qualification must distinguish software settings, active hardware/software state, working new speaker reference and effective far-end-only/double-talk suppression. AEC flags/wake debounce/server VAD do not prove effectiveness. No vendor archive/license contents inspected.

### Existing gateway ownership / interruption

CODE-CONFIRMED: `live_test.py` uses Live start/started and PCM16LE append but performs frontend mock commentary replies. These replies must not migrate. Existing local `live/mario_gateway.py` rejects frontend commentary/thinking and keeps gateway business ownership; query-evidence eligibility and finite existing coordinator limits remain unchanged.

CODE-CONFIRMED gap: inspected relay start schema allows query evidence but not playback evidence; downstream allowlist omits playback reports/control acknowledgements. Underlying `sophon_live.gateway` has negotiated playback controls, while baseline Live can send continuous idle/mixed-owner output. Server queue clearing alone cannot retract audio already buffered on the desktop/device.

P0 must inspect actual selected gateway control/session contract across every hop. Reuse existing supported controls if present; if this relay is selected, coordinate a bounded gateway-owned revision for existing playback capability/control/report pass-through and obtain approval for that scope. No silent S1B/native bypass, invented diagnostic protocol, local VAD, silence heuristic or false parity claim. No generic Mario runtime inspection is needed; later bounded Mario questions use the reference route.

## Ownership, profile and file scope

- Planner: this plan, its CHECK, existing HTML and task-specific CURRENT pointer only.
- Proposed one product implementation owner: `clients/roboclient/` package, continuous source/optional IPC, `cloud/sophon_live.py`, direct PCM player/null sink, existing-event UI/diagnostics, config/tests/README; relevant replacement usage docs. Original source remains read-only.
- Existing gateway owner: initial compatibility assessment read-only; any later relay/native change requires explicit scope and coordination, never competing writes to active work.
- Device/test owner: later finite authorized AEC/output qualification only.

Affected profile: Live gateway. Current document checking uses Windows `windows-control` Python 3.14.7 and standard library. Future product checks use exact selected `windows-test`/`linux-test` executables and available imports, separately identified. Read actual client/install/test manifests; RoboClient websockets >=13,<17 and current shared test pin 17.4 do not overlap. Propose isolated client compatibility/environment contract; no silent shared upgrade/install.

No backend/product/test/source file edits now; no source move/copy, vendor asset copying, private corpus/log inspection, native imports/extraction, network, mic/speaker, model, service, upload or Git lifecycle authority.

## Phases and acceptance

| Phase | Owner / scope | Exit gate |
| --- | --- | --- |
| P0 contracts | Planner; bounded capture/gateway source evidence | Viable continuous processed-source and existing all-hop playback-control contract; exact scope/resources/owners and actual approval before code. Device evidence can remain explicitly pending for P4. |
| P1 foundation | One product owner; isolated thin client/fixtures/tests | No local tools/TTS/VAD/wake gating/actuation; retained App/bus lifetime patterns; safe isolated fixture startup; existing regressions untouched. |
| P2 capture + Live | Same owner | No pre-ready audio; exact continuous sample order/count through silence/playback/tool wait; PCM format/conversion/packetization; bounded gap/overrun/handshake/reconnect failures. |
| P3 player + controls | Same owner | Direct gateway PCM; gateway-triggered scoped fences, late-chunk rejection, capture independence, accurate sample consumption, cleanup; no local business completion. Missing control path cannot qualify. |
| P4 qualification | Separately authorized device/test operator | Active frontend/reference/channel identity; finite silence/near-end/far-end/double-talk checks; no false echo-only interruption and genuine near-end interruption under agreed criteria; actual consumed/physical evidence distinct. |
| P5 replacement | Existing product owner coordinated by planner | New documented runner replaces interactive entrypoint; optional replay has no canned tool responder; all automated suites retained; reversible cutover. |

Detailed positive/failure matrix in HTML section 10. Prefer RED/GREEN through real consumer interfaces for implementation: continuity despite no VAD/wake and during tool/output waits, no client business outputs, exact PCM, output-pressure independence, all-hop existing controls, stale/fenced PCM, device-fake failures and joined cleanup. Retain relevant existing Live/gateway/player/scenario tests, not blanket GPU/full suite.

Do not mark device AEC/native continuity/interruption qualified from fixtures or configuration. No arbitrary server response terminal is invented for baseline S2. Client player drain is not conversational/tool completion. Existing coordinator capability/multi-turn limits are not expanded by client migration.

## Observability and safety

Apply mandatory observability rules to later changed instrumentation: three-decimal boundary-specific `_ms`, dual clocks and explicit clock instances, no uncalibrated cross-clock subtraction, integer half-open source/reference/render sample domains/rates, real session/turn/generation/delivery mappings and honest unknown/incomplete trace/speculative state. Preserve wire contracts/versioned aliases; do not add backend telemetry migration implicitly.

Keep actual deployment/interpreter/device values private; normal logs allowlist IDs/status/lengths, no payload audio/text/history/hex/tokens. Original assets/licenses remain private. Source sync, if separately requested later, preserves mandatory root exclusions `.claude/`, `.worktree-policy.yaml`, `AGENTS.md`, `CLAUDE.md` and non-source/private artifacts; upload is not activation.

Corrections follow the canonical six boundaries without fixed retry quotas or filename-only reapproval. Only seven material categories justify affected-work stop/user decision: scope/acceptance; safety; unauthorized/conflicting resource; new high-risk operation; disproved foundational assumption; possible damage; approach cannot meet acceptance within boundaries. Record evidence/consequence/smallest correction/owner/next transition. This planning revision remains awaiting approval, not automatically BLOCKED by technical findings.

## Rollout / next action

Coexist -> offline continuity/ownership/fence gate -> separately authorized AEC/control/device gate -> documented runner replacement. No silent mock fallback, old-code deletion, backend rollback, reset/cleanup/service restart/automatic commit. Stop only new owned resources and restore launcher/config selection if rollback needed.

Present v2 HTML and actual checks. R1-R6 are settled; do not ask again whether client VAD/external TTS/client tools should remain. Next evidence is the continuous audio SDK contract and selected gateway playback-control surface. Obtain explicit approval for the resulting viable implementation revision/resources; unchanged approved phases then continue continuously. Current requests authorize plan update only.
