# Cross-platform tooling hygiene — CHECK

- Plan: [v1](../plan/2026-12-11-cross-platform-tooling-hygiene-v1.md)
- State: DONE
- Current phase: P1/P2 complete — local tooling changes and required targeted acceptance passed.
- Actual user approval: `Approve v1 to proceed through implementation and targeted verification without further phase-by-phase confirmation.` Received after v1 was presented. Covers unchanged P1/P2 and local-only boundaries; no remote/model authority.
- Owner/canonical handoff: primary assistant acting as sophon-plan; this CHECK. Existing CURRENT and all other active plan/evidence files remain untouched under the user's explicit prior-evidence exclusion.

## Actual discovery

Read root AGENTS, canonical workflow/profile map, selected package configurations and tooling callers/tests. Read-only AST scan covered 197 tracked Python files; no product/model entry point imports. No Ruff configuration or persistent_ops.py found. Source sync already validates remote paths with PurePosixPath; three implicit subprocess decoders identified. Additional fixture/test-driver I/O identified; runtime findings excluded from implementation. Native lifecycle source/evidence driver excluded.

Interpreter/import discovery (not acceptance tests):

`PYTHONUTF8=1 py -3.14 -c "import sys, platform; ...; import ast, unittest, subprocess, pathlib"`

Exit 0. Actual role windows-control; Windows; Python 3.14.7; standard-library imports available. Machine-specific executable path is not copied into repository records.

## Pre-existing work attribution

Initial dirty files: .claude/tools/sophon-source-sync.py, .claude/tools/tests/test_source_sync.py; existing latency plan/CHECK/CURRENT; live/README.md, live/sophon_live/adapters.py, live/sophon_live/realtime.py, live/tests/test_cancel_input_lifecycle.py, live/tests/test_cancel_native_projection.py. Initial untracked protocol HTML remains unrelated. Initial source-sync implementation/test diff already contained 465 insertions and 18 deletions combined. None of that work is attributed to this task. Preserve it; no reset/stash/clean/stage.

## Validation and next action

Required local implementation and targeted acceptance completed below. No server/network/model/service operations performed; no runtime activation, Linux execution or model behavior claim.

Initial attempt to create these new records through one long Bash heredoc failed at shell parsing with exit 2; no implementation was attempted. Used dedicated file creation after that shell limitation.

Next: deliver the local-only result. No Git lifecycle, remote operation or additional test run follows automatically.

## Baseline reconciliation and attribution

On resume after the user interruption, HEAD had changed externally to eabc01b. All saved tool/source bytes still matched the pre-edit snapshot; three unrelated historical records had changed externally before this task resumed: the existing latency plan, its CHECK, and CURRENT. They were not reverted or edited by this task. The original substantial source-sync changes are now part of the external baseline; only the explicit encoding keywords below are attributable here. The task plan/CHECK had also been committed externally; no commit/stage/push was performed by this task.

Preservation check over the original 520 file identities found only expected task writes plus those same three externally changed records. All 24 existing Python edits were independently AST-compared to their saved pre-edit versions after removing only the introduced encoding keywords: equivalent. This preserves assertions, binary I/O, runtime logic, sync exclusions, security options and the prior source-sync implementation.

## Delivered scope and exact fixed call sites

158 existing call sites in 24 existing Python files now explicitly declare UTF-8. Line numbers are call starts (unchanged by the inline keyword additions). All previously implicit calls below received only `encoding="utf-8"`; no replacement decoding was added to structured protocol or path output.

| File | Fixed calls | Call-start lines |
| --- | ---: | --- |
| `.claude/tools/sophon-source-sync.py` | 3 | 587, 791, 806 |
| `.claude/tools/tests/test_check_format.py` | 1 | 22 |
| `.claude/tools/tests/test_compact_log.py` | 1 | 26 |
| `.claude/tools/tests/test_source_sync.py` | 2 | 248, 574 |
| `flash/tests/test_benchmark_http.py` | 7 | 141, 142, 151, 152, 171, 185, 212 |
| `live/live_test.py` | 2 | 58, 65 |
| `live/tests/test_live_playback_browser.py` | 2 | 70, 176 |
| `live/tests/test_live_replay.py` | 16 | 146, 148, 152, 226, 263, 307, 380, 389, 440, 609, 623, 626, 641, 659, 906, 907 |
| `live/tests/test_mario_closed.py` | 15 | 79, 98, 290, 303, 577, 579, 590, 606, 609, 717, 724, 726, 728, 779, 781 |
| `live/tests/test_mario_diagnostic_transport.py` | 19 | 81, 84, 168, 194, 211, 219, 251, 252, 270, 287, 302, 319, 334, 339, 347, 392, 393, 419, 433 |
| `live/tests/test_mario_gateway.py` | 1 | 668 |
| `live/tests/test_mario_live_client.py` | 1 | 243 |
| `live/tests/test_mario_model_process.py` | 10 | 547, 552, 578, 579, 585, 655, 693, 717, 746, 764 |
| `live/tests/test_mario_s2_process.py` | 6 | 469, 473, 498, 499, 559, 590 |
| `live/tests/test_mario_vehicle_workflow.py` | 1 | 142 |
| `live/tests/test_prepare_multiturn_audio.py` | 3 | 72, 89, 173 |
| `live/tests/test_realtime_probe.py` | 25 | 193, 197, 235, 248, 257, 268, 284, 306, 319, 341, 381, 387, 400, 499, 555, 559, 594, 665, 666, 759, 767, 802, 916, 923, 926 |
| `live/tests/test_realtime_timing.py` | 3 | 28, 110, 125 |
| `live/tests/test_s1_application.py` | 15 | 66, 284, 340, 391, 443, 505, 584, 648, 649, 649, 658, 764, 777, 812, 1039 |
| `live/tests/test_s1_browser_scenario.py` | 2 | 307, 431 |
| `live/tests/test_s1_browser_smoke.py` | 5 | 247, 273, 366, 615, 624 |
| `live/tests/test_s1_diagnostics.py` | 8 | 27, 29, 55, 131, 147, 281, 317, 329 |
| `live/tests/test_tag_tool_diagnostics.py` | 2 | 1120, 1125 |
| `mac/convert.py` | 8 | 26, 31, 52, 58, 58, 68, 71, 90 |

Other task files (six; total task scope 30 files including plan/CHECK):

- `.gitattributes` (new): explicit text/eol=lf for all nine requested extensions. No renormalization or historical byte rewrite.
- `AGENTS.md`: four mandatory Cross-Platform Windows/Linux Hygiene rules.
- `.claude/skills/sophon-source-sync/SKILL.md`: UTF-8-enabled Windows help-launch examples and path guidance; no additional operational authority.
- `.claude/tools/tests/test_cross_platform_hygiene.py` (new): ten focused offline regression/prevention cases. Its bounded syntax guard scans 78 tooling/test sources without importing them; not a full type checker or universal product linter.
- `doc/plan/2026-12-11-cross-platform-tooling-hygiene-v1.md`: approved plan and completion pointer.
- `doc/check/2026-12-11-cross-platform-tooling-hygiene-v1-CHECK.md`: actual approval, attribution, exact inventory and acceptance (this file).

Remote path audit: no defective local-Path construction of Linux control/sync paths was found in this checkout. Existing PurePosixPath validation was retained and tested with CJK/symbol paths and traversal/backslash/drive-path rejection. Linux worker filesystem Path usage was intentionally not rewritten.

## Actual verification

Role: windows-control. OS: Windows; Python 3.14.7. Verified the executable and required standard-library imports separately. No dependencies installed. Main tests/tooling launches used PYTHONUTF8=1. Syntax-helper children were bound to the same selected executable via SOPHON_PYTHON, not an arbitrary Python on PATH.

| Command/check | Exit | Result |
| --- | ---: | --- |
| `PYTHONUTF8=1 py -3.14 -m py_compile <all 24 existing Python files in the table plus the new hygiene test>` | 0 | 25 files compiled; new test recompiled after final refinements. |
| `PYTHONUTF8=1 py -3.14 -m unittest discover -s .claude/tools/tests -p test_cross_platform_hygiene.py -v` | 0 | Final 10/10 passed. |
| `PYTHONUTF8=1 py -3.14 -m unittest discover -s .claude/tools/tests -p test_source_sync.py -v` | 0 | 51 cases: 47 passed, 4 platform-related skips. |
| `PYTHONUTF8=1 py -3.14 -m unittest discover -s .claude/tools/tests -p test_check_format.py -v` | 0 | 4/4 passed. |
| `PYTHONUTF8=1 py -3.14 -m unittest discover -s .claude/tools/tests -p test_compact_log.py -v` | 0 | 5/5 passed. |
| `PYTHONUTF8=1 py -3.14 .claude/tools/sophon-source-sync.py --help` | 0 | Help emitted; stderr empty; no connection. |
| `git check-attr -z text eol -- <one probe per requested extension>` via focused test | 0 | text=set/eol=lf for all nine. |
| Raw-byte LF checks | 0 | All 25 touched Python files contain no CR bytes; policy/record files checked at completion. |
| Saved-source AST equivalence check | 0 | All 24 existing Python files equivalent after removing new encoding keywords. |
| Task-scoped `git diff --check` | 0 | No whitespace errors. |

Totals: 70 focused cases, 66 passed and 4 skipped; no unrelated product/browser/model matrix executed. Source-sync skips: POSIX executable permissions, POSIX ownership/directory FDs, and two unavailable Windows symlink fixtures. No Linux evidence is claimed or required for these encoding-only changes.

RED/GREEN: pre-fix witnesses exposed missing LF attributes, a legacy-decoded Git-root mismatch, corrupted UTF-8 worker JSON, GBK file decoding failure and implicit-call findings (exit 1). Test scaffold issues (module registration, nested escaping, a binary-API false positive, Windows Popen reader-thread exceptions) were corrected without weakening file/path/protocol acceptance. Final new tests all pass. Invalid UTF-8 is decoded synchronously in the rejection mock so Windows reader-thread behavior is not misrepresented as a production decoder change.

Code-page coverage: isolated children used `-X utf8=0`, PYTHONUTF8=0 and ASCII console output. Native Windows file encoding was observed as cp936 with UTF-8 mode off. Verified cp1252 fallback was injected for subprocess decoder tests. Real local Git output and mocked-SSH responses emitted UTF-8 bytes; no SSH executable was invoked. Ten actual standalone-tool open expressions were exercised through AST-extracted calls with fixture-only paths, avoiding model/live entry-point imports. CJK and —, →, ↔ survived correctly. Rejection tests assert CLI exit 2, empty stdout, error prefix, absent manifest and unchanged source bytes. This is not a claim of testing every installed Windows code page.

Private task-owned evidence is retained outside the checkout: directory `sophon-hygiene-v1-b2swygf8` under the OS temporary root, containing baseline/selected pre-edit sources, per-call ledger and acceptance logs (`green-final.log`, helper-specific logs, compile/help logs). These are local tool fixtures/source, not server/model captures. Fixture TemporaryDirectory instances cleaned themselves up; no service/process was left running.

## Deliberate exclusions and remaining limits

No Ruff configuration existed, so no dependency/universal toolchain was added. No persistent_ops.py existed locally. No script outside this repository was searched or modified. Newly edited scripts are LF; untouched historical bytes were not normalized and may retain original endings. Attributes do not imply that a deployed Linux tree changed.

The final read-only audit leaves 27 implicit-encoding findings in 21 excluded product/runtime or retained-evidence files. They are NOT fixed or asserted compliant by this pass:

| Excluded file | Call-start lines |
| --- | --- |
| `e2e/plugin/sophon_realtime/clone.py` | 55, 73 |
| `e2e/plugin/sophon_realtime/duplex.py` | 1149 |
| `e2e/plugin/sophon_realtime/env.py` | 42 |
| `finetune/sophon_swift/adapters.py` | 45, 50, 61 |
| `flash/plugin/sophon_realtime/duplex.py` | 1134 |
| `flash/plugin/sophon_realtime/env.py` | 42 |
| `live/sophon_live/backend.py` | 39 |
| `live/sophon_live/gateway.py` | 1321 |
| `live/sophon_live/mario_closed_worker.py` | 261 |
| `live/tests/native_lifecycle_support.py` | 156 |
| `mac/engine.py` | 115, 130 |
| `mac/live.py` | 52 |
| `mac/mlx_ear.py` | 59, 68 |
| `sophon_expressive/cosyvoice_lite/generator.py` | 734 |
| `sophon_expressive/e2_model.py` | 103 |
| `sophon_expressive/gateway.py` | 458 |
| `sophon_expressive/talker220_server.py` | 102 |
| `sophon_expressive/talker_model.py` | 18, 34 |
| `sophon_expressive/talker_server.py` | 102 |
| `tag/plugin/sophon_realtime/duplex.py` | 2282 |
| `tag/plugin/sophon_realtime/env.py` | 42 |

No runtime logic, protected ownership contracts, native lifecycle evidence driver, historical evidence, private connection records or sync exclusions were modified by this task. No remote verification, upload, environment installation, GPU/resident Tag operation, third-party patch, browser launch, service restart or live model session occurred. No commit/push/stage/stash/reset or cleanup of unrelated work was performed.
