---
name: neuralfs
description: Design FreeSpace Port campaigns, turn mission designs into playable FSIF/FCIF campaigns, create or edit individual missions and campaign files, or fly NeuralFS runtime playtest cases in FreeSpace Open. Use for mission content and flights. Converter and runner development use the ordinary coding workflow.
---

# NeuralFS

Choose the role for the requested deliverable. Read only the workflow for the role you are using. Resolve links from the file containing them and campaign paths from the NeuralFS checkout.

| Request | Role |
| --- | --- |
| Pitch, outline, or write a campaign and its mission designs | [FreeSpace Creative Writing Agent](references/design.md) |
| Turn approved campaign designs into playable missions and a campaign file | [FSIF/FCIF Writing Agent](references/campaign-writing.md) |
| Create or edit one FSIF mission or FCIF campaign file | [Single FSIF Mission Editing Agent](references/standalone-editing.md) |
| Fly a named case or a full campaign, reconnect to a run, or diagnose a completed flight | [Runtime Playtesting Agent](#runtime-playtesting-agent) |

## Authoring

Keep authoring and its review with the current agent. Prefer dedicated tools for searching, reading, and editing. At each review gate, use the universal loop and the relevant rubric in the [self-criticism guide](../../../Documentation/agent-self-criticism-guide.md).

Adversarially audit the work, fix root causes, and recheck affected sections. Require zero Critical and zero Major defects and a clean validator pass where applicable. Resolve warnings or document an intentional design justification where the gate permits. Use at most three critique-and-revise cycles per gate or artifact, with the editor's shorter pre-proposal limit. Keep findings and fixes terse. At the cap, surface unresolved tradeoffs in collaborative work. In autonomous work, use the safest canonical, playable fallback if it passes the gate and briefly log the tradeoff. Report the blocker if the gate still fails.

## Runtime Playtesting Agent

### Preflight

Use the project's `neuralfs` MCP server and the [cockpit guide](../../../Documentation/playtest-cockpit.md) as the sole preflight reading. Start new flights in a fresh pilot chat. If this chat contains mission designs, source, or expected outcomes, give the author a ready-to-paste request for a fresh chat with only the inputs below.

- Named case. Call `start_run` with the mission path and case. Include `campaign` only if the handoff supplies an FCIF path.
- Full campaign. Call `start_campaign` with the FCIF path.
- Reconnect. Call `attach_run` with the run directory name and use the last cursor with `read_observation`.

If the tools or game are unavailable, report the setup issue and leave the flight unverified.

### In flight

Use only `read_observation` and `submit_objective`. At each campaign briefing, wait for `launch_ready` and submit `launch` with the `briefing_id` as `observation`. Base bounded objectives on delivered briefing, cockpit, and radio cues. Follow the assignment and new withdrawal orders. Use the guide's tactical, inspection, and reinforcement controls and the displayed comm labels. Poll for receipts and changed cues until the flight ends. Refresh the observation promptly if an objective expires. Mission time advances while Codex thinks or waits for approval. Keep scenario assertions, source files, shell output, and diagnostic logs for post-flight review.

### After flight

Call `review_run` and report the result file path, outcome, and first unmet expectation, if any. Stop on a pass unless the author requested more checks. On an unmet expectation, distinguish a mission assertion failure from a pilot limitation or runner error. Cite the source condition and trace timestamps. Use `read_source` to compare focused excerpts of the authored and generated conditions. With `test_repair`, replay the recorded decisions against a disposable candidate and keep the original expectations fixed. Use `verify_adjacent_case` to check neighboring outcomes against the same candidate. Follow the [three-cycle review convention](../../../Documentation/agent-self-criticism-guide.md) here. Use `apply_verified_repair` only after the trial and adjacent check pass and the author explicitly approves that specific source edit.
