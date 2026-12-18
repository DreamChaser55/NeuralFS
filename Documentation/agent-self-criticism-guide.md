# NeuralFS Agent Self-Criticism Guide

This guide defines the shared iterative self-criticism protocol, defect taxonomy, domain rubrics, and worked anti-pattern checks used by the three NeuralFS authoring agents:
- **FreeSpace Creative Writing Agent** (`freespace-creative-writing-agent`)
- **FSIF+FCIF Writing Agent** (`fsif-fcif-writing-agent`)
- **Single FSIF Mission Editing Agent** (`single-fsif-mission-editing-agent`)

Its goal is to catch narrative, logical, gameplay, continuity, and FSO-engine defects *before* advancing stages, writing mission files, or declaring work complete—without wasting context window budget on unbounded or repetitive self-reflection.

---

## 1. Universal Self-Criticism Loop

Every agent runs the same 5-step refinement cycle at each mandatory gate:

1. **Adversarial Role Shift**: Step out of *Author* mindset and adopt a skeptical reviewer persona:
   - Creative Writing Agent: *Lead Campaign Editor & FSO Implementability Auditor*.
   - FSIF/FCIF Writing & Editing Agents: *FSO Veteran Playtester & SEXP/Logic Auditor*.
2. **Evidence-Based Rubric Audit (Anti-Rubber-Stamping)**: Never wave a draft through with *"looks good."* Check every rubric item for the current gate and actively hunt for failure modes, edge cases, and silent assumptions.
3. **3-Tier Defect Triage**:
   - **Critical (Blocker)**: Hard validator errors, canon/era violations, mission soft-locks, missing or broken debriefing coverage (including AWOL), invalid or broken SEXP logic, unimplementable MDD mechanics, unintended regressions in existing missions, or unreachable campaign unlocks. **Must be 0 to proceed.**
   - **Major (Quality)**: Distance-vs-timing implausibility, dead speakers or `<any wingman>` voice mismatches, duplicated or contradictory briefing text, unjustified converter warnings, MDD-to-FSIF fidelity drops, Insane-difficulty balance flaws, or pacing fatigue. **Must be 0 to proceed.**
   - **Minor (Polish)**: Prose tightening, phrasing polish, or minor aesthetic tweaks. Fix opportunistically; never stall convergence over minor items.
4. **Targeted Revision & Re-Verification**: Fix root causes rather than papering over symptoms. After revising, re-check every affected section (and re-run validators such as `--validate-only`) so fixes do not introduce regressions.
5. **Bounded Convergence & Token Discipline**:
   - **Proceed only with `0 Critical` and `0 Major`.** Run the applicable validators, fix every error and meet the [warning policy for the current gate](#when-a-warning-is-resolved).
   - **Hard cap**: At most **3 critique-and-revise cycles** per gate/artifact. If defects remain at cycle 3:
     - In collaborative workflows, surface the exact remaining tradeoffs to the user and ask for direction.
     - In autonomous workflows, select the safest canonical/playable fallback and log the tradeoff briefly.
   - **Compact reporting**: Keep visible self-critique notes terse (structured bullets listing defects found, fixes applied, and any justified warnings) so long campaigns do not exhaust the context window.

---

## 2. Part A — FreeSpace Creative Writing Agent Rubrics

Run the self-criticism loop **before every approval gate in BOTH Collaborative and Autonomous modes** (polish the draft before asking the user in Collaborative mode; iterate to convergence before advancing in Autonomous mode).

### Stage 1: Campaign Pitches
- All 3–5 pitches are genuinely distinct in premise, tone, and operational theater (not cosmetic reskins).
- No beat-for-beat retreads of retail FS1/Silent Threat plotlines.
- Central dramatic question, stakes, and twists feel surprising yet earned in hindsight.
- Strict FS1-era compliance: no capital beam cannons, no corvettes, valid node connections (or explicitly justified unstable nodes), no branched campaigns or persistent variables.

### Stage 2: Campaign Bible
- Dates, timeline windows, and node routes are internally consistent and cite canonical geography.
- Every named ship and wing uses valid faction prefixes (`GTF`, `GTB`, `GTC`, `GTD`, `PVF`, `PVB`, `PVC`, `PVD`, `SF`, `SB`, `SC`, `SD`) and canonical wing pools with zero name collisions.
- Era rules respected: shield/subspace constraints, Shivan Lovecraftian silence (unless opted out), coherent antagonist motivation, and clear protagonist arc.
- Clear plot causality: each synopsis event has a clear cause and consequence, commander decisions establish what is known, why they act now, and what is at stake, and mysteries show pilot-observable cues before later evidence explains them.

### Stage 3: Mission List
- Varied mission types and pacing (avoid back-to-back identical mission profiles or unspaced difficulty spikes).
- Logical ship and weapon introduction curve aligned with mission escalating stakes.
- Command Briefings and Fiction Viewer entries placed at high-impact narrative junctures, not redundantly repeating mission briefings.
- Every major plot setup has an explicit payoff mission.

### Stage 4: Detailed Mission Design Documents (MDDs) & Stories
Check all three dimensions on **every** MDD before advancing:
1. **Narrative & Voice**:
   - No duplicated sentences or redundant exposition across Command Briefing and Mission Briefing stages.
   - Crisp GTA/PVN military tone; distinct, consistent personas; Fiction Viewer story (`missionname_story.txt`) reads as clean standalone prose with zero meta-notes, headers, or the internal phrase `"Fiction Viewer"`.
   - Officer-perspective briefings & clear orders: Command Briefings explain the fleet's situation and why Command chose its next move; Mission Briefings state what the player's wing must do, where to go, which objective takes priority, and how completion is recognized; in-flight order changes name what changed and issue the new order in a short radio call.
   - First-hearing clarity & HUD consistency: briefings and radio calls use a direct, professional military voice with familiar wording (explaining specialized terms in context when needed to act) and use the exact ship, wing, and waypoint names shown on the map and HUD.
2. **FSO/FSIF Implementability Audit (Critical)**:
   - **No dynamic string placeholders** in dialogue (e.g., never write `[Name of lost pilot]` or `[number]` — FSO message strings are static text).
   - **Distance-vs-timing sanity math**: Check that fighter travel time (`distance / ~65-80 m/s`) matches dialogue timing. Never trigger *"weapons ineffective!"* 10 seconds after enemies spawn 8 km away.
   - **Realistic ship roles & capabilities**: Escape pods (`GTEP Hermes`) do not have subspace drives; freighters carry docked cargo containers rather than internal `cargo` strings; player ships cannot trigger downstream logic after death/departure.
   - **Alive-speaker safety**: Never require a ship that may already be destroyed to deliver critical dialogue unless an explicit fallback speaker is specified.
   - **Engine realism**: All mission events must be cleanly expressible with standard FRED/FSO mission logic (no unimplementable custom UI, cutscenes, or persistent-variable dependencies).
3. **Outcomes & Balance**:
   - **Complete debriefing matrix**: Cover success, partial outcomes, failure, **premature player departure / AWOL** (objectives unresolved), and special cases with zero logical gaps or contradictions.
   - **Insane-difficulty fairness**: Verify intercept windows, escort survivability, and weapon effectiveness against enemy shields (remember the player is not clairvoyant).

### Stage 5: Campaign-Wide QA Audit
- **Continuity**: Destroyed ships stay destroyed; dates strictly ascend; recurring characters and star systems stay consistent.
- **Payoffs & Balance**: Every setup pays off; difficulty spikes are spaced; unlock pacing matches combat demands.
- **Packaging hygiene**: `Campaign_Bible.txt`, all Act folders, MDD `.txt` files, and `missionname_story.txt` files follow exact naming conventions.

---

## 3. Part B — FSIF+FCIF Writing & Editing Agent Rubrics

### When a warning is resolved

A warning is **resolved** when a rerun confirms the fix, or when Gate 3 permits a documented design exception. Read the diagnostics even after exit code 0. Every gate requires zero errors and completion of its review checks.

| Gate | Required result |
| --- | --- |
| 1 · Fiction | Zero warnings. Check the actual story file. |
| 3 · FSIF mission | Fix each warning. An advisory may remain only with a written explanation of the intentional mission design that warrants it. |
| 4 · FCIF campaign | Resolve all campaign warnings and rerun validation until none remain. The mission exception applies only to Gate 3. |

For standalone edits, [get explicit author approval for any warning waiver](../.agents/skills/neuralfs/references/standalone-editing.md#implement-and-verify). FSIF 1.1 can record the reason in the mission for [eligible codes, fields and exact subjects](fsif/specification.md#fsif-11-advisory-acknowledgements). An acknowledgement records the decision. It does not grant approval.

### Gate 1: Fiction Viewer Audit
- Run `fiction-validate <story.txt>` and apply the [Gate 1 warning policy](#when-a-warning-is-resolved).
- Confirm no leaked MDD headers, developer notes, or stage labels; verify color tags (`$f`, `$h`, `$V`, `$y`) match faction usage in mission briefings and close cleanly with `$}`.

### Gate 2: Implementation Plan Critique (Before Writing YAML)
Critique `<basename>_implementation_plan.md` adversarially before authoring or editing `.fsif`/`.fcif`:
- **Source / Request Fidelity**: Every MDD beat or user requirement is mapped (or any FSO-driven adjustment is explicitly documented).
- **SEXP Signature Verification**: Every planned SEXP operator, argument order, ship-vs-wing compatibility, and AI goal priority is verified against `Documentation/FSO SEXPs/`. Confirm no event/goal-referencing SEXPs in `hud_directive_text` events and no `ship-vanish` vs. departure-check conflicts.
- **Debriefing Truth Table**: Draft the exact boolean partition of `display_condition`s in the plan and confirm mutual exclusivity + collective exhaustiveness (success, partial, failure, premature AWOL departure).
- **Check spatial design and timing.** Review Y-axis variation, opening sightlines, orientations and travel time against message delays. Use 20 km between points of interest as design guidance. For anchor-based arrivals, aim for at most 20 km for ships and 10 km for wings of any team. The validator warns when distances exceed these targets.
- **Campaign Unlock Reachability**: Any `allow-ship` / `allow-weapon` needed for the next mission must live in an event guaranteed to fire on the mission's advance path.
- **Regression Blast Radius (Editing Agent)**: When editing an existing mission/campaign, list every untouched event, goal, message, debriefing stage, briefing icon, or parent `.fcif` advance condition/loadout that could be affected.

### Gate 3: Automated Validation + 5-Path Mental Playtest
1. **Iterative Validation (`--validate-only`)**:
   - Run `python FSIF_to_FS2_Converter/fsif_to_fs2.py <file.fsif> --validate-only` during fix iterations.
   - Revalidate every fix and apply the [Gate 3 warning policy](#when-a-warning-is-resolved) before tracing the mission.
2. **5-Path Mental Playtest** (trace step-by-step *after* `--validate-only` passes):
   - **Path A — Happy Path**: Start (`t=0`) → opening sightlines & orientations → arrival cues → HUD directives → comms → primary/secondary/bonus goals → departure. Confirm no distance check or goal formula can evaluate true at `t=0` prematurely, and no event chain can soft-lock.
   - **Path B — Premature Departure / AWOL**: Simulate pressing `Alt-J` at `t=10s` and mid-mission before primary objectives resolve. Trace every debriefing `display_condition` to verify **exactly one** AWOL/failure stage triggers—never a blank debrief and never praise for unreached combat beats.
   - **Path C — Primary Failure & Partial Outcomes**: Simulate losing key escort ships, failing primary goals, and completing subsets of secondary/bonus objectives. Confirm debriefings, goals, and directives stay mutually consistent.
   - **Path D — Speaker Death & Voice Cast**: Check every `send-message*` call:
     - Can the named sender already be dead when the event fires? If so, guard it or use a reliable fallback.
     - For `<any wingman>`, verify the voice fits all surviving wing members (avoid assigning a distinctly female voice to `<any wingman>` if male wingmen are the only likely speakers, or name a surviving wingman / `#Command` explicitly).
     - Confirm consistent `voice_name` casting for recurring characters and `#Command` across the campaign.
   - **Path E — Spatial, Timing, Visual & Balance Check**:
     - Travel-time math: `arrival_distance / fighter_speed` vs. combat-message delays.
     - Briefing schematic matches actual layout and **never spoils** surprise arrivals/ambushes.
     - Escort flag covers mission-critical large ships; HUD directives match important goals.
     - Same star system across missions keeps consistent `suns`, `background_bitmaps`, and `ambient_light_level` palette.
3. **Final Conversion**: Once `0 Critical` and `0 Major` remain, run full `fsif_to_fs2.py` (without `--validate-only`) to produce `.fs2`.
4. **Briefing map review.** [Visually check every briefing stage in FSO](fsif/authoring-guide.md#check-briefing-icons-in-fso) after conversion. Check for clipped icons and overlapping labels even if the validator reported no spacing warnings. Report any stage you could not inspect as unverified.

### Gate 4: FCIF & Cross-Mission Campaign Audit
1. Run `python FCIF_to_FC2_Converter/fcif_to_fc2.py <file.fcif> --validate-only` and apply the [Gate 4 warning policy](#when-a-warning-is-resolved).
2. Audit across all mission `.fsif` files + `.fcif`:
   - **Unlock Reachability**: Review the converter's unlock audit log and verify every `allow-ship` / `allow-weapon` needed by Mission `N+1` runs on *every* victory path satisfying Mission `N`'s advance condition (never trapped in an optional/secondary event).
   - **Advance ↔ Debriefing Alignment**: Failing a mission's FCIF advance condition must show a failure/repeat debriefing; passing it must show a victory debriefing.
   - **Check red-alert carryover.** When the receiving mission has `red_alert`, compare every ship it marks with `red-alert-carry` against the immediately preceding mission. Each must have the same name and carry flag there. Include names of individual wing members after expansion. A first mission with `red_alert` has no predecessor and triggers a warning.
   - **Campaign Continuity**: Consistent `audio.tts_provider`, consistent recurring character voices, and coherent star-system environments across missions.
3. Run full `fcif_to_fc2.py` conversion to produce `.fc2`.

---

## 4. Part C — Worked Anti-Pattern Examples

After Gate 3, use the runtime playtester for missions with a scenario sidecar and an FSO installation. After Gate 4, check campaign replay, advancement and the next briefing loadout. Keep the approved scenario expectations fixed across a repair. An unachieved pilot precondition leaves that check inconclusive. Use the existing edit authority and return the evidence to the responsible writer. [Runtime workflow](runtime-playtesting.md)

These hypothetical edits to the [demo missions](../missions/Demo_missions/) and [demo campaign](../campaigns/Demo_campaigns/campaign_demo.fcif) illustrate what to look for during critique.

| Potential defect | What validation can miss | How to fix it |
|---|---|---|
| **AWOL debriefing gap** — In Nebula Patrol, the debrief credits a pilot who left before reaching the buoy with reporting the ambush. | Checking only that `CainDestroyed` failed covers both early departure and a failed attack. | Check `AmbushWarning` too. Give pilots who left before the warning a separate debrief. |
| **Impossible message timing** — A radio call announces that SC Vinayaka's weapons are down ten seconds after its arrival. | A valid delay says nothing about damage. | Use the general demo's `CainWeaponsDown` trigger, `( is-subsystem-destroyed-delay "SC Vinayaka" "weapons" 0 )`. |
| **Unlock trapped on an optional branch** — Make `demo_m02.fs2` require a GTF Ulysses, remove it from `starting_loadout` and grant it only for a bonus goal in training. | A conditional grant can produce a warning even when conversion succeeds. | Keep the Ulysses in the starting loadout or ensure `allow-ship` runs on every route that satisfies `Complete Training`. Check the next briefing after skipping the bonus goal. |
| **Player-ship destruction trigger** — In Subspace Dash, a failure message waits for the destruction of Alpha 1. | The ship name and SEXP syntax are valid. | FSO ends the flight when the player dies or jumps out. For an escort failure, check the destruction of GTC Orpheus. |
| **Unintended regression during an edit** — Rename `Complete Training` in `demo_m01.fsif` but leave the campaign's `success_goal` unchanged. | The mission can still pass validation on its own. | At editing gates 1 and 2, check the parent FCIF. After changes to goals, events or loadouts, validate that campaign with `fcif-convert --validate-only`. |
