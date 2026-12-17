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

## 4. Run a Python syntax check

```bash
python -m compileall -q common FCIF_to_FC2_Converter Fiction_Viewer_Validator FSIF_to_FS2_Converter neuralfs_playtest scripts
```
