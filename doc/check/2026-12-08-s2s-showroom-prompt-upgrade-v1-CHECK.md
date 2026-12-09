# Sophon–Mario S2S showroom prompt upgrade — CHECK v2

- Plan: [v2; canonical filename retained](../plan/2026-12-08-s2s-showroom-prompt-upgrade-v1.md).
- State: DONE — approved P1–P3 offline batch ONLY; P4/P5 NOT STARTED / unauthorized.
- Owner: parent acting as `sophon-plan`; canonical handoff.
- Current phase/step: P1–P3 complete; final checks PASS, primary acceptance/handoff complete, no active child.
- Approval evidence: actual user decision on 2026-12-08: "Approve the offline-only P1–P3 batch"; explicitly no runtime/product edits, live/model/upload/default switch, no P4/P5. Scope details are the session decision and approved plan addendum.
- Next action: STOP after P3 and report offline readiness only; quality/latency UNMEASURED. P4/P5 need separate explicit approval.

## Actual P1–P3 approval and isolated execution — 2026-12-08

The user explicitly approved the offline-only P1–P3 batch for this canonical plan, in parallel with and completely isolated from the v3 runtime correlation plan. Authorized: specification sync, opt-in C0/C1/inactive C2 fixture, existing offline preview/parser tests, local compilation, documentation and canonical handoff. No runtime/product edits, live services, model sessions, upload, default prompt switch, P4/P5, commit or push. The full user decision in this session is the approval source; generated state is not approval.

Primary is sole owner of this plan/CHECK/CURRENT and specification. One tooling owner owns the candidate JSON, `live/realtime_probe.py`, its focused tests and a bounded `live/README.md` addition. Protected runtime/correlation files, baseline fixture and all existing Live WAV bytes are privately hash-snapshotted before work. CURRENT changes only this showroom pointer. Earlier unapproved descriptions below are historical; approved P1–P3 govern, not P4/P5.

## P2/P3 actual offline results — 2026-12-08

Primary reviewed the completed tooling handoff against actual receipts/logs. No active child remains. This is local helper/specification work; no Linux/server/GPU check is required for its acceptance. Unit success does not substitute for runtime/model quality.

### Exact changed files (this batch; inherited work retained)

- `doc/plan/2026-12-08-s2s-showroom-prompt-upgrade-v1.md` — P1 spec, five routing rows, existing schemas, both rejection variants, SYS_TOOL decision, 30 scenarios and implemented preview matrix.
- `doc/check/2026-12-08-s2s-showroom-prompt-upgrade-v1-CHECK.md` — approval/results/canonical handoff.
- `doc/check/CURRENT.md` — ONLY this showroom pointer; all other sections preserved.
- `live/fixtures/showroom_prompt_upgrade_v1.json` — NEW opt-in C0/C1/inactive C2 pack.
- `live/realtime_probe.py` — offline candidate parser/composer and pre-write network gate.
- `live/tests/test_showroom_prompt_upgrade.py` — NEW composition/parser/CLI/failure-state tests.
- `live/tests/test_realtime_probe.py` — one inert fake-delivery delay; all 288 old assertions unchanged.
- `live/README.md` — candidate matrix, offline commands and limits; inherited content retained.

No runtime/product file, v3 plan/CHECK, showroom_v13 fixture, S1B manifest, WAV, native SYS_TOOL, existing tool schema, default prompt, binding or dependency/install file changed. HTML editions remain historical review material and were not regenerated.

### Actual test commands and exit statuses

Role: **Windows-test / Windows 11 / CPython 3.12.16**. `<windows-test>` is the exact privately bound `venv_python`, not PATH Python. Checkout-relative paths below render the recorded absolute checkout paths; expanded commands/logs are in private `probe-p2-p3/receipts.json`. No install or network/model service.

| Check | Actual command (checkout-relative rendering) | Exit / outcome |
| --- | --- | --- |
| Candidate RED/GREEN | `<windows-test> -m unittest discover -s live/tests -p test_showroom_prompt_upgrade.py -v` | RED **1** before APIs/gates; final **0**, **13 PASS**, no skips |
| Existing probe | `<windows-test> -m unittest discover -s live/tests -p test_realtime_probe.py -v` | Initial **1** (fake same-tick delivery); final **0**, **69 PASS** |
| Corrected original test | `<windows-test> -m unittest discover -s live/tests -p test_realtime_probe.py -k test_explicit_mode_roundtrip_late_asr_and_duplicate_once -v` | **0**, strict post-result ordering assertion retained |
| Caller selection | `<windows-test> -m unittest discover -s live/tests -p test_mario_model_process.py -k SelectionTests -v` | **0**, **8 PASS**, no model call |
| Caller reply | `<windows-test> -m unittest discover -s live/tests -p test_mario_model_process.py -k ReplyTests -v` | **0**, **1 PASS**, no model call |
| Compile | `<windows-test> -m py_compile live/realtime_probe.py live/tests/test_showroom_prompt_upgrade.py live/tests/test_realtime_probe.py` | **0**, all three changed Python files |
| Source/default contracts | `<windows-test> -I -B <private source-contract checker>` | **0**, existing construction/defaults/constants and all 288 assertions unchanged |
| Parent preservation | `<windows-test> -I -B <task-evidence>/check_preserved_tests.py <checkout> <task-evidence>` | **0**, all 69 old methods retained; only one fake-delay AST insertion |

Four final suites: **13 + 69 + 8 + 1 = 91 passing test executions**, not a single combined run. RED/intermediate/targeted reruns overlap and are not added to this total. These are not model scores for the 30 scenario specs.

### CLI, correction and preservation evidence

Real CLI help and fixture/direct C0/direct C1 previews exited **0**. Stdout remains the promised output path; consumer tests parse its strict JSON manifest, stderr empty. Candidate+connect, C2 and unknown selection exited **2**, empty stdout, diagnostic stderr, no output directory or budget change. Tests also reject URL/TLS/audio/ASR/black-box/receipt/proof/legacy-variant/tail combinations before writes; `run_probe` independently rejects candidate identities before URL/transport/budget processing. Actual directory-junction rejection passed when Windows denied file-symlink creation; this boundary was not skipped.

Same-route C0/C1 use identical native baseline/tools/scene. Direct C0 reads actual source policy, not legacy mario_request text. Its operator-supplied snapshot label is unbound, initial Script_1 only: not native session/turn proof or synthesized Script_4 execution. C2 stays INACTIVE/empty; edited active/examples packs reject. Actual local hashes and character/UTF-8 sizes are emitted; token_count is null and server-effective composition UNVERIFIED.

The old fake server delivered within the same Windows monotonic tick, failing strict response-after-result ordering. Only inert response.create delivery now waits 0.02 seconds, representing a later arrival; no production clock/network gate/assertion changed. Primary independently removed exactly that AST insertion for comparison and verified every other old test AST and all **288 assertions unchanged**. Original failing test and all 69 probe tests then passed. This is a fixture correction, not a runtime fix or latency gain.

Baseline SHA-256 remains `4a40406ebdc6b02cfd6692923855f63aee3bae4e22087ab8add0b724f294da7d`; all 12 audio bindings, P0/P1/P2 and UNMEASURED metadata retained. Final protected-file/CURRENT/reference checks are recorded after execution below.

Private authoritative root leaf: `showroom-p1-p3-klrmlefj`. Supporting index: `probe-p2-p3/receipts.json`. Logs: `red.log`, `green-final.log`, `existing-probe.log`, `transport-correction.log`, `existing-probe-final.log`, `caller-selection.log`, `caller-reply.log`, `compile-final.log`, `source-contracts.log`, `diff-check.log`, plus CLI stream receipts. Parent: `parent-preservation-command.json`/`parent-preservation.log`, P1/final checks. Failed staging commands and test failures remain attributed, not erased. Another oversized handoff heredoc failed shell parsing before execution; split staging succeeded without source/acceptance changes.

### Final P3 acceptance checks — PASS

Configured Windows-test CPython3.12.16 reran `check_spec.py` and `check_preserved_tests.py` with `-I -B`, each exit **0**. Five routing rows, all 30 specs/buckets8/18/4, exact source schemas, source identifiers and document references passed; **all 38 protected hashes unchanged**, unrelated CURRENT sections byte-identical; all 69 existing test methods and 288 assertions preserved (only documented fake-delay insertion). New JSON/Python files passed whitespace/AST checks; receipt/log digests and reported statuses verified; scoped eight-file `git diff --check` exit **0**, nonfatal newline warnings only. No formatting normalization.

The first parent final checker exited **1** because it incorrectly assumed README additions were appended at EOF. Bounded diff showed one inserted section before the pre-existing diagnostic section, with old bytes intact. Corrected checker removes that one exact insertion and requires byte-identical recovery of the saved README; GREEN **0**, no document/source change or preservation assertion weakened. Parent evidence: `parent-final-checks.json`, `final-spec-isolation.log`, `final-test-preservation.log`, `final-diff-check.log`.

All required P1–P3 deliverables/checks accepted; parent marks only this offline unit DONE and stops. No Linux/model/quality/native-activation test is represented as passed or needed to accept this local tooling scope. Full upgrade remains unevaluated, not DONE.

### P4/P5 gate — NOT STARTED / NOT AUTHORIZED

P1–P3 deliver **offline readiness only**. Model quality, speech naturalness and latency remain **UNMEASURED**. Activation, full effective native composition/tokenization, native attachment, actual stale/timeout/unknown behavior, render and physical sound remain UNVERIFIED by this batch. No new session capacity.

P4 requires separate explicit approval and runtime-owner coordination for a bounded opt-in integration preserving immutable tools/policy and runtime guards; no default switch is implied. P5 requires separate matched evaluation/resource approval: same-route controls, actual model/build/tool/context/audio conditions, fixed bucket denominators, repetitions/held-out paraphrases, finite sessions, evidence and cleanup. #4/#5/#6/#13 first require their distinct evidence/route contract. C2 examples/activation and silent Tag switching remain future decisions. No upload, restart, service/model probe, commit/push or P4/P5 follows this handoff. Independent v3 correlation state is untouched.

## P1 actual offline evidence — 2026-12-08

- Approval was recorded before source implementation. Exact approval: user's “Approve the offline-only P1–P3 batch” and its enumerated requirements/isolation boundaries in this session. No generated state or child report supplied approval.
- Canonical record path containment check: `py -3.14 -I -` (fixed-path containment assertions), exit **0**; all three canonical records stay within the checkout with no linked-path escape.
- Parent retained a private before-snapshot of 38 protected paths: the independent correlation plan/CHECK, prohibited runtime files, baseline fixture, S1B manifest and existing Live WAVs. Existing unrelated CURRENT sections were also captured. No stash/reset/cleanup or Git lifecycle action.
- Environment checks: Windows-control CPython 3.14.7 registered; configured Windows-test CPython 3.12.16 executable verified separately from numpy/aiohttp/websockets imports, both commands exit 0. Actual executable/version/dependencies are in private receipts; no installation or interpreter change.
- Scoped P1 record whitespace check: `git diff --check -- doc/plan/2026-12-08-s2s-showroom-prompt-upgrade-v1.md doc/check/2026-12-08-s2s-showroom-prompt-upgrade-v1-CHECK.md doc/check/CURRENT.md`, exit **0**, no diagnostics.
- P1 spec check: `<windows-test> -I <task-evidence>/check_spec.py <checkout> <task-evidence>`, exit **0**. Verified five routing rows; exact source-equivalent flat schemas; original 12 IDs and additional #1–#18; fixed buckets **8/18/4**, with #4/#5/#6/#13 exclusively bucket 3; both rejection variants, preface and unknown/currency wording; actual source method identifiers and document references. All 38 protected hashes unchanged and unrelated CURRENT sections byte-identical at this checkpoint. This is spec/content evidence, not runtime or model-quality evidence.
- Two preparation commands failed before executing their bodies: one Python SyntaxError from an escaped path separator, then one oversized Bash heredoc parse error. Corrected by `Path.as_posix()` and split private staging commands. No product partial writes or assertions weakened. Successful P1 staging and canonical synchronization completed afterwards.
- Private authoritative evidence root leaf: `showroom-p1-p3-klrmlefj`; `p1-spec-check-command.json` / `p1-spec-check.log`, `protected-before.json`, `test-environment.json`, `imports.json`, and saved pre-edit task files. No private connection/root values are copied into the checkout.

## Historical planning scope and attribution (before P1–P3 approval)

- Task-owned scope: this prompt plan/CHECK, its additional CURRENT pointer and the new HTML review edition. Other plans, fixtures, product source and runtime configuration remain outside this documentation task.
- Pre-existing workspace modifications include product/browser/source and several independent plan/check files. Preserve them; this task neither owns nor validates them.
- Profiles: Live gateway / Tag prompt composition. S2S means speech-to-speech, not selection of the S2 application route.
- Parent read showroom/evidence fixtures, probe composition/focused assertions, browser prompt entry, Live/Realtime/native prompt layers, Tag package and Live startup sources.
- Read-only architecture owner independently mapped Sophon route/state/authority constraints; returned source/test/document evidence without edits, tests or operations.
- Server-operator owner followed `mario-reference` for a bounded source question; verified private SSH identity and canonical reference-root containment before strict bounded reads. Relative reference paths and source hash prefixes are in the plan. No private connection/root values copied into repository records.

## Conclusions and evidence limits

- CODE-CONFIRMED: v13 version 2 is an experimental pack with 12 prepared cases, fictional no-op `mario_request`, explicit native Chinese baseline and conditional scene. Its measurement state remains UNMEASURED.
- CODE-CONFIRMED: Live browser persona is separate; fixture editing is not browser activation. Effective instructions have additional speech/native/tool layers and language/BackOffice conditions.
- CODE-CONFIRMED: S1A/S1B require different route policies; current S1 actions are closed fictional assets. BOTH routes retain immutable native instructions/tools with validated tool-result context for changes.
- CODE-CONFIRMED Mario source: owns dialogue/script/skill orchestration; not an established original-query/task or generic S2S adapter contract. Distinguish script silence, pending/results, authority and dispatch from completion. No Mario migration/correction authorized.
- Shared native spoken-preface policy conflicts with strict internal-switch silence. v1 retains the existing preface convention for controlled comparisons and does not promise prompt-enforced silence.
- Prompting cannot establish ASR truth, execution authorization/exactly-once, cancellation, history repair, model identity, native attachment, full trace correlation, acoustic/physical playback, production readiness or measured quality.
- Historical recorded outcomes were inspected as records, not rerun/requalified.

## Historical planning checks and operational evidence

- `py -3.14 -I -c` standard-library interpreter probe: exit 0; Windows, CPython 3.14.7 (`windows-control`). No product imports, installations or model loads.
- New plan-path check: exit 0; plan/CHECK names unused before creation.
- First combined Bash heredoc write failed shell parsing, exit 2; subsequent existence check exit 0 confirmed neither new file was created. Dedicated Write fallback created the records. No product partial edits.
- Mario child reports bounded read-only SSH commands exit 0. One local stdout-render attempt exit 1 due to Windows encoding; UTF-8 retry succeeded. No remote writes/uploads/tests/inference/service/process/log/GPU inspection. This is source intent, not runtime confirmation.
- CURRENT additive-pointer write/check (`py -3.14 -I -c`): exit 0; complete previous content preserved byte-for-byte.
- Documentation content/reference check (`py -3.14 -I -c`): exit 0; two UTF-8 records/two canonical links, awaiting approval, one new pointer, retained R12/R11/S1_A/V4/R10/RoboClient markers, and original 12-case UNMEASURED baseline verified. The checking command emitted a nonfatal Python string-escape SyntaxWarning; assertions completed successfully.
- `git diff --exit-code -- live/fixtures/showroom_v13.json live/realtime_probe.py`: exit 0, no diff. Scoped status shows only the two new task records plus the already-dirty CURRENT pointer; no product edits made by this task.
- No product/unit/browser/GPU/live/model test run in this planning task; none is reported passed.

## Execution acceptance

- P1 final spec: PASS (specification only). Five capability-first routing decisions, exact flat tool contracts, both rejection variants, runtime-owned fencing/unknown withholding, SYS_TOOL-compatible acknowledgement and 30 specs locked in canonical plan; bucket counts 8/18/4.
- P2 candidate/preview: PASS. Opt-in C0/C1 for same-route fixture/direct previews, closed inactive C2, strict pre-write network rejection and no runtime/default edit.
- P3 offline readiness: PASS; four focused suites 13+69+8+1 PASS, compile3 exit0, final references/protected hashes/assertion preservation/whitespace checks exit0. Quality/latency UNMEASURED.
- P4 integrated S1 wording: NOT STARTED / optional later unit.
- P5 matched audio/model quality: NOT STARTED / no operational/session authorization. Offline checks cannot replace it.

## HTML review edition and v2 reconciliation — 2026-12-08

- Actual user requested a current conclusion/system-prompt optimization plan and asked where the HTML is. This authorizes the documentation deliverable, NOT prompt implementation or model operations.
- Created [HTML plan v2](../protocol/Sophon_Mario_S2S_System_Prompt_Optimization_Plan_v2.html); the prior response had produced Markdown only. HTML is a review representation of this same plan, not a second ledger.
- Read the independent approved/in-progress orchestration v2 plan/CHECK. Its direct-readonly, optional-switch and async-ASR target supersedes this unapproved proposal’s earlier mandatory-switch assumptions for future S1B wording. Reconciled those assumptions and applicable scenarios directly; source-baseline findings remain historical, not claims of new runtime behavior.
- Prompt plan is now v2, AWAITING_USER_CONFIRMATION; original ID/filenames retained. P1–P3 remain unapproved; P4 must coordinate with the active runtime owner and P5 requires a separate finite resource grant. No other plan or implementation scope was taken over.
- Static HTML/content/link/record check (`py -3.14 -I -`, Windows-control / Windows CPython 3.14.7): initial exit 1 from an incorrect eight-section expectation in the one-off checker. Corrected the checker to the actual seven named sections; no HTML or acceptance assertion was removed. Rerun exit 0: balanced HTML, seven exact unique section IDs, 21 existing local links/anchors, UTF-8/viewport, candidate/status content, v2 canonical references, absent approval and preserved independent pointer.
- CURRENT update/inverse byte comparison: exit 0; only this prompt pointer/version/link changed, unrelated current content preserved byte-for-byte at write time.
- No visual browser review, product tests, inference, upload, service operation or runtime activation was run for this documentation deliverable. HTML is self-contained with no scripts or external resources.
