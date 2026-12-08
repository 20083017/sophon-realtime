---
name: sophon-workflow
description: Python development workflow for Sophon agents, validation, source synchronization and scoped remote work.
---

# Sophon development workflow

This is the canonical Claude workflow. Follow root `AGENTS.md`, explicit user scope, and applicable directory instructions. `CLAUDE.md`, agents, rules and skills reference this workflow; none adds a parallel approval lifecycle. Mario's runtime design is investigated only when a future development task needs it.

## Ownership and routing

| Task | Owner |
| --- | --- |
| Scope, decisions, records, acceptance | `sophon-plan` |
| Scoped architecture or compatibility question | `sophon-architecture-calibrator` (read-only) |
| Product Python, configuration and relevant tests | `sophon-python-dev` |
| Requested runs of existing local tests and independent local verification | `sophon-test-runner` |
| Unclear failures and diagnosis from existing logs or source | `sophon-bug-diagnostician` (read-only) |
| Scoped semantic/async/configuration review | `sophon-code-review` (read-only) |
| SSH, source sync, authorized remote validation/operation | `sophon-server-operator` |
| Python diagnostics, reporting and automation | `sophon-python-tooling` |
| Bash and shell helpers | `sophon-shell-tooling` |
| Requested Git/worktree lifecycle | `worktree-manager` |

Owners are routes, not a mandatory chain. Execute directly when the current owner can finish the task. One writer per file scope; children do not delegate. Read-only roles may read/search/diff but do not edit, run tests, install packages or operate services. Read-only findings return to the planner; they do not approve work or change the plan state.

## S1B test entry points

Use `/sophon-s1b-offline-test` ([skill](../skills/sophon-s1b-offline-test/SKILL.md)) for focused CPU/isolated browser-fixture checks, and `/sophon-s1b-live-test` ([skill](../skills/sophon-s1b-live-test/SKILL.md)) for an existing-handoff dry run, an explicitly requested finite manual window, or one authorized browser diagnostic. Reuse their existing tests/CLI and current handoff instead of rediscovering the procedure. The primary owner selects the phase; children execute only their assigned scope. Defaults do not start live services or inference, and these skills add no approval lifecycle or resource renewal.

Ordinary S1B diagnostic/manual tests explicitly select debug UI presentation
(`--ui-mode debug` / page `mode=debug`); explicit release/demo selects release.
Presentation never changes live authority, allowance/claim accounting or backend
execution policy. ASR/tool evidence follows the explicitly versioned direct or
legacy scenario; isolated release browser cases remain fixtures.

## Select the route

Small, understood, reversible changes use `inspect -> edit -> smallest relevant check -> report`. No saved plan or extra approval is required. Verify according to `AGENTS.md`: focused test, syntax check, or another minimal check that proves the changed behavior. Documentation corrections need only applicable content/reference checks. Do not require a blanket coverage percentage, full suite, remote run or delegated review for every change.

Consequential, cross-module or uncertain work, and an explicit request for a plan, use the planned route. Read relevant code, callers, configuration, types and tests before deciding. Use existing patterns; scope architectural analysis to the decision. Design depth: A = same contract/owner/lifetime; B = internal state/ownership/contract change; C = subsystem or public protocol change. Put B/C decisions, alternatives and acceptance in the same plan. Consult brainstorming or `grill-me` for unresolved material choices, not for facts inspectable in the repository.

## Planned records and authorization

Only `sophon-plan` writes `doc/plan/<id>.md`, `doc/check/<id>-CHECK.md` and `doc/check/CURRENT.md`. Resolve all paths inside the workspace; reject traversal and linked-path escape. The plan owns ID/version, scope/non-goals, design decisions, interfaces, profiles, resources, acceptance, phase owners and boundaries. The check owns approval evidence, overall state, phase/step, outcomes, actual commands/exit status, corrections, blocker evidence and next action. CURRENT is only a pointer. Do not create duplicate ledgers or treat an agent-written status as consent.

Planning permits bounded local reads and task-relevant read-only remote source/reference discovery through `sophon-server-session`, when required and within a user-selected root. It does not authorize edits, installs, tests, inference, service operations or uploads. Present the plan and wait for explicit approval of that version. Record the approval before implementation. Approval covers its unchanged phases and targeted corrections; no routine phase-by-phase confirmation. Approval attaches to the development objective, acceptance, authorized resources/actions and safety boundaries, not a frozen filename list. A plan's file list is an initial impact/ownership map unless the user explicitly makes particular files/paths an exclusive limit or exclusion.

| State | Entry and next action |
| --- | --- |
| `AWAITING_USER_CONFIRMATION` | Plan/version presented; wait for user review/approval. |
| `APPROVED` | Record actual approval and scope; start the approved phase. |
| `IN_PROGRESS` | Execute current phase, correct within scope, validate and advance. |
| `BLOCKED` | Confirm one material category below; record proof and await user direction. |
| `PAUSED` | User explicitly pauses; retain phase/step. |
| `DONE` | Required deliverables/checks and scoped cleanup complete; report limits. |
| `CANCELLED` | User cancels; stop and preserve records/work. |

Resume an unchanged blocked/paused plan only following user direction. Changed scope/acceptance requires a revised version and confirmation. Reconcile stale/missing records before resuming; never infer approval or replace another active plan silently. An unavailable required check remains pending and prevents DONE; an optional unrun check is disclosed, never reported as passed.

Direct work that becomes consequential stops further edits without reverting. Capture and attribute staged/unstaged/untracked changes, distinguish pre-existing or uncertain ownership, and include retention/correction of the partial work in the new plan. A captured baseline is not approval. Do not stash/reset/clean/stage merely to tidy it.

## Automatic transitions

`sophon-plan` selects the entry step and owns cross-agent handoffs and phase decisions. A request to add or change tests starts at **Develop** with the implementation owner of the behavior under test. A request to run existing local tests starts at **Test**, a log question at **Inspect logs**, and an unexplained bug report at **Diagnose**. An explicit standalone test/log/analysis request may finish with the requested finding. During ongoing authorized development, completing one diagnostic, test, review or delegated step is a handoff, not completion of the user's goal. The existing planner must select and start the next authorized action without waiting for another user prompt. For an authorized fix, continue through correction and retest; a passing diagnostic witness is not proof that the original runtime failure is fixed.

| Step | Owner | When this rule applies | Action and next step |
| --- | --- | --- | --- |
| Plan | `sophon-plan` | The task requires a plan | Present the version to the user. On explicit approval, record it and start the first approved step. |
| Assess architecture | `sophon-architecture-calibrator` | The planner needs a scoped compatibility or design decision | Return source evidence and tradeoffs to **Plan**. |
| Develop | `sophon-python-dev` | Product Python or configuration | Implement the change and proceed to local **Test**. |
| Develop | `sophon-python-tooling` | Python diagnostics, reporting or automation | Implement the tool change and proceed to local **Test**. |
| Develop | `sophon-shell-tooling` | Shell helpers | Implement the script change and proceed to local **Test**. |
| Test / Retest locally | `sophon-test-runner` | An existing local test run is requested or independent local verification is needed | Run the focused check. After a fix, rerun the original failing check first. Return the result to the planner. For an authorized fix, the planner routes a known cause to **Correct** and an unclear failure to **Diagnose**. |
| Test / Retest during development | `sophon-python-dev` (product/config), `sophon-python-tooling` (Python tools), or `sophon-shell-tooling` (shell) | A routine change has a focused local check | Run it directly. Correct a failure in the assigned scope and rerun the failing check. Return an unexplained result to the planner for **Diagnose**. Reuse passing evidence for the same version and acceptance. |
| Test / Retest remotely | `sophon-server-operator` | The check requires an authorized remote run | Verify the target and version, then run the check within its budget. Return passing evidence to `sophon-plan`. On failure or inconclusive output, capture the assertion or **Inspect logs** from that run. |
| Inspect logs locally / Diagnose | `sophon-bug-diagnostician` | A log question, unclear failure or conflicting evidence needs investigation | Apply **Log filtering** below. Trace the observed symptom to source. Return the supported cause for **Correct**, or identify the smallest check that distinguishes the remaining explanations. The planner assigns that check to the local test runner or remote operator. |
| Inspect logs remotely | `sophon-server-operator` | Evidence requires an authorized remote read | Filter at the source and return the relevant excerpt or evidence gap to `sophon-plan`. The planner routes unresolved causes to **Diagnose**. |
| Correct | `sophon-python-dev` (product/config), `sophon-python-tooling` (Python tools), or `sophon-shell-tooling` (shell) | The cause is established and a fix is authorized | Apply the targeted correction and proceed to **Retest** in the environment that exposed the failure. Route any cross-agent check through the planner. |
| Review | `sophon-code-review` | The request or approved phase calls for a scoped review | Return findings and existing check evidence to the planner. The planner routes an in-scope defect to **Correct** or a missing required check to **Test**. |
| Git / worktree operation | `worktree-manager` | The user requested a Git or worktree action | Follow the worktree policy for that action and return its outcome to the planner. |
| Advance or stop | `sophon-plan` | Phase evidence is ready or the next required action crosses a material boundary | Record the outcome and next action for planned work. Start the next approved phase when acceptance is met, mark `DONE` when all completion criteria hold, or record the material blocker and request the specific decision needed. |

After each result, apply the existing transition table: a supported cause with an authorized fix goes to **Correct**; an unclear cause with an available distinguishing check goes to **Test** or **Inspect logs**; fulfilled phase acceptance goes to **Advance**. A child finishing, an interim report, passing hypothesis checks, or saying "unresolved/next step" does not by itself justify ending an ongoing task. Reuse the current owner and passing evidence; do not create a mandatory agent chain or repeat discovery merely to show activity.

If the required distinguishing evidence or operation is unavailable within the authorized resources, confirm an existing material category, record the direct evidence, consequence, smallest missing input/decision, owner and next transition, and stop only the affected work. An unavailable historical trace is not permission to invent a cause, patch a hypothesis, switch hosts or start a new live attempt. Honor explicit pause/cancellation. Update existing planned records where applicable; direct work still needs no saved approval lifecycle.

At a handoff, give `sophon-plan` the observed result, command and exit status if run, relevant redacted evidence, and the outstanding question. For example, a remote traceback in product code goes from `sophon-server-operator` through `sophon-plan` to `sophon-python-dev` for correction. The planner assigns the remote retest to `sophon-server-operator` when the approval and remaining run budget cover it. Honor an explicit pause or cancellation at every step.

### Log filtering

- For a passing check, return the check name, exit status and acceptance result. For verbose checks, capture output once at its authorized location and preserve the check's own exit status before filtering.
- For a failure, scope the search to the failing test, request ID or timestamp before reading output into agent context. For shareable local logs, start with `bash .claude/tools/compact-log.sh "$log" 12 --brief --request "$request_id"`. Use `--time "$time_text"` for a timestamp, or omit the selector to search for failure patterns. Brief mode emits one excerpt with up to 12 context lines for this command. On a remote host, the operator uses bounded searches there.
- In the handoff, include the first relevant failure, the assertion or exception and the few lines needed to explain it. Collapse repeated messages to a count. Give a safe log reference and line numbers or timestamp so the next agent can inspect one more window if needed. Treat an empty or truncated excerpt as inconclusive.
- For logs containing private data, select only safe fields such as stage, error class and status before producing tool output. Keep credentials, transcripts, histories and payloads out of excerpts, including surrounding context.

## Corrections and material boundaries

An ordinary failure remains IN_PROGRESS when correction stays within the current approved phase, task-related files/authorized resources, scope/acceptance and safety boundary, requires no new high-risk operation, and is targeted. Continue reasoned correction and affected checks without fixed retry counts. Keep technical timeouts/workload bounds. Never weaken assertions or acceptance to get a pass.

Necessary edits or additions to related implementation, direct callers, tests/fixtures, documentation and local diagnostic helpers are ordinary adjustments when they serve the approved objective and preserve its contract, acceptance and operational limits. An omitted filename alone does not require a new plan version, BLOCKED state or user confirmation. Inspect the newly affected context, preserve unrelated edits, coordinate one writer per file, update the existing planned check/handoff with the reason and actual file scope, run affected checks, and continue. Routine direct work still needs no saved approval records.

This is not repository-wide permission or authority to rewrite safety rules to permit an otherwise unauthorized action. Explicit user file/path exclusions, read-only or no-source-edit instructions remain binding. New remote destinations/writes, uploads, environment/dependency installation, services, private data, real business actions and live/model attempts must remain within their actual authorization; related local source edits do not expand those resources or renew budgets.

Only these material categories require BLOCKED and a user decision:
1. Scope or acceptance must change.
2. A safety boundary changes.
3. A genuinely unauthorized file/resource must be modified: it is outside the approved objective, explicitly excluded by the user, owned by conflicting work, or outside the authorized operational/resource boundary. A newly discovered related support file is not by itself this category; coordinate ownership rather than overwrite another writer.
4. A new high-risk operation is required.
5. A foundational architecture/infrastructure assumption is disproved.
6. Continuing could damage data or the environment.
7. The approved approach cannot reasonably meet acceptance within the correction boundaries.

A failure count, missing optional tool, review severity or child's early return is not alone a material category. Record category, direct evidence, consequence, smallest correction, owner and next action; stop affected pending work safely. Necessary cleanup of owned processes or already-running safety recovery may finish without starting another phase.

## Python profiles and evidence

Select the affected profile in `.claude/workflows/sophon-serving-profiles.md`; do not install all variants together or invent one universal Python environment. Windows is a control/development environment; Linux/GPU evidence comes from the selected remote environment. Read actual checked-in install/constraint files before selecting interpreter or dependency versions.

For Mario-planner selection, inherit the serving profile map's **Mario planner model selection** section and its private `mario-planner` binding. Prefer the user-selected existing service for authorized real-model work; preserve explicit mock mode and actual model/service budgets. A workflow edit or destination selection does not activate a provider, launch a model or authorize inference.

Distinguish source, environment, configuration on disk, and loaded runtime. Use `CODE-CONFIRMED`, `CHECK-CONFIRMED`, `ENV-CONFIRMED`, `RUNTIME-CONFIRMED`, `PARTIAL`, or `HYPOTHESIS` for material conclusions. Syntax/unit tests do not prove model quality, deployment activation, latency or full-duplex behavior. State exactly which profile/environment was exercised.

Use the smallest check matching acceptance. Python syntax checks must not import model modules or start services. Run focused offline tests before relevant integration checks; widen only for changed risk/acceptance. Record command, exit status and outcome. For planned validation retain one bounded authoritative log when useful for acceptance/failure diagnosis; report a short excerpt and its path rather than duplicating full output. Successful equivalent checks do not need repeating.

## Remote operation and source sync

Read `sophon-server-session` for remote work and `sophon-source-sync` for transfer. Connection settings are user-local JSON outside the checkout. Use the configured SSH alias, verified destination identity, dedicated source root and Mario reference root. Never fall back to another host/project on failure. Keep host-key checking, noninteractive authentication, no forwarding/multiplexing, explicit target and bounded commands.

For the selected Linux test role, resolve `remote_artifact_root` from the private
session binding. Keep all new test outputs, logs, reports, recordings, temporary
files and caches beneath that resolved root in task-owned directories. Before
running, route temporary/cache/output settings there (including subprocesses),
prevent bytecode writes to an external venv, and reject linked-path escapes.
Do not use default home/system scratch locations or mutate an existing external
interpreter environment. If a tool cannot honor containment, stop that operation;
do not relocate or delete historical data or change global settings to enforce it.
This artifact policy grants no additional upload, install, model or service authority.

The local checkout is the source for requested uploads. Preview, upload, verify, environment install, model download, service start/restart, inference and benchmarking are distinct actions. Perform only actions in the current request/approved phase; upload does not activate code. Remote source edits must be reconciled before replacement. Never mirror/delete the remote parent tree or operate on Mario as part of Sophon source sync.

Source sync always excludes repository-root `.claude/`, `.worktree-policy.yaml`, `AGENTS.md` and `CLAUDE.md`, even if explicitly selected. The helper applies the same filter to preview, payload and verification; preserve unrelated/excluded remote files. Git metadata, local planning records, secrets, environments, model weights, caches and generated outputs are not source-transfer payloads. Keep needed checked-in fixtures.

## Handoffs, data and completion

A direct handoff specifies bounded task, owner, files, profile, expected behavior and minimal check. A planned handoff adds plan ID/version, actual approval evidence, phase, resources, acceptance, correction boundaries and material stops. Include source/remote identities only when relevant and keep private connection values outside committed records. Use source paths/hashes rather than copying entire reference projects. Never equate developer skills with application/runtime skills.

Audio, transcripts, histories and logs are not automatically synthetic. Keep credentials and private data out of committed files and ordinary reports. Use authorized fixtures and bounded redacted evidence. Prefer existing logging and configuration mechanisms; avoid unrelated frameworks or product refactors.

Follow `.worktree-policy.yaml` for explicit Git/worktree operations. Do not turn Git readiness into a prerequisite for ordinary content edits. Preserve dirty/untracked work; no implicit commit, push, merge, stash or cleanup. Destructive Git, broad deletion, system-package/account/firewall/SSH/permission changes and unrelated process/container destruction require explicit authorization for the exact effects. Existing authorization remains valid for unchanged scope; never bypass platform permission rejection.

Temporary cleanup is limited to paths created and owned by the task. Verify resolved absolute paths and content identity before deleting exact files/empty task directories. Keep recovery artifacts until their approved retention condition is met. Report changed behavior/files, actual verification, remaining limits and cleanup outcomes. DONE requires required acceptance, not just a successful edit or source upload.
