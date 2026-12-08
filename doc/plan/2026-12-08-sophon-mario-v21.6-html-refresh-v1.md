# Sophon–Mario v21.6 HTML refresh — v1

- ID: `2026-12-08-sophon-mario-v21.6-html-refresh-v1`
- Version: v1, 2026-12-08.
- State: DONE; approved docs-only phases and required offline checks complete.
- Owner: parent acting as `sophon-plan`, sole writer for new HTML and these records.
- CHECK: [canonical handoff](../check/2026-12-08-sophon-mario-v21.6-html-refresh-v1-CHECK.md).

## Objective, outputs and ownership

User wants minimal new v21.6 HTML editions reflecting bugs and established fixes
from recent days, not merely renamed versions. This request defines the objective;
the later actual user approval of v1 is recorded in CHECK. Preserve originals and unrelated
working changes. New outputs, all owned by parent:

| Read-only baseline | Output under `doc/protocol/` |
| --- | --- |
| `doc/protocol/Sophon_Mario_Protocol_and_State_Transitions_v21.3_zh-CN.html` | `Sophon_Mario_Protocol_and_State_Transitions_v21.6_zh-CN.html` |
| `doc/protocol/Sophon_Mario_Integration_Plan_v21.3_T0-T2.html` | `Sophon_Mario_Integration_Plan_v21.6_T0-T2.html` |
| `doc/todo/Sophon_Mario_v21_Protocol_Guide_zh-CN.html` | `Sophon_Mario_v21.6_Protocol_Guide_zh-CN.html` |

Preserve existing language, layout, CSS, section IDs, diagrams and ordering except
where a targeted correction requires a label/flow edit. No translation or redesign.
Patch affected normative statements directly, not only a contradictory appendix.
Add compact version/evidence notes and repair paired-document/relocated guide links.
Version 21.6 identifies DOCUMENT editions, not a new wire schema or engine release.

Parent owns current source/evidence analysis and writing. A read-only architecture
agent owns only baseline structure/claim/link mapping; its result is evidence, not
approval or implementation. No duplicate runtime audit or mandatory reviewer panel.
These records are the canonical docs handoff. Add only a separate CURRENT pointer,
preserving R11, S1A v5 and other active/historical plans and their authority.

## Design decisions (A: describe existing behavior, no runtime redesign)

1. BOTH S1A/S1B keep native instructions/tool schemas immutable after genuine
   initial configuration acknowledgement. Original-call `function_call_output`
   carries authoritative script logic, required fields, facts and revision.
   Remove per-result native instructions-update/ACK claims; distinguish S1A
   Mario planning from S1B Sophon-selected guarded actions.
2. Separate execution, output submission, standard `response.create`, exact
   matching created-item receipt, generated audio, successful send and render.
   Current continuation submission can precede the asynchronous receipt: fix the
   older state document’s acceptance-before-continuation implication. Matching
   call ID AND exact output proves gateway acceptance only. No automatic business
   retry, inferred rollback, native attachment or answer-quality claim.
3. Original-input endpoint precedes the 2500.000ms ASR/publication-readiness wait;
   retain the 15000.000ms overall proposal cap and bounded notice cleanup. Natural
   speech restart retains bounded original-input ASR, while stale generation/
   turn/input proposals remain fenced. Explicit cancellation/disconnect still
   invalidates owned work. Never borrow newer or historical transcripts.
4. `unauthorized_skill` stays rejected without automatic switch or skill effects.
   Trusted detached recovery identifies Script_1, required Script_4 and next
   `switch_script` action. Successful result/permission contracts stay unchanged.
5. Document energy-VAD endpoint default 900.000ms, bounded 100.000ms startup
   reserve/wait, continuous interpolation and at most 5.000ms synthetic flush
   fade where existing playback/input sections need it. Keep integer source
   sample accounting; prefill/starvation/fade consume no extra source samples.
   No physical-audibility or eliminate-all-artifacts promise.
6. In existing diagnostics/qualification sections, reflect private observation
   v3 nullable bounded `failure_category`, immediate first failure and retained
   terminal status; historical v1/v2 are not reinterpreted. Recording/sequence
   acceptance needs real producer-consumer evidence and complete lifecycle,
   not merely a video or spoken facts. Default-off dev allowance override skips
   only advisory local preflight, not upstream admission/counters/leases/claims;
   it cannot qualify reserved live evidence.
7. Separate CODE-CONFIRMED implementation, CHECK-CONFIRMED historical offline
   evidence, selected design and runtime unknowns. Full live qualification,
   semantic recovery, latency improvement, native history/KV, complete four-hop
   tracing and physical output remain unverified unless direct evidence exists.
   S1A automatic tests v5 remain proposed. Preserve future S2/native-say/filler/
   replay designs as unqualified design, not newly implemented functionality.
   Keep topology/ports as reference constraints, never private deployment facts.

Do not invent v21.4/v21.5 history. Preserve actual result v1/observation v3 schema
names, historical schema versions, script IDs, public fields and protocol values.
New/changed timing, clocks, samples and trace wording must follow observability.md.
Do not expand this docs update into implementing previously proposed mechanisms.

## Evidence and profile

Affected profile: Live gateway DOCUMENTATION ONLY. Read current s1_routes.py,
s1_application.py, adapters.py, s1_core.py, realtime.py, s1_diagnostics.py,
s1_failures.py, output-worklet.js and direct tests/consumers as needed.
The existing 2026-12-07 S1B plan/CHECK records immutable-policy amendments, V3/V4
fixes/offline evidence and failed/pending live work. The 2026-12-03 phased plan
separates existing S1A from proposed v5 automatic qualification. Cite stable local
source/record paths without publishing private logs, transcripts or connections.

Use offline Windows-control `py -3.14` standard library for documentation checks;
Windows CPython 3.14.7 executable and checker imports already verified. No product
Python edits, dependency install, GPU/model/live/browser session, SSH/upload,
service operation, Mario-reference/runtime investigation or Git lifecycle.

## Phases covered only after actual v1 approval

1. **Develop (parent):** snapshot baseline identities; create the three minimal
   v21.6 copies and apply the decisions above. Preserve source languages, styling,
   existing navigation/zoom behavior and unrelated content.
2. **Check/correct (parent):** run UTF-8/HTML structure and unique-ID checks;
   verify internal anchors and new/changed local links (including paired links
   that were broken/misdirected in the baselines); inspect scoped baseline diffs,
   versions/schema distinction, obsolete claims and observability wording.
   Correct within scope and rerun affected checks without routine reapproval.
3. **Finish (parent):** verify original baseline bytes unchanged, exact file scope,
   required acceptance and actual command/exits. Update CHECK and this task’s
   CURRENT entry only; report three deliverables and unverified runtime limits.

## Acceptance and boundaries

Three new v21.6 editions exist, preserve structure/style and agree on corrected
contracts. No stale affected prose/diagram contradicts those contracts; new or
changed links/fragments resolve. Report unrelated inherited defects rather than
silently repairing the whole corpus. Originals/unrelated work remain untouched.
Required offline documentation checks actually pass before DONE. Historical test
results are attributed, never reported as rerun. No GPU/full product suite needed.

Use canonical six correction boundaries/seven material categories. Necessary
related local documentation corrections stay in scope. Conflicting ownership,
changed acceptance, public protocol redesign or new resources/private-data needs
return to parent for the smallest user decision. No filename alone is a blocker.
