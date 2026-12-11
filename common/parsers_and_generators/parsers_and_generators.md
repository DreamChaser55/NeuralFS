# Data Generation Tools

Run `generate_fs_data.py` after changing the ship table or model reference data. When the weapon table changes, run `parse_tables.py` first to refresh weapon cargo sizes. Use `generate_weapons_compatibility.py` to refresh allowed weapon lists. The hardpoint and capacity Markdown exports are references for authors.

## `common/parsers_and_generators/extract_hardpoints.py`
Reads `ship_tables.txt` and exports the number of primary and secondary weapon banks for every fighter or bomber to `Documentation/FSO and fs2 format/fighter_bomber_hardpoints.md`.

```bash
python common/parsers_and_generators/extract_hardpoints.py
```

## `common/parsers_and_generators/parse_tables.py`
Reads `ship_tables.txt` and `weapon_tables.txt` and extracts two data sets needed by the weapon supply validation logic:
- **Secondary bank capacities** per fighter/bomber ship → written to `secondary_bank_capacities.md`
- **Cargo sizes** of all secondary weapons → written to `secondary_weapon_sizes.md`

`generate_fs_data.py` reads the secondary weapon sizes and parses bank capacities directly from the ship table.

```bash
python common/parsers_and_generators/parse_tables.py
```

## `common/parsers_and_generators/generate_weapons_compatibility.py`
Reads `ship_tables.txt` and extracts the allowed primary and secondary weapon lists for every fighter/bomber (from the `$Allowed PBanks` / `$Allowed SBanks` table fields). Writes the result to `weapons_compatibility_data.py` in the converter directory.

```bash
python common/parsers_and_generators/generate_weapons_compatibility.py
```

## `common/parsers_and_generators/generate_fs_data.py`
The converter uses the class, weapon, voice, and other engine references in `common/fs_data.py`. The generator combines roles, pilotable flags, bank counts and capacities from `ship_tables.txt` with the documented bounding boxes, dock points and subsystems from the POF models. The spacecraft class reference defines the supported roster.

To regenerate the reference data, run this from the checkout.

```bash
python common/parsers_and_generators/generate_fs_data.py
```
The generator reads these files.

- `ship_tables.txt`
- `FSO_Tokens_Reference.md`
- `spacecraft-classes.md`
- `ship-dockpoint-names.md`
- `terran-ships-subsystem-names.md`
- `vasudan-ships-subsystem-names.md`
- `shivan-ships-subsystem-names.md`
- voice name files from the provider folders in Documentation directory
- `secondary_weapon_sizes.md`
- `ship_bounding_boxes.md`

If any of these files is modified enough to break the parsing logic, this script might need to be updated.

## `common/parsers_and_generators/fetch_inworld_voices.py`
Fetches the current list of available Inworld TTS voices from the Inworld REST API and writes it to `Documentation/Inworld TTS/voices.txt`.

**Prerequisites:**
- The `requests` library must be installed (`pip install requests`).
- A valid Inworld API key must be present in `API_keys/Inworld_API_key.txt` (in the repository root).

```bash
python common/parsers_and_generators/fetch_inworld_voices.py
```

Run this script whenever the Inworld voice catalogue changes to keep the reference list in `Documentation/Inworld TTS/voices.txt` up to date.
