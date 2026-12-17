# FreeSpace Campaign Intermediate Format (FCIF) Implementation

This file documents the implementation details of FCIF and of the fcif->fc2 converter. It is not intended for `.fcif` file authors, but for FCIF converter programmers.

## Campaign Section

The `description` string will be automatically wrapped in `XSTR` for localization support by the converter.
The campaign type is always `single` (hardcoded by the converter).

**Validation:** The converter validates that `campaign.description` contains no double quotes (`"`). If any are found, conversion is aborted with an error. This is required because the description is emitted as `XSTR("...", -1)` — any `"` inside the string would produce invalid `.fc2` syntax.

## Missions Section

The converter always emits `+Flags: 0` and an empty `+Main Hall:` for every mission.

### Mission Filename Validation

Each mission entry has a bare filename of up to 30 characters including its case-insensitive `.fs2` extension. The model rejects path separators and applies the same identifier rules used by the FSIF converter. An empty mission list fails validation.

### Advance Condition Field Validation

All four advance condition fields use the same identifier rules. A supplied name must contain text. An event used for advancement must have a final outcome. The converter rejects references to events rooted in `every-time` or `every-time-argument`.

## Logic Generation

The converter translates the linear list into `.fc2` S-expression logic.

### Advance Condition Mapping

Each advance condition field maps to a specific SEXP operator:

| FCIF Field | SEXP Operator |
|---|---|
| `success_goal` | `is-previous-goal-true` |
| `success_event` | `is-previous-event-true` |
| `failure_goal` | `is-previous-goal-false` |
| `failure_event` | `is-previous-event-false` |

At most one condition field may be set per mission. This is enforced by a Pydantic model validator.

### Formula Patterns

1.  **Standard Mission (with condition)**:
    - If any advance condition field is present (e.g., `success_goal`, `success_event`, `failure_goal`, or `failure_event`):
      ```scheme
      ( cond
         ( ( <sexp-operator> "current.fs2" "Name" ) ( next-mission "next.fs2" ) )
         ( ( true ) ( next-mission "current.fs2" ) )
      )
      ```
    - The [demo campaign](../../../campaigns/Demo_campaigns/campaign_demo.fcif) illustrates each condition.
      - `success_goal: "Complete Training"`
        ```scheme
        ( cond
           ( ( is-previous-goal-true "demo_m01.fs2" "Complete Training" ) ( next-mission "demo_m02.fs2" ) )
           ( ( true ) ( next-mission "demo_m01.fs2" ) )
        )
        ```
      - `success_event: "Ambush triggered"`
        ```scheme
        ( cond
           ( ( is-previous-event-true "demo_m02.fs2" "Ambush triggered" ) ( next-mission "demo_m03.fs2" ) )
           ( ( true ) ( next-mission "demo_m02.fs2" ) )
        )
        ```
      - `failure_goal: "Convoy Destroyed"`
        ```scheme
        ( cond
           ( ( is-previous-goal-false "demo_m03.fs2" "Convoy Destroyed" ) ( next-mission "demo_m04.fs2" ) )
           ( ( true ) ( next-mission "demo_m03.fs2" ) )
        )
        ```
      - `failure_event: "Flagship lost"`
        ```scheme
        ( cond
           ( ( is-previous-event-false "demo_m04.fs2" "Flagship lost" ) ( next-mission "demo_m05.fs2" ) )
           ( ( true ) ( next-mission "demo_m04.fs2" ) )
        )
        ```

2.  **Standard Mission (unconditional)**:
    - If no condition field is set:
      ```scheme
      ( cond
         ( ( true ) ( next-mission "demo_m06.fs2" ) )
         ( ( true ) ( next-mission "demo_m05.fs2" ) )
      )
      ```

3.  **Last Mission**:
    - Targets `end-of-campaign` instead of a next mission filename.

## Advance Conditions Check

When the converter is invoked, it iterates over all missions and checks whether each mission has at least one advance condition defined (`success_goal`, `success_event`, `failure_goal`, or `failure_event`). If a mission does not define any advance conditions, it will log a warning (e.g., `Mission 'demo_m05.fs2' has no advance conditions (success or failure goals/events) defined. It will advance unconditionally.`). This is a non-fatal warning (does not abort conversion) because unconditional advancement is technically valid but often an oversight by campaign authors.

## Advance Condition Reference Check

After the advance conditions warning check, the converter performs a **fatal** reference check: for every mission that has an advance condition field set, it verifies that the referenced goal or event name actually exists in the corresponding `.fsif` file.

### What is checked

For each mission with an advance condition, the converter:

1. Infers the FSIF path as `input_path.parent / "fsif" / f"{mission_stem}.fsif"`.
2. Opens and parses the FSIF YAML file.
3. Reads `mission_flow.goals` (for `success_goal` / `failure_goal`) or `mission_flow.events` (for `success_event` / `failure_event`).
4. Checks that at least one item in the list has a `name` field that exactly matches the referenced string.

Missions with **no advance condition** are silently skipped.

### Fatal conditions

The following situations cause the check to return `False` and abort conversion with an `[ERROR]`:

- The inferred `.fsif` file does not exist or is not a file.
- The `.fsif` file cannot be parsed as YAML.
- The `.fsif` file does not parse as a YAML mapping.
- The referenced goal or event name is not found in `mission_flow.goals` / `mission_flow.events`.

This differs from the loadout check, which treats a missing `.fsif` as a non-fatal warning. Because a typo in a campaign progression condition silently breaks campaign advancement (FSO will simply never advance from the mission), these errors are fatal.

### Output

On failure, the converter emits an `[ERROR]` that includes:
- The offending FCIF field name (e.g., `success_goal`).
- The referenced name that could not be found.
- A list of available goal/event names when the collection exists but the referenced name is absent.
- Actionable advice on how to fix the issue.

On success, an `[INFO]` confirmation is logged.

### Example error

If the demo campaign refers to `Complete Trainig` instead of `Complete Training`, the converter reports the misspelling.

```text
[ERROR] Campaign advance condition reference check failed in mission 'demo_m01.fs2':
  Field 'success_goal' references goal 'Complete Trainig', but no goal with that name exists in '.../fsif/demo_m01.fsif'.
  Available goals: 'Complete Training'
  Actionable advice: Fix the FCIF condition name to match an existing goal in mission_flow.goals, or define the referenced goal in the FSIF mission file.
```

## Campaign-Wide Player Loadout Check

When the converter is invoked, it performs a pre-conversion check to verify that the player's ships and weapons across the entire campaign are either in `starting_loadout` or explicitly granted by `allow-ship`/`allow-weapon` SEXPs in a previous mission. The converter infers the path to the `.fsif` files by checking the `fsif` directory relative to the input `.fcif` path (e.g., `input_path.parent / "fsif" / f"{mission_stem}.fsif"`).

### Why this matters

For any mission after the first one, an `allow-ship` or `allow-weapon` SEXP executed in a previous mission can make a ship class or weapon available. Every ship class and every weapon used by the player in any mission must therefore be present in `starting_loadout` or granted by an `allow-ship`/`allow-weapon` SEXP in a previous mission — otherwise FSO will simply not load or display those entities in the mission.

### What is checked

The converter iterates through all missions sequentially, parsing the FSIF YAML file (using `yaml.safe_load`) and extracting player loadouts for the current mission:

- **Ship classes** from:
  - Friendly wings named "Alpha", "Beta", or "Gamma", using the class and banks from the wing template. The FSIF validation rule requires `player_setup.start_ship` to be a member of a Friendly Alpha, Beta, or Gamma wing, so the start ship's class is covered by the wing check.
  - `player_setup.additional_ship_choices`
- **Primary weapons** from `weapons.primary` lists on the extracted ships and their templates, as well as `player_setup.additional_weapons`.
- **Secondary weapons** from `weapons.secondary` lists on the extracted ships and their templates, as well as `player_setup.additional_weapons`.

The converter compares each mission's loadout with `starting_loadout` and grants from preceding missions. It reads event actions with the SEXP parser and follows literal booleans, `when` guards, `if-then-else` branches, and ordered `cond` clauses. It traces positive event and goal dependencies from the FCIF advance condition. If advancement requires at least one of several events that each grant the same item, the item is covered even when the particular event can vary.

A later mission can rely on a grant when the analysis proves that the item is awarded on every normal advancing sortie. A `when` event that must fail on advancement cannot contribute its success actions when the event cannot be reset. A runtime predicate or state reset can leave coverage conditional. Native verification can check those paths, including timing and the loadout actually offered at the next briefing. The analysis covers normal advancement and leaves manual mission skips and script-driven state changes to playtesting. [Runtime playtesting](../../runtime-playtesting.md#author-a-scenario)

The audit reports `on-mission-skip` grants as unreachable on normal advancement. For `allow-ship` and `allow-weapon` actions that take `<argument>`, it reports individual items supplied by literal providers such as `any-of`.

The campaign reader inspects only the mission data needed for this audit. Validate each complete mission with `fsif-convert --validate-only` to check [event syntax and argument types](../../fsif/specification.md#selected-sexp-notes), including the predicate and actions in each `cond` clause.

### Output

- A missing `.fsif` yields a loadout warning. An unreadable or malformed file stops conversion with an error that identifies the mission.
- If a required ship or weapon has no reachable earlier grant and is absent from `starting_loadout`, an `[ERROR]` lists the missing item and any unreachable grant events. Conversion stops.
- If a required item has only conditional grants, a `[WARNING]` lists the item and grant events. Conversion proceeds so the handoff can be checked in FreeSpace Open.

## Cross-Mission Consistency Checks & Unlock Audit

After the fatal reference and loadout checks pass, `check_campaign_consistency()` runs three non-fatal cross-mission checks across all readable `.fsif` files in campaign order:

1. **TTS Provider Consistency (`[WARNING]`)**: Collects all real `audio.tts_provider` values (`google`, `elevenlabs`, `inworld`; ignoring omitted/`none`) across campaign missions. If more than one real provider is mixed in the same campaign, emits a warning listing each provider and its missions.
2. **Red-alert carry parity**. The first mission produces a warning if it has `red_alert` because there is no preceding mission. For later red-alert missions, the converter checks that each ship or expanded wing member with `red-alert-carry` has the same flag in the preceding mission.
3. **Unlock-Event Audit (`[INFO]`)** identifies grant events and marks whether the item is covered, conditional, or unreachable on advancement.

## Validation-Only (Log-Only) Mode

`process_campaign(validate_only=True)` runs the full validation pipeline (steps 1–6) and short-circuits **before** calling `write_fc2()`, so no `.fc2` file is ever created.

The pipeline that runs in validate-only mode is identical to a normal conversion run:

1. Input path and extension check.
2. `load_fcif()` — full Pydantic schema validation.
3. `check_campaign_advance_conditions()` — non-fatal unconditional-advancement warnings.
4. `check_campaign_advance_condition_references()` — fatal reference check.
5. `check_campaign_player_loadouts()` — fatal loadout check.
6. `check_campaign_consistency()` — non-fatal TTS provider parity, `red-alert-carry` parity, and unlock-event audit logging.

On clean validation the function logs:

```text
[SUCCESS] Validation successful; no FC2 file written (validation-only mode).
```

and returns `True`.  Any earlier fatal failure causes the function to return `False` exactly as it would during a normal conversion run — exit-status semantics are fully preserved.

The CLI flag `--validate-only` maps directly to this parameter.  When both `--validate-only` and `-o/--output` are supplied, the output path is silently ignored and an informational message is logged.

The GUI "Validate only (no FC2 file output)" checkbox in the "Output Options" section passes `validate_only=True` to `process_campaign()` and greys out the Output file row while the mode is active.

## Version Handling

The converter accepts FCIF version **1.0**. Files with other `fcif_version` values are rejected with a validation error.
