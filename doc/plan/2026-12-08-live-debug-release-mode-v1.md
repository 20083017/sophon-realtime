# Live debug/release presentation modes — v1

State: DONE. Date: 2026-12-08.
Owner: primary sophon-plan route. Profile: Live gateway/S1 application/browser and development tooling.

## Objective and authority

User requests debug/release deployment modes, release frontend INPUT-ASR rendering off, backend ASR/readiness/barge-in/tools unchanged, mode-aware existing test/demo skills and offline Chrome/CLI coverage. Exact source/skill/script inventory was presented before editing these records. Actual user approved this exact v1: "Approved—go ahead and execute Plan v1 (`doc/plan/2026-12-08-live-debug-release-mode-v1.md`) and run all offline Windows, Linux, and isolated Chrome checks. Keep me posted once offline verification passes and you're ready for the live test window." Approval covers unchanged P1-P4/offline resources only; no live window or inference authority.

Preserve R11 DONE/expired, separate S1A v5 awaiting approval, dirty source and concurrent profile/README/protocol/plan edits. This is a separate objective; no expired live resources are renewed.

## Findings and design (B/C depth)

- index.html observeS1 lines139-151 writes transcript status; log lines171-173 updates event-count DOM; onEvent lines311-313 renders S1 user transcripts, lines331-333 renders S2 input deltas. Assistant output text is separate.
- realtime.py _asr lines672-674 publishes ASR before readiness settlement. s1_application.py on_upstream lines354-361 consumes/caches ASR, then line388 forwards to browser; execute_tools requires that original transcription. Gateway Live ASR also publishes authoritative query evidence. No distinct display-only ASR event type was found.
- ApplicationConfig strictly rejects unknown JSON keys. Static files are exact bytes, checked by recorder source pins. Existing recorder page URL admits only route=s1_b, socket admits exactly the route-only path, and summary mode already means execute/dry_run.

### Proposed contract

1. Only debug/release, omitted default debug. Explicit URL override > configured deployment UI mode > debug. Startup CLI override wins over configuration/default. Invalid/empty/duplicate/conflicting explicit values reject before side effects. Selection is connection-owned, not a mid-turn/business-state toggle.
2. Gateway --mode and SOPHON_LIVE_MODE launcher setting; optional ApplicationConfig ui_mode default debug and application CLI --mode. Effective ui_mode/UI-ASR rendering flag acknowledged in session.created/session.updated or session.started. Keep presentation metadata out of native instructions/tools/model/audio-ASR configuration.
3. Page ?mode=debug|release works with route. Transmit override in existing initial session.update/session.start metadata, preserving route-only WebSocket queries and admission. S1 application consumes/strips UI metadata before model-owned configuration and owns its browser-facing acknowledgement. S2 proxy propagates its configured default when client has no explicit override. Existing clients remain debug-compatible.
4. debug retains current behavior. release bypasses input-ASR caption/ASR diagnostic-slot/event-count/log DOM dispatch BEFORE transcript inspection, dedupe-set growth or concatenation; no hidden caption history. Mark captions intentionally disabled. Keep assistant output text, generic errors, input/audio controls, playback/sample accounting and speech-start interruption unchanged. Never set transcription.enabled false for release.
5. Retain ASR wire events needed by application/query/recording consumers: these are not a separate UI-only feed. No global filtering or new diagnostic channel. If a genuinely display-only feed is discovered, suppress only its final browser-bound copy after internal consumption. CSS-only hiding rejected because it retains work; disabling ASR or dropping gateway-to-app transcription rejected because it changes business behavior.
6. Recorder uses --ui-mode and requested/effective ui_mode evidence, NOT existing operational mode. Test skills explicitly select/verify debug even against a release-default server. Explicit release/demo selection preserves the same source/URL/socket/admission/durable-claim/reserve/cleanup guards. Map mode-qualified navigation to the SAME hashed static file; do not broadly permit new network requests.
7. Release recorder/verifier expects no visible INPUT captions but STILL requires genuine wire ASR, tools/results, application diagnostics and render evidence for strict qualification. Never substitute fixture text or weaken ASR checks. Preserve old evidence reading without retroactive UI-mode attestation; malformed/mismatched new metadata fails. Release is not redaction: opt-in private recordings can retain ASR text.
8. No new dependencies/frameworks or timing telemetry. Existing privacy, clock-domain/integer-sample contracts remain; offline checks do not prove measured responsiveness, physical audibility or native quality.

## One owner per scope

- Primary planner: this plan/CHECK/CURRENT, canonical handoffs and acceptance. No child delegation.
- One product Python owner after approval: live/sophon_live/gateway.py, realtime.py (presentation transport only), s1_application.py; small ui_mode.py helper if useful; live/tests/test_s1_application.py and focused mode product tests. No ASR/tool-state refactor.
- Parent browser/tooling owner: live/sophon_live/static/index.html; live/s1_browser_smoke.py, s1_browser_scenario.py; tests/test_s1_browser_smoke.py, test_s1_browser_scenario.py, test_s1_recording_integration.py, test_live_playback_browser.py, live_playback_cases.js and directly required fixtures. No playback/worklet algorithm changes.
- One scoped shell/tooling owner (transferred from parent before edits): live/start_live.sh; relevant live/README.md and live/S1_BROWSER_TEST.md sections; .claude/skills/sophon-s1b-offline-test/SKILL.md and sophon-s1b-live-test/SKILL.md; matching .claude/commands/sophon-s1b-offline-test.md and sophon-s1b-live-test.md; short clarification in .claude/workflows/sophon-workflow.md. No source-sync/server-session skill or serving-profile contract changes.
- Selected server operator: bounded reviewed source preview/upload/verify and Linux CPU tests only under private selected bindings; no repository edits. Related support filenames may adjust under canonical correction boundaries; coordinate ownership first. Do not change unrelated backend-only diagnostic protocols merely to add UI presentation metadata.

## Phases (continuous after real approval)

P1 product/config/browser: shared validated mode contract, initial handshakes and browser dispatch; RED/GREEN default/invalid/override/backend-equivalence witnesses. Product owner and parent agree metadata seam first.

P2 tooling/startup/skills/docs: mode-aware page URL/source identity and recorder verification; explicit debug tests and release/demo instructions in existing skills/wrappers, not a duplicate framework. Mock startup validation; no real launch.

P3 offline validation: focused Windows product/integration/tooling, actual installed-Chrome debug/release flows, shell checks; reviewed bounded source sync and required selected-Linux CPU regressions. Correct ordinary failures and affected checks within these bounds.

P4 acceptance/docs: exact command/skill/reference checks, actual outcomes and owned offline-fixture cleanup; record limits. No implicit deployment/live attempt follows completion.

## Required checks

- Real config/CLI/control tests: absent/default/debug/release; URL overrides in both directions; invalid/empty/duplicate/conflicting modes; legacy behavior; presentation metadata never changes native policy/ASR.
- Actual isolated Chrome debug: existing INPUT captions and transcript observations render; genuine ASR and complete diagnostics still required. Skills explicitly select debug, not inherited release.
- Actual isolated Chrome release: representative ASR traffic through real page causes zero per-event input-caption/ASR-slot/count DOM updates or caption-history retention; zero console/DOM errors. Three-turn audio/tool/follow-up/render flow completes, assistant output text and interruption/errors still work.
- Equivalent backend fake inputs in both UI modes: same ASR dispatch/records/readiness, grounding, switch/skill outputs, exact accepted result/continuation and barge-in. Retain focused readiness/VAD/core/routes/application/diagnostics/receipt regressions. No fabricated native proof.
- Recorder regression: current security/hash/socket/claim/reserve guards; mode mismatch; intentional release caption absence; legacy reading; genuine missing wire-ASR failure; dev allowance override remains independent. Actual application producer integration join still passes.
- Interpreter/import checks separately: registered windows-control py -3.14 for standard-library tooling; exact private windows-test3.12 venv for product/producer/browser harness; exact private linux-test3.12 for required product CPU checks. Record actual OS/executable/version/imports and dependency differences. py_compile every changed Python file using its selected role. No install.
- bash -n for changed shell, shellcheck if available, mocked mode propagation/rejection BEFORE effects and safe repeated smoke where feasible. Do not run start_live.sh against live services.
- Content/reference checks and exact debug/release CLI, startup, manual-test and skill examples. Source/disk config is not activation. Old test passes do not validate this new feature.

## Proposed resources and limits

Approval of v1 would authorize listed source edits and OFFLINE checks, including a reviewed changed-source sync to the EXISTING selected Linux development root and CPU regression using its external interpreter read-only. All remote new HOME/temp/cache/bytecode/logs/output/owned loopback fixtures confined to private task artifact root. Strict SSH and source-sync preview/upload/verify, preserve remote conflicts. Mandatory exclusions include root .claude/, .worktree-policy.yaml, AGENTS.md, CLAUDE.md and planning/doc/book/Git/private/generated/env/model material; development skill updates remain local.

Excluded: private deployment/session binding edits, dependencies/downloads, GPU/ASR/model inference, remote service start/restart/stop, new demo lease, private histories/audio inspection, Mario reference/runtime analysis, commits/push/merge/stash/reset/unrelated cleanup. R11 remains expired and S1A v5 remains unapproved.

Canonical six correction boundaries/seven material categories apply without an extra lifecycle/panel/retry quota. Missing required checks remain pending and prevent DONE. Report actual evidence and smallest needed decision for material stops.

## Completion

P1-P4 offline scope DONE. Windows product/integration327run326pass1platformskip; tooling/isolatedChrome/startup64PASS0skip,2targetedURLretets and bothCLI dry-runs PASS; selectedLinux311run309pass2Windows-onlyskips,compile11/cleanup/sourceverify0; final65source manifest SHA faf8f261fa8149f9f0cd4b536d3e0f1da9b666f8a398f40c9223dfbd11d8e339. Local12Pythoncompile/shellsyntax/mock/docs checks passed; optional shellcheck unavailable. Exact counts, preserved failures/private guard correction, resources and limits in CHECK. Ready for separately authorized fresh debug live window; no activation/live/model/service operation performed. Other plans/dirtywork preserved.

## R12 — user-requested manual-only debug window (IN_PROGRESS)

Actual new user direction: "I want to test debug mode myself". This requests manual operational access after completed offline v1, not another automatic test. Execute using the established finite manual-window bounds: one fresh20minute lease, at most2human sessions of5minutes each, one concurrent, ZERO assistant/operator app/native WebSockets, one GPU6 auxiliary ASR load and one startup warmup at most, Mario0/S1AOFF/BackOfficeOFF. The20minute selection is the existing bounded operational pattern, not a fabricated quote of minutes from the user. No extension/reset/retry after dispatch/protected native/reference/planner restart/Tag upload/install/modeldownload.

Parent owns records/final readiness and expiry acceptance. One operator owns fresh R12 task-local controls/configuration/gateway+app/strict loopback forward/watchdogs. Use completed mode-v1 source65 manifest SHA faf8f261fa8149f9f0cd4b536d3e0f1da9b666f8a398f40c9223dfbd11d8e339, reverify actual local/remote/module identity. No source changes or new upload anticipated. Gateway --mode debug and application ui_mode=debug; manual link mode=debug; initial handshake proof remains unobserved until human Start, never open a session to probe it. All ASR/display/diagnostic evidence preserved, no dev allowance bypass. Reuse inspected guarded R11 startup pattern; do not run convenience start_live.sh. Keep configuration/disk/loaded process distinct and machine values private.

Preflight selected strictSSH/interpreter/imports/ASRassets/GPU6/ports/owned containment/protected baselines before effects. Unused planner is not a dependency and stale historical PID is not authority; no Mario runtime probe. Reuse genuinely valid owned stack if present without reloading; otherwise fresh single owned startup. Preserve other listeners, externalvenv, expired leases/counters and parallel plans. Deadline watchers own cleanup, stop only task-created instances. Promptly hand off verified debug URL, exact dated UTC/UTC+8 expiry, remaininghuman slots and session bounds; leave stack until fixed expiry and verify owned cleanup afterward. Readiness/source/HTTP proves no native/manual/physical quality yet. Offline v1 remains DONE; separate S1A/RoboClient proposals not approved by this request.

R12 readiness: manual DEBUG URL handedoff after actual readiness/static/config/source checks0. Fresh20minute window expires2026-12-08T05:58:35.891Z (13:58:35.891+08);2human slots<=5min each/oneconcurrent, assistant0/Mario0, oneASRload/warmup. Keepstackactive to deadline. Actualhumanhandshake/qualityunverified; ownedexpirycleanup audit pending. See CHECK for authoritative private receipts.

R12 closure: originaldeadline lease-expired server05:58:36.257Z/Windows05:58:36.071Z, remaining0. Actual corrected read-only audit remote0/overall0, retainedgateway/app/supervisor absent andownedgroup/sessionsempty, priorWindows tunnel/supervisor absence verified. Local SSH duplicate-identical identity/optionalfield issues corrected privately without weakening trust/identity guards; no restart/extension/newsession/forcedcleanup. R12/offscopecleanup DONE; userreportedslowness rootcause remains unresolved and latency-unqualified. See CHECK and actual R11savedtimeline analysis; no newinstrumentation/liveapproval inferred.
