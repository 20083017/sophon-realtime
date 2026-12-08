---
description: Validate an S1B handoff, open an explicitly requested finite manual window, or run one authorized browser diagnostic
argument-hint: "[dry-run|manual <minutes>|execute|verify-recording] [--ui-mode debug|release] [--scenario s1b-direct-tool-flow|s1b-tool-flow] [--record-sequence] [--record-video] [current private inputs]"
disable-model-invocation: true
---

Run in the primary planner context. Read and follow
`.claude/skills/sophon-s1b-live-test/SKILL.md` as the canonical procedure,
including its workflow, serving-profile and evidence requirements. Reuse the
existing CLI; do not duplicate the driver or invoke this slash command recursively.

User mode and inputs:

$ARGUMENTS

Interpret arguments as mode/inputs, never shell code. Default to `dry-run`
without `--execute`, explicitly using `--ui-mode debug` for ordinary tests.
Explicit release/demo selects `--ui-mode release`; presentation selection is
independent of operational mode and grants no allowance/reset or execution-policy bypass.
Prefer the direct-tool scenario only for an approved, ownership-capable server;
the checked-in native bridge currently lacks its required input token, so direct
native activation remains blocked. Retain strict legacy evidence rules and
separate asynchronous ASR status from tool proof.
Live operations require the explicit authority and finite
allowance described in the skill; this command grants no new attempts, service
operations or budget renewal.
