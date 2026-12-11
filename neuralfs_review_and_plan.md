# NeuralFS — Project Review, Bug Audit, Improvements & Implementation Plan

## Executive Summary

NeuralFS is an ambitious and thoughtfully engineered framework combining multi-agent campaign authoring (`.agents/skills/neuralfs/`, Zoo Code `.roomodes`, OpenCode `opencode.json`), concise YAML intermediate formats (**FSIF** / **FCIF**), multi-layer static validation (Pydantic schemas, structural/spatial/balance validators, transpiled FSO SEXP type checker), multi-provider TTS, and a genuine closed-loop **FreeSpace Open (FSO)** runtime playtesting harness (`neuralfs_playtest` + `pilot.lua` + stdio MCP server).

**Baseline health observed during this review:**
- `python -m pytest` skips native FSO tests without `NEURALFS_RUN_FSO_TESTS=1`.
- `python -m neuralfs_playtest doctor` reports ready on this machine (`fsport25`, FSO 25.0.0).
- `Ships_in_Company/` (Act I, 3 missions) validates with **0 errors and 0 warnings**, while `Vega_Requiem/`, `missions/battle_of_endor_style.fsif`, and `missions/Demo_missions/` carry **70+ text-styling warnings** plus several real logic bugs.

A line-by-line audit across the entire repository uncovered **concrete engine-breaking `.fs2`/`.fc2` output bugs, a critical OBB rotation-matrix bug, SEXP validation gaps/false positives, an MCP/playtest deadlock & orphan-process leak, and cross-editor prompt drift**.

```mermaid
flowchart LR
    A["Creative Writing Agent"] -->|"Campaign Bible + MDDs + *_story.txt"| B["FSIF/FCIF Writing Agent"]
    B -->|"FSIF / FCIF YAML"| C["FSIF & FCIF Converters"]
    C -->|"Validators + SEXP Checker"| D["Generated .fs2 / .fc2 + TTS .wav"]
    D -->|"Isolated Mod Staging"| E["Runtime Playtest Runner + pilot.lua"]
    E <-->|"Stdio MCP Cockpit"| F["Runtime Playtesting Agent"]

    style A fill:#2b3a4a,color:#fff
    style C fill:#5c2b29,color:#fff
    style E fill:#5c4529,color:#fff
```

---

## Part 1 — Verified Issues & Bugs

### 1. Critical & High-Severity Bugs

#### B. Spatial, Schema & Validator Bugs
7. **OBB collision detector transposes FSO orientation matrices (rotates hulls backwards)**
   - **Location:** [spatial.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/validator/spatial.py#L380-L387)
   - **Root cause:** `_get_world_obb()` reads local axes from matrix **columns** (`[o[0], o[3], o[6]]`, etc.) and rotates the local center by **rows**. FSO `$Orientation` and [compute_facing_orientation()](file:///d:/Programming/Github_repos/NeuralFS/common/utils.py#L85-L146) store basis vectors (`rvec`, `uvec`, `fvec`) in **rows**. For a `GTD Orion` rotated +45° yaw, `_get_world_obb` places its bow at -45° (90° perpendicular to the true hull!), causing both false negatives on real bow collisions and false positives on clear space.
8. **Non-player ships and Shivan fighters never have weapon names validated**
   - **Location:** [ship_wing_checks.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/validator/ship_wing_checks.py#L186-L226)
   - **Root cause:** Weapon-name validation only runs when `ship.name in player_starting_ship_names` AND `ship.ship_class in WEAPON_COMPATIBILITY`. All hostile/NPC ships and Shivan fighters (7 classes absent from `WEAPON_COMPATIBILITY`) bypass weapon existence and primary-vs-secondary slot checks completely.

#### C. Advanced SEXP Validator & Transpiler Bugs
12. **Quoted numbers/booleans in string slots rejected (`SexpParser` discards quoting)**
    - **Location:** [advanced_sexp_validator.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/Advanced_SEXP_Validator/advanced_sexp_validator.py#L229-L238) & [L527](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/Advanced_SEXP_Validator/advanced_sexp_validator.py#L527)
    - **Root cause:** Valid FSO SEXPs like `( has-primary-weapon "Alpha 1" "0" "Avenger" )` or `( ship-change-callsign "42" "Alpha 1" )` fail with `Type Mismatch: Expected String, Got Number` because quotes are stripped without setting `node.is_quoted`.
13. **12 FSO boolean operators misclassified as `NUMBER` in `sexp_definitions.py`; `beam-create` transpiler corruption**
    - **Location:** [generate_sexp_db.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/Advanced_SEXP_Validator/generation_tools/generate_sexp_db.py#L23-L32), [generate_argument_logic.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/Advanced_SEXP_Validator/generation_tools/generate_argument_logic.py#L179-L225), [sexp_argument_logic.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/Advanced_SEXP_Validator/generated_code/sexp_argument_logic.py#L1163-L1175)
    - **Root cause:** `is-in-box`, `is-nan`, `directive-value`, `is-container-empty`, `list-has-data`, `map-has-key`, `map-has-data-item`, `primary-fired-since`, `secondary-fired-since`, `turret-fired-since`, `shield-quad-low`, and `time-elapsed-last-order` are generated with `return_type=4 (NUMBER)` instead of `BOOL`, rejecting valid missions. Stacked inner `case` labels in `generate_argument_logic.py` nest into the first `if`, corrupting `beam-create` (`OP_BEAM_FLOATING_FIRE`), while `OP_SEND_BUILTIN_MESSAGE` falls through into `OP_SEND_MESSAGE_LIST` and `s.replace("!", "not ")` mangles `!=`.
14. **`map_opf_to_opr` & `<argument>` break `modify-variable`, `any-of`, `when-argument`, and allow argument-providers in `BOOL`/`NULL` slots**
    - **Location:** [advanced_sexp_validator.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/Advanced_SEXP_Validator/advanced_sexp_validator.py#L377-L441), [L873-L924](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/Advanced_SEXP_Validator/advanced_sexp_validator.py#L873-L924)
    - **Root cause:** `OPF_AMBIGUOUS`, `OPF_ANYTHING`, `OPF_DATA_OR_STR_CONTAINER`, `OPF_GAME_SND`, and `OPF_FLEXIBLE_ARGUMENT` all collapse to `STRING`; `"<argument>"` is rejected by atom validators inside `when-argument`; and `SEXP_ARGUMENT_OPERATOR` returns `17 (AMBIGUOUS)` instead of `18 (FLEXIBLE_ARGUMENT)`, letting `( when ( for-players ) ( do-nothing ) )` pass silently.
15. **5 domain-literal ship OPFs have no atom validator; `OPF_SHIP_TYPE` validates ship classes instead of ship types**
    - **Location:** [advanced_sexp_validator.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/Advanced_SEXP_Validator/advanced_sexp_validator.py#L103-L141) vs [L567-L603](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/Advanced_SEXP_Validator/advanced_sexp_validator.py#L567-L603)
    - **Root cause:** `OPF_SHIP_WING_WHOLETEAM`, `OPF_SHIP_OR_NONE`, `OPF_SHIP_WITH_BAY`, `OPF_SHIP_WING_POINT_OR_NONE`, and `OPF_SHIP_NOT_PLAYER` are missing from `_atom_validators`, leaving bogus ship names in `change-iff`, `alter-ship-flag`, `weapon-create`, `num-ships-in-battle`, etc. unvalidated. Meanwhile `OPF_SHIP_TYPE` calls `_validate_ship_class_name`, rejecting valid `( is-ship-type "Fighter" "Alpha 1" )`.
16. **Player-ship outcome check wrongly errors on Debriefing stages; `sexp_checks.py` rejects 5 valid 30–31 char FSO operators and drifts from `SEXP_DEFINITIONS`**
    - **Location:** [advanced_sexp_validator.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/Advanced_SEXP_Validator/advanced_sexp_validator.py#L729-L751), [sexp_checks.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/validator/sexp_checks.py#L40-L49) & [L247-L286](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/validator/sexp_checks.py#L247-L286)
    - **Root cause:** Both validators fire on `Debriefing stage N display_condition` (where `( has-departed-delay 0 "Alpha 1" )` is valid and recommended by [briefing.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/validator/briefing.py#L242-L243)), with conflicting severities (error vs warning). `sexp_checks.py` also enforces `len(token) >= 30` (breaking 5 valid 30–31 char FSO operators) and uses `fs_data.ALLOWED_SEXP_OPERATORS`, which disagrees with `SEXP_DEFINITIONS` on 45 tokens (32 valid SEXPs missing, 13 non-SEXP player AI order strings erroneously included).

#### D. TTS & GUI Bugs
17. **Inworld TTS double-wraps WAV header on `LINEAR16`**
    - **Location:** [tts_inworld.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/tts_inworld.py#L93-L147)
    - **Root cause:** Requests `"audioEncoding": "LINEAR16"` (which returns a complete WAV with a 44-byte RIFF header) and writes it into `wave.open(..., "wb")` as raw PCM, prepending a click/pop artifact to every generated clip.
18. **`VoiceManager` collides across different voices/styles & duplicates paid TTS calls**
    - **Location:** [voice_manager.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/voice_manager.py#L17-L148), [tts_provider_base.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/tts_provider_base.py#L84-L209)
    - **Root cause:** `reserved_filenames` keys only on `text_content`, ignoring `voice_name`, `voice_style_instructions`, and `section`. Two identical texts with different voices reuse one `.wav` filename, silently overwriting or playing the wrong voice; identical items are also synthesized twice in `overwrite` mode.
19. **FSIF GUI permanently bricks Convert button on invalid rate-limit delay; thread-unsafe Tk access across both GUIs**
    - **Location:** [fsif_converter_gui.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/fsif_converter_gui.py#L315-L326), [fcif_converter_gui.py](file:///d:/Programming/Github_repos/NeuralFS/FCIF_to_FC2_Converter/fcif_converter_gui.py#L162-L168), [converter_gui_base.py](file:///d:/Programming/Github_repos/NeuralFS/common/converter_gui_base.py#L20-L75)
    - **Root cause:** `start_conversion()` disables the button before calling `DoubleVar.get()`, where empty/non-numeric input raises unhandled `tk.TclError` and leaves the button permanently disabled. Both GUIs call `root.after()` or `.get()` on Tk variables from worker threads without thread-safe queues or `TclError`/`RuntimeError` guards on window close.

#### E. Runtime Playtesting, Lua, MCP Server & Scripts Bugs
21. **MCP server crashes (`params: null`, `YAMLError`), double JSON-RPC responses, and orphan FSO process leaks**
    - **Location:** [tools.py](file:///d:/Programming/Github_repos/NeuralFS/neuralfs_playtest/tools.py#L97-L162) & [L320-L366](file:///d:/Programming/Github_repos/NeuralFS/neuralfs_playtest/tools.py#L320-L366)
    - **Root cause:** `"params": null` or `"arguments": null` raises uncaught `AttributeError`; `evidence()` doesn't catch `yaml.YAMLError` or `mission_flow: null`; errors inside `api.available()` *after* writing a response emit a second JSON-RPC response for the same `id`; detached FSO child processes (`start_new_session` / `CREATE_NEW_PROCESS_GROUP`) are never terminated or reaped when stdio closes (leaking FSO up to 90 min); and child stderr is sent to `DEVNULL`.
22. **`protocol.py` deadlock on partial `submit()`, `observation=True` silent drop, TOCTOU race, and broken `--resume-run` evaluation**
    - **Location:** [protocol.py](file:///d:/Programming/Github_repos/NeuralFS/neuralfs_playtest/protocol.py#L201-L246) & [L284-L304](file:///d:/Programming/Github_repos/NeuralFS/neuralfs_playtest/protocol.py#L284-L304)
    - **Root cause:** Persisting `decisions/XXXXXXXX.json` before `atomic_write(objective.txt)` permanently deadlocks future submits if writing `objective.txt` fails; `observation=True` writes `"True"` to `objective.txt` where Lua's `tonumber("True")` returns `nil`; `public` is read outside `publish_lock`; and `evaluate()` defines `terminal` only via `kind == "debrief"`, making `--resume-run` checks (which exit at `handoff` without debrief) report `"inconclusive"` whenever `within` is omitted.
23. **`runner.py` `lua_literal(None)` emits invalid Lua `null`, uncaught `IndexError` in `runner.py`/`campaign.py`, and missing scenario validation**
    - **Location:** [runner.py](file:///d:/Programming/Github_repos/NeuralFS/neuralfs_playtest/runner.py#L58-L67), [L170-L269](file:///d:/Programming/Github_repos/NeuralFS/neuralfs_playtest/runner.py#L170-L269), [campaign.py](file:///d:/Programming/Github_repos/NeuralFS/neuralfs_playtest/campaign.py#L130)
    - **Root cause:** `lua_literal(None)` emits `"null"` (undefined global) and tuples emit `"[...]"`; `sample_seconds: true` passes `isinstance(True, (int, float))` and crashes Lua arithmetic; `mission_timeout` is unvalidated; empty `fcif["missions"]` hits `paths[0]` `IndexError`; `campaign.py:130` indexes `self.order[len(self.completed)]` without bounds check; and `runner.py:453-457` unlinks `.exe`/`.dll` inside `finally:` without catching `PermissionError`.
24. **`pilot.lua` state-machine, JSON, comm-menu, escort, and record-drop bugs**
    - **Location:** [pilot.lua](file:///d:/Programming/Github_repos/NeuralFS/neuralfs_playtest/pilot.lua#L23-L36), [L91-L94](file:///d:/Programming/Github_repos/NeuralFS/neuralfs_playtest/pilot.lua#L91-L94), [L179-L208](file:///d:/Programming/Github_repos/NeuralFS/neuralfs_playtest/pilot.lua#L179-L208), [L311-L387](file:///d:/Programming/Github_repos/NeuralFS/neuralfs_playtest/pilot.lua#L311-L387), [L606-L656](file:///d:/Programming/Github_repos/NeuralFS/neuralfs_playtest/pilot.lua#L606-L656), [L694-L815](file:///d:/Programming/Github_repos/NeuralFS/neuralfs_playtest/pilot.lua#L694-L815)
    - **Root cause:**
      - Non-finite floats (`nan`/`inf`) break JSON parsing for the rest of the run; `lastView or {}` serializes as `[]` instead of `{}`; `append()` silently drops lines on Windows lock contention while incrementing `seq`; `launchFromBriefing()` polls `objective.txt` every frame without throttling.
      - Interrupting an `order` with another `order` sends two `SQUADMSG_MENU` toggles on the same frame (collapsing to one close).
      - Capturing `action.handle` for non-target comm orders (`"Cover me"`, `"Depart"`) aborts the order if an unrelated target dies during menu traversal.
      - `verifyOrder()` skips `menu: wings` orders (`breed ~= "Ship"`); positional `"Escort N"` breaks active escorts when an earlier escort ship dies or HUD toggles; `acquireContact`/`selectSubsystem`/`selectBank` lack cycle caps; missing `:isValid()` checks on `hv.Weapon`, `bank.WeaponClass`, and `Loadout_Ships[1]`.

---

### 2. Medium-Severity Bugs & Inconsistencies

| Area | File & Lines | Issue Summary |
|---|---|---|
| **FSIF CLI** | [fsif_to_fs2.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/fsif_to_fs2.py#L211-L289), [L344-L350](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/fsif_to_fs2.py#L344-L350) | Filename length (30-char) checked against input `.fsif` instead of `-o` output `.fs2`; paid TTS executes before checking output dir writability; legacy `--tts-overwrite`/`--tts-skip-existing` override explicit `--tts-mode`; misleading TTS logs under `--validate-only`. |
| **Validators** | [spatial.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/validator/spatial.py#L204-L245), [L345-L354](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/validator/spatial.py#L345-L354), [L601-L608](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/validator/spatial.py#L601-L608), [L704-L718](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/validator/spatial.py#L704-L718) | Docking-Bay wings falsely flagged colliding with their own carrier; `validate_shared_waypoint_orders` flags one entity referencing a path twice; `'SC 5'` cargo container misclassified as a 150 m cruiser; `validate_spawn_collisions` includes pre-destroyed wreckage. |
| **Validators** | [ship_wing_checks.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/validator/ship_wing_checks.py#L19-L28), [L208-L215](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/validator/ship_wing_checks.py#L208-L215), [L429-L450](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/validator/ship_wing_checks.py#L429-L450), [L479-L549](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/validator/ship_wing_checks.py#L479-L549) | 11 classes without subsystems & 9 classes without dockpoints skip validation instead of rejecting bogus names; docking arrival-cue check mishandles non-`(true)` conditional cues; `#Command` accepted as arrival/departure anchor & self-anchoring allowed; `'Terran Probe'` missing from `_SMALL_UTILITY_CLASSES` and `balance.py` `NON_COMBAT_SHIP_CLASSES` (along with `'GTI Polaris Pylon'`). |
| **Validators** | [sexp_checks.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/validator/sexp_checks.py#L325-L355), [briefing.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/validator/briefing.py#L164-L201), [misc.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/validator/misc.py#L20-L47), [core.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/validator/core.py#L169-L242) | `send-message-chain`, `training-msg` arg 1, `hud-set-message`, and `when-argument` messages falsely marked unused; invalid `icon_type` emits cascading bogus `display_class` error; `debriefing.recommendation` skipped by styling checks; `validate_global_names` is case-sensitive (FSO is case-insensitive); calling `validate()` twice duplicates errors/warnings. |
| **SEXP Validator** | [advanced_sexp_validator.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/Advanced_SEXP_Validator/advanced_sexp_validator.py#L761-L766), [L1042-L1058](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/Advanced_SEXP_Validator/advanced_sexp_validator.py#L1042-L1058), [L1090-L1094](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/Advanced_SEXP_Validator/advanced_sexp_validator.py#L1090-L1094), [L1402-L1431](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/Advanced_SEXP_Validator/advanced_sexp_validator.py#L1402-L1431) | `current_subject` ignores `add-ship-goal`, `add-wing-goal`, and `remove-goal` (also misrouting `ai-dock` DockerPoint checks onto the dockee); `_is_number` accepts floats (`2.5`), `nan`, `inf` (FSO requires integers); `#Command` accepted as a ship/wing/point; classes absent from `ALLOWED_DOCKPOINTS`/`ALLOWED_SUBSYSTEMS` bypass class checks. |
| **FCIF Converter** | [fcif_to_fc2.py](file:///d:/Programming/Github_repos/NeuralFS/FCIF_to_FC2_Converter/fcif_to_fc2.py#L100-L118), [L158-L238](file:///d:/Programming/Github_repos/NeuralFS/FCIF_to_FC2_Converter/fcif_to_fc2.py#L158-L238), [L468-L473](file:///d:/Programming/Github_repos/NeuralFS/FCIF_to_FC2_Converter/fcif_to_fc2.py#L468-L473), [L694-L719](file:///d:/Programming/Github_repos/NeuralFS/FCIF_to_FC2_Converter/fcif_to_fc2.py#L694-L719), [campaign_unlocks.py](file:///d:/Programming/Github_repos/NeuralFS/FCIF_to_FC2_Converter/campaign_unlocks.py#L110-L152) | Empty string `""` in advance conditions triggers 4-way contradiction; empty `missions: []` passes and writes an unplayable `.fc2`; `StartingLoadout` rejects YAML `null` lists; corrupt `.fsif` YAML downgraded to warning (`unavailable=True`) and skipped in loadout check; `red_alert` on Mission 1 unchecked; `on-mission-skip` grants treated as reachable on normal advancement; `when-argument` `<argument>` not expanded in `allow-ship`/`allow-weapon`; no check against `success_event`/`failure_event` targeting an `every-time` event. |
| **Fiction Viewer** | [fiction_viewer_validator.py](file:///d:/Programming/Github_repos/NeuralFS/Fiction_Viewer_Validator/fiction_viewer_validator.py#L62-L119), [validation_utils.py](file:///d:/Programming/Github_repos/NeuralFS/common/validation_utils.py#L3-L34) | Does not reject NUL/control bytes or filenames `> 30` chars; `find_non_ascii_characters(bytes)` is uncapped (flooding output on binary files). |
| **TTS Robustness** | [tts_google.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/tts_google.py#L130-L152), [tts_elevenlabs.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/tts_elevenlabs.py#L132-L158), [tts_inworld.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/tts_inworld.py#L111-L147), [voice_manager.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/voice_manager.py#L26-L81) | Non-atomic WAV writes poison future `keep`/`unique` runs on interruption; Google omits empty-PCM check, ignores `config.model_id`, and has no retry/timeout; CLI/env API keys unstripped; `BaseTTSProvider` checks emptiness before stripping tags; `VoiceManager` misses Windows reserved device names (`aux.wav`, `con.wav`, `com1.wav`) and `.WAV` on Linux; `fsif_converter_gui.py` uses `glob.glob()` (breaks on `[`/`]` in directory paths). |
| **Playtest Runner / Tools** | [runner.py](file:///d:/Programming/Github_repos/NeuralFS/neuralfs_playtest/runner.py#L76-L101), [L258-L262](file:///d:/Programming/Github_repos/NeuralFS/neuralfs_playtest/runner.py#L258-L262), [L348-L382](file:///d:/Programming/Github_repos/NeuralFS/neuralfs_playtest/runner.py#L348-L382), [tools.py](file:///d:/Programming/Github_repos/NeuralFS/neuralfs_playtest/tools.py#L83-L103), [L239-L242](file:///d:/Programming/Github_repos/NeuralFS/neuralfs_playtest/tools.py#L239-L242), [L287-L305](file:///d:/Programming/Github_repos/NeuralFS/neuralfs_playtest/tools.py#L287-L305) | FSO/Knossos discovery hardcoded to Windows + `FSO-25.0.0` + `FASTDBG.exe`; `safeStages` regex breaks on `(` inside strings and `READ_ONLY` omits common read-only SEXPs; `supervise()` misses exit-time `fs2_open.log` fatals; `test_repair` can only edit Mission 1 of a campaign and mismatches `--campaign-variant` SHA; `evidence()` omits `radio`/`objective` kinds; `read_observation` has a `result.json` race; `CampaignProgress.succeeded()` cannot advance FCIF campaigns that intentionally use `failure_goal` or `success_event` without all primary goals complete. |
| **Common & Packaging** | [utils.py](file:///d:/Programming/Github_repos/NeuralFS/common/utils.py#L17-L52), [fetch_inworld_voices.py](file:///d:/Programming/Github_repos/NeuralFS/common/parsers_and_generators/fetch_inworld_voices.py#L11-L58), [generate_fs_data.py](file:///d:/Programming/Github_repos/NeuralFS/common/parsers_and_generators/generate_fs_data.py#L404) | `sanitize_path('""')` / `'   '` returns `"."`; `atomic_text_output` creates POSIX files as `0600` (ignoring `umask`) and doesn't ensure `parent` dir exists; `fetch_inworld_voices.py` has no HTTP timeout and crashes on `null` JSON fields; `generate_fs_data.py:fmt_set()` breaks if an element contains `]`. |
| **Docs, Prompts & Demos** | [text_styling_guide.txt](file:///d:/Programming/Github_repos/NeuralFS/Documentation/FSO%20and%20fs2%20format/text_styling_guide.txt#L41), [implementation_details.md](file:///d:/Programming/Github_repos/NeuralFS/Documentation/fsif/converter/implementation_details.md#L18), [general_demo.fsif](file:///d:/Programming/Github_repos/NeuralFS/missions/Demo_missions/general_demo.fsif#L401-L420), [nebula_demo.fsif](file:///d:/Programming/Github_repos/NeuralFS/missions/Demo_missions/nebula_demo.fsif#L50-L136), [subspace_demo.fsif](file:///d:/Programming/Github_repos/NeuralFS/missions/Demo_missions/subspace_demo.fsif#L46-L151), [Vega_Requiem](file:///d:/Programming/Github_repos/NeuralFS/Vega_Requiem/) | Contradiction between `text_styling_guide.txt:41` (nested spans) and `common/text_styling_utils.py` (flat spans only); stale `orientation` / balance / Inworld / CLI docs; `Using NeuralFS with VS Code/OpenCode.md` contradict collaborative Single-Mission Editing Agent; `general_demo.fsif` fires reinforcement messages before `GTC Somerset` arrives; `nebula_demo.fsif` makes Nav Buoy `Hostile` so Alpha destroys it and lacks AWOL debrief; `subspace_demo.fsif` completes its attack directive on enemy arrival and sends radio from `Alpha 1`; 70+ padded `$}` punctuation warnings across `Vega_Requiem/`, `battle_of_endor_style.fsif`, and `general_demo_story.txt`; Zoo Code/OpenCode Single-Mission prompts instruct saving plan files *before* user approval and omit `runtime-playtesting.md` links for `.playtest.yaml`; typo `intented` in 6 prompt locations; `neuralfslogo.png` is 12.5 MB tracked in git. |

---

## Part 2 — Brainstorming: High-Impact Improvements

### 1. Architecture & Maintainability
- **Single-pass parsed SEXP AST cache:** Today, every mission SEXP is parsed **6+ separate times** across `sexp_checks.py`, `spatial.py` (regex), and `advanced_sexp_validator.py`. Parsing once into a shared AST (preserving `is_quoted`) eliminates duplicate parsing, removes regex fragility in `spatial.py`, and lets `Validator` and `Advanced_SEXP_Validator` share one operator DB (`SEXP_DEFINITIONS`) and one player-terminal check.
- **Unified ship-class metadata table in `common/fs_data.py`:** Replace fragmented hardcoded sets (`NON_COMBAT_SHIP_CLASSES`, `SENTRY_GUN_CLASSES`, `_SMALL_UTILITY_CLASSES`, `_TRANSPORT_CLASSES`, `_CARGO_CONTAINER_CLASSES`, `_get_ship_radius` prefixes) with one table generated directly from `ship_tables.txt` (role, playable flag, bounding box, hardpoints, sbank capacities).
- **Unify atomic file writing & TTS provider base:** Merge `common/utils.py:atomic_text_output` and `neuralfs_playtest/protocol.py:atomic_write` into one helper (Windows `PermissionError` retry, POSIX `umask`-respecting permissions, `parent.mkdir`), and hoist shared TTS logic (key stripping/lookup, atomic WAV writes, retry/backoff, provider registry) into `BaseTTSProvider`.

### 2. Agentic Workflow & Token Efficiency
- **Stronger CI/automated guardrails:** Expand `tests/test_agent_prompts_sync.py` to check (a) cross-surface workflow parity between `.agents/skills/neuralfs/references/*.md`, `.roomodes`, and `opencode.json`, (b) all Markdown links & heading anchors across `README.md`, `developer_setup.md`, and `Documentation/**/*.md`, and (c) `--validate-only` + `fiction_viewer_validator.py` on `Ships_in_Company/` and demo missions/stories.
- **Smarter runtime playtest MCP & repair loop:**
  - Add `--root PATH` to `neuralfs-playtest tools` so global MCP configs (Antigravity, Windsurf, Cline) work regardless of editor CWD, and optionally ship `.agents/mcp_config.json`.
  - Add an optional `mission` parameter to `test_repair` (matching `read_source`) so the Runtime Playtesting Agent can repair Mission 2+ of a campaign.
  - Expose optional `profile` and `speed` parameters on `start_run` / `start_campaign` / `check_setup`, capture launcher stderr to `launcher.log`, and include `radio`/`objective` rows in `evidence()`.
  - Add scenario pre-flight validation of scripted `rules[*].do` before launching FSO.

### 3. Developer & User Experience
- **Zero-friction `.venv` MCP invocation:** Provide a tiny cross-platform `.venv`-aware launcher (or document `uv`/absolute interpreter setup without dirtying tracked MCP files) so GUI editors outside an activated shell don't fail on bare `python`.
- **Repo & UX polish:** Compress `neuralfslogo.png` (12.5 MB → ~200–400 KB lossless/WebP/optimized PNG), add a concise Quickstart in `README.md` featuring `Ships_in_Company/`, and update user manuals with real Knossos.NET / local mod folder install paths.

---

## Part 3 — Phased Implementation Plan

> [!IMPORTANT]
> Several fixes involve deliberate design choices (listed under **Open Decisions** below) where existing behavior or tests encode a previous convention. Confirming those choices upfront avoids unintended breaking changes.

### Phase 1 — Critical `.fs2` / `.fc2` Output & Converter Correctness
3. **Schema, Loader & CLI hardening (`data_models.py`, `mission_loader.py`, `fsif_to_fs2.py`, `validate_sexp_scalar_styles.py`, `common/utils.py`):**
   - Fix `fsif_to_fs2.py`: resolve `op` before validation (validate `-o` filename length and output dir writability before TTS), fix `--tts-mode` vs legacy flag priority, and silence misleading TTS logs under `--validate-only`.
   - Fix `common/utils.py`: `sanitize_path('""')` → `""`, unify `atomic_text_output` / `atomic_write` with Windows retry + POSIX `umask` preservation + `parent.mkdir`, guard `None`/`NaN` in `slugify_filename`/`ensure_wav_extension`/`compute_facing_orientation`.

### Phase 2 — Validators, Advanced SEXP Validator, FCIF & Fiction Viewer
1. **Fix [spatial.py](file:///d:/Programming/Github_repos/NeuralFS/FSIF_to_FS2_Converter/validator/spatial.py):**
   - Fix `_get_world_obb()` row-major orientation matrix bug (plus add non-axis-aligned 45° OBB collision unit tests!).
   - Fix Docking-Bay wing carrier exemption, deduplicate `validate_shared_waypoint_orders`, fix `'SC 5'` radius fallback, skip pre-destroyed ships in `validate_spawn_collisions`, and align Docking-Bay fallback & `arrival_method` guards.
2. **Fix `ship_wing_checks.py`, `balance.py`, `briefing.py`, `environment.py`, `ascii_checks.py`, `misc.py`, `core.py`:**
   - Validate weapon existence & primary/secondary slots for **all** ships (not just player wings).
   - Treat ship classes absent from `ALLOWED_SUBSYSTEMS`/`ALLOWED_DOCKPOINTS` as empty sets instead of bypassing checks.
   - Fix `validate_docking` arrival-cue logic, exclude `#Command` from anchors and reject self-anchoring, add `'Terran Probe'` and `'GTI Polaris Pylon'` to non-combat/utility sets, fix invalid `icon_type` cascading error, validate `debriefing.recommendation`, make `validate_global_names` case-insensitive, and reset `self.errors`/`self.warnings` at start of `validate()`.
3. **Fix `Advanced_SEXP_Validator` & `generation_tools/`:**
   - Fix `generate_sexp_db.py` (correct 12 misclassified boolean operators, map `SEXP_ARGUMENT_OPERATOR` → `18`, resolve symbolic `max_args`) and `generate_argument_logic.py` (fix stacked inner `case` fallthrough for `beam-create`, inner-switch fallthrough for `OP_SEND_BUILTIN_MESSAGE`, and `!=` mangling) and regenerate `generated_code/`.
   - Preserve `node.is_quoted` in `SexpParser`, fix `map_opf_to_opr` (`AMBIGUOUS` / `FLEXIBLE_ARGUMENT`), add scoped `<argument>` support for `when-argument`/`every-time-argument`, register atom validators for the 5 missing ship OPFs + `OPF_SHIP_TYPE` (ship types, not classes), track `current_subject` on `add-ship-goal`/`add-wing-goal`/`remove-goal`, enforce integer-only `_is_number`, restrict `#Command` to `WHO_FROM`, exclude debriefing stages from player-terminal errors, and unify `sexp_checks.py` onto `SEXP_DEFINITIONS` with a `<= 31`-char token limit + `send-message-chain`/`training-msg` arg 1 coverage.
4. **Fix `FCIF_to_FC2_Converter` & `Fiction_Viewer_Validator`:**
   - Reject empty `""` advance conditions, empty `missions: []`, filenames over 30 characters, and coerce `StartingLoadout` `null` lists to `[]`.
   - Separate missing-file (`unavailable=True`) from corrupt YAML (fatal error) in `campaign_missions.py`; mark `on-mission-skip` grants unreachable on normal advancement; expand `<argument>` in `campaign_unlocks.py`; warn/error on `red_alert` on Mission 1 and on `every-time` advance events.
   - Add NUL/control-byte and filename-length checks to `Fiction_Viewer_Validator` and cap `find_non_ascii_characters(bytes)` output.
   - Resolve the `text_styling_guide.txt` vs `common/text_styling_utils.py` nested-span & `$quote` mismatch (per Decision #1 below).

### Phase 3 — TTS Pipeline & Tkinter GUIs
1. **Fix Inworld TTS WAV double-wrapping** (`"audioEncoding": "PCM"` or RIFF detection/stripping) and implement shared atomic WAV writing + stripped API key resolution + retry/backoff + Google `model_id`/empty-PCM checks in `BaseTTSProvider` and all 3 providers.
2. **Fix `VoiceManager` collision & cross-platform bugs:** Include `(section, voice_name, style, text)` in `reserved_filenames`, deduplicate identical `out_path` items in `BaseTTSProvider`, sanitize Windows reserved filenames (`con`/`aux`/`com1`...), strip color tags before slugifying, and use case-insensitive `.wav` scanning.
3. **Fix both Tkinter GUIs (`fsif_converter_gui.py`, `fcif_converter_gui.py`, `converter_gui_base.py`):** Validate inputs before disabling the Convert button, move all Tk `.get()` calls to the main thread before launching worker threads, replace direct worker `root.after()` with a thread-safe `queue.Queue` + safe window-close handling, and replace `glob.glob()` with `Path.iterdir()`.

### Phase 4 — Runtime Playtesting (`neuralfs_playtest` & `pilot.lua`)
1. **Harden `protocol.py`:** Unlink newly created `slot` if `atomic_write(objective.txt)` fails (preventing permanent deadlock), enforce strict `int` check on `observation` (rejecting `bool`), read `public` inside `publish_lock`, fix `matches()` (`bool` and non-numeric guards), tolerate corrupt JSONL lines cleanly, and fix `evaluate()` terminal detection for `--resume-run` (`handoff`).
2. **Harden `tools.py` (MCP Server):** Validate `params`/`arguments` dicts, catch `yaml.YAMLError`, isolate `api.available()` from request responses (no duplicate JSON-RPC IDs), skip blank stdin lines and return `-32700` for JSON parse errors, reconfigure `sys.stdout` to `\n`, reap/terminate `api.process` on EOF/exit, capture child stderr to `launcher.log`, fix `read_observation` `result.json` race, add `mission` parameter to `test_repair` + fix `--campaign-variant` SHA, add `radio`/`objective` to `evidence()`, and add `--root` CLI option.
3. **Harden `runner.py` & `campaign.py`:** Fix `lua_literal(None)` → `"nil"` and tuple handling, validate `sample_seconds` (reject `bool`), `mission_timeout`, `markers`, and scripted `rules[*].do` pre-flight, guard `mission_flow: null` and `display_condition: null`, replace regex in `safeStages` with parsed SEXP AST + expanded `READ_ONLY`, scan tail of `fs2_open.log` after process exit, retry/guard `finally` `.exe`/`.dll` cleanup, add bounds checks in `campaign.py:130` & `runner.py:235`, and support Linux/macOS Knossos & FSO discovery.
4. **Fix `pilot.lua`:** Guard non-finite floats & `objectTag` in JSON, throttle `launchFromBriefing()` polling, fix same-frame `SQUADMSG_MENU` double-toggle, capture `action.handle` only for target-dependent comm orders, verify wing orders in `verifyOrder()`, track active escorts by handle rather than shifting `"Escort N"` index, add cycle caps to `acquireContact`/`selectSubsystem`/`selectBank`, and add `:isValid()` guards.

### Phase 5 — Agent Prompts, Documentation, Example Content & Regression Suite
1. **Fix cross-editor prompt drift:** Fix Single-Mission Agent plan-before-approval contradiction, add `Documentation/runtime-playtesting.md#author-a-scenario` to FSIF/FCIF prompts, sync Runtime Playtesting Agent guidance (fresh-chat guard, `launch_ready`/`stop`, mission-clock warning), fix `intented` typos & leading `/` paths, and align generated-file inspection rule.
2. **Update Documentation & User Manuals:** Sync `implementation_details.md`, `specification.md`, `authoring-guide.md`, `cli.md`, converter/validator READMEs, `playtest-cockpit.md`, `runtime-playtesting.md`, `index.md`, and User Manuals (fixing collaborative editing workflow, FSO Knossos paths, MCP `cwd` + approval timeouts).
3. **Fix Example Missions & Stories:** Fix logic bugs in `general_demo.fsif`, `nebula_demo.fsif`, and `subspace_demo.fsif`; clean up the 70+ padded `$}` punctuation warnings across `Vega_Requiem/`, `battle_of_endor_style.fsif`, and `general_demo_story.txt`; optimize `neuralfslogo.png`.
4. **Expand Test Suite:** Add unit tests for every bug fixed in Phases 0–4, plus Markdown link/anchor verification across docs, cross-surface prompt parity checks, and clean validation assertions on `Ships_in_Company/` and demo missions.

---

### Verification Plan
After each phase:
1. Run `python -m pytest` (ensuring all existing 846+ tests plus new regression tests pass with 0 failures).
2. Run `python -m compileall -q common FCIF_to_FC2_Converter Fiction_Viewer_Validator FSIF_to_FS2_Converter neuralfs_playtest scripts`.
3. Validate all `.fsif`, `.fcif`, and `*_story.txt` files in `Ships_in_Company/`, `Vega_Requiem/`, `missions/`, and `campaigns/`.
4. For Phases 1 and 4, set `NEURALFS_RUN_FSO_TESTS=1` and run `python -m pytest tests/test_runtime_playtest.py` using the locally installed FSO 25.0.0 client.

---

### Open Decisions for Your Input

1. **Nested FSO color spans (`$y{ ... $g{ ... $} ... $}`):** Should we **A)** update `common/text_styling_utils.py` to support balanced nested color spans (matching FSO's engine and `text_styling_guide.txt:41`) while still flagging unclosed/unbalanced spans, or **B)** keep the flat-span-only rule (simpler/safer for LLMs) and update `text_styling_guide.txt:41` to remove the nested example?
Answer: A) Update `common/text_styling_utils.py` to support balanced nested color spans.
2. **Campaign playthrough advancement (`campaign.py`):** Should `CampaignProgress` remain strict about requiring all primary goals complete (current behavior), or read the FCIF's per-mission `success_goal`/`failure_goal`/`success_event`/`failure_event` so intentional-retreat / `failure_goal` campaigns can also complete `playthrough`?
Answer: `CampaignProgress` should read the FCIF's per-mission advance conditions.
