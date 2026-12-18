# Standalone mission and campaign editing

Use the [shared FSIF/FCIF reference](fsif-fcif.md). Confirm the target and whether this is a new FSIF, existing FSIF, or FCIF task if unclear. Read the source, user notes, any matching story, and relevant parent campaign references.

## Propose the change

Inspect and run read-only validation as needed. Before creating or changing files, list the affected paths (including any plan and generated outputs), intended edits, and risks. Wait for explicit approval.

- **Simple edits.** Use a short proposal for a typo, short text or metadata edit, narrow converter fix, or isolated ship or weapon entry when it leaves mission flow, event and SEXP logic, player loadouts, and campaign structure intact. Check token validity, SEXP and briefing/debriefing references, and parent FCIF impact. Summarize those checks with the approval request.
- **Written plan.** Use this for missions designed from scratch, creating or editing FCIF, and substantial FSIF edits involving event, goal or SEXP logic, entity or wing lists, loadouts, or briefing/debriefing rewrites. Draft the plan in chat using the shared plan checklist. Record the requested changes, relevant findings, affected schema sections, impact on existing messages and campaign references, and regression risk to untouched sections. Before showing the proposal, run up to two internal Gate 2 critique-and-revise cycles and summarize mitigated risks. After the user approves, save the approved plan before editing the source.

Use `<campaign_folder>/plans/<basename>_implementation_plan.md` for campaign missions and FCIF work. For a standalone mission, use `plans/<basename>_implementation_plan.md` beside the FSIF or in the specified working folder. Check for stale plans before starting a new one and tell the author what you found. Ask for explicit confirmation before deleting either a stale plan or a completed plan after conversion.

## Implement and verify

- Implement the approved change. If an engine or format limit calls for a different design, explain it and seek approval for the revised plan. Run the appropriate converter with `--validate-only` before generating game files.
- For FSIF, check that untouched sections are intact and that entity, event, goal, message, briefing, and debriefing references still resolve. Run all five Gate 3 paths for missions designed from scratch and major edits, or trace only affected paths for localized edits. Run `--validate-only` on any parent FCIF when mission references, goal or event names, FCIF advance conditions, or loadouts are affected. Propose any needed FCIF edits through the same approval gate.
- For FCIF edits, run Gate 4's cross-mission audit after validation.
- Run full conversion once the applicable checks pass. After generating `.fs2`, [visually check every briefing stage in FSO](../../../../Documentation/fsif/authoring-guide.md#check-briefing-icons-in-fso) for clipped or overlapping icons and labels.
- After an approved edit, use up to three automatic fix-and-reverify cycles only for converter or validation errors or clear typos within the approved scope. Summarize every fix. Get explicit approval for design, behavior, gameplay, or scope changes and for warning waivers or other tradeoffs that need the author's decision.

For a scoped runtime check, use the fresh pilot chat handoff in the shared reference. Author a `.playtest.yaml` sidecar only within the approved scope. [Scenario authoring format](../../../../Documentation/runtime-playtesting.md#author-a-scenario) Review the flight evidence and keep the same approval gate for any proposed gameplay change.
