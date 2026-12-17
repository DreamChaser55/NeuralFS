# Converter CLI

## Purpose
Document how to invoke the FSIF → FS2 converter, expected inputs/outputs, and common usage patterns.

## Installation

Use Python 3.9 or later. From the NeuralFS checkout, install the package in your Python environment.

```sh
python -m pip install -e .
```

## Entry Point
Run `fsif-convert` from any directory after installation. The script in the checkout accepts the same arguments.

## Basic Usage
```sh
fsif-convert missions/Demo_missions/general_demo.fsif
```

## Path Quoting

Quote input and output paths that contain spaces.

```sh
fsif-convert missions/Demo_missions/nebula_demo.fsif -o "Nebula Patrol.fs2"
```

## TTS Options
The converter supports automatic voice generation using Google GenAI, ElevenLabs, or Inworld TTS. The TTS provider should ideally be specified in the `.fsif` file itself under the `audio.tts_provider` field. Each mission uses only its resolved provider's key and model overrides, including in GUI folder conversions. If provider initialization or synthesis fails, conversion exits with an error and preserves the existing FS2.

- `--enable-tts`: Request TTS generation. Generation proceeds only when a real provider is specified by `--tts-provider` or by `audio.tts_provider` in the `.fsif` file. If no provider is specified, the converter emits a warning and skips TTS generation.
- `--tts-provider <google|elevenlabs|inworld|none>`: Force a specific TTS provider, overriding the `.fsif` file setting. Using `none` will skip TTS generation with a warning when `--enable-tts` is passed.
- `--tts-mode <mode>`: Voice filename strategy (default: `unique`).
  - `unique` preserves existing WAVs and generates new names as needed. Recommended for shared directories.
  - `overwrite` regenerates a take at its mission-specific name, replacing any matching WAV.
  - `keep` skips synthesis for an existing mission-specific name. Use this to rebuild unchanged lines without paying for them again.
- `--tts-overwrite`: [Deprecated] Equivalent to `--tts-mode overwrite`.
- `--tts-skip-existing`: [Deprecated] Equivalent to `--tts-mode keep`.
  An explicit `--tts-mode` takes precedence over either legacy flag.
- Add `--tts-dry-run` to `--enable-tts` with a selected provider to preview voice generation offline. The converter still writes the FS2.
- `--google-api-key <key>`: Provide a Google API key directly (overrides other key sources).
- `--elevenlabs-api-key <key>`: Provide an ElevenLabs API key directly (overrides other key sources).
- `--inworld-api-key <key>`: Provide an Inworld API key directly (overrides other key sources).
- `--google-model <id>` selects the Google TTS model. The default is `gemini-3.1-flash-tts-preview`.
- `--elevenlabs-model <id>`: ElevenLabs model ID (default: `eleven_v3`).
- `--inworld-model <id>`: Inworld model ID (default: `inworld-tts-1.5-max`).
- `--tts-rate-limit-delay <seconds>`: Delay in seconds between consecutive TTS API calls (default: `0.0`).

**Upgrading an existing voice pack.** [Voice filenames](implementation_details.md#voice-filename-generation) now depend on the mission, provider, model and spoken line. Old short names such as `msg1.wav` are left untouched. Even `keep` can incur synthesis costs after an upgrade. Preview with `--enable-tts --tts-dry-run -o preview.fs2` and a selected provider. To reuse recordings, match each old line to its new reference, copy the verified WAV to that name and rebuild with `--tts-mode keep`. Keep older packs available for previously generated missions.

Each provider sets a 60-second request timeout and retries transient failures up to twice. A voice file replaces an existing WAV only after synthesis and WAV writing finish.

### Effective TTS Provider Resolution

When `--enable-tts` is passed, the converter determines the active provider using the following priority order:

1. **`--tts-provider <value>` CLI argument** (or equivalent GUI selection) — always overrides everything else, including the FSIF file.
2. **`audio.tts_provider` field in the `.fsif` file** — the recommended way to record the intended provider with the mission.
3. **No active provider** — if neither source specifies a real provider, or if the resolved provider is `none`, the converter logs a warning and skips TTS generation. There is no implicit default provider.

Voice-name validation is provider-aware but independent from generation: if a real provider is specified by CLI/GUI or by `audio.tts_provider`, voice names are validated against that provider's voice catalogue even when `--enable-tts` is not passed. If no real provider is specified, voice-name validation is skipped because the converter cannot know which provider catalogue to use.

### API Key Resolution Priority

The converter searches for the API key according to the following priority for each provider.

#### Google (Gemini TTS)
1. **CLI argument**: `--google-api-key <key>` (or the GUI text field)
2. **Environment variables**: `GEMINI_API_KEY` or `GOOGLE_API_KEY`
3. **File**: `Gemini_API_key.txt` in the `API_keys` directory
4. **Vertex AI**: Application Default Credentials (for GCP environments)

#### ElevenLabs TTS
1. **CLI argument**: `--elevenlabs-api-key <key>` (or the GUI text field)
2. **Environment variable**: `ELEVENLABS_API_KEY`
3. **File**: `Elevenlabs_API_key.txt` in the `API_keys` directory

#### Inworld TTS
1. **CLI argument**: `--inworld-api-key <key>` (or the GUI text field)
2. **Environment variable**: `INWORLD_API_KEY`
3. **File**: `Inworld_API_key.txt` in the `API_keys` directory

The first source that provides a valid key is used.

### Using API Key Files

To use a key file, create a text file named `Gemini_API_key.txt`, `Elevenlabs_API_key.txt`, or `Inworld_API_key.txt` in the `API_keys` directory located in the NeuralFS root folder, containing only your API key.

**Security note:** Make sure your API key files are not committed to version control. The `API_keys` directory is listed in `.gitignore`, so this should not happen with Git.

## Validation-Only (Log-Only) Mode

Use `--validate-only` to run the full validation pipeline without writing any output files or generating TTS audio. If you pass `-o`, validation checks the chosen filename without accessing the destination.

## Advanced Validation
The Advanced SEXP Validator runs automatically. It performs a deep semantic check on all FSIF SEXP-bearing fields — event and goal formulas, ship/wing `arrival_cue`, `departure_cue`, and `initial_orders`, and debriefing `display_condition` — using FSO engine logic (type checking, return types, reference validation).

## Output

The output must identify a different file from the input. The converter writes the new FS2 beside the destination and replaces it only after writing succeeds.
The selected output filename must be at most 30 characters including the extension. By default, the converter writes a peer `.fs2` file next to the input and preserves the base name.
- Input: `missions/Demo_missions/general_demo.fsif`
- Output: `missions/Demo_missions/general_demo.fs2`

## Version and Implementation Details
- [FSIF specification](../specification.md)
- [Converter implementation details](implementation_details.md)

## Exit Status and Logs
- Non-zero exit on fatal errors (e.g., invalid YAML, missing required fields that prevent writing)
- Warnings are printed to stdout/stderr and should be treated as actionable authoring feedback even when the run succeeds

## Examples

### Convert demo missions
```bash
python FSIF_to_FS2_Converter/fsif_to_fs2.py "missions/Demo_missions/general_demo.fsif"
python FSIF_to_FS2_Converter/fsif_to_fs2.py "missions/Demo_missions/nebula_demo.fsif"
python FSIF_to_FS2_Converter/fsif_to_fs2.py "missions/Demo_missions/subspace_demo.fsif"
```

### Batch conversion (PowerShell example)
```powershell
Get-ChildItem -LiteralPath missions/Demo_missions -Filter *.fsif | ForEach-Object {
  python FSIF_to_FS2_Converter/fsif_to_fs2.py $_.FullName
}
```

### Batch conversion (cmd.exe example)
```bat
for %%F in (missions\Demo_missions\*.fsif) do (
  python FSIF_to_FS2_Converter/fsif_to_fs2.py "%%F"
)
```

## Diagnostic output

Add `--diagnostics-json findings.json` to conversion or validation. The versioned report
lists severity, code, authored field, subjects, evidence, corrections and available line
and column numbers. `debrief_coverage.partial` indicates unresolved conditions or an
exhausted enumeration budget. The maximum is 4,096 assignments per mission.

Use distinct paths for the FS2, JSON, HTML, and source files. The converter checks
aliases before writing. A report write failure stops conversion before voice generation.
JSON includes validation failures. The HTML report requires a valid mission.
The GUI log, CLI, JSON and HTML separate outstanding warnings from acknowledged
advisories. Expand **Validation** in the HTML report for the affected fields,
corrections and acknowledgement reasons. Mission balance findings point to
`entities` and keep the mission-wide acknowledgement subject.

## Offline mission report

```sh
python -m FSIF_to_FS2_Converter.fsif_to_fs2 missions/Demo_missions/general_demo.fsif --validate-only --report-html general_demo.html
```

Open the file offline. Switch between plan, elevation and orbit, pan with the arrow
keys, zoom with plus and minus, or inspect the object table. In orbit mode drag to
rotate and Shift-drag to pan. Volumes attached to a moving ship use the ship's
authored position and orientation. Scripted moves and conditional arrivals are
separate from the launch configuration. Intersections use bounding boxes.

Use `--report-trace RUN_DIRECTORY` to include a completed run with matching source
hashes. The report shows observed times and ranges. It draws motion only when the
trace supplies positions. New flights record the pilot’s coordinates in the private trace.
A white line shows the observed track for each attempt. Older traces can still supply
event times and range readings. Keep the report with the author during live playtesting.
