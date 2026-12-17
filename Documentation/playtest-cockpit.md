# Flying a runtime test

Start a fresh flight with the mission path and case the user specified. Read the pilot assignment, briefing, radio and cockpit through `read_observation`. Keep the returned cursor and pass it as `after` on your next call. Pass `wait` for up to 25 seconds. Add `events_only: true` to wait for a radio message, comm event or objective receipt while Lua continues flying. In flight, the server exposes the two cockpit tools.

Mission time advances during tool approval prompts and between calls. If the editor's MCP execution timeout is shorter than your observation wait, shorten `wait` or adjust the editor timeout before the flight.

Submit an objective with the ID of the observation that prompted it, a mission-time duration and a short description of when to stop. Use the spelling of a marker on the briefing chart or an escort label shown in the cockpit. `approach` and `withdraw` fly to a charted marker. `escort` follows a displayed escort. `engage` acquires a hostile through the targeting controls and uses the armed banks when aligned and in range. `order` opens the comm menu. Supply the ship label or `first available` and the order as it appears on the menu. `hold` reduces throttle and `jump` requests normal warp.

For a scripted campaign, call `start_campaign` with `campaign` and `case`. Include `scenario` only when the user supplies an alternate YAML file. Observe through `read_observation`. The runner handles launch and objectives, and rejects manual commands.

For a live FCIF playthrough, call `start_campaign`, then read the briefing and wait for `launch_ready`. Submit `launch` using the `briefing_id`. Each native debrief leads to the next briefing, a retry, or the campaign ending. Use the new briefing or cockpit observation IDs after each sortie. Closing the MCP connection stops the flights it launched. To connect to a flight already running in a terminal, call `attach_run` with its run directory name and continue from your last cursor.

| Action | Options and feedback |
| --- | --- |
| `acquire` | Give a named contact or set `selector` to `reticle` or `bomb`. Read the selected contact from the HUD. |
| `inspect` | Give a named contact from the briefing, radar target display or radio. The objective approaches and stays aligned until the cargo scan is confirmed. |
| `order` | Use `menu: ships` (the default) or `wings` with a recipient and order. Use `reinforcements` with a recipient, or `support` with the displayed command such as `Rearm/Repair Subsys`. Check for a separate arrival or docking event. |
| `escort` | Supply an escort label from the cockpit. The objective follows the selected ship while it remains visible, even if its HUD slot changes. Optional `standoff_m` sets the following distance. `match_speed: true` adjusts throttle to stay with the escort. |
| `select_subsystem` and `select_bank` | Use the subsystem label on the selected ship or supply `bank: primary\|secondary` and the `weapon` name. Check the selection receipt. |
| `engage` | Optionally identify the hostile by name and set `fire` to `primary`, `secondary` or `both`. A selected subsystem can be engaged until it is destroyed. |
| `intercept` | Use `threat: bomb` for the native bomb target cycle or `threat: asteroid` for an asteroid already selected on the HUD. |

Read the receipts. A received objective can subsequently complete, become blocked, time out or be interrupted by a newer decision. Change objectives when a radio instruction, a contact, damage or a receipt warrants it. Lua handles steering and firing between decisions. Use `until_radio` to interrupt immediately on a delivered phrase, such as a recall. The `stop` text records the pilot’s intent, and `duration` limits the action in mission seconds. Report uncertainty when sensors lose a contact.

A jump request has a `sent` receipt. Watch for `warp_started` and then `warp_departed` or `warp_debrief` to confirm what FSO did.

When the flight ends, review the run. Identify the first unmet expectation and the evidence relating it to the authored mission. Use `read_source` for an exact excerpt, `test_repair` for a disposable copy and `verify_adjacent_case` for a different named case. Apply only after both pass and the author explicitly approves that change. If no adjacent case exists, leave the candidate for review.

## Local cue handling

During live flight use `submit_objective` with action `queue`, an observation, a stop description
and up to eight `rules`. Each has a unique `id`, a simulation-time `expires`, public `when`
fields and an ordinary `do` objective. A later cue can supersede earlier unmatched rules.
Queueing starts at the next observation after registration. Check for `queue` in the assignment's capabilities.
Use action `cancel` and the ID in `cancel` to remove one. A manual objective clears the queue.

```sh
neuralfs-playtest queue RUN 42 --rules '[{"id":"recall","expires":400,"when":{"kind":"radio","text__contains":"jump back"},"do":{"action":"jump"}}]'
neuralfs-playtest objective RUN 43 compression --speed 2
```

Compression accepts 1, 2 or 4. Check the measured simulation seconds per wall second
on the receipt. Each launch restores the configured speed. Deadlines stay in mission time.

## Precision navigation

Check for the `navigation` capability. Use `approach` with `standoff_m` (50–3,000 m)
to brake near a visible charted mark. Omitting it retains the 240 m approach.
Use `face` with optional `tolerance_deg`, `set_speed` with `speed_mps`,
`match_speed` with a visible target and optional separation in `standoff_m`,
or `fly_through` with a target and optional `radius_m`. A missed crossing or
lost reference requires a new objective. The private navigation trace records
heading error, speed and range when available.

Use `land` after clearance. Set `target` to the approach mark and `centerline` to
the second visible reference. The controller brakes at the first mark, turns,
then flies at up to `speed_mps` (35 by default, maximum 40). A lost reference,
overshoot or unsafe threshold crossing produces a blocked receipt. Go around
with a new objective. Confirm recovery from the native debrief and credited goal.
