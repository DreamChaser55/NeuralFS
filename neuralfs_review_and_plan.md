# NeuralFS project review

All issues identified in this review have been addressed.

## Project workflow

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

## Verification

- Run `python -m pytest` for the converter, recorder, editor workflow, documentation link, and example corpus checks.
- Run `python -m compileall -q common FCIF_to_FC2_Converter Fiction_Viewer_Validator FSIF_to_FS2_Converter neuralfs_playtest scripts` for Python syntax checks.
- Run the FSIF and FCIF converters with `--validate-only` and the Fiction Viewer validator on the example sources in `Ships_in_Company/`, `Vega_Requiem/`, `missions/`, and `campaigns/`.
- For native runtime checks, set `NEURALFS_RUN_FSO_TESTS=1` and run `python -m pytest tests/test_runtime_playtest.py` using the FSO 25.0.0 profile. [Runtime setup](Documentation/runtime-playtesting.md#configure-the-game)
