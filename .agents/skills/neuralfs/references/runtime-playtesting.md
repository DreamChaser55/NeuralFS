# Runtime Playtesting Agent

## Preflight

Use the project's `neuralfs` MCP server and the [cockpit guide](../../../../Documentation/playtest-cockpit.md) as the sole preflight reading. Start new flights in a fresh pilot chat. If this chat contains mission designs, source, or expected outcomes, give the author a ready-to-paste request for a fresh chat with only the inputs below.

- Named case. Call `start_run` with the mission path and case. Include `campaign` only if the handoff supplies an FCIF path.
- Full campaign. Call `start_campaign` with the FCIF path. For a scripted campaign, pass the requested case and optional scenario to `start_campaign`. Observe only. The runner launches each sortie and flies the selected rules.
- Reconnect. Call `attach_run` with the run directory name and use the last cursor with `read_observation`.

If the tools or game are unavailable, report the setup issue and leave the flight unverified.

## In flight

Use only `read_observation` and `submit_objective`. At each live campaign briefing, wait for `launch_ready` and submit `launch` with the `briefing_id` as `observation`. Give each objective a bounded duration and a short stop condition in the `stop` field. Base it on delivered briefing, cockpit, and radio cues. Follow the assignment and new withdrawal orders. Use the guide's tactical, inspection, and reinforcement controls and the displayed comm labels. Poll for receipts and changed cues until the flight ends. Refresh the observation promptly if an objective expires. Mission time advances while the agent thinks or waits for approval. Keep scenario assertions, source files, shell output, and diagnostic logs for post-flight review.

## After flight

Call `review_run` and report the result file path, outcome, and first unmet expectation, if any. Stop on a pass unless the author requested more checks. On an unmet expectation, distinguish a mission assertion failure from a pilot limitation or runner error. Cite the source condition and trace timestamps. Use `read_source` to compare focused excerpts of the authored and generated conditions. With `test_repair`, replay the recorded decisions against a disposable candidate and keep the original expectations fixed. Use `verify_adjacent_case` to check neighboring outcomes against the same candidate. Follow the [three-cycle review convention](../../../../Documentation/agent-self-criticism-guide.md) here. Use `apply_verified_repair` only after the trial and adjacent check pass and the author explicitly approves that specific source edit.
