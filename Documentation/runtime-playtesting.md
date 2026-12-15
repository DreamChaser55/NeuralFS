# Runtime playtesting

The Runtime Playtesting Agent flies a single-player FSO client through Lua. The editor supplies the agent model. The Python runner stages a separate mod and pilot profile, converts the authored sources and evaluates scenario assertions. Your game installation supplies the engine, retail data and mods.

## Configure the game

Install NeuralFS in the Python environment used by the editor with `python -m pip install -e .`. Run `neuralfs-playtest doctor` or call `check_setup` in the editor to verify the binary, retail VPs and ordered mods before flying. The `fsport25` profile uses FSO 25.0.0 FastDebug with FSPort MediaVPs 4.7.2, FSPort 3.7.3, MVPS 4.7.3 and MjnMHs 1.7.3 in that order.

The runner reads Knossos.NET settings from `%APPDATA%/KnossosNET` on Windows, `~/Library/Application Support/KnossosNET` on macOS, or `${XDG_CONFIG_HOME:-~/.config}/KnossosNET` on Linux. Set `NEURALFS_KNOSSOS` to a specific library containing `FS2` and `bin` to override discovery. The runner prefers the verified FSO 25.0.0 build and can fall back to another installed stable build. It recognizes Windows executables, Linux binaries and AppImages, and the executable inside a macOS app bundle. [Knossos.NET installer](https://knossoslauncher.com/) [FSO 25.0.0 builds](https://github.com/scp-fs2open/fs2open.github.com/releases/tag/release_25_0_0)

A custom `--profile` YAML takes `binary`, `fs2_root` and an ordered `mods` list. Paths from `--binary` and `--fs2-root` take precedence, followed by profile fields, the `NEURALFS_FSO_BINARY` and `NEURALFS_FS2_ROOT` environment variables, and library discovery. FSO also needs a working graphics context. For a process startup failure, check the native error in `result.json` and the run's `process.log`.

## Fly from the editor

Use the repository `neuralfs` skill in any Agent Skills-compatible editor (or select **Runtime Playtesting Agent** in Zoo Code or OpenCode). In a fresh chat, give it a mission path and case such as `Vega_Requiem/fsif/Mission_1_1.fsif` and `return-to-marker`. Add `Vega_Requiem/Vega_Requiem.fcif` to test campaign advancement. The project MCP configs start the local server with `python -m neuralfs_playtest tools --static-catalog` (OpenCode uses the dynamic catalog in `opencode.json`). The server checks the flight phase on every call. [Editor setup and example flight](<User manuals/Using NeuralFS with Agent Skills.md#fly-a-runtime-case>)

For editor-wide MCP settings, pass `tools --root PATH` to choose the workspace independently of the editor’s working directory. When the editor starts the server with the checkout as its `cwd`, that directory is used by default. Supply `profile` and `speed` to `start_run`, `start_campaign`, or `check_setup` to select the engine profile and time compression. The defaults are `fsport25` and normal mission speed. [Global MCP config example](<User manuals/Using NeuralFS with Agent Skills.md#connect-the-neuralfs-mcp-server>)

Settle tool permissions before launching a timed case. FSO keeps running while the pilot waits for editor approval. Configure the editor's tool execution timeout to accommodate the requested `read_observation` wait, which is bounded at 25 seconds. The runner's deadlines govern the flight separately. [Cockpit timing and receipts](playtest-cockpit.md)

The writer prepares the scenario from the approved design and hands off the mission path and case name. The agent calls `start_run`, then `read_observation` and `submit_objective`. The two in-flight tools expose briefed goals and markers, conservative radar returns, selected-target range, own hull and ammunition, radio messages and comm-menu choices. A partial return carries no identity. The pilot receives the visible directive-line count on FSO 25.0.0. Internal event directive strings can describe future events and belong to post-flight diagnosis. A closed or disabled comm choice produces a blocked receipt. After flight, `review_run` supplies identified ships, AI orders, goals, eligible debrief stages and source evidence. [Pilot tool reference](playtest-cockpit.md)

## Fly a complete campaign

Give a fresh pilot chat the FCIF path and ask it to fly through the ending. The pilot calls `start_campaign` with that path. The runner checks each native debrief, next briefing and final ending against the FCIF mission's success or failure condition. A mission without an advance condition advances unconditionally. The post-flight report records the advance separately from the primary objective results. At every briefing, wait for `launch_ready` and use the `briefing_id` as the observation for a `launch` objective.

```sh
neuralfs-playtest playthrough Ships_in_Company/Ships_in_Company.fcif
neuralfs-playtest tools --run .neuralfs-playtests/RUN
neuralfs-playtest playthrough Ships_in_Company/Ships_in_Company.fcif --resume-run .neuralfs-playtests/RUN
```

In the editor, call `attach_run` with the run directory name to connect to a game started in a terminal. Use the last observation cursor with `read_observation` to catch up on radio and receipts. An MCP connection stops its own flights when it closes. Each of those runs stores launcher diagnostics in `launcher.log`. Resume copies the isolated pilot from the most recent verified checkpoint into a new run directory and validates the source and converted mission revisions. The report lists each attempt, native debrief, actual handoff and any checkpoint used.

### Run a scripted campaign

```sh
neuralfs-playtest playthrough Ships_in_Company/Ships_in_Company.fcif --case complete-campaign --speed 4
```

Choose `replay-opening` to jump early once and require a native replay before clearance.
The [campaign manifest](../Ships_in_Company/Ships_in_Company.playtest.yaml) selects adjacent
mission cases in FCIF order. Use `--scenario` with `--case` for another manifest or supply
`case` and optional `scenario` to `start_campaign`. Scripted flights accept read-only observation.
Resume with the same case and unchanged sidecars. The runner checks the pilot, save, inputs
and policy before launch. Each attempt retains its own assertions and primary results in
`attempt_results`. Native progression, retries and final ending are recorded separately.

## Repeat a case from the terminal

```sh
python -m neuralfs_playtest run Vega_Requiem/fsif/Mission_1_1.fsif --case early-jump
python -m neuralfs_playtest run Vega_Requiem/fsif/Mission_1_1.fsif --case weapons-and-comms
python -m neuralfs_playtest run Vega_Requiem/fsif/Mission_1_1.fsif --case jump-on-clearance
python -m neuralfs_playtest run Vega_Requiem/fsif/Mission_1_1.fsif --case return-to-marker --campaign Vega_Requiem/Vega_Requiem.fcif
```

The installed command is `neuralfs-playtest`. The default scripted policy makes repeatable decisions using the cockpit stream. To fly interactively from a terminal, add `--policy live` and use `observe RUN` and `objective RUN OBSERVATION_ID ACTION` from a second terminal. `tools --run RUN` attaches an MCP client to the same flight. Use a fresh run directory each time. The runner prints its location at startup. The default is `.neuralfs-playtests/<id>/`.

Each run keeps `result.json`, decisions, converter output, native log, generated mission, and separate cockpit and diagnostic JSON Lines under `nfsplaytest/data/cache/`. Reports identify source and generated-file hashes, loadout, actual difficulty, time compression and ordered mods. Exit codes are 0 for passed, 1 for mission assertion failed, 2 for runner error and 3 for inconclusive. A pilot that dies on the return flight leaves the jump result inconclusive. The `--timeout` and `--stall-timeout` options bound wall-clock time and missing progress. Use `--speed 2` or `--speed 4` for accelerated runs. Match speed and pilot setup across a comparison. Combat outcomes can vary.

## Author a scenario

Place `NAME.playtest.yaml` beside `NAME.fsif`, or supply `--scenario`. List charted markers and named cases. The pilot can navigate to a sensor-visible nav buoy when its label appears as a navigation icon on a delivered briefing stage that names it. Set `sample_seconds` to change the cockpit sampling interval (0.1–5 mission seconds, default 0.5). `watch_events` lists authored events whose status changes go into the verifier trace. Each case defines the pilot assignment, a positive `mission_timeout` in mission seconds (default 420) and checks.

The scripted policy uses an ordered list of `when` conditions on cockpit observations and `do` objectives. The runner checks each condition and objective before opening FSO. Use the same action, arguments and 1–600 mission-second duration accepted by `submit_objective`. A later cue, such as a retreat order, can preempt an unfinished maneuver. Conditions match fields exactly and support `__contains`, `__gte` and `__lte`. Use dotted paths for nested values, such as `markers.Still Float__lte`. A live agent receives the assignment. Rules, checks and diagnostic records stay with the verifier. [Strange Fires scenarios](../Vega_Requiem/fsif/Mission_1_1.playtest.yaml)

An assertion names its source and specifies an `after` precondition and either `expect` or `forbid`. Optional `within` bounds mission seconds from the precondition and takes a finite, non-negative number. `unless_seen` excludes an already-exercised branch. An unmet precondition is inconclusive. The runner snapshots the scenario in each run directory so replays can check the same expectations. Use `on_miss: inconclusive` for a pilot capability or reachability check. Campaign-specific checks can assert the next mission and ship availability. Debrief eligibility probes evaluate only recognized read-only expressions. An uninspected stage makes an otherwise unproven absence assertion inconclusive. Tests of rendered text, audio or perceived difficulty need additional observation.

For a conditional ship grant, set `next_ship` to the ship class and add a `campaign_checks` assertion after the expected `handoff`. Match `kind: selectable_ship` with the ship name and the expected `unlocked` and `available` values. [Example campaign handoff](../Vega_Requiem/fsif/Mission_1_1.playtest.yaml)

## Reproduce and repair

Match the first unmet assertion to its cue, decision, input and engine response in the report. Compare the generated condition with the authored FSIF or FCIF. Use `read_source` to locate the exact line in the authored or generated file. `test_repair` stages an exact FSIF or FCIF replacement, validates it and replays the original decisions on matching cues. `verify_adjacent_case` flies a second case using the same candidate and setup. `apply_verified_repair` requires author authorization, passing trial reports and matching source hashes. Use this command to replay a terminal run.

```sh
neuralfs-playtest run PATH/NAME.fsif --case CASE --variant PATH/candidate.fsif --replay ORIGINAL_RUN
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

## Ships in Company regressions

See the [verification results](ships-in-company-verification.md) for the comparison baselines, campaign outcomes and repeated flights.

Run `python scripts/ships_regression.py .neuralfs-playtests/suite` for all 32 standalone
cases. Use a new directory for new inputs. Reusing the directory resumes an interrupted
batch. The local summary records the 162 original checks separately from the contact,
survivor, range and Rally observations. The hold check uses sampled cockpit positions.
Use `python scripts/ships_regression.py RUN --audit` for a completed campaign or case.

### Replaying a scripted route

Use `playthrough CAMPAIGN.fcif --replay RUN_DIRECTORY` on a recorded scripted flight. The verifier checks the saved campaign scenario and each mission sidecar against the original hashes and retains the original named assertions. Decisions follow the recorded public cues within their original mission and attempt. A different briefing cannot trigger a recorded launch. Older hand-authored recordings without IDs keep their explicit cue conditions. The report lists mission and campaign assertions under `checks`, advancing goal verdicts under `primary_checks`, and the engine's ending separately under `native_completion`.

### Navigation range

With the native profile configured, run `python -m neuralfs_playtest run tests/fixtures/navigation_range.fsif --case precision --speed 4`. The test requests an excessive speed, checks a reachable speed, matches a moving courier without an escort slot and brakes at 300 m. A reversed approach must produce a wave-off before the pilot crosses the mark on a new command. Inspect the navigation samples in the private trace after debrief.

After a run closes, use `python scripts/ships_regression.py RUN_DIRECTORY --audit --summary-file AUDIT.json` to save a separate local summary. Choose a new filename to keep earlier evidence. Summaries link to local traces and list each attempt, named check, transition count and goal total. Resumed runs reference their earlier run for the original traces. An interrupted launch can have a runner error without a trace.

When a scripted baseline started at a checkpoint, a repair trial starts a fresh pilot at the first briefing. It checks the campaign and sidecar hashes before flying the original route. Use `verify_adjacent_case` for another named campaign case against the same candidate.
