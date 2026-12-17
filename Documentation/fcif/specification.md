# FreeSpace Campaign Intermediate Format (FCIF) Specification

FCIF is a simplified, YAML-based format for defining FreeSpace 2 campaigns. It is designed to be human-readable and easily writable by AI agents, abstracting away the verbose syntax of the legacy `.fc2` format.

## Version
Use `fcif_version: "1.0"`. Omitting it defaults to `"1.0"`. The FCIF reader also accepts numeric `1.0` by converting it to a string. Quote version strings in both formats for consistency.

## File Structure

The file consists of three main sections: `campaign`, `starting_loadout`, and `missions`.

```yaml
fcif_version: "1.0"

campaign:
  name: <string>
  description: |
    <multiline string>

starting_loadout:
  ships:
    - <string>
    - <string>
  weapons:
    - <string>
    - <string>

missions:
  - filename: <string>
    success_goal: <string> (optional)
    success_event: <string> (optional)
    failure_goal: <string> (optional)
    failure_event: <string> (optional)
```

## Field Details

### Campaign Section
- **name**: The display name of the campaign.
- **description**: A description of the campaign. Use single quotes or the `$quote` placeholder for quotation marks in the displayed text.

Keep the campaign name, mission filenames, and advance condition names on one line. These identifiers cannot contain control characters, double quotes, or FSO comment delimiters.

The campaign type is always `single` (hardcoded by the converter).

### Starting Loadout
- **ships**: A list of ship classes available to the player at the start of the campaign (e.g., `GTF Apollo`).
- **weapons**: A list of weapons available to the player at the start (e.g., `ML-16 Laser`).

Each list defaults to empty when omitted or set to YAML `null`.

List the ships and weapons needed in player loadouts and selection pools here, or grant them in an earlier mission with `allow-ship` or `allow-weapon`. An enemy cruiser needs no player unlock. A recognized ship class can still be unsuitable for the player. The converter warns when a starting ship lacks the `player_ship` flag in the bundled tables.

The campaign loadout check covers Friendly Alpha, Beta, and Gamma wings and their weapons, plus the named player ship and the `additional_ship_choices` and `additional_weapons` fields. The converter tracks earlier grants in campaign order and checks them against each mission's normal advance condition. A required item with only conditional grants produces a warning. A required item with no reachable grant causes conversion to fail. A missing `.fsif` produces a warning for the loadout check. A present file must be readable and parse as a YAML mapping.

### Missions Section
List at least one mission in play order. Each mission filename must be unique within the campaign, regardless of case.

- **filename** is the bare mission filename, such as `demo_m01.fs2`. It can contain up to 30 characters including the `.fs2` extension. Path separators and double quotes are invalid.

#### Advance Condition Fields

Each mission may optionally specify **one** advance condition that determines whether the campaign progresses to the next mission or repeats the current one. If no condition is set, the campaign advances unconditionally.

Set at most one of the following fields per mission and give it a name containing text. For an event condition, use an event that can reach a final outcome, such as a `when` event. Repeating `every-time` and `every-time-argument` events cannot drive advancement.

- **success_goal**: The name of a **goal** in the mission that must be **true** (succeeded) to advance.
  - Emits `is-previous-goal-true` in the fc2 formula.
  - `success_goal: "Complete Training"` advances when the training goal succeeds.

- **success_event**: The name of an **event** in the mission that must be **true** (succeeded) to advance.
  - Emits `is-previous-event-true` in the fc2 formula.
  - `success_event: "Ambush triggered"` advances when the ambush event fires.

- **failure_goal**: The name of a **goal** in the mission that must be **false** (failed) to advance.
  - Emits `is-previous-goal-false` in the fc2 formula.
  - `failure_goal: "Convoy Destroyed"` advances when the convoy destruction goal fails.

- **failure_event**: The name of an **event** in the mission that must be **false** (failed) to advance.
  - Emits `is-previous-event-false` in the fc2 formula.
  - `failure_event: "Flagship lost"` advances when the flagship loss event evaluates to false.

If none of these fields is set, the campaign advances to the next mission regardless of the outcome (unconditional advancement). **Note:** While this is perfectly valid, the converter will emit a warning for each mission that lacks an advance condition, to help catch potential oversights.

**Double-quote restriction on advance condition fields**: All four advance condition fields (`success_goal`, `success_event`, `failure_goal`, `failure_event`) must **not contain double quotes** (`"`). The value is emitted inside a quoted string in the generated `.fc2` SEXP logic; a `"` inside would break the FC2 parser. The converter enforces this as a fatal validation error.

**Advance condition reference validation**: The converter verifies that the name given in each advance condition field actually exists in the corresponding mission's `.fsif` file (`mission_flow.goals[*].name` for goal fields, `mission_flow.events[*].name` for event fields). This check is **fatal**: if the referenced name is not found — or if the FSIF file is missing or unparseable for a mission that has an advance condition — the converter aborts with an `[ERROR]` and does not write the `.fc2` output. The name must be an exact match (case-sensitive). If an advance condition field contains a typo or refers to a goal/event that was renamed, the error message will list the available names to help pinpoint the problem.

### Goals vs. Events

In FreeSpace missions, **goals** and **events** are distinct concepts:

- **Goals** are objectives visible to the player (primary, secondary, bonus). They appear in the mission objectives list. Use `success_goal` / `failure_goal` when the advance condition depends on a mission objective.
- **Events** are internal mission triggers that control scripted sequences (e.g., enemy arrivals, message sending, AI goal changes). They are not directly visible to the player as objectives. Use `success_event` / `failure_event` when the advance condition depends on an internal event rather than a player-facing objective.

### Example

This `missions` section comes from the [demo campaign](../../campaigns/Demo_campaigns/campaign_demo.fcif). The [first four mission sources](../../campaigns/Demo_campaigns/fsif/) define the referenced goals and events. The final two entries are placeholders for unconditional advancement and the campaign ending.

```yaml
missions:
  - filename: demo_m01.fs2
    success_goal: "Complete Training"
  - filename: demo_m02.fs2
    success_event: "Ambush triggered"
  - filename: demo_m03.fs2
    failure_goal: "Convoy Destroyed"
  - filename: demo_m04.fs2
    failure_event: "Flagship lost"
  - filename: demo_m05.fs2
  - filename: demo_m06.fs2
```
