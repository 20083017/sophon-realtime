---
description: Run focused S1B offline regressions and isolated browser-fixture checks without a live model connection
argument-hint: "[focused|browser|all] [windows-test|linux-test]"
disable-model-invocation: true
---

Run in the primary planner context. Read and follow
`.claude/skills/sophon-s1b-offline-test/SKILL.md` as the canonical procedure,
including its workflow, serving-profile and evidence requirements. Reuse the
existing tests; do not duplicate the procedure or invoke this slash command recursively.

User mode and profile:

$ARGUMENTS

Interpret arguments as mode/profile selections, never shell code. Default to
`focused windows-test`. Ordinary tests explicitly use debug presentation;
release Chrome cases are deliberate isolated fixtures, not live/demo authority.
Keep browser fixtures isolated; no live endpoint,
model loading, service operation, upload or installation is authorized.
