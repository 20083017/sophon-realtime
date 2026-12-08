# S1B minimal orchestration / async ASR / latency evidence — v3 CHECK

Plan: [canonical v3](../plan/2026-12-08-conversation-latency-instrumentation-v1.md).
State: BLOCKED (category3 selected-Linux current-source check; local Step2 PASS).
Phase: Step2 local implementation/verification complete;272PASS,10Python compile0. No active child; required Linux current-source verification/activation outstanding, no resource authority inferred.
Owner: primary sophon-plan. V3 approval below governs; following v2 approval is historical. Actual v2 approval: user said "approve and please continue help me optimze the s1_b process" after v2 presentation. Offline P1-P4/resources approved; live remains HOLD.

## Step2 final local handoff — implementation retained, Windows offline PASS

Approved metadata transport AND approved annotation integration are implemented; no design/annotation reapproval is pending. Original category5 source-level blocker is resolved by the ordered, exact-buffer native adapter and immutable request snapshots, CHECK-CONFIRMED in Windows memory/AST tests. Native model/runtime activation is NOT confirmed. Current remaining boundary is category3: required current-source selected-Linux product verification cannot be performed under the retained no-upload limit. Do not promote old Linux/v2 tests or installed editable Tag1.5.0 into evidence for this local1.6.2-source delta. This blocks overall DONE/activation, not retention of the passing offline fix.

Final owners: all children finished; primary owns final source/check handoff and any targeted correction. Native owner handed core23PASS + existing6PASS to primary; primary completed metadata-only exact-state handler and genuine request-ID latch receipt, then integrated the actual producer roundtrip. Live owner handed169PASS before final receipt strengthening; annotation owner handed67PASS. These overlapping interim totals are NOT added together. Final assembled affected suite is272run/272PASS/0skips, exit0, Windows-test CPython3.12.16. Selected Linux current-source tests unrun; no upload/install/model/ASR/service/deployment occurred.

Exact changed scopes (pre-existing content retained):
- Product: live/sophon_live/realtime.py, live/sophon_live/adapters.py, tag/plugin/sophon_realtime/duplex.py.
- Annotation tooling/data: live/cases/s1b-tool-flow-v1/manifest.json, live/s1_browser_scenario.py, live/s1_browser_direct.py.
- Tests: new live/tests/test_s1_input_ingress.py, test_s1b_native_correlation.py, test_s1b_native_roundtrip.py, test_s1_browser_annotations.py; existing test_realtime_vad_segmentation.py ONLY approved manifest hash updated. Existing test_s1b_direct_readonly.py bytes unchanged; its guards/tests remain active.
- Usage docs: live/README.md, live/S1_BROWSER_TEST.md (readiness/annotation wording only); canonical plan/CHECK/CURRENT. No showroom plan, prompts, tool/protocol schema identifiers, dependency/install/config bindings, WAV bytes or unrelated files changed.

Metadata-only control latches exact state.audio_buffer after preceding append tail and updates only the owned metadata key, preserving unrelated metadata and the same native config/runtime/prompt/tools/policy objects/generation. It does not call the ordinary runtime rebuild. The native receipt echoes the exact update event_id only AFTER latch; Live requires BOTH this proof and matching owner, not generic metadata echo. Ordinary legacy updates delegate unchanged. Direct gateway buffers candidate onset until existing VAD allocates a real ID, preserving PCM/frame remainders/order and idle/trailing silence; the checked Live admission/policy methods are AST-identical to the dirty baseline.

Per-buffer voiced ownership survives preroll/remainder/merge/retry/follow-up/speculative release. Missing/mixed/retired/stale source is unbound/suppressed, never relabeled with current metadata. Independent review found a P1 in an intermediate quiet-remainder optimization: later zero fragments could dilute old voiced A and falsely select B. Primary reproduced RED, retained bounded per-sample provenance for <=319 remainder samples and added split/unsplit voiced-A and quiet-A regressions; GREEN29native tests. This was an ordinary in-scope correction, not an acceptance weakening. Genuine-latch proof also reproduced RED against a same-owner generic echo; strengthened receipt GREEN54Live/direct tests. Combined actual original Tag buffer/request/bridge -> adapter polling -> gateway -> application executes the real read-only fixture once; absent/mismatched/old tokens reject with zero operations, GREEN2tests. Intermediate fixture-only threshold/import-shadowing errors were corrected without changing VAD thresholds or production assertions.

Approved source endpoints now consumed by direct markers:14760/135840/78480 exclusive at24000Hz, user_approved_energy_estimate_v1, linguistic_ground_truth=false, pinned WAVs unchanged. Historical unannotated recordings remain incomplete. Provisional800.000/1800.000 ms diagnostic targets remain recorded, NOT offline gates or measured results. Target miss retains this fix and proceeds to same-run bottleneck diagnosis without model-attempt renewal.

Next: explicit source-only transfer/verification authority for selected-Linux CPU tests (mandatory sync exclusions unchanged), then separately authorize/reconcile activation of the actual installed plugin source and a NEW bounded diagnostic readiness window/attempt. Do not silently install/change editable roots or restart protected native services. No target/annotation reconfirmation is needed. Fresh receipt/unused allowance, one assistant diagnostic plus reserved human capacity and standard cleanup are still required; prior R12 URLs/receipts stay expired. Exact CLI/verification commands remain in CHECK. No latency/complete four-hop trace/physical-audibility or GPU-cancellation claim.

## Final Step2 commands and evidence (Windows offline only)

`<windows-test>` below is the exact `venv_python` from the private test-session binding, not a PATH alias. Role/OS/interpreter/import receipts are retained privately: Windows-test / Windows 11 / CPython 3.12.16. Private machine paths are intentionally not copied here.

Actual final combined invocation: `<windows-test> -B -c <program below>`, exit **0**, **272 tests PASS**, no skips. The program is copied verbatim from `combined-final-command.json`:

```python
import unittest,sys
loader=unittest.defaultTestLoader
suite=unittest.TestSuite([loader.discover('live/tests',pattern='test_s1b_native_*.py')])
for name in (
 'live.tests.test_s1_input_ingress','live.tests.test_s1b_direct_readonly',
 'live.tests.test_realtime_query_readiness','live.tests.test_realtime_terminal_status',
 'live.tests.test_realtime_timing','live.tests.test_ui_mode','live.tests.test_s1_adapter_acceptance',
 'live.tests.test_realtime_vad_segmentation','live.tests.test_s1_browser_annotations',
 'live.tests.test_s1_browser_direct.DirectSequenceTests','live.tests.test_s1_browser_direct.DirectRunnerTests',
 'live.tests.test_s1_browser_direct.DirectEvidenceTests','live.tests.test_s1_browser_latency',
 'live.tests.test_s1_recording_integration'):
 suite.addTests(loader.loadTestsFromName(name))
for test in loader.loadTestsFromName('live.tests.test_s1_browser_scenario.ScenarioTests'):
 if 'test_actual_chrome_' not in test.id():suite.addTest(test)
result=unittest.TextTestRunner(verbosity=1).run(suite)
sys.exit(not result.wasSuccessful())
```

Actual final compilation (private task-owned `PYTHONPYCACHEPREFIX`), exit **0**, all 10 files:

```bash
<windows-test> -B -m py_compile   live/sophon_live/adapters.py   live/sophon_live/realtime.py   tag/plugin/sophon_realtime/duplex.py   live/s1_browser_scenario.py   live/s1_browser_direct.py   live/tests/test_s1_browser_annotations.py   live/tests/test_s1b_native_correlation.py   live/tests/test_s1_input_ingress.py   live/tests/test_s1b_native_roundtrip.py   live/tests/test_realtime_vad_segmentation.py
```

Additional final preservation assertions, exit **0**: native runtime/prompt method ASTs and long prompt literals match the saved dirty baseline; Live `_guard`, `_queue_tool`, `_validate_tool_call`, `_sys` ASTs unchanged; existing direct-readonly test bytes unchanged; all three WAV hashes and approved endpoints/rate verified. Scoped `git diff --check`, exit **0**, emitted only non-fatal LF-to-CRLF warnings; no newline normalization performed. Final documentation acceptance also exited **0**: all four new untracked tests passed AST/whitespace checks; canonical state, embedded command syntax and affected document references passed; other CURRENT plan sections were preserved byte-for-byte. Receipt: `final-handoff-checks.json`. The final scoped `git diff --check` after handoff edits also exited **0**, with only the same non-fatal newline warnings.

Authoritative private evidence directory: `s1b-step2-parent-20261208-session1` under the user-local Sophon evidence root. Leaf files: `combined-final-command.json`, `combined-final.log`, `compile-final.log`, `final-source-checks.json`; targeted RED/GREEN logs: `fragment-provenance-*`, `latch-proof-*`, `native-handler-*`, `quiet-remnant-*`, `vad-pin-*`, plus `roundtrip-final.log`. Logs retain actual failures and subsequent corrections, not just passing summaries. Annotation/Live/native owner receipts remain supporting overlapping evidence, not additional independent test totals.

Selected-Linux current-source regression, real Chrome/native/model/GPU/ASR, real Silero inference, loaded-plugin activation, full trace correlation, measured latency and physical audibility: **UNRUN / UNVERIFIED** for this batch. Inert local HTTP acceptance fixtures do not qualify as product/model-service testing. Earlier installed-source reads and old Linux passes are not current-source activation/qualification evidence.

## Step2 actual user approval — metadata transport and annotation integration

Actual user approved: "Approve the existing `session.metadata.input_item_id` transport for bounded v3 ordered buffer/request correlation, retaining all ownership guards, frozen instructions/tools invariants, and offline-only limits." Also approved exclusive24000Hz endpoints turn1=14760,turn2=135840,turn3=78480 and manifest/consumer integration in this offline batch. No further annotation or transport approval is pending for that specified objective.

Implementation acceptance: metadata-only session.update must not mutate/reload/reset native instructions/tools/direct policy; only ordered identity latching before corresponding audio and immutable originating-request owner snapshots. No latest-session-metadata stamping at planning/publication. Missing/mixed/mismatched/stale owners fail closed. Preserve prompts/tool schemas/showroom plan, unrelated dirty content, legacy behavior and all Live guards. Approved annotation provenance is user-reviewed ENERGY ESTIMATE, not exact linguistic ground truth; keep WAV bytes/pins and historical evidence meaning unchanged. No live/models/services/ASR/deployment/install/upload authority follows.

Owners: primary correlation/Live test scope and canonical records; tooling owner manifest/direct-scenario/annotation consumer and focused tests only; server operator bounded read-only follow-up on installed update/state hooks to establish first-buffer latch before product correlation edits. No duplicate writer. Inspect actual installed control ordering/state creation; configuration transport alone does not prove buffer ownership. Continue unchanged authorized implementation/tests continuously; only a confirmed canonical material boundary stops affected work. Passing annotation work does not close correlation acceptance.

### Step2 concrete native adapter decision and ownership handoff

Installed-source follow-up (five bounded reads, exit0) proves no supported pre-audio state-aware plugin hook: prepare_runtime_config precedes create_session_state; runtime_config_for_update has no state; prepare_prompt_config is after PCM processing and may not run for early chunks. Evidence: installed plugin.py296-300,427-446; manager.py487-519; control.py262-289; runner.py972-1004; model_channel append path. Merely returning metadata in runtime config would violate acceptance.

In-scope implementation decision: reuse Tag's existing bounded framework-adapter pattern (_same_voice_patch/_fence_floor_patch) for a metadata-ONLY control interception with the exact session model_state.audio_buffer, waiting preceding append tail. Do not edit installed framework files or schema definitions. Only latch owned input identity and preserve/echo metadata; no native runtime/config-generation/prompt/tools/sampling reset/rebuild. Other control updates delegate unchanged. Version/API mismatch must fail closed for the negotiated correlation path, not fabricate ownership. Focused original-source AST tests must verify the exact-state/first-buffer and frozen-state invariant. This supplies the missing binding within the already approved Tag implementation objective; no new public control event or runtime operation is inferred.

One writer per scope: Native owner duplex.py + new Tag-focused test module; Live owner realtime.py/adapters.py/direct-readonly and focused ingress tests; tooling owner manifest/scenario/direct annotation consumers/tests; primary owns records and final combined producer->gateway->application join after writer handoffs. No overlapping source writers. Gateway must not forward onset PCM under the previous ID: bounded candidate buffering until actual VAD allocation, then ordered metadata latch before release, preserving remainders/order and idle/trailing silence. Mixed/ambiguous source ownership remains unbound, not borrowed. Parent verifies assembled behavior, not child status labels.

### Step2 annotation owner handoff and dependent-pin correction

Annotation implementation complete (correlation remains active): manifest now carries approved exclusive endpoints14760/135840/78480 at24000Hz with user_approved_energy_estimate_v1 provenance, linguistic_ground_truth=false and threshold-sensitivity-not-confidence-bounds. Manifest/scenario/direct consumer plus new test_s1_browser_annotations.py only; no WAV bytes or existing schema identifiers/tool text changed. Whole-manifest SHA256 is82fa72a1822f856bad802873c4d601ee569ab31dca52a1a222b338c2765137c1. Historical unannotated evidence stays incomplete; no retroactive annotation attachment.

Actual tooling-owner checks: initial RED18-test-development suite began with16 tests/exit1 for missing behavior, final Windows-control3.14.7 annotation suite18PASS/exit0. Combined Windows-test3.12.16 offline suite67PASS/exit0 (annotation, DirectSequence/Runner/Evidence, browser latency, recording integration and non-Chrome ScenarioTests); exact unittest loader script retained in private v3-approved-energy-annotations-20261208-session1/combined-offline-command.json. All3 changed Python files compiled on BOTH roles, exit0 each; safe control CLI help/stdout/empty-stderr and scoped diff whitespace check exit0. No browser/live fixture servers/models/remote operations.

Newly affected related support file, parent owns: live/tests/test_realtime_vad_segmentation.py separately pins manifest. Ran `<windows-test> -B -m unittest live.tests.test_realtime_vad_segmentation -v` RED exit1 (4 pin failures); changed ONLY the old whole-manifest hash to the approved new hash, retaining all assertions/audio pins; reran exact same command GREEN exit0,4PASS. This is ordinary consumer-pin alignment, not permission to weaken native lifecycle receipts or assertions. Parent evidence leaf s1b-step2-parent-20261208-session1 holds both logs/commands.json. Compile of parent-owned pin change and final combined checks pending other writer handoffs. Source versions after correlation edits require affected retest; do not add overlapping check counts as independent test totals.

### Combined acceptance seam — genuine latch receipt, not metadata echo

Installed old control already echoes preserved session metadata without latching a buffer. Therefore owner-value echo ALONE must not qualify native binding. The sender must distinguish the new state-aware latch acknowledgement (for example exact existing event_id request correlation emitted ONLY after successful native latch) from generic/old session.updated. Metadata requests must not manufacture their own receipt proof. Missing/stale/wrong/unbound acknowledgements, including same-owner generic echoes, must send no associated PCM. This adds no tool/schema definition or prompt change; it verifies the actual operation boundary required by approved ownership semantics. Parent combined roundtrip test owns the actual production Tag snapshot/publication -> Live gateway -> application join after Native/Live writer handoffs; hand-tokened fixtures alone are not acceptance.

## Latest v3 ingress authorization — current execution handoff

Actual user decision authorizes ordered gateway-to-native input_item_id ingress, bounded remote READ-ONLY installed native append-parser inspection, and conditional offline implementation in realtime.py/adapters.py/Tag duplex plus focused tests. Full decision is captured in plan. If parser strips/ignores/rejects append metadata, user explicitly requires STOP BEFORE product edits and smallest EXISTING supported alternative for one-line approval. Prior ingress-authority blocker below is historical and no longer awaiting that same approval.

Primary owns plan/CHECK/CURRENT and final classification; server operator owns installed-framework source-only inspection; waveform analyst independently proposes reviewed-candidate endpoints from three checked-in WAVs. No implementation child/writer yet. Private session2 baseline hashes capture current dirty source/records without reset/stash. No product edits, uploads, installs, protected probes, services/model/ASR calls or deployments. Existing prompt/schema/showroom/WAV/consumer files stay unchanged. Other active records preserved.

Current disposition: installed parser strips metadata; explicit Step1 STOP honored. Supported alternative below awaits one-line approval; waveform candidates await user signoff. Both analysis owners finished, no product writer/child active. Current approval is NOT permission to implement a stripped-field workaround. Provisional800.000/1800.000 ms targets already confirmed; no reconfirmation needed. Waveform proposals are unapproved annotations until user signs off.

### Installed-parser result — CODE-CONFIRMED, user-required STOP

ENV-CONFIRMED selected Linux CPython3.12.16; installed vllm-omni0.30.0/vllm0.30.0/duplexjev-vllm0.3.0; editable sophon-realtime-tag1.5.0. Installed plugin source is separate from uploaded tree (uploaded metadata1.6.2). Interpreter matches installed Tag startup selection and vllm shebang. No claim that a live process loaded either tree. No machine connection/reference paths in this record.

Actual chain: Realtime serving -> envelope/translate_realtime_command -> build_append_audio/decode_audio_append -> REALTIME_INPUT_HINT_KEYS selection -> AppendAudio.payload -> runner._on_append_audio payload reconstruction -> buffer.prepare_append. Top-level input_item_id and metadata.input_item_id are silently STRIPPED. Nested vad.input_item_id survives hint copying but final runner payload drops it. event_id becomes internal realtime_event_id, also absent from buffer payload. No parser error is needed to lose identity.

Distribution-relative installed source evidence (not checkout paths):

| Source | Lines | SHA256 |
| --- | --- | --- |
| `vllm_omni/entrypoints/duplex/serving.py` | 590-614,640-655 | `1a435e76f42364f075a5f63c52480c97d3fd45b6dcd3092addd50de9d18de16a` |
| `vllm_omni/engine/duplex/realtime_commands.py` | 117-138,210-211,294-345 | `3780c7e224a82d81373ae6f95b5a3be0ff8a5ccdac3b91378aad966eaa766765` |
| `vllm_omni/protocol/realtime/audio_input.py` | 55-71,163-166,225-271 | `d04a4170eb39a265785661a47ea6753024ada2e0acc285f5de986b93f246d2b7` |
| `vllm_omni/engine/duplex/commands.py` | 61-77,94-119 | `90601860622f8d4f16b0bd01d6bb5e10670c5c8284b252d6e6df1c481e1a13e8` |
| `vllm_omni/engine/duplex/session/runner.py` | 548-557,796-977; decisive878-895,972-977 | `b318b32fb65870688e603985c43c2178a78f6e64ec45d0c2cc4f2cc4868c4358` |
| `vllm_omni/engine/duplex/config.py` | 577-597 | `1c4c92f967b0adf5cc1ea62df88ecde38d1e616a16c3854b4f57a4e0a4991a33` |
| `vllm_omni/engine/duplex/session/control.py` | 200-265 | `8ae0f8b6c7e84d1c17bc80ee802673908926890b7415f0d9ff4aef6253d7feda` |
| Installed Tag `sophon_realtime/duplex.py` | 250,352-359,700-726 | `2606ea03a618fe6ebd503accfb1c02bcf3b27d5e45796e0b5b95e3acd28f1f06` |

Material category5 confirmed: direct append-field preservation assumption disproved. Explicit Step1 condition requires STOP BEFORE product edits, which is honored. The two later user "continue" instructions continue the inspection/report, not approval of an unpresented alternate channel. No product/test/guard/prompt/schema/WAV/manifest/consumer/showroom edits and no native fix claim. Source inspection proves installed disk behavior only, not activation or latency.

### Smallest existing supported alternative — pending one-line approval

Supported transport is session.update -> session.metadata.input_item_id -> UpdateSession.patch -> control.on_session_update -> DuplexSessionConfig.apply_realtime_update -> config.extra_body.realtime_metadata.input_item_id -> plugin.runtime_config_for_update(candidate_config,current). Installed config.py594-597 and control.py230-237,261-265 establish preservation/invocation; installed Tag hook is duplex.py716-726. Parent inspected current checkout counterpart `tag/plugin/sophon_realtime/duplex.py:949-960`: it also does NOT consume realtime_metadata. No assumption that configuration state already identifies an audio buffer.

Illustrative existing native message (NOT SENT):

```json
{
  "type": "session.update",
  "event_id": "<unique_update_event_id>",
  "session": {
    "metadata": {
      "input_item_id": "<gateway_owned_input_item_id>"
    }
  }
}
```

This confirms a supported transport ONLY TO THE PLUGIN CONFIG boundary. It is NOT already per-input correlation. Proposed implementation must preserve unrelated metadata/prompts/tools, serialize update/acceptance and corresponding audio on the same native connection, prove the correct buffer latches identity BEFORE audio/turn reset (including first turn, preroll, merging/remnants), and freeze each originating request. A later session update must never relabel an older request. Do not copy latest metadata during publication/planning and call it verified. Missing/mixed/stale/superseded ownership must still fail closed. Turn.signal.payload is not an equivalent: installed turn signaling changes turn state and does not forward arbitrary metadata to buffer. No framework-schema/new-control-protocol implementation is approved implicitly.

One-line proposed decision: "Approve the existing session.metadata.input_item_id transport for the bounded v3 ordered buffer/request correlation implementation, retaining current guards and offline-only limits." This alternative approval has NOT been received. Continue after actual approval; if existing hooks cannot establish ordered buffer latching, return that concrete gap rather than claiming configuration transport is sufficient.

### Step1 / waveform execution receipt and unrun Step2

- Strict selected SSH alias host/user/port resolution verified. Eight final bounded remote inspections exited0: selected native interpreter with `-I -B -` and stdlib importlib.metadata/Path/AST stdin scripts for distribution metadata and the source chain above. No framework/model imports, remote writes/uploads/install/tests/service/model/ASR/GPU/log/process inspection. Two initial local driver errors (SSH option-output parsing and Windows decoding) exited1 and were corrected without weakening identity/trust/forward/auth policy.
- Waveform `py -3.14 -I -` inline stdlib analysis exit0; registration/stdlib import verification exit0, CPython3.14.7 Windows-control. Candidates remain proposals, not signed-off annotations.
- Local product/test pre-gate baseline assertions `py -3.14 -I -` exit0. Temporary record checker initially exit1 because it looked for IN_PROGRESS in generic CURRENT title; corrected to the active S1B section and reran exit0, no document/acceptance weakening. Final `py -3.14 -I - <v3 STOP/alternative/candidate/local-link/product-baseline/WAV-pin assertions>` exit0: all3 canonical records agree,3 local links resolve,4 product/test baselines unchanged,3 WAV pins intact. Its first attempt exit1 matched only the wording stripped rather than CURRENT wording strips; corrected the checker lexical stem, with no record/runtime acceptance changes. Exact local outcomes retained in private session2/local-checks.json.
- Step2 code implementation, new producer/roundtrip tests and compilation NOT RUN because parser stripping invokes explicit stop. Existing27PASS tests are historical same-source guard evidence, not new native correlation acceptance. No live readiness or performance evidence.

### Waveform proposals completed — user review/signoff still pending

Read-only Windows-control CPython3.14.7 stdlib analysis, `py -3.14 -I -` inline wave/struct/math/hashlib program, exit0. Registration/import verification `py -0p && py -3.14 -I -c <sys/wave/struct/math/json/hashlib checks>` exit0. No listening/model/test execution or waveform/manifest/consumer edits. All file and PCM hashes/rates/counts match the existing pinned manifest.

Method: source mono PCM16 24000 Hz, nonoverlapping120-sample/5.000 ms RMS windows aligned at0; threshold -60 dBFS (RMS32.768 PCM16 units). Candidate is exclusive end of last qualifying window plus one120-sample/5.000 ms guard. File-relative timestamp_ms = sample*1000/24000; this is a source audio position, NOT wall/monotonic time or a timed trace. Review interval spans -45 through -65 dBFS thresholds with the same guard, NOT a confidence interval.

| Exact clip under `live/cases/s1b-tool-flow-v1/` | Proposed exclusive speech_end_sample | File-relative timestamp_ms | Below-threshold remaining tail | Threshold-sensitivity review interval |
| --- | --- | --- | --- | --- |
| `turn1.wav` | 14760 | 615.000 | 749.500 ms | 13800-14760 / 575.000-615.000 ms |
| `turn2.wav` | 135840 | 5660.000 | 789.500 ms | 135360-135960 / 5640.000-5665.000 ms |
| `turn3.wav` | 78480 | 3270.000 | 759.500 ms | 77760-78720 / 3240.000-3280.000 ms |

Near-boundary RMS evidence (half-open sample ranges, PCM16 units): turn1 last qualifying[14520,14640)=36.885, guard[14640,14760)=11.256; turn2 last qualifying[135600,135720)=40.926, guard[135720,135840)=29.924; turn3 last qualifying[78240,78360)=37.970, guard[78360,78480)=26.227. Nonzero decay remains after candidates; exact-zero tail is669.500/669.542/709.500 ms respectively. Energy drop is NOT linguistic truth. Candidates may classify quiet phonemes/synthesis decay as silence; user review is mandatory before treating them as annotations. Existing SHA256 pins below identify exact bytes; all candidates lie within their source sample bounds. Do not silently adopt, update fixture pins, or imply current consumer accepts annotations. Both waveform and native parser owners finished; no active child remains.

## v3 authoritative handoff — actual approval and confirmed P1 stop

Actual user approved preparing AND implementing the bounded v3 native-correlation extension without weakening Live ownership, and supplied provisional diagnostic targets. Exact decision is in governing v3 plan. Original bounded producer/test work is NOT awaiting approval. Primary owns records/Live tests; one native read-only analyst returned evidence, independently confirmed by primary. No active child/writer remains. Pre-existing dirty/untracked work retained with private baseline hashes. No product/test/prompt/schema/WAV/showroom-plan edits, uploads, installs, services or model/ASR sessions occurred.

### Direct evidence and smallest missing decision

Gateway `_user()` allocates the ID (`live/sophon_live/realtime.py:656-670`) but sends only audio (`389-401`). Real adapter serialization (`live/sophon_live/adapters.py:80-84`) emits only type/audio/format/sample_rate_hz. Tag preparation/payload (`tag/plugin/sophon_realtime/duplex.py:418-444,613-619`) cannot receive the gateway token; request info (`1368-1377`) has no verified mapping to freeze. `_announce()` (`1599-1630`) cannot invent it from session key/native generation/current buffer. Return polling already preserves supplied tokens (`adapters.py:356-366`). Live guards remain unchanged.

Parent OFFLINE actual-method witness: real VllmOmniAdapter with memory-only Wire, send_audio on320 zero float32 samples, assert exactly four existing JSON keys and absent input_item_id; exit0. This confirms missing ingress, not a fix. Native parser/caller is external vllm_omni, installer pin0.30.0, absent from selected Windows-test. Preservation of arbitrary append metadata is UNVERIFIED. No blind field/current-owner stamping/fixture-only success was implemented.

BLOCKED/category5 persists because verified identity transport is absent, NOT merely because related support filenames were omitted. The requested Tag-emitted positive integration cannot honestly qualify under producer-only propagation. Smallest next decision: extend bounded design to ordered gateway/adapter input association and Tag buffer/request freezing, plus authorize read-only inspection of selected installed native append parser/caller. If no existing metadata extension survives parsing, discuss the actual minimal protocol choice first; do not silently introduce a larger bridge binding protocol. Freeze owner BEFORE native turn reset; preserve it through speculative release/follow-up/resume, with mixed/unavailable ownership unbound.

### Actual commands/results, not native-fix qualification

| Check/command | Actual environment | Exit/result |
| --- | --- | --- |
| `py -3.14 -I -` read-only manifest/hash/RIFF/header inspection | Windows-control3.14.7 stdlib | 0; three pins match, no exact speech-end metadata |
| `<windows-test> -B -c <sys.version/platform/executable + find_spec check>` | Windows11 CPython3.12.16 | 0; vllm_omni absent; executable in private evidence only |
| `<windows-test> -B -c <separate numpy/aiohttp/websockets imports>` | same | 0; numpy2.5.5/aiohttp3.14.5/websockets17.4 |
| `<windows-test> -B -m unittest live.tests.test_s1b_direct_readonly -v` | same, memory transports | 0; 27 run,27 PASS,0 skips; controlled tokens NOT native proof |
| `<windows-test> -B -c <real send_audio + memory-Wire assertions>` | same | 0; input_item_id_forwarded=false; exact inline code in private checks.json |
| `py -3.14 -I - <canonical state/targets/local-link/baseline/WAV-pin assertions>` | Windows-control3.14.7 | 0; all3 records agree v3 BLOCKED, targets present,3 local links resolve, producer/test baseline hashes unchanged,3 WAV pins intact |

Private evidence leaf `s1b-native-correlation-v3-20261208-session1` under existing user-local evidence root: baseline.json, environment.json, imports.json, checks.json, existing-direct-guards.log, adapter-ingress-witness.log. Witness exposes no raw audio/transcript. Product compilation/new Tag integration RED-GREEN/selected-Linux v3 fix checks NOT RUN: no verified implementation made; old Linux/v2 results are not promoted. Required fix acceptance is incomplete.

### USER-CONFIRMED provisional targets and speech-end annotation request

Diagnostic durations: speech-end -> first acknowledgement source render <= 800.000 ms; speech-end -> first useful post-mario_skill source render <= 1800.000 ms. Reviewed integer source endpoint and actual first source render must share verified AudioContext origin/sample mapping. Useful output requires genuine skill result/receipt, not filler/completion. Targets do NOT gate offline correlation acceptance; a measured miss retains the fix and routes directly to that run's bottleneck diagnosis, never automatic new model attempts. Recorded targets are not runtime budget-parser/configuration changes or measured results.

All three exact clips lack speech_end_sample (mono PCM16,24000 Hz). Only fmt/data chunks and sample-count manifest, no annotation sidecars. Supply exclusive source sample index plus reviewer/method and matching hash:

| Clip under `live/cases/s1b-tool-flow-v1/` | Source samples / EOF (NOT speech end) | SHA-256 |
| --- | --- | --- |
| `turn1.wav` | 32748 / 1364.500 ms | `8e6583aabbd53ed616e62c000077c6c7528a8ea682b59690f92d093d79e1045a` |
| `turn2.wav` (tool-answer turn) | 154788 / 6449.500 ms | `9e6504f6af8114f4112a98284c2fa972b58cf85dd05f5f09c4e452a168256016` |
| `turn3.wav` | 96708 / 4029.500 ms | `1be1ee40f22b447b95a152d419ad35c57270c50b7a9b85ab43d724a59123a354` |

Annotation consumer/pins must be reconciled when marks arrive; no current recorder integration or fixture edit is claimed. Missing marks are separate from offline identity-fix acceptance; EOF/last nonzero/onended are not linguistic endpoints.

### Future live command / authority — NOT RUN or ready now

After verified correlation implementation/offline acceptance, annotated metric integration, authorized source upload/activation as actually needed, and a NEW bounded readiness receipt:

```text
py -3.14 -B -m live.s1_browser_smoke --receipt <fresh-private-readiness-receipt> --url <selected-url> --output <new-private-output> --ui-mode debug --scenario s1b-direct-tool-flow --record-sequence --observe-s 180 --timeout-s 240 --execute
```

No live go-ahead exists. Future explicit direction must authorize ONE assistant diagnostic attempt within this bound, one reserved human slot, and separately any needed source transfer/owned gateway/app/forward/ASR startup. Protected native restart/activation is never inferred. Collect application observations then verify offline with `--verify-recording <private-run-dir> --application-evidence <collected-private-JSONL>`; do not rerun a model to replace missing evidence. Do not ask to reconfirm the already recorded800.000/1800.000 ms targets. R12/other plans remain intact. State is BLOCKED, not DONE/native-ready.

## Retained v2 evidence (historical; v3 above governs)

## Historical request/version reconciliation (before recorded v2 approval)

Latest repeated pasted request is comparison/plan BEFORE runtime code: remove S1B ASR dependencies/forced switch chain, async tools/speech, preserve UI modes. Prior request requires same-clock offline metrics and no live before budget/go-ahead. Neither is approval of this unpresented v2. Initial instrumentation-only v1 draft was assistant-authored, unpresented/unapproved; retained verbatim in v2. No runtime partial edits followed it. CHECK/CURRENT now reconcile its previously missing records, not invent approval.

Mode-v1/R12 DONE and other S1A/RoboClient/showroom proposals remain unchanged. Pending showroom guard assumptions require reconciliation if resumed; no approval/edit here.

## Completed inspection and actual evidence

- Read root/canonical/Live-profile contracts and actual runtime callers/configuration/tests/requirements-test.txt, UI, worklet and recorder. No new product tests/py_compile/upload/activation.
- Locally re-read private R12 fresh-v4 result: check_pass=true, remote_command_exit_status=0, audit_exit_status=0, owned gateway/app/supervisor absent and groups/sessions empty, prior Windows tunnel/supervisor cleanup verified. No fresh remote audit/connection/signals/writes/models/WebSockets. Scoped task inventory, not whole-server proof.
- Single previous read-only reference owner completed selected-root collection through mario-reference/server-session. Private reference-ui-latency-20261208-session1/source-evidence.json retains excerpts/hashes. Successful reads0; two composite docs1 recovered with narrower reads; local UTF-8 evidence write corrected; revision128 unavailable. No reference runtime/log/service/model/test/upload/write or separate Mario-root traversal.
- Source confirms custom reference HTML; lightweight script state/direct skill dispatch without universal Script_4 gate; async tool jobs/audio reader; no independent-ASR gate in inspected native path. Reference timing excludes speech/VAD and does not measure render.
- Local gateway tool barrier and application transcript prerequisite both found. Audio pump already independent, ASR off-loop. Current app input binds after commit: remove dependencies only with explicit earlier input ownership. Core/prompt/verifier force extra two-tool chain.
- Historical R12 slow session had zero tools; cause remains unresolved. No measured fix or1000.000 ms promise.
- Inspection failures: assumed reference evidence dict instead of list (1), corrected bounded index read; absent live/requirements.txt (1), actual requirements-test.txt read, no install. Two oversized Bash heredoc attempts failed shell parsing (2) BEFORE execution; no partial writes from those. Split bounded writes succeeded. These are not product-test failures.

## Historical execution-entry acceptance state (superseded by final handoff below)

All implementation P1-P4, Windows/Linux/actual-Chrome tests and compilation PENDING, not passed. Changed files only plan/CHECK/CURRENT; prior source edits preserved. New acceptance explicitly removes mandatory two-call/ASR-before-tool choreography for new direct-readonly evidence, retaining strict legacy readers and safety witnesses.

Execution-entry transition: actual v2 approval was recorded; execute unchanged offline phases continuously. No live until offline acceptance AND user metric/budget confirmation AND explicit go-ahead. Child/generated statuses and UI selection never grant approval/resources.

## Execution entry

Real user approval recorded before implementation. Product owner receives realtime/gateway/core/routes/application/diagnostics and product tests; parent exclusively owns browser/recorder/integration tests/docs. Agree additive policy/input/result-schema seam before overlapping consumers. Required tests remain pending until run. Preserve pre-existing dirty files and all other plans.

## P1-P3 progress (not final acceptance)

- Product owner exclusively owns gateway/realtime/core/routes/application/diagnostics and product tests. Browser owner exclusively owns static JS, controlled-source/recording JS and playback browser harness. Parent owns recorder Python/consumer integration/docs. No duplicate writers/delegation by children.
- Parent added s1_browser_direct.py helper/new explicit s1b-direct-tool-flow scenario in EXISTING CLI, shared reducer knobs retaining legacy defaults, strict v2 sequence/v4 application selection, and s1_browser_latency.py pure integer-frame arithmetic. No new live driver/framework. ASR is optional for new direct-flow functional evidence; old schemas/order/revisions remain strict.
- Windows-control CPython3.14.7: direct-contract RED1 (module missing); latency RED1 (module missing); GREEN19run17pass2optional-Chrome-skips after parent changes. Existing recorder suites60run56pass4optional-Chrome-skips exit0. These are offline fixtures, not native proof. Later additions still require rerun/final compile.
- Preserved ordinary corrections: new fixture initially served capability JSON instead of asset bytes (served_source_hash_mismatch), corrected to existing asset-serving helper and original check passed. Evidence-builder method collided with fixture evidence Path, renamed; direct execution/receipt tests passed. No assertions weakened. CLI/legacy tests retain source/admission/claim/reserve guards.
- Seven changed parent control Python files compiled with py -3.14 and private pycache prefix exit0. Parent private log root s1b-direct-async-parent-20261208-session1. Source annotations not invented: existing WAVs have no reviewed linguistic speech endpoint; new timing must report unknown if unavailable, separately from exact source EOF/VAD/render clocks.
- Backend/browser owner results, actual new/legacy Chrome flows, real application-producer join, selected Linux CPU/source sync and final docs/compile/cleanup remain PENDING. No upload/live/model/service work performed yet.

Browser owner completed and transferred its files back to parent for consumer seam/ordinary corrections: actual bound Windows-test3.12.16 installed-Chrome suite16tests375assertions exit0, compile/diffcheck0; full integration still pending. Parent added same-browser performance-clock receive→render-REPORT-receipt duration from retained raw readings before rounding, not cross-clock subtraction. Affected browser retest required.

## Confirmed material boundary during acceptance review

Parent verified reviewer findings against actual callers/producers: Live adapters._poll projects only call_id/name/arguments; selected local Tag duplex producer publishes the same plus wall t, with NO input token/rid. Current direct queue default stamps current input on unscoped arrival. A delayed A proposal after B can therefore be misbound. Reference/native trace labels do not fix execution ownership; wall time cannot infer it.

Canonical category5 (foundational interface assumption disproved), with explicitly excluded Tag/protected-native changes needed for a true end-to-end correlation extension. Native/direct activation and overall DONE are stopped pending a revised user-approved boundary decision. Parent applied and tested the in-scope safety correction: reject unscoped direct proposals, preserve optional supplied input token through Live adapter, and retire stale pending deliveries without reexecution. No native/Tag edits or service operations authorized/performed. Read-only native source boundary check is not a Mario-runtime audit.

Independent Linux CPU/source work may finish its approved bounded checks/owned cleanup; source drift after review must be reconciled, never reported as matching stale source. Required actual native functionality cannot be claimed from memory-engine fixtures. Parent's real-producer consumer join and timing/documentation verification may finish independently, but neither resolves the native producer gap. Smallest next decision: revised plan permitting verified native call-to-input propagation (or explicitly revising this correlation contract for a session-scoped read-only demo); neither is assumed approved.

## Final offline handoff — 2026-12-08, overall BLOCKED/category 5

### Implemented behavior and actual safety correction

- Direct-only closed synthetic read-only skill executes from Script_1 without a
  compulsory switch/model round-trip. Optional allowlisted context selection
  remains. Both gateway and application ASR prerequisites are removed only for
  this policy; ASR stays enabled/asynchronous in both UI modes. S1A/other tool
  contracts and strict historical evidence retain their original requirements.
- Gateway opt-in --s1b-direct-readonly defaults off; application private JSON
  s1b_direct_readonly defaults true, explicit false selects legacy. Initial
  server-owned policy acknowledgment required; UI mode cannot choose policy.
  README/CLI/skills warn that these settings do NOT qualify native ownership.
- Parent verified local Tag duplex producer/Live adapter caller, not just a
  reviewer label. Native producer lacks input_item_id/rid; wall t and internal
  call_gen are not a verified source-input mapping. No Tag edit/upload occurred.
  Adapter preserves a supplied input_item_id but never invents it. Direct queue
  admission uses that original input record, rejects absent/stale tokens, and
  never borrows the current input. Positive memory fixtures explicitly supply
  their own controlled token and are labeled non-native qualification.
- New input retires stale pending output delivery without erasing call tombstones
  or unknown outcomes. A new independently owned input completes once; old calls
  are not replayed/reexecuted. Rejection and successor-progress regressions pass.
  Parent assumed related adapters.py/test scope after reading its producer/caller;
  ordinary in-scope safety correction, not Tag authorization/unrelated rewrite.
- Existing recorder/CLI gained explicit s1b-direct-tool-flow, sequence-v2 and
  application-v4/result-v2 joins; original s1b-tool-flow/legacy readers stay strict.
  Empty/failed/conflicting ASR is bounded optional observation, not a direct
  business prerequisite. Real application-producer failed-ASR join passed.
- Timing uses opt-in bounded private backend journal and payload-free bounded
  browser/source/worklet markers, raw monotonic or same-context integer frames.
  No cross-clock/UTC latency, native-ID/release fabrication or audibility claim.
  First supplied acknowledgment and final-after-tool output remain distinct.

### Actual final checks (not native/model performance results)

| Check | Selected actual environment | Actual result |
| --- | --- | --- |
| Product/runtime/real application join/playback-browser union | windows-test, Windows, CPython3.12.16 | 285 run, 284 pass, 1 expected symlink-privilege skip; exit0 |
| Final affected producer integration including new ASR-failure observation case | same bound windows-test | 6 run, 6 pass, 0 skips; exit0; rerun after 285 union, not added wholesale to its count |
| Recorder/legacy/direct/latency/mock-startup and actual isolated Chrome | windows-control, Windows, CPython3.14.7 | 88 run, 88 pass, 0 skips; exit0 |
| Required selected Linux CPU union | linux-test, Linux, CPython3.12.16 | 348 run, 346 pass, 2 expected Windows-only skips; failures/errors0, exit0 |
| Final changed Python compilation | exact windows-test / registered windows-control | 13 product/test +7 control/test files; py_compile exit0/0, private pycache |
| Selected-current Linux compilation | exact bound linux-test | 11 files, exit0 |
| Actual direct CLI dry run in debug and release | windows-control3.14.7 | both exit0, consumer-parsed one-line JSON stdout, empty stderr, no output/claim/network/browser |

Actual Windows commands, with private executable omitted here:

```text
<bound-windows-test> -B -m unittest live.tests.test_ui_mode live.tests.test_s1_core live.tests.test_s1_routes live.tests.test_s1_application live.tests.test_s1_diagnostics live.tests.test_s1b_direct_readonly live.tests.test_realtime_query_readiness live.tests.test_realtime_timing live.tests.test_s1_recording_integration live.tests.test_s1_adapter_acceptance live.tests.test_live_playback_browser -v
<bound-windows-test> -B -m unittest live.tests.test_s1_recording_integration -v
S1_BROWSER_OFFLINE_CHROME=1 py -3.14 -B -m unittest live.tests.test_s1_browser_smoke live.tests.test_s1_browser_scenario live.tests.test_s1_browser_direct live.tests.test_s1_browser_latency live.tests.test_live_startup_mode -v
<role-python> -m py_compile <explicit changed files recorded in private compile-scope-final.json>
```

Executable/import probes retained separately in private evidence. Actual Chrome
covers historical and direct three-turn debug/release flows; fixtures supply
native-shaped events, not actual native generation. Page/worklet checks retain
interpolation/reserve/fade/zero-PCM/underrun/sample-ledger assertions. Owned browser
profiles/fixture media/servers cleaned by their checked lifetimes. start_live.sh
unchanged; startup checks use isolated copied launcher/mocks only. No changed
shell script or new dependency/toolchain installation.

Private parent root: %LOCALAPPDATA%/Sophon/evidence/s1b-direct-async-parent-20261208-session1.
Authoritative final logs: windows-product-browser-final.log,
producer-asr-observation-final.log, tooling-chrome-final.log; final compilation
logs/scope and direct-cli-final.json retained there. Earlier RED/failures retained:
missing helpers, wrong asset fixture, evidence method collision, JS rounding tie,
initial release cleanup, absent owner token in one positive fixture. Corrected
focused checks passed without deleting assertions/reinterpreting old evidence.
One final oversized record-write Bash heredoc also failed shell parsing (exit2)
before execution; no partial write, replaced by bounded successful writes.

### Required Linux reviewed source sync and contained acceptance

- First r1 controller verified65baseline; reviewed62selected (48unchanged,
  11replacements/3additions), uploaded14 and verified68union/compiled10.
  Subsequent parent safety edits changed three identities. Canonical source guard
  correctly refused parity (source content/mode drift); r1 CPU tests UNRUN. No
  stale-source PASS or silent forced upload was accepted.
- Reused inspected strict controller in NEW private r2 leaf. Verified retained
  68baseline, reviewed same62selected with exactly3replacements/59unchanged:
  adapters.py, realtime.py, test_s1b_direct_readonly.py. Uploaded only these3;
  verified62current-selected and68union. Six deferred Windows-only baseline files
  remain remote unchanged, NOT claimed equal to current local tooling/integration
  sources. Local source remains authoritative; no full-tree mirror/deletion.
- Controller stages prepare/preview/upload with reviewed manifest/verify/
  interpreter/imports/compile/tests/cleanup/final all completed exit0. Final
  loaded source matched selected-current; post-test source unchanged. Strict SSH,
  selected target/pins, mandatory root .claude/,.worktree-policy.yaml,AGENTS.md,
  CLAUDE.md exclusions and Git/doc/book/private/generated/env/model exclusions
  retained. No Tag/reference/source-control material uploaded.
- Selected-current62 manifest SHA256:
  f300aac841d0bc20f0123f98e7f9b09550abccecf9234b0c9e39b32cccf22887.
  Final68union manifest SHA256:
  8583299c917739b336c957cf91387eec8bd0a472c7baaeb2fbbb9d6d0f772c0b.
- Linux imports: NumPy2.3.5/aiohttp3.14.5/websockets17.4/httpx0.29.0. NumPy differs
  from shared2.5.5 pin; disclosed, unchanged, no install. Exact bound external
  venv read-only. All new HOME/temp/cache/bytecode/log/output/children contained
  under bound task artifact root. Cleanup:16owned fixture listeners absent,
  owned process groups absent, scratch empty, source unchanged. Model requests0,
  activation false. This proves source/test state, not loaded native identity.
- Private receipts/controller: Sophon/evidence/s1b-direct-linux-20261208-session1-r1
  and -r2; r2 linux-tests-result.json, linux-cleanup-result.json,
  final-source-verification.json and final-union-verification-manifest.json own
  actual commands/containment/source identities. No new service/model session.

### Incomplete acceptance, stop and next owner

CODE-CONFIRMED: checked-in native producer lacks verified call-to-input ownership.
CHECK-CONFIRMED: unscoped calls fail closed and controlled direct fixtures pass.
Actual native direct execution is NOT qualified; passing memory/Chrome tests do
not resolve category5. Overall remains BLOCKED, not DONE. Smallest next decision
is revised approved scope for verified native propagation (or an explicit
correlation-contract change); neither is inferred approved. Parent owns that
future plan/decision, no implementation/remote operator remains active.

Actual reviewed linguistic speech-end annotation is still unavailable. Constructed
known-frame fixtures verify calculation; actual Chrome source-EOF-to-render is
available, but actual source-speech-end-to-render remains null/incomplete. Do not
replace it with EOF/last nonzero/onended. Budget unconfigured; no native latency
PASS, approximately1000.000 ms improvement, full four-hop correlation, physical
playback, model generation timing or deployment activation claim. P3 actual
annotated-speech-end evidence is not complete merely because tests passed.

R12 remains expired/owned-cleanup verified. New live window remains HOLD until
ownership/acceptance reconciled, actual target metric/budget confirmed AND
explicit user go-ahead. No native/Tag edit/upload/restart, ASR/GPU/model load,
protected/reference/planner service action, binding change, install/download,
private-audio/history inspection or Git delivery. Other plans/unrelated
pre-existing dirty work and historical claims preserved.

### Final documentation/CLI acceptance

Gateway/application/recorder --help each exit0, empty stderr, documented
policy/timing/config/diagnostics/scenario/UI options present; no service start.
Nine affected Markdown files:75local reference paths resolve. Native BLOCKED/hold
warning and canonical state assertions pass. Initial content check found the live
skill lacked an explicit BLOCKED/hold label despite describing the stop; added
the explicit disposition and reran the original check successfully. Scoped
read-only git diff --check exit0. Private docs-cli-final.json/help logs/diff log
retain results. No Git mutation. Final README/control/integration changes are
outside the Linux selected-current manifest; no stale current-local parity claim
is made for deferred Windows/documentation files. Canonical handoff remains this
CHECK; plan/CURRENT now agree BLOCKED/category5. No further authorized native step.
