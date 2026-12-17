# FCIF Converter CLI

## Purpose
Document how to invoke the FCIF → FC2 converter, expected inputs/outputs, and common usage patterns.

## Installation

Use Python 3.9 or later. From the checkout, run `python -m pip install -e .`.

## Basic Usage

```sh
fcif-convert campaigns/Demo_campaigns/campaign_demo.fcif
```

The installed `fcif-convert` command works from any directory. The checkout's `FCIF_to_FC2_Converter/fcif_to_fc2.py` script accepts the same arguments.

Run the examples from the checkout root. The [demo campaign](../../../campaigns/Demo_campaigns/campaign_demo.fcif) has four [mission sources](../../../campaigns/Demo_campaigns/fsif/) and two placeholders. Expect warnings about missing sources and unconditional advancement for `demo_m05.fs2` and `demo_m06.fs2`. You can inspect the generated FC2, but the campaign cannot be played through.

## Arguments

### Positional Arguments
| Argument | Description |
|---|---|
| `input` | Path to the input `.fcif` file. |

### Optional Arguments
| Flag | Description |
|---|---|
| `-o`, `--output` | Path to the output `.fc2` file. If omitted, defaults to the input path with the extension changed to `.fc2`. Ignored when `--validate-only` is active. |
| `--validate-only` | Run all validation checks and exit without writing an FC2 file. |

## Path Quoting

Quote input and output paths that contain spaces.

```sh
fcif-convert campaigns/Demo_campaigns/campaign_demo.fcif -o "Demo Campaign.fc2"
```

## Validation-Only (Log-Only) Mode

Use `--validate-only` to run the full validation pipeline without writing any output file.

## Advance Condition Reference Check

For every mission that has a `success_goal`, `failure_goal`, `success_event`, or `failure_event` field set, the converter verifies that the referenced name actually exists in the corresponding `.fsif` file. The `.fsif` path is inferred from the `.fcif` location: `campaign_folder/fsif/<mission_stem>.fsif`.

- **Goal fields** (`success_goal`, `failure_goal`): the referenced name must match `mission_flow.goals[*].name` in the FSIF.
- **Event fields** (`success_event`, `failure_event`): the referenced name must match `mission_flow.events[*].name` in the FSIF.

If the FSIF file is missing or unparseable for a mission that has an advance condition, or if the referenced name is not found, an `[ERROR]` is printed and the conversion is aborted. Missions without an advance condition are silently skipped. The error message lists all available goal/event names to help identify the mismatch.

## Campaign-Wide Player Loadout Check

The first mission of a campaign is special: no `allow-ship` or `allow-weapon` SEXP has run before it, so every player ship class and weapon it uses must be in `starting_loadout` — otherwise it will not appear in the game. In subsequent missions, the player can only use ships and weapons that are either in `starting_loadout` or explicitly granted by an `allow-ship` or `allow-weapon` SEXP in a previous mission.

The converter checks Friendly Alpha, Beta and Gamma wings, the named player ship, additional ship choices and additional weapons against starting equipment and grants from earlier missions. A grant behind an always-false condition cannot cover a later loadout. A grant on the successful advance event, or on an event required by the successful advance goal, can cover a later loadout when its action is guaranteed to run.

If the only possible grants for a required item depend on runtime conditions, the converter emits a `[WARNING]` that names the item and grant events. Check availability at the next briefing on the relevant routes, including early departure when it can advance the campaign. A required item with no reachable grant causes an `[ERROR]`. A missing FSIF file yields a warning during the loadout check. A present file must be readable and parse as a YAML mapping. [Runtime playtesting](../../runtime-playtesting.md#author-a-scenario)

## Output
The output must identify a different file from the input. The converter replaces the destination after the complete campaign has been written successfully.

## Version and Implementation Details
- [FCIF specification](../specification.md)
- [FC2 emission and campaign formulas](implementation_details.md)

## Exit Status and Logs
- Non-zero exit (`sys.exit(1)`) on fatal errors:
  - Invalid YAML syntax
  - Pydantic validation errors (missing required fields, unrecognized fields, wrong types)
  - Input file not found
  - Error writing the output file
- All progress messages (successes, warnings, and errors) are printed to stderr (`logging.basicConfig` default output):
  - `Loading FCIF: <path>`
  - `Converting '<campaign_name>' (<N> missions)...`
  - `Successfully wrote: <output_path>`
  - `Validation successful; no FC2 file written (validation-only mode).` (validate-only mode)

## Examples

### Single conversion (deriving output name)
```bash
python FCIF_to_FC2_Converter/fcif_to_fc2.py campaigns/Demo_campaigns/campaign_demo.fcif
# Creates campaigns/Demo_campaigns/campaign_demo.fc2
```

### Single conversion (explicit output name)
```bash
python FCIF_to_FC2_Converter/fcif_to_fc2.py campaigns/Demo_campaigns/campaign_demo.fcif -o demo.fc2
```

### Validate only (no FC2 output)
```bash
python FCIF_to_FC2_Converter/fcif_to_fc2.py campaigns/Demo_campaigns/campaign_demo.fcif --validate-only
```

## Troubleshooting
- **"Validation Error" with "path separators"** (e.g. `it must not contain path separators`):
  - A `missions[*].filename` entry contains a `/` or `\` character. The field must be a bare mission filename such as `demo_m01.fs2`, with no directory components.
- **"Validation Error" with "missing '.fs2' extension"** (e.g. `must end with the '.fs2' extension`):
  - A `missions[*].filename` entry is missing the `.fs2` extension or has the wrong extension (e.g. `.fc2`, `.fsif`). The field must look like `demo_m01.fs2`.
- **"Validation Error" with "double quotes"** (e.g. `must not contain double quotes`):
  - A `missions[*].filename`, `success_goal`, `success_event`, `failure_goal`, or `failure_event` entry contains a `"` character. These values are emitted inside quoted strings in the FC2 SEXP output; a `"` inside would break the FC2 parser.
- **"Validation Error" with "extra inputs are not permitted"**:
  - The FCIF file contains an unrecognized field. The converter uses strict validation (`extra='forbid'`). Only fields documented in the [FCIF Specification](../specification.md) are accepted. Remove any extra or misspelled fields.
- **"Validation Error" with "field required"**:
  - A required field is missing. Check the [FCIF Specification](../specification.md) for required fields (`campaign`, `starting_loadout`, `missions`, etc.).
- **"Error: Input file '...' not found."**:
  - Check the input path for typos. Ensure the `.fcif` file exists at the specified location.
- **"Error parsing YAML"**:
  - The FCIF file contains invalid YAML syntax. Check for indentation errors, missing colons, or unquoted special characters.
