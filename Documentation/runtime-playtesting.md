# Runtime playtesting

The Runtime Playtesting Agent flies a single-player FSO client through Lua. The editor supplies the agent model. The Python runner stages a separate mod and pilot profile, converts the authored sources and evaluates scenario assertions. Your game installation supplies the engine, retail data and mods.

## Configure the game

Install NeuralFS in the Python environment used by the editor with `python -m pip install -e .`. Run `neuralfs-playtest doctor` or call `check_setup` in the editor to verify the binary, retail VPs and ordered mods before flying. The `fsport25` profile uses FSO 25.0.0 FastDebug with FSPort MediaVPs 4.7.2, FSPort 3.7.3, MVPS 4.7.3 and MjnMHs 1.7.3 in that order.

The runner reads Knossos.NET settings from `%APPDATA%/KnossosNET` on Windows, `~/Library/Application Support/KnossosNET` on macOS, or `${XDG_CONFIG_HOME:-~/.config}/KnossosNET` on Linux. Set `NEURALFS_KNOSSOS` to a specific library containing `FS2` and `bin` to override discovery. The runner prefers the verified FSO 25.0.0 build and can fall back to another installed stable build. It recognizes Windows executables, Linux binaries and AppImages, and the executable inside a macOS app bundle. [Knossos.NET installer](https://knossoslauncher.com/) [FSO 25.0.0 builds](https://github.com/scp-fs2open/fs2open.github.com/releases/tag/release_25_0_0)

A custom `--profile` YAML takes `binary`, `fs2_root` and an ordered `mods` list. Paths from `--binary` and `--fs2-root` take precedence, followed by profile fields, the `NEURALFS_FSO_BINARY` and `NEURALFS_FS2_ROOT` environment variables, and library discovery. FSO also needs a working graphics context. For a process startup failure, check the native error in `result.json` and the run's `process.log`.

## Fly from the editor

Use the repository `neuralfs` skill in any Agent Skills-compatible editor (or select **Runtime Playtesting Agent** in Zoo Code or OpenCode). For a first flight, save the [Nebula Patrol scenario](#nebula-patrol-example), then ask the pilot in a fresh chat to fly `missions/Demo_missions/nebula_demo.fsif` using the `ambush-warning` case.

The project MCP configs start the local server with `python -m neuralfs_playtest tools --static-catalog` (OpenCode uses the dynamic catalog in `opencode.json`). The server checks the flight phase on every call. [Editor setup and example flight](<User manuals/Using NeuralFS with Agent Skills.md#fly-a-runtime-case>)

For editor-wide MCP settings, pass `tools --root PATH` to choose the workspace independently of the editor’s working directory. When the editor starts the server with the checkout as its `cwd`, that directory is used by default. Supply `profile` and `speed` to `start_run`, `start_campaign`, or `check_setup` to select the engine profile and time compression. The defaults are `fsport25` and normal mission speed. [Global MCP config example](<User manuals/Using NeuralFS with Agent Skills.md#connect-the-neuralfs-mcp-server>)

Settle tool permissions before launching a timed case. FSO keeps running while the pilot waits for editor approval. Configure the editor's tool execution timeout to accommodate the requested `read_observation` wait, which is bounded at 25 seconds. The runner's deadlines govern the flight separately. [Cockpit timing and receipts](playtest-cockpit.md)

The writer prepares the scenario from the approved design and hands off the mission path and case name. The agent calls `start_run`, then `read_observation` and `submit_objective`. The two in-flight tools expose briefed goals and markers, conservative radar returns, selected-target range, own hull and ammunition, radio messages and comm-menu choices. A partial return carries no identity. The pilot receives the visible directive-line count on FSO 25.0.0. Internal event directive strings can describe future events and belong to post-flight diagnosis. A closed or disabled comm choice produces a blocked receipt. After flight, `review_run` supplies identified ships, AI orders, goals, eligible debrief stages and source evidence. [Pilot tool reference](playtest-cockpit.md)

## Fly a complete campaign

Use a campaign with an FSIF source for every mission. The [demo campaign](../campaigns/Demo_campaigns/campaign_demo.fcif) illustrates how progression works, but its last two entries are placeholders. You can check its advance conditions with `fcif-convert campaigns/Demo_campaigns/campaign_demo.fcif --validate-only`. It cannot run as a full playthrough.

Give a fresh pilot chat the FCIF path and ask it to fly through the ending. The pilot calls `start_campaign` with that path. The runner checks each native debrief, next briefing and final ending against the FCIF mission's success or failure condition. A mission without an advance condition advances unconditionally. The post-flight report records the advance separately from the primary objective results. At every briefing, wait for `launch_ready` and use the `briefing_id` as the observation for a `launch` objective.

From a terminal, run `neuralfs-playtest playthrough CAMPAIGN.fcif` with the path to your complete campaign. Use `neuralfs-playtest tools --run RUN_DIRECTORY` to attach an MCP client. To resume from a checkpoint, repeat the playthrough command with `--resume-run RUN_DIRECTORY`.

In the editor, call `attach_run` with the run directory name to connect to a game started in a terminal. Use the last observation cursor with `read_observation` to catch up on radio and receipts. An MCP connection stops its own flights when it closes. Each of those runs stores launcher diagnostics in `launcher.log`. Resume copies the isolated pilot from the most recent verified checkpoint into a new run directory and validates the source and converted mission revisions. The report lists each attempt, native debrief, actual handoff and any checkpoint used.

### Run a scripted campaign

Add `--case CASE` to the playthrough command. The runner reads a `.playtest.yaml` file beside the FCIF. Its `version` must be `1`, its `campaign` must point to the FCIF, and each case's `missions` mapping must select one named case from each mission's adjacent scenario file. Use `--scenario` with `--case` for a different manifest or supply `case` and optional `scenario` to `start_campaign`.

To test a forced retry, set `max_attempts_per_mission` to at least 2 and provide `first_attempt`, `subsequent` and `expect_first_replay: true` for the relevant mission. Scripted flights accept read-only observation. Resume with the same case and unchanged scenario files. The runner checks the pilot, save, inputs and policy before launch. Each attempt retains its own assertions and primary results in `attempt_results`. Native progression, retries and final ending are recorded separately.

## Repeat a case from the terminal

Save the [Nebula Patrol scenario](#nebula-patrol-example) first, then run this command from the checkout root.

```sh
python -m neuralfs_playtest run missions/Demo_missions/nebula_demo.fsif --case ambush-warning
```

For a mission that opens a complete campaign, add `--campaign CAMPAIGN.fcif` to check the first handoff. The three [standalone demos](../missions/Demo_missions/) are independent of the demo campaign.

The installed command is `neuralfs-playtest`. The default scripted policy makes repeatable decisions using the cockpit stream. To fly interactively from a terminal, add `--policy live` and use `observe RUN` and `objective RUN OBSERVATION_ID ACTION` from a second terminal. `tools --run RUN` attaches an MCP client to the same flight. Use a fresh run directory each time. The runner prints its location at startup. The default is `.neuralfs-playtests/<id>/`.

Each run keeps `result.json`, decisions, converter output, native log, generated mission, and separate cockpit and diagnostic JSON Lines under `nfsplaytest/data/cache/`. Reports identify source and generated-file hashes, loadout, actual difficulty, time compression and ordered mods. Exit codes are 0 for passed, 1 for mission assertion failed, 2 for runner error and 3 for inconclusive. A pilot that dies on the return flight leaves the jump result inconclusive. The `--timeout` and `--stall-timeout` options bound wall-clock time and missing progress. Use `--speed 2` or `--speed 4` for accelerated runs. Match speed and pilot setup across a comparison. Combat outcomes can vary.

Playtest staging uses the [FSIF story search](fsif/specification.md) and copies only a unique match.
If a story is missing or ambiguous, the runner skips the copy and records an
`asset_warnings` entry in `result.json`. The automated pilot skips the fiction viewer.
Check story rendering separately in the packaged mod.

## Author a scenario

Place `NAME.playtest.yaml` beside `NAME.fsif`, or supply `--scenario`. List charted markers and named cases. The pilot can navigate to a sensor-visible nav buoy when its label appears as a navigation icon on a delivered briefing stage that names it. Set `sample_seconds` to change the cockpit sampling interval (0.1–5 mission seconds, default 0.5). `watch_events` lists authored events whose status changes go into the verifier trace. Each case defines the pilot assignment, a positive `mission_timeout` in mission seconds (default 420) and checks.

The scripted policy uses an ordered list of `when` conditions on cockpit observations and `do` objectives. The runner checks each condition and objective before opening FSO. Use the same action, arguments and 1–600 mission-second duration accepted by `submit_objective`. A later cue, such as a retreat order, can preempt an unfinished maneuver. Conditions match fields exactly and support `__contains`, `__gte` and `__lte`. Use dotted paths for nested values, such as `markers.Nav Buoy__lte`. A live agent receives the assignment. Rules, checks and diagnostic records stay with the verifier.

An assertion names its source and specifies an `after` precondition and either `expect` or `forbid`. Each of these conditions and the optional `unless_seen` must be a nonempty mapping. A field set to `null` matches only an explicit JSON null. For `forbid`, use a known top-level trace field. Nested names such as marker labels depend on the mission. Scripted rules can use `when: {}` for an unconditional trigger.

The window includes the first matching `after` row and the deadline. Optional `within` takes a finite, non-negative number of mission seconds. With `within: 0`, only that row and following rows at the same timestamp qualify. `unless_seen` excludes a branch if it matched before the trigger. An unmet precondition is inconclusive. The runner snapshots the scenario in each run directory so replays can check the same expectations. Use `on_miss: inconclusive` for a pilot capability or reachability check. Campaign-specific checks can assert the next mission and ship availability. Debrief eligibility probes evaluate only recognized read-only expressions. An uninspected stage makes an otherwise unproven absence assertion inconclusive. Tests of rendered text, audio or perceived difficulty need additional observation.

For a conditional ship grant, set `next_ship` to the ship class and add a `campaign_checks` assertion after the expected `handoff`. Match `kind: selectable_ship` with the ship name and the expected `unlocked` and `available` values.

### Nebula Patrol example

Save this YAML as `missions/Demo_missions/nebula_demo.playtest.yaml` beside [Nebula Patrol](../missions/Demo_missions/nebula_demo.fsif). The case checks that approaching the Nav Buoy triggers the ambush warning and that the pilot can jump out after hearing it. Destroying the cruiser is a separate mission objective.

```yaml
markers: [Nav Buoy]
watch_events: [AmbushWarning]
cases:
  ambush-warning:
    assignment: Approach the Nav Buoy and jump out when you hear the hostile contact report.
    mission_timeout: 90
    rules:
      - when: {kind: cockpit, action: idle}
        do: {action: approach, target: Nav Buoy, duration: 60, stop: contact reported}
      - when: {kind: radio, text__contains: "Hostile contacts detected"}
        do: {action: jump, stop: return to base}
    checks:
      - name: The patrol receives the ambush warning.
        source: mission_flow.events.AmbushWarning
        after: {kind: sortie_started}
        expect: {kind: radio, text__contains: "Hostile contacts detected"}
      - name: The pilot reaches debrief after the jump request.
        source: mission_flow.debriefing
        after: {kind: warp_request}
        expect: {kind: debrief}
```

[Run the case from a terminal](#repeat-a-case-from-the-terminal) or [fly it from the editor](#fly-from-the-editor).

## Reproduce and repair

Match the first unmet assertion to its cue, decision, input and engine response in the report. Compare the generated condition with the authored FSIF or FCIF. Use `read_source` to locate the exact line in the authored or generated file. `test_repair` stages an exact FSIF or FCIF replacement, validates it and replays the original decisions on matching cues.

Use `verify_adjacent_case` with a **different** case name from the same scenario. The original case and all adjacent cases must pass on the same candidate and setup. `apply_verified_repair` requires explicit author approval for the specific change and rechecks the staged sources, campaign, engine and expectations before writing. If a live campaign or single-case scenario has no neighboring case, leave the candidate for review. To apply through the tool, run a scenario with both cases and test the repair there.

To replay the Nebula Patrol case against an edited copy, save the copy as `nebula_candidate.fsif` in the checkout root and replace `ORIGINAL_RUN` with the original run directory.

```sh
neuralfs-playtest run missions/Demo_missions/nebula_demo.fsif --case ambush-warning --variant nebula_candidate.fsif --replay ORIGINAL_RUN
```

Rerun adjacent cases with the same candidate and setup. Use `test_repair` with `mission` to select a staged mission, including later missions in a campaign. The terminal equivalent is `--mission-variant MISSION FSIF`. Both retain the in-game mission filename. To change campaign progression, use `--campaign-variant` with the original FCIF. A full campaign trial starts at the first briefing and can replay decisions from a recording that began there. A campaign handoff records the equipped ship, unlocked items, and spare pool. Add `--resume-run COMPLETED_RUN` to reopen an independent copy of the saved pilot and check that loadout again.

## Cockpit latency

`observe --after` uses public observation IDs. Attached clients cache the most recent 512
observations and rescan older requests. The result's `latency` groups exclude launches.
Read, match and publication durations are monotonic milliseconds. Observation-to-receipt
deltas are simulation seconds. Missing timings remain unknown.

On Windows 11 build 26300 with Python 3.14.3, a 10,097,453 byte public log with 11,059
records took a median 129.68 ms to scan and 0.13 ms to poll warm over 30 iterations.
Use the counters in `tests/test_public_reader.py` for repeatable CI comparisons.

## Post-flight review

`diagnosis` records a possible cause, confidence, trace references and affected checks.
Always consult `first_unmet` for the actual verdict. A jump receipt of `sent` records only
input. Check `warps` for start, departure and debrief. A scenario can set
`warp_start_timeout` (15 simulation seconds), `warp_departure_timeout` (30 seconds)
and `warp_retries` (0 or 1). A retry requires a fresh in-flight cockpit sample.

## Campaign inventory

The fsport25 verifier reads campaign permissions, pools, assigned banks and wing slot
locks at each briefing. The permission and spare count are independent. An unlocked
ship with no spare and no assignment to the pilot is unavailable. Unsupported permissions
stay unknown. `equipment` contains the FCIF requirements, conditional grants and mission
choices. `inventories`, `launches` and `inventory_checks` contain native evidence. Resume
compares the checkpoint inventory with the restored briefing before authorizing launch.
These records are private until the run ends.

For an isolated persistence check, add `--verify-restore` to a `playthrough --resume-run`
command. The runner compares the saved briefing with the reopened pilot, records the
inventory differences and stops before launch.

## Replaying a scripted route

Use `playthrough CAMPAIGN.fcif --replay RUN_DIRECTORY` on a recorded scripted flight. The verifier checks the saved campaign scenario and each mission sidecar against the original hashes and retains the original named assertions. Decisions follow the recorded public cues within their original mission and attempt. A different briefing cannot trigger a recorded launch. Older hand-authored recordings without IDs keep their explicit cue conditions. The report lists mission and campaign assertions under `checks`, advancing goal verdicts under `primary_checks`, and the engine's ending separately under `native_completion`.

When a scripted baseline started at a checkpoint, a repair trial starts a fresh pilot at the first briefing. It checks the campaign and sidecar hashes before flying the original route. Use `verify_adjacent_case` for another named campaign case against the same candidate.

## Navigation range

After the [Nebula Patrol flight](#nebula-patrol-example), inspect the private trace for `cockpit` samples that include `markers.Nav Buoy`. Compare the first range below 800 m with the arrival of SC Dakini and the `AmbushWarning` event. The pilot samples range periodically, so the first recorded crossing can follow the actual trigger.
