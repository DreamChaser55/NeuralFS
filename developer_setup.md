# Developer setup and tests

A `pyproject.toml` at the repository root declares all runtime and optional dependencies.

## 1. Create and activate a virtual environment

**Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python -m venv .venv
source .venv/bin/activate
```

## 2. Install dependencies

Install the core runtime dependencies plus the dev extras (`pytest`):
```bash
pip install -e ".[dev]"
```

To also install optional TTS dependencies (all three providers):
```bash
pip install -e ".[dev,google-tts,elevenlabs-tts,inworld-tts]"
```

GUI editors can launch the playtest server directly from the virtual environment. Put the absolute interpreter path and `tools --root` arguments in your personal MCP config. [Editor configuration example](<Documentation/User manuals/Using NeuralFS with Agent Skills.md#connect-the-neuralfs-mcp-server>)

## 3. Run the test suite

```bash
python -m pytest
```

The default run includes the converters, advanced SEXP validator, waypoint checks, fiction viewer, common utilities, agent prompts, and playtest runner. An installation supplies `fsif-convert`, `fcif-convert` and `fiction-validate` for validating files from any working directory.

The native FreeSpace Open tests are opt-in. Follow the [runtime setup](Documentation/runtime-playtesting.md), then run `python -m neuralfs_playtest doctor` to check the installation. Set `NEURALFS_RUN_FSO_TESTS=1` before running pytest to enable the native tests.

For a single demo flight, save the [Nebula Patrol scenario](Documentation/runtime-playtesting.md#nebula-patrol-example) and run it directly from the checkout root.

```sh
python -m neuralfs_playtest run missions/Demo_missions/nebula_demo.fsif --case ambush-warning
```

### Regression audits

Run `python scripts/ships_regression.py --audit RUN_DIRECTORY` to print the
original run verdict and a separate `audit_status`. Use `--summary-file NEW.json`
to keep the expanded report. The supplemental checks cover `sic_2_2` with
`rear-guard` and `sic_2_3` with `observe` or `evade`.

| Audit exit | Meaning |
| --- | --- |
| 0 | Run passed and all applicable supplemental checks passed |
| 1 | Run failed a mission assertion or a supplemental check failed |
| 2 | Runner error, invalid arguments or unreadable result |
| 3 | Inconclusive run or insufficient trace evidence |
| 4 | Run passed with trace evidence but no supplemental checks apply |

Use `python scripts/ships_regression.py NEW_DIRECTORY --speed 4` for a native batch.
Choose a new or empty directory. Batch mode runs the standalone scenarios, writes
`summary.json` after each case and returns 0 when all runs pass with sufficient
evidence and all applicable extra checks pass. Use a campaign run for campaign assertions.

Use `python scripts/example_manifest.py current.json --compare baseline.json`
for an offline comparison. By default differences print for review and only
conversion or validation failures make the comparison fail. Add `--fail-on-change`
to fail on any difference in CI.

## 4. Run a Python syntax check

```bash
python -m compileall -q common FCIF_to_FC2_Converter Fiction_Viewer_Validator FSIF_to_FS2_Converter neuralfs_playtest scripts
```
