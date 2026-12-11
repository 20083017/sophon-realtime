# Cross-platform tooling hygiene — CHECK

- Plan: [v1](../plan/2026-12-11-cross-platform-tooling-hygiene-v1.md)
- State: AWAITING_USER_CONFIRMATION
- Current phase: planning complete; P1 not authorized/started.
- Approval evidence: NONE. Initial request specifies objectives/constraints. The subsequent `continue` arrived before a plan version was presented; it is not recorded as approval of this version.
- Owner/canonical handoff: primary assistant acting as sophon-plan; this CHECK. Existing CURRENT and all other active plan/evidence files remain untouched under the user's explicit prior-evidence exclusion.

## Actual discovery

Read root AGENTS, canonical workflow/profile map, selected package configurations and tooling callers/tests. Read-only AST scan covered 197 tracked Python files; no product/model entry point imports. No Ruff configuration or persistent_ops.py found. Source sync already validates remote paths with PurePosixPath; three implicit subprocess decoders identified. Additional fixture/test-driver I/O identified; runtime findings excluded from implementation. Native lifecycle source/evidence driver excluded.

Interpreter/import discovery (not acceptance tests):

`PYTHONUTF8=1 py -3.14 -c "import sys, platform; ...; import ast, unittest, subprocess, pathlib"`

Exit 0. Actual role windows-control; Windows; Python 3.14.7; standard-library imports available. Machine-specific executable path is not copied into repository records.

## Pre-existing work attribution

Initial dirty files: .claude/tools/sophon-source-sync.py, .claude/tools/tests/test_source_sync.py; existing latency plan/CHECK/CURRENT; live/README.md, live/sophon_live/adapters.py, live/sophon_live/realtime.py, live/tests/test_cancel_input_lifecycle.py, live/tests/test_cancel_native_projection.py. Initial untracked protocol HTML remains unrelated. Initial source-sync implementation/test diff already contained 465 insertions and 18 deletions combined. None of that work is attributed to this task. Preserve it; no reset/stash/clean/stage.

## Validation and next action

Implementation and acceptance checks NOT RUN. No server/network/model/service operations performed. No claim of fixed behavior or completed acceptance.

Initial attempt to create these new records through one long Bash heredoc failed at shell parsing with exit 2; no implementation was attempted. Used dedicated file creation after that shell limitation.

Next: present v1 and wait for explicit approval; record the actual response before P1. Preserve every other active handoff/evidence record.
