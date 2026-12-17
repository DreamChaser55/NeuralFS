# FSIF Specification

## Status
- Supported versions are `"1.0"` and `"1.1"`. Both require a quoted version string. See the [migration guide](migration-guide.md).
- Scope: Field shapes, required/optional keys, defaults, constraints. This is the canonical contract for authoring FSIF.
- Not in scope: Converter implementation details, extended examples/tutorials, exhaustive FSO operator catalogs.
- This file is the single source of truth for FSIF. Non-normative details will remain in the Authoring Guide and Converter Implementation Details.

## Token fidelity requirement
- Author only the canonical tokens enumerated in this spec or linked references. Do not invent synonyms, alternative casing, or punctuation variants.
- Match operator names, wildcard literals and message priorities exactly. The converter preserves expression text outside replaced [condition references](#reusable-boolean-conditions-in-fsif-11). For ship and wing `initial_orders`, supply bare orders. The converter trims surrounding whitespace and wraps the orders in `( goals ... )`.

## FSIF document structure

Each mapping must have unique keys. The FSIF, FCIF and playtest readers report both lines of a repeated key. An explicit key may override an inherited YAML merge (`<<`). Use a single merge with a list of sources to inherit from multiple mappings.

An optional field set to YAML `null` uses the same default or inherited value as an omitted field. An explicit empty list remains an empty list.

- `fsif_version` (String, required): Use `"1.0"` or opt into `"1.1"` for the extensions below.
- `mission_info` (Mapping, required):
  - `name` (String, required)
  - `author` (String, optional, default: `"FSIF Converter"`)
  - `description` (String, optional, default: `"No description provided."`)
  - `game_type` (String, optional, default: `"single"`). Enum: `"single"`, `"multiplayer"`, `"training"`.
  - `flags` (List[String], optional, default: `[]`)
  - `disallow_support_ships` (Boolean, optional, default: `false`)
- `environment` (Mapping, required):
  - `ambient_light_level` (List[Integer], required). Format: `[red, green, blue]`, each channel `0..255`.
  - `suns` (List[Mapping], optional, default: `[]`):
    - `texture` (String, required)
    - `angles` (List[Float], required). Format: `[pitch, heading]` in radians. Bank is omitted because sun sprites are rotationally symmetric.
    - `scale` (Float, optional, default: `1.0`)
  - `background_bitmaps` (List[Mapping], optional, default: `[]`):
    - `texture` (String, required)
    - `angles` (List[Float], required). Format: `[pitch, bank, heading]` in radians.
    - `scale` (Float or Mapping `{x, y}`, optional, default: `1.0`)
  - `nebula` (Mapping, optional):
    - `enabled` (Boolean, optional, default: `false`)
    - `pattern` (String, optional). Background color pattern. If omitted while `enabled` is `true`, FSO displays a completely black background with no stars.
    - `sensor_range` (Float, optional, default: `3000.0`). AWACS/sensor radius in meters for full-nebula missions.
    - `storm` (String, optional, default: `"none"`)
    - `cloud_sprites` (List[String], optional, default: `[]`). FSO nebula poof sprite names.
  - `asteroid_field` (Mapping, optional):
    - `object_type` (String, optional, default: `"asteroid"`). Enum: `"asteroid"`, `"debris"`. Selects the visual object genre of the field.
    - `behavior` (String, optional, default: `"passive"`). Enum: `"active"`, `"passive"`. Active fields track and strike ships; passive fields drift freely.
    - `num_objects` (Integer, optional, default: `50`)
    - `average_speed` (Float, optional, default: `20.0`)
    - `bounds` (Mapping, optional). Keys: `min`, `max` (Vectors). Default: `min: [-1000, -1000, -1000]`, `max: [1000, 1000, 1000]`.
    - `object_variants` (List[String], optional). Visual variant names. Defaults depend on `object_type`. Must not be empty — omit to get the full default set for the selected `object_type`. Allowed values are mutually incompatible between the two field types.
    - `target_ships` (List[String], optional, default: `[]`). Ship names the field will actively pursue. Active fields only.
- `player_setup` (Mapping, required):
  - `start_ship` (String, required). Must be the name of a ship that is a member of a Friendly `Alpha`, `Beta`, or `Gamma` wing. Standalone player ships and ships belonging to any other wing are a validation error.
  - `additional_ship_choices` (List[Mapping], optional, default: `[]`). Items: `{class: String, count: Integer}`. Loadout-screen alternative ship pool.
  - The converter warns with `NON_PLAYABLE_SHIP` when the starting ship or an alternative class lacks the `player_ship` flag in the bundled tables. Verify any intentional exception against the target mod. This advisory does not apply to ordinary NPCs.
  - `additional_weapons` (List[String], optional, default: `[]`). Extra weapons added to the Weaponry Pool for the loadout screen.
- `entities` (Mapping, required):
  - `ship_templates` (Mapping, optional). Keys are template names, values are ship properties mappings. Override semantics are **shallow**: a top-level key on the ship replaces the entire template value; nested mappings such as `weapons` and `subsystems` are replaced wholesale — to override only `weapons.primary` you must re-author the complete `weapons` block. Ships in wings are defined solely by the referenced template (overrides are not supported on wing definitions). The following fields are **not allowed** in ship templates: `arrival_method`, `arrival_anchor`, `arrival_distance`, `arrival_delay`, `arrival_cue`, `departure_method`, `departure_anchor`, `departure_delay`, `departure_cue`, `initial_orders`, `dock`, `docked_with`, `docker_point`, `dockee_point`. In addition to these, fields `name`, `position`, `orientation` and `template` are also not allowed in ship templates, for obvious reasons.
  - `ships` (List[Mapping], optional). See Ship Properties below.
  - `wings` (List[Mapping], optional). See Wing Properties below.
  - `waypoints` (Mapping, optional). Keys are path names, values are Lists of `[x,y,z]`. Invisible to the player; for AI paths and internal SEXP references only.
  - `reinforcement_wings` (List[Mapping], optional):
    - `name` (String, required)
    - `max_uses` (Integer, optional, default: `1`). Maximum number of times this reinforcement wing can be called.
    - `arrival_delay` (Integer, optional, default: `0`)
  - `reinforcement_ships` (List[Mapping], optional). References standalone ships as callable reinforcements. Does not support `max_uses`:
    - `name` (String, required)
    - `arrival_delay` (Integer, optional, default: `0`)
  - `jump_nodes` (List[Mapping], optional):
    - `name` (String, required)
    - `position` (List[Float], required). Format: `[x, y, z]`.
- `mission_flow` (Mapping, required):
  - `fiction_viewer` (String, optional) takes a bare ASCII `.txt` filename up to 30 characters including the extension. Omit directory components. The converter looks beside the FSIF, in the campaign's `fiction/` and `data/fiction/` directories, and under `Detailed_Mission_Design_Documents/`. Missing or ambiguous files produce a warning so you can still convert a source-only checkout. Run `fiction-validate` on the actual story before packaging.
  - `events` (List[Mapping], optional):
    - `name` (String, optional)
    - `formula` (String, required). SEXP.
    - `hud_directive_text` (String, optional). Text shown in the HUD Directives list.
  - `goals` (List[Mapping], optional):
    - `name` (String, required)
    - `type` (String, optional, default: `"Primary"`). Enum: `"Primary"`, `"Secondary"`, `"Bonus"`.
    - `objective_text` (String, required). Text shown in the Goals menu.
    - `formula` (String, required). SEXP.
  - `messages` (List[Mapping], optional):
    - `name` (String, required)
    - `text` (String, required). The displayed/spoken message text.
    - `voice_name` (String, optional)
    - `voice_style_instructions` (String, optional)
  - `briefing` (Mapping, optional):
    - `stages` (List[Mapping], optional):
      - `text` (String, required)
      - `voice_name` (String, optional)
      - `voice_style_instructions` (String, optional)
      - `camera_time` (Integer, optional, default: `500`)
      - `icons` (List[Mapping], optional):
        - `icon_type` (String, required). Canonical briefing icon type string. See Tokens Reference.
        - `team` (String, required). Enum: `"Friendly"`, `"Hostile"`, `"Unknown"`.
        - `map_position` (List[Float], optional, default: `[0, 0]`). Format: `[x, z]` on the briefing map.
        - `label` (String, optional)
        - `display_class` (String, conditionally required). Ship class shown when icon is selected in-game.
          - **Ship icon types** (e.g., `"Fighter"`, `"Cruiser"`, `"Capital Ship"`, `"Transport"`, etc.): **required**. Must be a valid ship class from `spacecraft-classes.md`. Must not be `"Terran NavBuoy"`.
          - **Non-ship icon types** (`"Waypoint"`, `"Jump Node"`, `"Planet"`, `"Small Planet"`, `"Asteroid Field"`, `"Unknown"`, `"Unknown Wing"`): **must be omitted**. The converter automatically uses the safe default `"Terran NavBuoy"` for these icon types.
        - `highlighted` (Boolean, optional, default: `false`)
  - `debriefing` (Mapping, optional):
    - `stages` (List[Mapping], optional):
      - `text` (String, required)
      - `voice_name` (String, optional)
      - `voice_style_instructions` (String, optional)
      - `display_condition` (String, optional, default: `"( true )"`). SEXP Boolean condition.
      - `recommendation` (String, optional)
  - `command_briefing` (Mapping, optional):
    - `stages` (List[Mapping], optional). Fields: `text`, `voice_name`, `voice_style_instructions`.
- `audio` (Mapping, optional):
  - `mission_music` (String, optional)
  - `briefing_music` (String, optional)
  - `tts_provider` (String, optional). Specifies the preferred Text-to-Speech provider for the mission. Valid options: `"google"`, `"elevenlabs"`, `"inworld"`, `"none"`.

**Ship Properties:**
- `name` (String, required for `ships`)
- `template` (String, optional). Name of a template defined in `ship_templates`.
- `class` (String, required)
- `team` (String, required). Enum: `"Friendly"`, `"Hostile"`, `"Unknown"`.
- `position` (List[Float], required for `ships`). Format: `[x, y, z]`. World-space spawn location.
- `orientation` (List[Float] or String, optional, default: Identity matrix). Applies to Hyperspace arrivals. Directional arrivals face the anchor and Docking Bay arrivals follow the exit path. Two forms are supported.
  - **Matrix form**: 9 floats in row-major FS2 `$Orientation:` order: `[m00, m01, m02, m10, m11, m12, m20, m21, m22]`. FRED interprets the three rows as the ship's world-space basis vectors: row 1 `[m00, m01, m02]` is local right, row 2 `[m10, m11, m12]` is local up/top, and row 3 `[m20, m21, m22]` is local forward/nose. Therefore the visible nose direction is row 3 and the visible top direction is row 2. The identity matrix `[1, 0, 0, 0, 1, 0, 0, 0, 1]` points the ship nose along world `+Z` and the ship top along world `+Y`. Authored matrices should be orthonormal rotation matrices. The converter emits the authored matrix directly; it does not transpose it or convert between math-library matrix conventions. Do not infer target-facing matrices from generic local-to-world examples; use the FRED-verified formulas and cardinal examples in the Authoring Guide.
  - **Target-name form**: A quoted string naming an existing object in the mission. The converter resolves the name to a position at load time and computes a facing matrix equivalent to FSO's `set-object-facing-object` (using the same `vm_vector_2_matrix` algorithm with default up = world `+Y`). Valid target types: any ship (including individual wing members), wings (faces the wing centroid), jump nodes, and waypoint points using `"PathName:N"` notation with a 1-based index N. A conversion error is raised if the target name is unknown or the source and target are at the same position. Example: `orientation: "GTC Dauntless"`. See the Authoring Guide for examples and per-member wing behavior.
- `ai_class` (String, optional)
- `cargo` (String, optional, default: `"Nothing"`)
- `initial_speed_percent` (Integer, optional, default: `33`). Ship speed at spawn as a percentage (0–100).
- `initial_hull_percent` (Integer, optional, default: `100`). Starting hull integrity as a percentage (0–100).
- `arrival_method` (String, optional, default: `"Hyperspace"`). Enum: `"Hyperspace"`, `"Docking Bay"`, `"Near Ship"`, `"In front of ship"`, `"In back of ship"`, `"Above ship"`, `"Below ship"`, `"To left of ship"`, `"To right of ship"`.
- `arrival_anchor` (String, optional)
- `arrival_distance` (Integer, optional)
- `arrival_cue` (String, optional, default: `"( true )"`). SEXP. Boolean condition that triggers arrival. Docker ships (pre-spawn docking) must explicitly set this to `"( false )"`.
- `arrival_delay` (Integer, optional, default: `0`)
- `departure_method` (String, optional, default: `"Hyperspace"`). Enum: `"Hyperspace"`, `"Docking Bay"`.
- `departure_anchor` (String, optional)
- `departure_delay` (Integer, optional, default: `0`)
- `departure_cue` (String, optional, default: `"( false )"`). SEXP.
- `flags` (List[String], optional, default: `["cargo-known"]`)
- `respawn_priority` (Integer, optional, default: `0`)
- `subsystems` (Mapping, optional). Keys: `status` (`"all_ok"` or `"custom"`), `list` (List of `{name, health}`). Names must match the per-ship canonical lists.
- `weapons` (Mapping, optional). Keys are `primary`, `secondary`, and `secondary_ammo_counts`. When setting ammo levels, give one integer percentage from 0 to 100 for each entry in `secondary`. With two banks, `[50, 100]` starts the first bank half full and the second full.
- `dock` (Mapping, optional). Keys: `dockee` (name of the ship being docked to), `docker_point`, `dockee_point`. Author only on the docker; pairs only; player ships cannot be pre-spawn docked.
- `initial_orders` (String, optional). SEXP. Initial AI orders assigned at mission start. FSO SEXP docs commonly refer to these as "AI goals".
- `escort_list_priority` (Integer, optional, default: `0`). Controls ordering/importance in the HUD escort list. Requires the `escort` flag.
- `destroyed_before_mission_seconds` (Integer, optional, default: `0`). Seconds before mission start when the ship is destroyed to create pre-placed wreckage. `0` means normal spawning.

**Wing Properties:**
- `name` (String, required)
- `template` (String, required). Name of a template defined in `ship_templates`.
- `count` (Integer, required). Number of ships in the wing.
- `position` (List[Float], required). Format: `[x, y, z]`. Centroid of the wing's spawn line. Individual ship positions are computed along the X axis spaced `member_spacing` meters apart.
- `orientation` (List[Float] or String, optional, default: Identity matrix). Uses the same forms and arrival rules as the ship field. Every member uses the authored matrix or computes its own facing toward the named target.
- `wave_count` (Integer, optional, default: `1`). Number of waves for this wing.
- `next_wave_threshold` (Integer, optional, default: `0`). The next wave can spawn once at most this many ships survive. The threshold must be less than `count`.
- `next_wave_delay_min` (Integer, optional). Minimum delay in seconds before the next wave. Setting only the minimum gives a fixed delay.
- `next_wave_delay_max` (Integer, optional). Maximum delay in seconds before the next wave. It must be at least as large as the minimum.
- `arrival_method` (String, optional, default: `"Hyperspace"`). Enum: `"Hyperspace"`, `"Docking Bay"`, `"Near Ship"`, `"In front of ship"`, `"In back of ship"`, `"Above ship"`, `"Below ship"`, `"To left of ship"`, `"To right of ship"`.
- `arrival_anchor` (String, optional)
- `arrival_distance` (Integer, optional)
- `arrival_cue` (String, optional, default: `"( true )"`). SEXP. Boolean condition that triggers arrival. Reinforcement wings should omit this so they remain callable.
- `arrival_delay` (Integer, optional, default: `0`). Starts to tick after the arrival condition becomes true.
- `departure_method` (String, optional, default: `"Hyperspace"`). Enum: `"Hyperspace"`, `"Docking Bay"`.
- `departure_anchor` (String, optional)
- `departure_cue` (String, optional, default: `"( false )"`). SEXP.
- `departure_delay` (Integer, optional, default: `0`). Starts to tick after the departure condition becomes true.
- `initial_orders` (String, optional). SEXP. Initial AI orders for wing members. FSO SEXP docs commonly refer to these as "AI goals".
- `flags` (List[String], optional, default: `[]`).
- `member_spacing` (Float, optional, default: `50.0`). Distance in meters between adjacent wing members.

## Minimal FSIF skeleton
- Minimal and standard FSIF skeletons are provided in the Authoring Guide.

## Null semantics for optional collections

Optional list and mapping fields in FSIF may be omitted entirely or set explicitly to `null`; both are treated identically by the converter — the value is normalized to the documented default (usually an empty list `[]` or an empty mapping `{}`).

## Constraints quicklist
- Floating-point fields such as positions, angles and speeds require finite numbers.
- `no-shields` flag: only valid on fighters and bombers. Larger ships (cruisers, destroyers, transports, etc.) cannot carry a shield mesh in FSO, so the flag is superfluous on them.
- `player_setup.start_ship` **must** be a member of a Friendly `Alpha`, `Beta`, or `Gamma` wing present at mission start. Leave that wing's `arrival_cue` at its default `( true )` unless the condition can already succeed at load time. FSO [skips reinforcements](https://github.com/scp-fs2open/fs2open.github.com/blob/release_25_0_0/code/mission/missionparse.cpp#L5349-L5356) and [wings with false cues](https://github.com/scp-fs2open/fs2open.github.com/blob/release_25_0_0/code/mission/missionparse.cpp#L4387-L4395), then [uses the player ship immediately](https://github.com/scp-fs2open/fs2open.github.com/blob/release_25_0_0/code/mission/missionparse.cpp#L6561-L6584). A positive `arrival_delay` on this wing only produces a warning because [FSO resets it to zero](https://github.com/scp-fs2open/fs2open.github.com/blob/release_25_0_0/code/mission/missionparse.cpp#L5092-L5102). The converter ignores `destroyed_before_mission_seconds` on the player ship.
- For pre-spawn docking, author a pair on the follower and keep player ships out of the pair. The follower's arrival cue must be literal false. The leader can use the default true cue or a conditional cue.
- Author only canonical per-ship subsystem and dockpoint names (see references)
- Reinforcements: author them in `entities.reinforcement_wings` / `entities.reinforcement_ships`.
- Missions with `subspace` in `mission_info.flags` always require an empty `environment.background_bitmaps` list. In a full nebula, a nonempty list requires `fullneb_background_bitmaps` in `mission_info.flags`.
- Message priorities: `"Low"`, `"Normal"`, `"High"` (canonical spellings)
- Object, event, goal, and message names must contain fewer than 30 characters. Unquoted SEXP tokens can contain up to 31 characters.
- Avoid YAML `#` comments inside SEXP blocks.


## Tokens and SEXPs
- For exact spelling of tokens, wildcards, music file names, background bitmaps, etc., consult `../FSO and fs2 format/FSO_Tokens_Reference.md`.
- For an exhaustive catalog of FSO SEXPs, consult `../FSO SEXPs/INDEX.md`.

### Selected SEXP notes
- In an event, give `cond` one or more clauses, each with a Boolean expression followed by one or more actions. The first true clause runs. For example, `( when ( has-time-elapsed 25 ) ( cond ( ( true ) ( allow-ship "GTF Valkyrie" ) ) ) )` unlocks the ship for later missions. An FSIF 1.1 condition can supply the Boolean at the start of a clause.
- NeuralFS rejects [fighter and bomber orders](ai-orders.md#orders-reserved-for-fighters-and-bombers) on other ship types in both `initial_orders` and event assignments. These orders can produce erratic behavior in play, especially on large ships, even when FSO accepts them. A fighter can guard a cruiser, but a cruiser cannot receive `ai-guard`. Assign formation orders to individual followers when the leader is in the receiving wing.
- Give `send-message-list` one or more complete groups of sender, priority, message and delay in milliseconds. Use `0` for no delay. For `send-message-chain`, put the cancellation event before the first group. FSO drops an incomplete final message.
- Supply complete option and value pairs for `set-sound-environment`, `update-sound-environment` and `set-explosion-option`. The two `tech-*-intel-xstr` operators expect each entry with its XSTR ID. Use `-1` for an entry without an ID. Each `add-to-map` key needs a value.

## FSIF 1.1 advisory acknowledgements

Follow the [Gate 3 warning policy](../agent-self-criticism-guide.md#when-a-warning-is-resolved).
For standalone edits, [obtain explicit author approval for a waiver](../../.agents/skills/neuralfs/references/standalone-editing.md#implement-and-verify)
before recording it. Use `fsif_version: "1.1"` and supply exact subjects with a reason.

```yaml
validation:
  acknowledgements:
    - code: STANDALONE_WING_MEMBER_NAME
      field: entities.ships
      subjects: [Beta 1, Beta 2, Beta 3]
      reason: Each aircraft has an independent carrier recovery cue.
```

`FRIENDLY_CARGO_HIDDEN` and `MISSING_ESCORT_LISTING` also use `entities.ships`.
A grouped advisory requires every listed subject. For `MISSION_BALANCE` use
`field: mission` and `subjects: [mission]`. Errors, wildcards, duplicate entries and
unknown scopes are rejected. Stale entries warn. Acknowledged items remain visible
in the console, JSON and HTML report, with separate totals. Remove this metadata before downgrading
to 1.0. Campaign files stay at FCIF 1.0.

## Reusable Boolean conditions in FSIF 1.1

```yaml
conditions:
  flight_active: |-
    ( not ( or ( is-cargo "Cleared" "Home" )
               ( is-cargo "Recalled" "Home" ) ) )
```

Use `( fsif-condition "flight_active" )` in a Boolean position in another literal
SEXP block. Names must be unique even after case folding. Only one side-effect-free
Boolean expression is allowed per definition. References can nest up to 32 levels.
Expansion allows 10,000 nodes per field. Expanded definitions and mission fields
together may use up to 100,000 nodes and 16,000,000 UTF-8 bytes per mission.
External includes, parameters and action macros are unsupported.

For a 1.0 downgrade, replace each reference with its inline expression, remove
`conditions` and `validation`, set `fsif_version` to `"1.0"` and validate again.
