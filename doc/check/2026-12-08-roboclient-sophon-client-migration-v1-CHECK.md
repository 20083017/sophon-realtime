# RoboClient to Sophon integration - CHECK

- Stable plan ID: `2026-12-08-roboclient-sophon-client-migration-v1`
- Proposal revision: **v2**, 2026-12-08; artifact names retained for stable links.
- Plan: [canonical plan](../plan/2026-12-08-roboclient-sophon-client-migration-v1.md)
- Deliverable: [HTML v2 and three dataflow diagrams](../protocol/RoboClient_Sophon_Migration_Plan_v1.html)
- User-designated baseline: [current RoboClient process](../protocol/RoboClient_v2_调用链路与数据流.html), read-only.
- Overall implementation state: `AWAITING_USER_CONFIRMATION`
- Current phase/step: P0 / present revised thin-client plan and obtain missing SDK/control evidence.
- Implementation approval evidence: **none**. Requirements confirmed below; requests to continue/update the plan are not implementation or resource approval.

## Actual user direction and revision history

### Initial v1 request and delivery

User selected sibling `WTP365_HyperMind/RoboClient_v2`, requested diagnosis plus detailed HTML migration plan with dataflow image. Initial v1 treated replacement entrypoint as unresolved and proposed default S1 desktop route. Diagnosis/HTML delivered; no implementation authorized or begun.

### User-confirmed requirements for v2

The user supplied four explicit requirements and said "continue update the plan":

1. Replace `live/live_test.py`, keeping all automated offline/regression suites intact.
2. Direct Sophon response-audio playback matching gateway format; no external text-to-TTS.
3. Tools/definitions/execution/completion strictly gateway-owned; RoboClient thin audio/UI with existing session/diagnostic events only.
4. No client VAD; continuous PCM; investigate hardware/software AEC and focus continuity/playback interruption regressions instead of legacy client-VAD drain fixes.

Subsequent user message: "continue". Latest direction: update integration plan according to `doc/protocol/RoboClient_v2_调用链路与数据流.html`, identified as the current RoboClient process.

Recorded as real requirements/planning authorization, not approval to implement/run tests/install/connect devices or services. v2 supersedes v1 route/segmentation/tool alternatives in this record family. Existing unrelated plans and dirty files preserved.

## Ownership and actual changed scope

Primary planner owns only this CHECK, its existing plan/HTML and task-specific CURRENT pointer. v1 had independent read-only Sophon contract discovery. v2 delegated one narrow read-only RoboClient acoustic/AEC discovery; primary inspected user baseline and current local gateway contracts. No implementation agent or second writer; no product edits/tests/imports/native/network/device operations.

User baseline HTML and sibling RoboClient sources remain unchanged. Requirements preserve automated suites; proposed new client implementation remains unstarted. Potential native/gateway compatibility scope must be explicitly coordinated and approved, not silently written over existing work.

## Source findings used for v2

- Baseline HTML sections 1-14 mapped to retained App/bus/IPC lifetime patterns and bypassed wake/VAD/session/text-TTS/RBTCM paths. No claim that its historical wording is a new runtime check.
- Source includes vendor software-AEC settings `aec_on=true` with competing 4-mic/2-reference and 1-mic/1-reference variants. Actual active frontend/hardware AEC/reference routing and new speaker reference unverified.
- Native callback format conversion/channel handling does not establish continuous post-AEC delivery. Need SDK/header/source evidence; bypass all Python gates rather than fix unused VAD drains.
- `live_test.py` confirms Live start/started/PCM append but includes frontend mock commentary. New client must not reproduce that responder.
- Inspected `live/mario_gateway.py` start schema lacks playback evidence and downstream allowlist lacks playback reports/acks. Underlying gateway negotiated controls are not automatically usable through relay. Actual selected endpoint/all-hop control support is P0 evidence gate.
- RoboClient websockets range >=13,<17 versus current shared test pin 17.4: compatibility/environment decision required, no install performed.

## Actual checks - retained v1 evidence

- Bounded local source/config/manifest/test inspection; source inventory 36 package Python files and 15 test modules; native-library inventory 0 matching `*.so*` files. Unopened archive/elsewhere assets not covered.
- `py -0p`: exit 0; registered 3.14 observed, not a 3.12 launcher claim.
- `py -3.14 -I -c <stdlib runtime/import probe>`: exit 0; actual `windows-control`, Windows, Python 3.14.7; HTML/path/XML imports. No product dependency probe.
- Oversized Bash heredocs: exit 2, shell parse errors before file creation; used file writer. Artifact-delivery correction, not product failure or approval boundary.
- v1 standard-library HTML/SVG/reference validator: exit 0; strict nesting, 14 sections, 3 accessible valid SVG/XML, unique IDs/refs, contained existing local document links, no scripts/external assets/IPv4 values, whitespace/newlines and pending approval consistency. Not browser rendering or comprehensive secret scanning.
- `git diff --check -- doc/check/CURRENT.md`: exit 0; existing LF-to-CRLF policy warning, no normalization. New-doc whitespace included in validator.
- v1 CURRENT insertion: exit 0; exact preservation of all previous bytes after removing inserted planning pointer asserted. Existing handoffs not superseded.
- v1 scoped status: exit 0; three new documents plus task pointer in already dirty CURRENT. No source implementation.

## Actual checks - v2

- Bounded local reads of updated workflow/profile, prior own records, current-process HTML, `live/live_test.py`, existing local gateway/relay schemas, relevant regression names and actual manifests. Read-only AEC source findings returned with path:line evidence; no execution/imports/extraction.
- Initial HTML narrative extraction with default Windows output encoding: exit 1 (`UnicodeEncodeError` for a document emoji). Retried with `py -3.14 -I -X utf8`; exit 0. Plain HTMLParser text/anchor extraction only; no HTML scripts executed or source changed.
- `py -0p` and `py -3.14 -I -X utf8 -c <stdlib runtime/import probe>`: exit 0; Windows, windows-control Python 3.14.7; HTML/XML/path imports available, no product imports.
- v2 standard-library document validator (`py -3.14 -I -X utf8 -c`): exit 0. PASS: strict HTML nesting; 14 sections; 3 accessible XML-valid SVG diagrams; unique IDs/labels/markers; 26 valid local links including section anchors in the user process reference; no scripts/external assets/IPv4 connection values in the plan; Markdown references/whitespace/newlines; revision, settled requirements and no-implementation-approval consistency. No visual browser or comprehensive secret-scan claim.
- CURRENT task-pointer update: exit 0; changed only the RoboClient line to revision v2 and asserted exact preservation of all other bytes by reversing that replacement in memory. Existing active handoffs unchanged.
- `git diff --no-index --check /dev/null <HTML>`: exit 1, difference-versus-empty-file status; no whitespace errors printed, only Git LF/CRLF policy warning. The loop stopped there; no claims for unrun remaining no-index comparisons. All three documents were independently included in the successful standard-library whitespace checks.
- `git diff --check -- <four task artifact paths>`: exit 0; existing CURRENT LF-to-CRLF policy warning only, no normalization performed. Scoped `git status --short -- <same paths>`: exit 0; same three untracked planning artifacts and already-dirty CURRENT pointer. No product implementation.
- Planning revision delivered as v2; implementation remains awaiting confirmation. AEC/device/control support remains source-limited/unverified as stated.

## Current phase status

| Phase | State | Evidence / next action |
| --- | --- | --- |
| P0 contracts | Awaiting implementation confirmation / missing contract evidence | User requirements settled. Continuous processed-output SDK contract and actual all-hop gateway playback controls need viable scoped handoff. |
| P1 foundation | Not started | No source port, installs or product checks. |
| P2 continuous source + Live | Not started | No adapter or capture changes. |
| P3 direct player + controls | Not started | No player/device code or product regression execution. |
| P4 AEC/device qualification | Not authorized / not started | No hardware/mic/speaker/native/model/service attempt. |
| P5 runner replacement | Not started | No launcher/default switch or deletion. |

## Limits / next action

Planning deliverable only. No deployed endpoint/config/library identity, active hardware/software AEC, new speaker reference, native continuity/channel/rate, effective acoustic suppression/double-talk, end-to-end playback controls, product tests/builds, GUI/runtime/model/business success, latency, complete trace mapping or physical audibility proven.

Present v2, use user current-process reference as baseline, keep R1-R6 settled. Obtain SDK/continuous-output and actual gateway-control evidence plus approval of the resulting viable implementation scope/resources. Missing optional tooling is not a blocker; no generated state grants approval or auto-BLOCKED. No local VAD/business/TTS workaround or implicit native/gateway implementation. Any later Mario reference is bounded through the existing reference route.
