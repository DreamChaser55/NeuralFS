# FCIF to FC2 Converter (part of NeuralFS)

## Overview
This tool converts campaign files from the concise FreeSpace Campaign Intermediate Format (.fcif) into the standard, engine-readable FreeSpace Open campaign format (.fc2).
FCIF is a YAML-based, human-readable, and LLM-friendly representation that abstracts `.fc2` boilerplate, enabling rapid campaign definition and AI-driven content creation.

## Features (high level)
- Concise YAML syntax for campaign definition
- Pydantic-based schema validation with strict field checking
- Checks that all text fields use ASCII characters only
- Validates that each `missions[*].filename` is a bare `.fs2` filename with no path separators (`/` or `\`) and no double quotes (`"`)
- Rejects double quotes (`"`) in all FCIF fields that are emitted inside FC2 quoted strings (`missions[*].filename`, `success_goal`, `success_event`, `failure_goal`, `failure_event`)
- Automatic S-Expression (SEXP) logic generation for mission progression (conditional and unconditional branching)
- Localization of the campaign description via XSTR
- Linear campaign progression with optional per-mission advance conditions
- Four advance condition types: goal true/false, event true/false (`is-previous-goal-true`, `is-previous-event-true`, `is-previous-goal-false`, `is-previous-event-false`)
- **Advance condition reference validation**: for every mission with a `success_goal`, `failure_goal`, `success_event`, or `failure_event` field set, the converter verifies that the referenced name actually exists in the corresponding `.fsif` file (`mission_flow.goals[*].name` or `mission_flow.events[*].name`). A missing name, missing FSIF file, or unparseable FSIF is a fatal error; the error message lists available names to help fix typos.
- **Campaign-wide player loadout check** verifies starting equipment and earlier `allow-ship`/`allow-weapon` grants against the campaign's advance conditions. A required item without a reachable grant is an error. A required item with only conditional grants produces a warning. A missing FSIF source yields a warning from the loadout check. A present FSIF source must be readable and parse as a YAML mapping.
- **Validation-only (log-only) mode**: run all checks (schema, advance condition references, loadout) and obtain the validator log without writing an FC2 file

## Versions
FCIF and converter versions:
- **FCIF**: 1.0 (current)
- **FCIF version support**: the converter accepts FCIF **1.0**. Files with other `fcif_version` values are rejected.

## Requirements
- Python 3.9+
- PyYAML
- pydantic>=2.0

## Installation
Install from the checkout root.

```bash
python -m pip install -e .
```

## Documentation
- [FCIF Specification](../Documentation/fcif/specification.md)
- [CLI Usage](../Documentation/fcif/converter/cli.md)
- [Converter Implementation Details](../Documentation/fcif/converter/implementation_details.md)

## Usage (CLI)

```sh
fcif-convert campaigns/Demo_campaigns/campaign_demo.fcif --validate-only
fcif-convert campaigns/Demo_campaigns/campaign_demo.fcif
```

The [demo campaign](../campaigns/Demo_campaigns/campaign_demo.fcif) illustrates all four advance conditions. Its two final missions are placeholders, so both commands warn about unconditional advancement and missing sources. Conversion succeeds, but the campaign cannot be played through.

## Usage (GUI)
A graphical user interface (`fcif_converter_gui.py`) is available for users who prefer not to use the command line.

From the checkout, run the GUI.

```bash
python -m FCIF_to_FC2_Converter.fcif_converter_gui
```
This tool allows you to:
- Select a single `.fcif` file.
- Configure the output path.
- Toggle validation-only (log-only) mode.
- View real-time conversion logs.

## Project Structure
- `fcif_to_fc2.py` — CLI entry point: loads FCIF, validates it, generates SEXP logic, and writes FC2. Contains data models, logic generation, and the CLI in a single file.
- `fcif_converter_gui.py` — Graphical user interface (GUI) for the converter.
- `fc2 file examples/` — Reference `.fc2` campaign files for understanding the output format.

## Notes
- Ship and weapon names in `starting_loadout` must match canonical FSO tokens exactly. Do not invent synonyms or casing/spacing variants.
- The order of missions in the `missions` list determines campaign progression. The first mission is the starting mission; the last mission targets `end-of-campaign`.
- Any ship or weapon used in the campaign must be either listed in `starting_loadout` or explicitly allowed with the appropriate SEXP (`allow-ship` or `allow-weapon`) during the campaign; otherwise it will not appear in the game even if it is defined in the mission files.
- Use a campaign playtest to check the next briefing's loadout when the converter flags a conditional grant. [Campaign playthroughs](../Documentation/runtime-playtesting.md#fly-a-complete-campaign)
- The converter uses Pydantic with `extra='forbid'`, so any unrecognized fields in the FCIF file will cause a validation error. Only fields documented in the [FCIF Specification](../Documentation/fcif/specification.md) are accepted.
