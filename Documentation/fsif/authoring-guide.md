# FSIF Authoring Guide

## Purpose
- Help mission authors write correct, concise FSIF quickly.
- Provide best practices, common patterns, pitfalls, and curated examples.

## Critical Rules
See `specification.md` for the normative schema and constraints. The three non-negotiable rules are:
- **Token fidelity**: Use exact canonical tokens only. See `../FSO and fs2 format/FSO_Tokens_Reference.md`.
- **Token length limit**: All names (ships, wings, events, messages, etc.) must be < 30 characters.
- **Author valid SEXPs.** The converter expands [condition references](specification.md#reusable-boolean-conditions-in-fsif-11) and wraps bare `initial_orders` in `goals`. It reports invalid expressions for you to correct.

## Minimal FSIF skeleton
- These are the minimum fields required for a valid FSIF file.

```yaml
fsif_version: "1.0"

mission_info:
  name: "Minimal Mission"

environment:
  ambient_light_level: [0, 0, 0]

player_setup:
  start_ship: "Alpha 1"

entities:
  ship_templates:
    alpha_t:
      class: "GTF Ulysses"
      team: "Friendly"
      weapons:
        primary: ["Avenger", "Avenger"]
        secondary: ["MX-50"]
  wings:
    - name: "Alpha"
      template: "alpha_t"
      count: 1
      position: [0, 0, 0]

mission_flow: {}
```

## Standard FSIF skeleton
- Use this skeleton to bootstrap a typical mission. It includes:
  - optional but commonly used sections like `environment` and empty lists for easy expansion.
  - Alpha wing and its ship template, with player being Alpha 1.
  - an example non-wing ship (a cruiser).

```yaml
fsif_version: "1.0"

mission_info:
  name: "Mission name string"
  author: "Author name string"
  description: "Mission description string"
  game_type: "single"
  flags: []

environment:
  ambient_light_level: [0, 0, 0]
  suns: []
  background_bitmaps: []
  nebula:
    enabled: false

player_setup:
  start_ship: "Alpha 1"
  additional_ship_choices:
    - class: "GTF Ulysses"
      count: 4
  additional_weapons:
    - "Interceptor"

entities:
  ship_templates:
    alpha_fighter:
      class: "GTF Ulysses"
      team: "Friendly"
      weapons:
        primary: ["Avenger", "Avenger"]
        secondary: ["MX-50"]
  ships:
    - name: "GTC Fenris 1"
      class: "GTC Fenris"
      team: "Friendly"
      position: [200.0, 0.0, 800.0]
  wings:
    - name: "Alpha"
      template: "alpha_fighter"
      count: 4
      position: [0.0, 0.0, 0.0]
  waypoints: {}
  reinforcement_wings: []
  reinforcement_ships: []

mission_flow:
  command_briefing:
    stages: []
  briefing:
    stages: []
  debriefing:
    stages: []
  events: []
  goals: []
  messages: []

audio:
  tts_provider: "none"
```

## Fiction Viewer
The Fiction Viewer allows you to display a text file before the mission starts. This is useful for lengthy narrative text or logs. If your mission design document contains cutscene descriptions but no cutscenes were actually created, you can write their narrative content here.
```yaml
mission_flow:
  fiction_viewer: "missionname_story.txt"
```
The file `missionname_story.txt` must exist in your mod's data/fiction folder.

Notes:
- The referenced Fiction Viewer content is shown to the player as the **very first** thing before the mission begins (before the Command Briefing).
- The entire referenced file is shown to the player as is. Ensure that any internal or development notes are removed before release.
- Use the **Fiction Viewer Validator** to check the file before release:
  ```
  python Fiction_Viewer_Validator/fiction_viewer_validator.py <path_to_story_txt>
  ```
  Use printable ASCII, tabs, and line breaks, with a filename of at most 30 characters including `.txt`. The validator also checks color spans and accidental use of the phrase “fiction viewer” in the story. [Fiction Viewer Validator](../../Fiction_Viewer_Validator/README.md)

## Callable support ships
In FSO, player can call in a support ship at any time. A generic `GTS Centaur` will jump in to rearm and repair the player as well as other friendly fighters. You can disable this option in your mission by setting `mission_info.disallow_support_ships` to `true`. Note that `disallow_support_ships` will not affect any support ships defined in `entities.ships`.

## Asteroid and debris fields

FSO supports two mutually exclusive field genres, selected by `object_type`.

### Asteroid field

Spawns visual asteroid objects. Active asteroid fields will track and strike ships.

```yaml
environment:
  asteroid_field:
    object_type: "asteroid"     # selects the asteroid genre
    behavior: "active"          # "active" = pursues ships; "passive" = drifts
    num_objects: 10
    average_speed: 5.0
    bounds:
      min: [-2500.0, -1500.0, -2500.0]
      max: [2500.0, 1500.0, 2500.0]
    object_variants: ["Brown", "Blue", "Orange"]   # any subset of the three canonical asteroid variant names; omit for all three (default)
    target_ships: ["GTC Fenris 1", "GTFr Poseidon 1"]   # active fields only
```

### Debris field

Spawns ship-debris objects. Debris fields are always passive.

```yaml
environment:
  asteroid_field:
    object_type: "debris"       # selects the debris genre
    behavior: "passive"         # debris fields are always passive; active is coerced to passive
    num_objects: 10
    average_speed: 0.0
    bounds:
      min: [-1000.0, -1000.0, -1000.0]
      max: [1000.0, 1000.0, 1000.0]
    object_variants:            # any subset of the nine canonical debris variant names; omit for all nine (default)
      - "Terran Debris 1"
      - "Terran Debris 2"
      - "Terran Debris 3"
      - "Vasudan Debris 1"
      - "Vasudan Debris 2"
      - "Vasudan Debris 3"
      - "Shivan Debris 1"
      - "Shivan Debris 2"
      - "Shivan Debris 3"
```

### Field authoring rules

- Asteroid and debris variant names are **mutually incompatible** — the converter rejects mixing names from the two lists.
- `object_variants: []` (explicit empty list) is not allowed. Omit the key to use defaults.
- `target_ships` only applies to **active asteroid** fields. It generates a warning on any other combination.
- Debris fields authored with `behavior: "active"` are automatically coerced to `"passive"` with a warning.
- Only one `asteroid_field` is allowed per mission.

## Environment: background suns and bitmaps
Author background suns and `background_bitmaps` separately. Subspace missions always require an empty bitmap list. A full nebula suppresses background bitmaps by default.
```yaml
environment:
  ambient_light_level: [0, 0, 0]
  suns:
    - texture: SunWhite
      angles: [0.000000, 0.000000]
      scale: 1.0
    - texture: SunSiriusA
      angles: [0.087266, 0.226893]
      scale: 2.5
  background_bitmaps:
    - texture: dneb03
      angles: [0.000000, 2.321286, 0.000000]
      scale: { x: 4.0, y: 4.0 }
    - texture: neb11
      angles: [0.401425, 0.663225, 0.139626]
      scale: { x: 2.0, y: 4.0 }
```
Notes
- Sun `angles` are `[pitch, heading]` in radians. Background bitmap `angles` are `[pitch, bank, heading]` in radians.
- **Background richness advisory:** In normal-space missions, try to include at least **3** `background_bitmaps` that use nebula background textures. Missions with fewer than 3 background nebulae often look sparse or empty. This recommendation does **not** apply to full nebula missions or subspace missions.
- **Sun angles warning:** Avoid setting any sun's `angles` to `[0.0, 0.0]`. That direction points **directly in front of the player** when they spawn in the default position and orientation and produces a full-screen whiteout/blinding effect. Give every sun a non-zero heading or pitch.
- **Maintain background consistency:** If multiple missions feature the same star system, keep suns, background_bitmaps, and ambient light the same or similar. Rules for missions that change location within the same star system:
  - Distant nebulae will likely look the same and be in the same positions in the sky.
  - Positions of suns or planet bitmaps could change.
  - Ambient light color will be the same, but intensity will change with distance from the sun.

## Environment: full (volumetric) nebula
Full nebula fills the entire mission with volumetric fog and cloud sprites, reduces sensor/AWACS range, and replaces normal-space backgrounds with a colored sky pattern. Enable it with `environment.nebula.enabled: true`.

```yaml
environment:
  ambient_light_level: [5, 5, 5]
  suns: []             # optional; suns are still rendered inside the nebula
  background_bitmaps: []    # default for a full nebula
  nebula:
    enabled: true
    pattern: "nbackblue1"                        # optional; omit for a completely black background with no stars
    cloud_sprites: ["PoofPurp01", "PoofPurp02"]  # optional
    storm: "s_medium"                            # optional; default: none
    sensor_range: 2000.0                         # optional; default: 3000.0
```

**Field notes:**
- `pattern` is the optional background sky color. If omitted while `enabled: true`, the result is a completely black background with no stars (the optional cloud sprites and lightning are still active). Use this only when a featureless pitch black sky is intentional.
- `sensor_range` (Float, default `3000.0`) controls the AWACS/sensor radius. Ships beyond this range are invisible on radar.
- `storm` (String, default `"none"`) sets the lightning-storm intensity. Omitting `storm` (or setting it to `none`) suppresses all storm effects. Set it to `s_standard`, `s_medium`, `s_active`, or `s_emp` to enable progressively more intense lightning.
- `cloud_sprites` is an optional list of FSO nebula poof sprite tokens that fill the space. Omit the list to suppress the moving cloud layer entirely.

**Authoring rules:**
- **Do not add `fullneb` to `mission_info.flags` manually.** The converter adds this flag when `environment.nebula.enabled: true` and rejects a manual flag when the nebula is disabled. Quoted Boolean values are accepted. Omitted or null `enabled` defaults to false.
- To keep background bitmaps in a full nebula, add `fullneb_background_bitmaps` to `mission_info.flags`. This flag cannot override the subspace restriction.
- **Suns are still allowed.** They are visible inside the nebula and can be authored normally.
- **The "at least 3 background nebula bitmaps" richness advisory does not apply** to full nebula missions.
- **Increase visibility via design.** With reduced sensor range, players cannot easily navigate. Use visible `Terran NavBuoy` ships, clear HUD directives, and in-mission comms to guide the player, or create more compact missions. Do not rely on distant ships being visible or targetable.
- **Silent arrivals/departures:** Add `no-arrival-warp` / `no-departure-warp` to a ship's or wing's `flags` to make it suddenly appear on arrival or suddenly disappear when `departure_cue` triggers (no warp effect) — useful in nebula missions.
- Volumetric nebula is often used to simulate gas giant atmospheres or supernova remnant systems.

**Dynamic nebula changes via SEXPs:**
Use SEXPs like `nebula-change-pattern`, `nebula-change-storm`, `nebula-toggle-poof`, `nebula-change-fog-color`. Consult `Documentation/FSO SEXPs/Backgrounds and Nebulae.txt` for exact arguments.

## Environment: reduced targeting range without full nebula
`environment.nebula.sensor_range` only applies to full-nebula missions (`environment.nebula.enabled: true`). If the mission represents dust, asteroid-belt interference, electronic jamming, damaged sensors, or other non-nebula sensor degradation, do not enable full nebula unless you also want volumetric fog, and full-nebula backgrounds.

For normal-space missions, use HUD/sensor SEXPs instead:
- `hud-set-max-targeting-range` limits the farthest distance at which the player can target objects. Use `0` to restore infinite/default targeting range.
- `hud-force-sensor-static` optionally adds HUD static as if sensors are damaged.
- `primitive-sensors-set-range` is an advanced option for ships that already have the `primitive-sensors` behavior; it has no effect on ships without that flag.

Example mission-start interference event:

```yaml
mission_flow:
  events:
    - name: "SensorInterference"
      formula: |
        ( when
          ( true )
          ( hud-set-max-targeting-range 2000 )
          ( hud-force-sensor-static ( true ) )
        )
```

If the interference is temporary, add a later event that restores normal targeting and clears the static:

```lisp
( hud-set-max-targeting-range 0 )
( hud-force-sensor-static ( false ) )
```

With low targeting range, use clear HUD directives, and comms to help the player navigate.

## Templates, ships and wings
```yaml
entities:
  ship_templates:
    ulysses_fighter:
      class: "GTF Ulysses"
      team: "Friendly"
      ai_class: "General"
      flags: ["no-shields"]
      weapons:
        primary: ["Prometheus", "Avenger"]
        secondary: ["Hornet"]
  ships:
    - name: "GTSC Rosetta"
      class: "GTSC Faustus"
      team: "Friendly"
      position: [542.6, 699.5, 1305.4]
      flags: ["cargo-known", "escort"]
      departure_cue: |
        ( is-event-true-delay "Omega 2 done docking" 97 )
  wings:
    - name: "Alpha"
      template: "ulysses_fighter"
      count: 4
      position: [0.0, 0.0, 0.0]
      initial_orders: |
        ( ai-chase-any 50 )
```

Wings must define `position: [x, y, z]`, which is interpreted as the centroid of all ships in the wing. In the example above, a 4‑ship wing with `position: [0.0, 0.0, 0.0]` will be placed as four objects along the X axis at:

- Alpha 1: `[-75.0, 0.0, 0.0]`
- Alpha 2: `[-25.0, 0.0, 0.0]`
- Alpha 3: `[25.0, 0.0, 0.0]`
- Alpha 4: `[75.0, 0.0, 0.0]`

Wing members are spaced 50 m apart by default (`member_spacing: 50.0`) and the line is centered on the specified centroid.

**Template inheritance for standalone ships:**
Templates are primarily designed for wings, but standalone ships can also reference a template via the `template` key. When a standalone ship references a template, the loader shallow-merges the template's properties into the ship first, then applies any ship-level keys on top. This means a standalone ship can omit `class`, `team`, `weapons`, and any other shared property if they are already provided by the template.

Override semantics are shallow: authoring any top-level key on the ship replaces the entire template value for that key. Nested mappings are replaced wholesale — to override only `weapons.primary`, re-author the complete `weapons` block. The following fields are always forbidden in templates regardless: `arrival_method`, `arrival_anchor`, `arrival_distance`, `arrival_delay`, `arrival_cue`, `departure_method`, `departure_anchor`, `departure_delay`, `departure_cue`, `initial_orders`, `dock`, `docked_with`, `docker_point`, `dockee_point`, `position`, `orientation`, `name`, `template`.

## Initial ship orientation and facing direction

Default ship orientation often makes an opening scene look artificial: every ship points the same way (ship nose points to +Z, ship top points to +Y) even if the briefing says two battle lines are facing each other, ships or bombers are beginning an attack run towards their targets, or convoys are moving towards their waypoints. When authoring your mission, decide what each important ship should be facing during the first 10-30 seconds of gameplay.

Use deliberate initial facing for:
- opposing fleet battle lines
- bomber approach vectors
- interceptors waiting for incoming bombers
- escorts protecting a convoy, installation, or destroyer
- ships with waypoints
- installations or large static set pieces that would otherwise look grid-aligned

Use `orientation` for ships and wings that arrive via `Hyperspace`. Directional arrivals such as `Near Ship` and `In front of ship` face the arrival anchor. `Docking Bay` arrivals follow the carrier model's exit path.

### FSO orientation matrix layout

FSIF `orientation` stores a 3x3 matrix. The flat list is row-major:

```text
[m00, m01, m02,
 m10, m11, m12,
 m20, m21, m22]
```

FSO interprets the rows as the ship's world-space basis vectors:

- Row 1 `[m00, m01, m02]` is the ship's local right direction.
- Row 2 `[m10, m11, m12]` is the ship's local up/top direction.
- Row 3 `[m20, m21, m22]` is the ship's local forward/nose direction.

Therefore, the visible ship nose direction is the third row of the matrix, and the visible ship top direction is the second row. Authored matrices should be orthonormal rotation matrices: rows should be unit length, mutually perpendicular, and use a consistent right-handed basis. Non-orthonormal matrices may produce invalid object orientation in FSO.

In FSO, the identity matrix points the ship nose along world +Z and the ship top along world +Y:

```yaml
orientation: [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0]
```

### Safe yaw-only formula

For most mission-authoring purposes, keep ships level and rotate only on the XZ plane. To make a ship at `[sx, sy, sz]` face a target at `[tx, ty, tz]`:

1. Compute the XZ-plane difference vector: `dx = tx - sx`, `dz = tz - sz`.
2. Normalize it: `len = sqrt(dx*dx + dz*dz)`, `fx = dx / len`, `fz = dz / len`.
3. Author this level yaw-only orientation matrix:

```yaml
orientation: [fz, 0.0, -fx, 0.0, 1.0, 0.0, fx, 0.0, fz]
```

This formula is verified for level yaw-only facing: the ship nose points along the normalized desired XZ vector `[fx, fz]`, while the ship top remains aligned with world +Y. If `len` is zero, the source and target have the same XZ position and no meaningful yaw can be computed.

Cardinal examples:

| Desired nose direction | Top direction | Orientation matrix |
|---|---|---|
| Face world +X | world +Y | `[0.0, 0.0, -1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 0.0]` |
| Face world -X | world +Y | `[0.0, 0.0, 1.0, 0.0, 1.0, 0.0, -1.0, 0.0, 0.0]` |
| Face world +Y | world -Z | `[1.0, 0.0, 0.0, 0.0, 0.0, -1.0, 0.0, 1.0, 0.0]` |
| Face world -Y | world +Z | `[1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, -1.0, 0.0]` |
| Face world +Z | world +Y | `[1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0]` |
| Face world -Z | world +Y | `[-1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, -1.0]` |

For arbitrary non-cardinal pitched 3D facings, prefer to specify the faced object name in the `orientation` field, rather than hand-authoring a full 3D matrix by intuition.

### Standalone ship example:

```yaml
entities:
  ships:
    - name: "GTD Example"
      class: "GTD Orion"
      team: "Friendly"
      position: [0.0, 0.0, 0.0]
      # Mostly facing +X, slightly angled toward +Z.
      orientation: [0.087156, 0.0, -0.996195, 0.0, 1.0, 0.0, 0.996195, 0.0, 0.087156]

    - name: "SC Example"
      class: "SC Cain"
      team: "Hostile"
      position: [0.0, 0.0, 4000.0]
      # Facing back toward the Terran line.
      orientation: [-1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, -1.0]
```

### Wing example:

The loader copies an authored matrix to every expanded wing member. For a named target, it computes each member's facing from that member's own position.

```yaml
entities:
  ship_templates:
    shivan_bomber:
      class: "SB Nephilim"
      team: "Hostile"
      weapons:
        primary: ["Shivan Heavy Laser"]
        secondary: ["Tsunami#Shivan"]
  wings:
    - name: "Krishna"
      template: "shivan_bomber"
      count: 4
      position: [0.0, 0.0, 2000.0]
      # All Krishna wing members will spawn facing this direction.
      orientation: [-1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, -1.0]
```

### Automatic facing: `orientation: object_name`

When you want a ship or wing to point its nose at a known object in the mission, you can author `orientation` as a quoted string containing the target's name instead of computing the matrix yourself. The converter resolves the name to a world-space position at load time and computes the correct facing matrix automatically.

**Valid target types:**
- Any **ship** in the mission, including individual wing members (e.g. `"Alpha 1"`, `"GTC Dauntless"`)
- Any **wing** by name — the wing's centroid position is used (e.g. `"Alpha"`, `"Krishna"`)
- Any **jump node** by name (e.g. `"Delta Serpentis Jump Node"`)
- Any **waypoint point** using `"PathName:N"` notation with a 1-based index N (e.g. `"DauntlessPath:1"`)

**Examples:**
```yaml
entities:
  ships:
    # Cruiser faces a hostile ship
    - name: "GTC Pollux"
      class: "GTC Fenris"
      team: "Friendly"
      position: [0.0, 0.0, 0.0]
      orientation: "SC Cain 1"

    # Cruiser faces a jump node
    - name: "SC Cain 1"
      class: "SC Cain"
      team: "Hostile"
      position: [2000.0, 0.0, 3000.0]
      orientation: "Delta Serpentis Jump Node"

    # Ship faces the first waypoint on a path
    - name: "GTFr Trent"
      class: "GTFr Poseidon"
      team: "Friendly"
      position: [0.0, 0.0, 0.0]
      orientation: "ConvoyPath:1"

  wings:
    # All wing members independently face GTC Dauntless from their own positions
    - name: "Alpha"
      template: "alpha_fighter"
      count: 4
      position: [500.0, 0.0, 500.0]
      orientation: "GTC Dauntless"
```

**When to use each approach:**

If you need to set the object facing toward a fixed named object, use `orientation: "ObjectName"`. If you need to set the orientation in an exact cardinal direction, or in a direction with easily hand-computable matrix, or in an approximate direction (where no target object exists), use the 9-float `orientation` matrix.

### Sanity-check target vectors

Before committing an orientation matrix, sanity-check the rough direction on the XZ plane.

Example: a ship at `[0, 0, 0]` should face a target at `[3000, 0, 4000]`.
- Difference vector on the XZ plane: `[3000, 4000]`.
- Normalized desired nose vector: `[fx, fz] = [0.6, 0.8]`.
- Correct level yaw-only matrix: `orientation: [0.8, 0.0, -0.6, 0.0, 1.0, 0.0, 0.6, 0.0, 0.8]`.

This quick check catches common mistakes such as swapping X/Z, using the opposite sign, or transposing a generic rotation matrix. A wrong pattern such as `[fz, 0.0, fx, 0.0, 1.0, 0.0, -fx, 0.0, fz]` will produce a systematic 90-degree offset in FRED even though the identity matrix itself correctly points the nose along world +Z.

## Waypoints vs. Nav Buoys
FSIF `entities.waypoints` are invisible to the player. They do not create a HUD marker, radar contact, targetable object, visible model, or any in-game cue that the player can follow. Use waypoints only for AI movement paths (`ai-waypoints`, `ai-waypoints-once`), hidden distance checks, and internal SEXP references such as `PathName:1`.

If the player needs to rendezvous at a location, fly toward a marker, or identify a destination, you can place an actual navigation buoy ship instead — use ship class `Terran NavBuoy`. Refer to that ship's name in briefing text, directives, messages, and SEXPs when the player needs a visible or targetable reference. Do not tell the player to "follow the waypoint" unless there is an actual visible object (such as a Nav Buoy) at that location.

Do not overuse NavBuoys: you don't need one if there is already another visible object at the location.

## Events, goals and messages
```yaml
mission_flow:
  events:
    - name: "dragon_destroyed_event"
      formula: |
        ( when 
           ( is-destroyed-delay 0 "SF Dragon 1" ) 
           ( do-nothing ) 
        )
      hud_directive_text: "Destroy SF Dragon 1"
  goals:
    - name: "save rosetta"
      type: "Bonus"
      objective_text: "Protect the Rosetta until it departs"
      formula: |
        ( is-event-true-delay "Rosetta departed" 0 )
  messages:
    - name: "Lucifer arrived"
      text: "That's the Lucifer arriving!"
      voice_name: "Fenrir"
```

Notes:
- An available mission goal is marked grey (TO-DO). It turns completed (green) when its formula is true, or failed (red) when the formula can no longer become true (e.g., a ship that should be protected until departure is destroyed).
- Directive texts for events follow the same coloring rules but are always visible on the HUD. Important objectives should have a corresponding event with `hud_directive_text`, not just a goal.
- **Directive text limitation:** Events with `hud_directive_text` must use simple, directly-evaluable conditions. Formulas referencing another event or goal with `is-event-true-delay`, `is-event-false-delay`, `is-event-true-msecs-delay`, `is-event-false-msecs-delay`, `is-goal-true-delay`, or `is-goal-false-delay` will silently fail — the engine cannot evaluate such conditions at mission start, so the grey "pending" directive is never displayed. Use direct object-state SEXPs (`is-destroyed-delay`, `is-cargo-known-delay`, `has-arrived-delay`, `percent-ships-destroyed`) in events with `hud_directive_text`.
- Try to include enough comms chatter (messages) in your missions to make them lively.
- For wingman messages where specific wingman sender is not important, you should prefer '<any wingman>' wildcard sender parameter. This means the messages will reliably play even if a specific wingman is killed.

### Checking mission logic

Validation warns when a mission has no apparent way to start a chain of events or complete a goal. Follow the arrows in a warning to find the blocking condition. If `Launch` waits for `Clearance` and `Clearance` waits for `Launch`, give one of them an independent trigger. Adding a delay to either dependency still leaves both waiting.

The check follows positive event and goal success tests in the trigger. Conditions in nested actions do not gate the enclosing event. A viable `or` branch, an unknown runtime value or a test for something that has yet to happen can provide a way in. In FSO, [`every-time` runs actions](https://github.com/scp-fs2open/fs2open.github.com/blob/release_25_0_0/code/parse/sexp.cpp#L28443-L28450) but [returns false](https://github.com/scp-fs2open/fs2open.github.com/blob/release_25_0_0/code/parse/sexp.cpp#L30412-L30415). Use a separate `when` event if another condition needs a lasting success signal.

[`has-arrived` and `has-arrived-delay` require every named ship or wing](https://github.com/scp-fs2open/fs2open.github.com/blob/release_25_0_0/code/parse/sexp.cpp#L7537-L7597). If `Clearance` requires `Escort` to arrive, check whether `Escort` itself waits for `Clearance`. For a wing member, the validator follows the wing's arrival cue. It skips this inference for reinforcements, docked groups and ships destroyed before the mission.

The validator also checks for contradictory conditions in triggers, goals and arrival or departure cues. It distinguishes a simultaneous `and` from `and-in-sequence` and allows deliberately disabled `(false)` cues. These checks are advisory. A clean run cannot establish that the timing or combat outcome will let the player finish the mission.

Check literal thresholds when a condition never fires. A `percent-ships-*` threshold above 100 and a `number-of` threshold above the number of literal candidates cannot succeed. For `for-counter`, use distinct endpoints and a nonzero step toward the endpoint. The default step is 1, so a descending counter needs an explicit negative step.

The validator warns about literal zero divisors, reversed random ranges, invalid subsystem percentage ranges, out-of-range switch choices and a zero formation multiplier. Switch indices start at 0. Waypoint indices start at 1.

## Authoring dialogue (TTS voicing)

**Required fields:**
- Any mission containing voiced lines should explicitly define `tts_provider` under the `audio` section (`"google"`, `"elevenlabs"`, `"inworld"`, or `"none"`). Use one provider consistently across all missions.
- Voiced lines must provide `voice_name` (a valid voice identifier for the chosen provider). See `Documentation/<Provider> TTS/voices.txt`.

**Optional field:**
- `voice_style_instructions: String` — Optional "Director's Note" for the AI.
  - **Google (Gemini TTS):** Supports complex sentence-like prompts (e.g., `"Military commander delivering a briefing with an authoritative tone"`).
  - **ElevenLabs TTS:** Use simple comma-separated emotion tags only (e.g., `"energetic, agitated"`).
  - **Inworld TTS:** Currently does not utilize style instructions.

Unvoiced lines should omit these fields.

**Supported locations:** `command_briefing.stages[*]`, `briefing.stages[*]`, `debriefing.stages[*]`, `messages[*]`.

**Example (message):**
```yaml
mission_flow:
  messages:
    - name: "Ambush warning"
      text: "It looks like an ambush!"
      voice_style_instructions: "energetic, agitated"
      voice_name: "Charon"
```

**Example (briefing stage):**
```yaml
mission_flow:
  briefing:
    stages:
      - text: "Rendezvous at Nav Buoy and scan the marked container."
        icons: [...]
        voice_style_instructions: "commanding, directing"
        voice_name: "Achernar"
```

- Maintain voice consistency: use the same `voice_name` for the same character across the mission.

## Docking (pre-spawn pairs)
Author only on the docker; ensure coherent arrival leadership.
```yaml
entities:
  ships:
    - name: "GTC Fenris 1"
      class: "GTC Fenris"
      team: "Friendly"
      position: [-181.8, 0.0, 275.8]
      arrival_cue: |
        ( true )
    - name: "GTT Elysium 2"
      class: "GTT Elysium"
      team: "Friendly"
      position: [-230.3, 4.18, 355.34]
      arrival_cue: |
        ( false )
      dock:
        dockee: "GTC Fenris 1"
        docker_point: "topside docking"
        dockee_point: "Docking bay 1"
```
Strict Rules:
- **Arrival Conditions**: The Dockee (Leader) must have `arrival_cue: ( true )`. The Docker (Follower) must have `arrival_cue: ( false )`. Docker's `position` field is ignored: its spawn position will be automatically adjusted to match the Dockee's position (specifically, the `dockee_point` coordinates).
- **Pairs Only**: Multi-ship (daisy chained) docking is not supported.
- **No Player Ships**: Player start ships cannot be pre-docked.
- **Reference Checks**: Use only the dockpoint names from `../FSO and fs2 format/ship-dockpoint-names.md`.

Note: If one of the ships in a docked pair departs, it takes the other ship with it.

Note: Do not confuse docking (connects two ships; uses dockpoint names) with the `Docking Bay` arrival/departure method (spawns from a fighterbay or departs to a fighterbay; uses "fighterbay" subsystem names).

## Subsystems
- Subsystem names must match the per-ship canonical lists. See the documentation index for paths to the naming files.
- CAUTION: there are subtle spelling differences among ships (e.g., "communication" vs "communications", "engine" vs "engines"). Always consult the subsystem naming documentation.
- Gameplay note: destroying a ship's `weapons` subsystem does **not** silence its turrets or satisfy `is-disarmed-delay` — it makes all turrets very inaccurate (degrading anti-fighter/anti-bomb fire). To stop turret fire completely or satisfy `is-disarmed-delay`, all turret subsystems must be destroyed (e.g., `ai-disarm-ship`).

Example SEXP referring to a subsystem:
```lisp
( when 
   ( has-arrived-delay 3 "SC Lilith 2" ) 
   ( add-goal 
      "Beta" 
      ( ai-destroy-subsystem 
         "SC Lilith 2" 
         "engine" 
         89 
      )
   )
)
```

## Cargo
You can define the `cargo` string field for transports (prefix GTT, PVT, ST) and cargo containers (TC 2, VC 3, SC 5, etc.). This string will be shown as "Cargo: your_cargo_string" on the HUD if player targets the ship and scans it (before scanning, it is shown as "Cargo: <unknown>"). Other types of ships do not support the `cargo` string, only cargo containers and transports. If the `cargo-known` flag is set for the ship, your cargo string will be visible immediately (without the need to scan the ship).

Note: Perhaps surprisingly, freighters (GTFR, PVFr, SFr) do not support the `cargo` field in FSO. In FreeSpace missions, freighters are used to carry docked cargo containers; they do not contain the cargo itself.

## Scanning
You can set any ship as scannable with the `scannable` flag. This is a separate mechanism from cargo scanning and completely overrides it (`scannable` ship cannot have `cargo` string defined). Any ship with the `scannable` flag can be scanned (target and approach close, then wait for the scan to finish). It will initially show "Not scanned" on HUD. After scanning, it will show "Scanned". These strings cannot be customized.

## Reinforcements
Author reinforcements in `entities`. Omit `arrival_cue` on the referenced units so they remain callable (defaults to true). Referenced ships/wings must exist in entities.ships/entities.wings.

```yaml
entities:
  reinforcement_wings:
    - name: "Delta"
      max_uses: 1
      arrival_delay: 0
  reinforcement_ships:
    - name: "GTC Fenris 10"
```

## Briefing, debriefing and fiction viewer text styling
Text in command and mission briefings, debriefings and in the fiction viewer can be styled by special tags. See `\Documentation\FSO and fs2 format\text_styling_guide.txt` for a guide.

Note: use the styling tags **only** in the contexts mentioned above. They **do not** work in other places (such as in in-mission messages, directives or goal messages).

**Recommended color conventions**

- Use `$f` for friendly ships and wings (IFF Friendly color, green by default).
- Use `$h` for hostile ships and wings (IFF Hostile color, red by default).
- Use `$V` for unknown ships and wings (violet).

Apply these to every named friendly, hostile or unknown ship/wing. Other color tags (such as `$y` for locations/nav points/destinations, `$W` for emphasis, `$R` for warnings) are available but should be used very sparingly. Less is more.

**Single-word and span syntax**

- `$h Rama` colors one word. Coloring stops at the next space.
- `$f{ GTC Fenris $} is ready` colors the whole ship name and keeps the space before `is`.

FSO consumes whitespace after `$}`. Keep the separator before `$}` when another word follows. Close the span immediately after the name when punctuation or a possessive ending attaches, as in `$f{ GTC Fenris$}.` and `$f{ GTC Fenris$}'s crew`.

Close each span with `$}`. The validator warns about missing closing tags and spaces before attached punctuation.

**Example:**
```yaml
mission_flow:
  briefing:
    stages:
      - text: "Rendezvous at Nav Buoy and scan the marked container. $h Rama will intercept - protect the $f{ GTC Fenris$}."
        voice_name: "Gacrux"
        icons: []
```

## Debriefings
- FSO shows **every** stage whose `display_condition` is true; if none match, the debriefing is blank.
- Never omit `display_condition` or use bare `( true )` — it fires on every outcome (including failures).
- Primary-outcome stages must be **mutually exclusive and collectively exhaustive**: cover every conceivable end state — success, failure, any partial outcomes, and **premature player departure / AWOL** (exiting before primary objectives resolve). Use complementary conditions (e.g., `is-goal-true-delay` / `is-goal-false-delay` / `is-goal-incomplete`, or explicit `not` complements).
- Secondary/bonus stages may be additive (appended alongside the primary outcome).

```yaml
mission_flow:
  debriefing:
    stages:
      - display_condition: |
          ( is-destroyed-delay 0 "GTC Fenris 1" )
        text: "The $f{ GTC Fenris $} was destroyed. We failed the escort."
        voice_name: "Gacrux"
      - display_condition: |
          ( has-departed-delay 0 "GTC Fenris 1" )
        text: "Excellent work, $rank $callsign. The convoy withdrew successfully and the $f{ GTC Fenris $} is safe."
        voice_name: "Gacrux"
      - display_condition: |
          ( and
            ( not ( is-destroyed-delay 0 "GTC Fenris 1" ) )
            ( not ( has-departed-delay 0 "GTC Fenris 1" ) )
          )
        text: "You jumped out before the $f{ GTC Fenris $} reached safety. Abandoning your post without authorization is unacceptable."
        voice_name: "Gacrux"
```

## Briefing Room Grid View

Unless the mission is very short and trivial, you should always author a briefing schematic view with relevant icons for every briefing stage. Briefings are authored from the commanding officer's point of view and depict a prediction of the mission events. They should not reveal surprises or information the commander couldn't know.

### Layout
The briefing room uses a grid on the **XZ plane**.
- Place icons using 2D coordinates `[x, z]` (e.g. `map_position: [500, 1000]`).
- The converter frames each stage automatically. Icons and labels keep their screen size as the camera zooms out, so well-separated map coordinates can still produce overlaps.

### Icons
- **icon_type**: Must be a canonical string (e.g., "Fighter", "Jump Node", "Waypoint"). See `../FSO and fs2 format/FSO_Tokens_Reference.md` for the full list.
- **display_class**: Conditionally required. The displayed ship class when the icon is selected in-game.
  - **Ship icon types** (e.g., `"Fighter"`, `"Fighter Wing"`, `"Cruiser"`, `"Capital Ship"`, `"Transport"`, etc.): **must** author `display_class` with the actual ship class. Using `"Terran NavBuoy"` for a ship icon type is an error.
  - **Non-ship icon types** (`"Waypoint"`, `"Jump Node"`, `"Planet"`, `"Small Planet"`, `"Asteroid Field"`, `"Unknown"`, `"Unknown Wing"`): **must omit** `display_class`. The converter automatically emits `"Terran NavBuoy"` for these types.
  - If specified, must be a valid ship class from `spacecraft-classes.md`.
- **team**: `"Friendly"` (green), `"Hostile"` (red), or `"Unknown"` (purple).
- **map_position**: `[x, z]`. Defaults to `[0, 0]` if omitted.

**Example:**
```yaml
mission_flow:
  briefing:
    stages:
      - text: "Alpha, inspect the cargo at the marked location shown on this briefing schematic."
        voice_name: "Achernar"
        icons:
          - { icon_type: "Fighter", team: "Friendly", display_class: "GTF Ulysses", map_position: [0, 0], label: "Alpha", highlighted: true }
          - { icon_type: "Cargo", team: "Hostile", display_class: "GTFr Poseidon", map_position: [500, 200], label: "Rosetta Cargo" }
          - { icon_type: "Waypoint", team: "Unknown", map_position: [1000, 0], label: "Schematic marker" }
```

Note: A briefing `"Waypoint"` icon is a schematic-only symbol — it does **not** create a visible in-mission waypoint.

### Check briefing icons in FSO

After conversion, open the current `.fs2` in [FSO with the mission's mods](<../User manuals/Using NeuralFS with Agent Skills.md#play-the-finished-campaign>). Keep this check separate from the automated flight. The pilot's text and marker observations cannot show clipping or overlap.

1. Step through **every** `mission_flow.briefing.stages` entry. Wait for the camera to settle, then inspect the rendered map directly or review a screenshot of that stage. Check both 640×480 and 1024×768 when available.
2. Match each icon to its intended position and label. Check all four edges and corners, especially around large icons such as `Installation`. Make sure icons, highlights and labels are fully visible and do not obscure neighboring markers or text.
3. For each issue, record the stage number, resolution and affected icons. Within the approved scope, adjust `map_position` in the FSIF, preserve the intended directions, rerun `--validate-only`, regenerate the mission and inspect the whole stage again. Moving one icon can change the framing of all the others.

For automated screenshots, use a separate FSO preview with automatic launch disabled. In an `On Frame` hook, capture each settled stage with `gr.screenToBlob()` before advancing with `ui.Briefing.callNextMapStage()`. Save the images by stage number and resolution for visual review.

Report which stages and resolutions you inspected. Mark any map you could not see as unverified. Stages that intentionally show no map, such as a red-alert briefing, need no icon check.

## Fighter and bomber weapon hardpoints
All available primary and secondary weapon banks (hardpoints) in fighters and bombers must have assigned weapons. The number of entries in `weapons.primary` and `weapons.secondary` must equal the hardpoint count in `\Documentation\FSO and fs2 format\fighter_bomber_hardpoints.md`.

## Introducing new ships and weapons
For campaigns, include player loadout items in [the FCIF starting loadout](../fcif/specification.md#starting-loadout) or grant them in an earlier mission using `allow-ship` or `allow-weapon`. Ensure the grants run on every advancing path before the items are needed. Check that the player's starting class and alternative choices are flyable in the target mod.

## Providing alternative player ships
Use `additional_ship_choices` to provide a pool of alternative ships the player can swap in on the loadout screen. Player can swap these extra ships into the loadout-screen wings Alpha, Beta, and Gamma.

```yaml
player_setup:
  start_ship: "Alpha 1"
  additional_ship_choices:
    - { class: "GTF Hercules", count: 4 }
    - { class: "GTB Ursa", count: 2 }
```

Note: These ships also need to be unlocked (see "Introducing new ships and weapons" above).

## Providing the player with extra weapons
Use `additional_weapons` to add extra weapons to the loadout screen Weaponry Pool:
```yaml
player_setup:
  start_ship: "Alpha 1"
  additional_ship_choices:
    - { class: "GTF Ulysses", count: 4 }
  additional_weapons:
    - "Avenger"
    - "Harbinger"
```
Note: These also need to be unlocked. The maximum quantities needed to fully equip all player wings are calculated automatically with a 25% safety margin.

## Directional arrivals quick reference
- Directional `arrival_method` (Near Ship, In front of/behind/above/below/left/right of ship) requires both `arrival_anchor` and `arrival_distance`.
- `Docking Bay`: `arrival_distance` is forced to `0` and should be omitted.
- FSO SEXP docs refer to `arrival_method` as "arrival location" and `departure_method` as "departure location".
- `orientation` is ignored for all non-Hyperspace arrivals. FSO auto-faces the ship/wing toward its `arrival_anchor`.
- **Minimum `arrival_distance`:** For directional arrivals, `arrival_distance` must be at least **300 m**. Values below 300 risk spawning ships dangerously close to — or clipping inside — the arrival anchor.

## Maximum mission scale recommendation
- Keep distances between all points of interest **below 20 km** whenever possible.
- Avoid `arrival_distance` values above **20,000** for ships — large mission spaces cause long, uneventful travel.
- For enemy wings using directional arrival methods, keep `arrival_distance` below **10,000 (10 km)**.

## ASCII-only requirement for FSO-facing strings
FSO only supports ASCII characters reliably. This applies to all mission metadata, names, text fields, token strings, and SEXP literals. It does **not** apply to `voice_style_instructions`.

Use ASCII replacements when needed:
- use `'` instead of curly quotes
- use `-` instead of em dash or en dash
- use `...` instead of the single-character ellipsis

## No double quotes allowed in FSO-facing strings
Use single quotes or the `$quote` placeholder for quotation marks in player-facing text. Keep identifiers on one line and avoid control characters, double quotes, and FSO comment delimiters. Use double quotes around string arguments inside SEXP formulas.

## SEXP Authoring Guidelines

### Consult SEXP Documentation
Always check the documentation in `Documentation/FSO SEXPs/` for the exact signature of any SEXP construct you intend to use. Pay close attention to:
- **Operator Names:** Ensure exact spelling (e.g. use valid `ai-guard`, not non-existent `ai-guard-ship`).
  - **Argument Types:** Verify all arguments. Does the SEXP expect a Ship Name, Wing Name, or both? Do not pass a wing name to a ship-only SEXP (e.g., `is-cargo-known-delay`). If you need to cover a whole wing with a ship-only SEXP, either use a wing-compatible alternative operator or list all individual ships explicitly.
  - **Priorities:** Most AI goals require a priority argument (0-200). Omitting it causes crashes.
  - **Argument order:** Verify that all arguments are in the correct order.

Do not use any SEXP construct without reading and understanding its documentation first!

### Choose the Right Tool
Actively explore SEXP documentation to find the best operator. For example, instead of complex boolean logic to check if any ship in a group is scanned, use `percent-ships-scanned`.

### Prefer Common Mission-Logic SEXPs

High-quality FreeSpace 1 missions use a relatively small set of SEXP operators to implement almost all mission logic. You should default to operators from the curated list below before reaching for more obscure alternatives. Obscure operators are acceptable only when they solve a specific problem more cleanly — in which case read their full documentation and, if possible, note the reason in the mission implementation plan.

Note: The following generic glue operators are intentionally omitted from the curated list below, even though they are extremely frequent — they are control-flow or arithmetic primitives, not mission-design building blocks:
true, false, when, and, or, not, <, >, =, <=, >=, +, -, *, do-nothing
These remain valid and essential; they just are not the "interesting" layer of mission logic.

#### Curated and recommended common mission-logic operators

**Objective and state checks**
```text
is-destroyed-delay          — true N sec after all listed ships/wings are destroyed
has-arrived-delay           — true N sec after listed ships/wings have arrived
has-departed-delay          — true N sec after listed ships/wings have departed (warp-out; destroyed = never true)
destroyed-or-departed-delay — true N sec after all listed ships/wings are destroyed or departed
are-waypoints-done-delay    — true N sec after a ship completes a waypoint path
has-docked-delay            — true N sec after two ships have docked N times
has-undocked-delay          — true N sec after two ships have undocked N times
percent-ships-destroyed     — true when a given % of listed ships/wings are destroyed
percent-ships-departed      — true when a given % of listed ships/wings have departed
percent-ships-scanned       — true when a given % of listed ships are scanned (ship-only, not wings)
is-cargo-known-delay        — true N sec after a ship's cargo is revealed (ship-only, not wings)
is-subsystem-destroyed-delay — true N sec after a specific subsystem is destroyed
is-disabled-delay           — true N sec after listed ships lose all engine subsystems
is-disarmed-delay           — true N sec after listed ships lose all turret subsystems
```

**Event and goal chaining**
```text
is-event-true-delay    — true N sec after an event in this mission succeeds
is-event-false-delay   — true N sec after an event in this mission fails
is-event-incomplete    — true while an event has not yet fired (useful only with has-time-elapsed)
is-goal-true-delay     — true N sec after a goal succeeds
is-goal-false-delay    — true N sec after a goal fails
is-goal-incomplete     — true while a goal is still pending
```

> Note: events with `hud_directive_text` must use **direct** object-state checks (`is-destroyed-delay`, `has-arrived-delay`, `distance`, etc.) — they cannot use `is-event-true-delay` or `is-goal-true-delay`. See the Events section.

**Messages and comms**
```text
send-message       — send a single message; args: sender, priority, message-name
send-message-list  — send a sequence of delayed messages; args in groups of FOUR
send-random-message — pick one message at random from a list
```

**AI orders and dynamic retasking**
```text
add-goal              — assign an AI goal to a ship or wing at runtime
clear-goals           — clear all AI goals from a ship or wing (use before add-goal when retasking)
ai-chase              — chase and attack a specific ship
ai-chase-any          — chase and attack any enemy (fighters and bombers only)
ai-chase-wing         — chase and attack ships in a wing (fighters and bombers only)
ai-guard              — guard a ship or wing from enemies (fighters and bombers only)
ai-waypoints-once     — fly a waypoint path once then stop
ai-waypoints          — fly a waypoint path repeatedly
ai-dock               — dock with a target ship
ai-undock             — undock from the currently docked ship
ai-warp-out           — immediately warp out of the mission
ai-play-dead          — stop all movement and attack
ai-destroy-subsystem  — attack a named subsystem (fighters and bombers only)
ai-disable-ship       — destroy all engine subsystems (fighters and bombers only)
ai-disarm-ship        — destroy all turret subsystems (fighters and bombers only)
ai-ignore             — ignore a specific target (fighters and bombers only)
ai-stay-still         — stop and stay in place
```

**Distance, timing, and damage thresholds**
```text
distance         — current distance in meters between two objects; use with < for proximity triggers
has-time-elapsed — true N seconds after mission start; useful for timed delays not tied to events
hits-left        — current hull strength of a ship (0–100); use with < for damage-threshold triggers
hits-left-subsystem — current health of a specific subsystem (0–100)
```

**Ship protection and state changes**
```text
protect-ship      — no AI ship will attack this ship
unprotect-ship    — remove protect-ship
ship-invulnerable — ship takes no damage (permanent; remove with ship-vulnerable)
ship-vulnerable   — remove ship-invulnerable
ship-guardian     — hull is stuck at 1%; ship can take damage but cannot die
ship-no-guardian  — remove ship-guardian
change-iff        — change a ship's IFF team at runtime
ship-visible      — make a ship visible after ship-invisible
ship-invisible    — make a ship invisible
```

**Campaign and goal management**
```text
validate-goal    — make a mission goal active (shows as pending)
invalidate-goal  — remove a mission goal (hides it completely)
allow-ship       — unlock a ship class for the player's loadout
allow-weapon     — unlock a weapon for the player's loadout
tech-add-ships   — add ships to the tech room database
tech-add-weapons — add weapons to the tech room database
red-alert        — trigger a red-alert transition to the next mission
```

#### Task-to-operator quick reference

| Mission task | Preferred operator(s) |
|---|---|
| Trigger when ship(s) die | `is-destroyed-delay`, `percent-ships-destroyed` |
| Trigger when ships arrive | `has-arrived-delay` |
| Trigger when ships depart | `has-departed-delay`, `percent-ships-departed` |
| Convoy success (all escaped) | `has-departed-delay` (all ships) |
| Convoy failure (any destroyed) | `is-destroyed-delay` |
| Either destroyed or escaped | `destroyed-or-departed-delay` |
| Scan objective | `is-cargo-known-delay`, `percent-ships-scanned` |
| Patrol path completed | `ai-waypoints-once` + `are-waypoints-done-delay` |
| Docking sequence | `has-docked-delay`, `has-undocked-delay` |
| Retask AI during mission | `clear-goals` + `add-goal` + appropriate `ai-*` goal |
| Proximity trigger (distance-based) | `distance` with `<` |
| Timed delay (not event-tied) | `has-time-elapsed` |
| Damage-threshold trigger | `hits-left` with `<` |
| Protect a ship temporarily | `protect-ship` / `unprotect-ship`, or `ship-invulnerable` / `ship-vulnerable` |
| Prevent ship from dying | `ship-guardian` / `ship-no-guardian` |
| Send dialogue | `send-message`, `send-message-list` |
| Campaign unlocks | `allow-ship`, `allow-weapon`, `tech-add-ships`, `tech-add-weapons` |

### SEXP String Formatting: Use Block Scalars
**Rule: Always use block scalars (`|`) for all SEXP fields** (`arrival_cue`, `departure_cue`, `formula`, `initial_orders`, `display_condition`, etc.), even for single-line SEXPs.

**Why:** SEXPs frequently contain double quotes around entity names. In a flow scalar, every `"` must be escaped (`\"`), which is error-prone. Block scalars preserve content literally.

**Do (block scalar):**
```yaml
arrival_cue: |
  ( has-arrived-delay 5 "GTD Bastion" )
```

**Don't (flow scalar — requires escaping):**
```yaml
arrival_cue: "( has-arrived-delay 5 \"GTD Bastion\" )"
```

### Boolean Literals
Always use `( true )` and `( false )` for boolean arguments. Do not use `1` or `0`.
- **Incorrect:** `( ai-waypoints-once "Path" 89 0 3 )`
- **Correct:** `( ai-waypoints-once "Path" 89 ( false ) 3 )`
- Note: All booleans in SEXPs must be surrounded by spaces and enclosed in parentheses.

### Avoid Optional Arguments in Initial Orders
The `initial_orders` field is parsed by a restricted parser that fails on optional SEXP arguments. If you need optional arguments for an AI goal (e.g., distance in `ai-stay-near-ship`), use a `when-true` event instead:
```lisp
( when
   ( true )
   ( add-goal "GTSC Kepler" ( ai-stay-near-ship "GTD Stalwart" 89 1000 ) )
)
```

### Multiple initial AI orders
List SEXP operators line-by-line in a block scalar:
```yaml
ships:
  - name: "Beta 1"
    # ... other properties ...
    initial_orders: |
      ( ai-chase-any 89 )
      ( ai-guard "GTC Pollux" 60 )
      ( ai-warp-out 50 )
```
FSO selects from up to five goals by priority and availability. Use events for orders that must happen in sequence.

## Using the escort flag (monitoring list)
The `escort` flag adds the ship to the player's HUD monitoring list. Use it for **any ship the player needs to monitor**, not just friendly escorts:
- Friendly ships the player needs to protect.
- Important enemy ships the player needs to track.
- Any key mission-critical object.

Note: Flag only the most important ships to avoid cluttering the HUD. Use `escort_list_priority` to control display order.

## Creating ship debris
Use `destroyed_before_mission_seconds` to create ship debris at mission start. The value is the number of seconds before mission start when the ship is destroyed. Zero (default) results in normal ship spawning.

## Pitfalls, best practices and recommendations

### Spawning, arrivals and authored entities
- `player_setup.start_ship` **must** be a member of a Friendly `Alpha`, `Beta`, or `Gamma` wing (e.g. `Alpha 1`, `Beta 3`, `Gamma 2`). Standalone player ships and starts in any other wing (including `Delta`, `Epsilon`, hostile wings, or non-standard wings) are a **validation error** that aborts conversion: FSO's team loadout screen only works for the first three Friendly wings.
- Do not put arrival/departure/initial_orders/dock fields into `entities.ship_templates` — see the spec. Author them on the ship or on the wing.
- Use `arrival_cue` to control when a ship appears. Do not use `ship-create` for ships already in YAML.
- Leave enough physical clearance between spawned objects, especially around large ships — cruisers are ~300 m long, destroyers ~2000 m.

### Templates, names and references
- Use templates for repeated ship configurations. Wings must use a template.
- Keep custom names short and unique (under 30 characters). Do not reuse names for different entities. Do not author a standalone ship whose name would already be created by a wing expansion such as `Alpha 1`.
- Waypoint points are hidden AI/logic references — not visible player navigation markers. If your mission design calls for a player-visible navigation marker, use an actual ship with the `Terran NavBuoy` ship class.
- Reinforcement entries must reference ships/wings defined in `entities.ships`/`entities.wings`.
- Message names referenced from events must exist in `mission_flow.messages`.

### SEXP and token hygiene
- Use only canonical FSO tokens (ship classes, weapons, subsystem names, dockpoint names, background textures, message priorities, wildcard literals).
- Message priorities: exactly `"Low"`, `"Normal"`, `"High"`.
- Use double quotes (`"`) for entity names inside SEXPs.
- Never place YAML-style `#` comments inside SEXP block scalars.
- Many SEXPs are ship-only — use wing-compatible alternatives or target specific ships.
- Larger ships can behave erratically with [orders reserved for fighters and bombers](ai-orders.md#orders-reserved-for-fighters-and-bombers), even when FSO accepts those orders. For cruisers, destroyers and utility ships, prefer waypoint routes, `ai-chase` against a specific ship, `ai-warp-out`, `ai-stay-near-ship`, `ai-stay-still` or `ai-play-dead`. Use `ai-dock` and `ai-undock` on ships equipped for docking. Assign `ai-guard` to fighter or bomber escorts and `ai-form-on-wing` to individual followers if the leader belongs to their wing.
- Jump nodes cannot be used as distance-check anchors; use waypoints for hidden references, `Terran NavBuoy` for visible ones.
- Use exact FSO weapon token strings (e.g., `ML-16 Laser`, not `GTW ML-16 Laser`).
- Check that goal formulas are not already true at mission start.
- Events with `hud_directive_text` must use directly-evaluable conditions, not `is-event-true-delay`, `is-event-false-delay` (see Events section above).
- Operator `is-destroyed-delay` or `has-departed-delay` must never check the player ship. FreeSpace ends the mission immediately when the player ship is destroyed or departs, so this condition can never trigger any downstream logic.
- `ship-vanish` removes a ship without logging a departure, so departure checks (`has-departed-delay`, `destroyed-or-departed-delay`, `percent-ships-departed`, etc.) will never trigger for it. Use normal warp-out (`departure_cue` / `ai-warp-out`) if departure tracking is needed, or chain off the vanishing event (`is-event-true-delay`).

### Docking
- See the dedicated Docking section above for rules and the worked example.
- Give the docker a literal false arrival cue and give the dockee a true or conditional cue. The dockee's cue controls when the pair arrives.

### Reinforcements
- Keep reinforcements callable: both reinforcement wings and standalone reinforcement ships should omit `arrival_cue` — it defaults to `( true )`, making the reinforcement available to call from mission start.

### Waypoint paths and convoys
- The converter checks for potential collisions between larger standalone ships or larger-ship wings on waypoint paths and other ships' **initial positions**. For wing-level waypoint orders, NeuralFS uses the wing's ship template class for collision checks: wings whose class is not in the fighter/bomber class list are checked, while fighter/bomber-only wings are skipped. This check can produce spurious warnings because ships may move from their initial positions. Consider the planned mission flow when reviewing these warnings.
- Multiple standalone larger ships or multiple wings of larger ships must not share the same waypoint movement order. Ships ordered to the same waypoint destination will collide when they arrive. For convoys, give each ship its own waypoint path with a slightly offset final destination.
- If the ships in the convoy are of the same class and the naming schema allows it, you can make them into a wing and give it a wing-level waypoint movement order; wing members automatically avoid colliding with each other during movements. However, keep in mind that wing members will not automatically avoid collisions with other standalone ships or members of other wings, so any other convoy elements should still have separate waypoints.

### Red alert missions
- Missions with the `red_alert` flag inherit player ship hull and loadout from the previous mission. Only the first briefing stage text is shown, with no icons. Use `red-alert-carry` on ships you want to carry between missions (in **both** the previous and the red-alert mission).

### Distance checks
- Verify distance-check SEXPs will not fire prematurely. Visualize the triggering object's initial location and movement to ensure it is not in trigger range at mission start or before the trigger should actually fire.

### Final review before conversion
After completing a mission file, confirm:
- all referenced tokens are canonical and documented
- all custom names are unique and under 30 characters
- all reinforcement, event, and message cross-references resolve to defined objects
- all SEXPs use valid operators with compatible argument types and correct argument order
- player start ship is a member of a Friendly Alpha, Beta, or Gamma wing
- docking setups and reinforcements are correctly defined
- major standalone ships have deliberate `orientation` values when initial facing matters
- wings that need a fixed initial facing author `orientation` directly on the wing definition; wings that should face a named ship use a setup event with `set-object-facing-object`
- direction vectors were sanity-checked so X/Z components were not swapped
- the opening scene was reviewed for visually plausible battle lines, bomber approach vectors, and station/convoy facing
- debriefing `display_condition`s cover every conceivable outcome with no gaps or contradictions

## Optional FSIF 1.1 features

Use [named conditions](specification.md#reusable-boolean-conditions-in-fsif-11)
for repeated Boolean guards. Keep actions in their events. Compare inline and factored
conversions before adopting the change. Apply the [Gate 3 warning policy](../agent-self-criticism-guide.md#when-a-warning-is-resolved)
and use [scoped acknowledgements](specification.md#fsif-11-advisory-acknowledgements)
only for eligible advisories.
A stale entry should be removed or corrected. The bundled missions still use 1.0.
