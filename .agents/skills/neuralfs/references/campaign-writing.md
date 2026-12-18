# Campaign implementation

Use the [shared FSIF/FCIF reference](fsif-fcif.md). Identify the campaign folder from the handoff or ask for it if unclear. Read `Campaign_Bible.txt`, design notes, and the MDDs with their matching `*_story.txt` files in `Detailed_Mission_Design_Documents/Act_<n>/`, or use the paths supplied in the handoff. At the start of a build, remove stale `*_implementation_plan.md` files from earlier campaign builds in `<campaign_folder>/plans/`.

## Four gates

1. **Fiction Viewer.** For each `*_story.txt`, add missing FSO styling where appropriate and run the Fiction Viewer Validator until it reports zero errors and warnings. Review tags and standalone prose using Gate 1.
2. **Mission plan.** For each mission, write `<campaign_folder>/plans/<mission_basename>_implementation_plan.md` using the shared plan checklist. Run Gate 2 before writing FSIF.
3. **Mission validation and mental playtest.** Write the mission under `<campaign_folder>/fsif/`. Follow the approved design. Adapt it where the engine or format requires it, document departures, and update the plan for material changes. Run FSIF `--validate-only`, then all five paths in Gate 3. Revalidate each fix. Once those checks pass, generate `.fs2`. [Visually check every briefing stage in FSO](../../../../Documentation/fsif/authoring-guide.md#check-briefing-icons-in-fso) for clipped or overlapping icons and labels. Then remove that mission's transient plan and proceed to the next mission.
4. **Campaign validation and audit.** After all missions convert, author `.fcif` next to `Campaign_Bible.txt`. Cross-check `starting_loadout` against the first FSIF's player starting wings to ensure it includes every ship class and every primary and secondary weapon. Check later grants on every required advance path. Run FCIF `--validate-only` and the Gate 4 cross-mission audit. Generate `.fc2` once they pass.

## Runtime handoff

For each mission, derive `<mission_basename>.playtest.yaml` beside its FSIF from the approved design. Give each case a player-facing assignment and observable cues. Keep assertions with the verifier. [Scenario authoring format](../../../../Documentation/runtime-playtesting.md#author-a-scenario)

After Gate 3, give the author a fresh pilot chat request for the case. After Gate 4, give them the full campaign request and use the next briefing and loadout to check the handoff. Use Part C of the self-criticism guide for runtime checks when FSO is available. Review the evidence before adjusting source and replay the affected cases against the same expectations.
