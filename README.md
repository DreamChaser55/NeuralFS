# NeuralFS

<p align="center">
  <img src="neuralfslogo.webp" alt="NeuralFS Logo" />
</p>

NeuralFS is an agentic AI framework that can create fully playable original campaigns for the FreeSpace Open (FSO) engine from text descriptions. It consists of four AI agents (LLMs with tool calling and custom system prompts) and specialized Python conversion and validation scripts. NeuralFS can be used with:

- Any AI editor or CLI supporting the [Agent Skills](https://agentskills.io) standard via the [repository skill `neuralfs`](.agents/skills/neuralfs/SKILL.md) (for example: Codex, Cursor, VS Code with GitHub Copilot, Antigravity, Gemini CLI, Claude Code, Windsurf, and others)
- Visual Studio Code (using the Zoo Code extension with `.roomodes`)
- OpenCode (using `opencode.json` custom agents or the repository skill)

## Quickstart

[Ships in Company](Ships_in_Company/Ships_in_Company.fcif) follows the 6th Fleet through ten missions in three acts. Fly as Alpha 1 from GTD Renown, starting with the withdrawal from Harrow.

From the checkout root, [set up Python](developer_setup.md), install NeuralFS, and validate the campaign's mission references, advance conditions, and loadouts.

```sh
python -m pip install -e .
fcif-convert Ships_in_Company/Ships_in_Company.fcif --validate-only
```

Convert the [missions](Ships_in_Company/fsif/) and the campaign. Each converter writes its output beside the source file.

```sh
fsif-convert Ships_in_Company/fsif/sic_1_1.fsif
fsif-convert Ships_in_Company/fsif/sic_1_2.fsif
fsif-convert Ships_in_Company/fsif/sic_1_3.fsif
fsif-convert Ships_in_Company/fsif/sic_1_4.fsif
fsif-convert Ships_in_Company/fsif/sic_2_1.fsif
fsif-convert Ships_in_Company/fsif/sic_2_2.fsif
fsif-convert Ships_in_Company/fsif/sic_2_3.fsif
fsif-convert Ships_in_Company/fsif/sic_3_1.fsif
fsif-convert Ships_in_Company/fsif/sic_3_2.fsif
fsif-convert Ships_in_Company/fsif/sic_3_3.fsif
fcif-convert Ships_in_Company/Ships_in_Company.fcif
```

Several missions have intentional balance, callsign, or identification warnings. For example, the larger enemy force in the fourth mission arrives as Alpha receives orders to return to the carrier.

Copy the ten `.fs2` files and `Ships_in_Company.fc2` into `data/missions/` in a [local mod](<Documentation/User manuals/Using NeuralFS with Agent Skills.md#play-the-finished-campaign>) with FreeSpace Port MediaVPs as a dependency. Launch the mod and select **Ships in Company** in the campaign room.

For an automated check, [configure FreeSpace Open and FreeSpace Port MediaVPs](Documentation/runtime-playtesting.md#configure-the-game), then run the first mission's `early-jump` case.

```sh
neuralfs-playtest doctor
neuralfs-playtest run Ships_in_Company/fsif/sic_1_1.fsif --case early-jump --campaign Ships_in_Company/Ships_in_Company.fcif
```

To run the ten-mission route locally, use
`neuralfs-playtest playthrough Ships_in_Company/Ships_in_Company.fcif --case complete-campaign --speed 4`.
Use `--case replay-opening` to test an early jump and retry in the first mission.

In the single-mission example, the pilot jumps after ten seconds to check the early-departure debrief and replay. Use `--case on-station` to fly the escort and check the next briefing. For a [full campaign playthrough](Documentation/runtime-playtesting.md), give the pilot the FCIF path. The runner saves reports under `.neuralfs-playtests/`.

## Main Components

### AI Agents

#### FreeSpace Creative Writing Agent

This agent brainstorms and iteratively writes the campaign description in natural language, beginning with a basic idea, then producing a comprehensive reference document and a plot outline, and ending with detailed mission plans (scenarios). At every stage gate (in both Collaborative and Autonomous modes), it runs a structured adversarial self-criticism loop against `Documentation/agent-self-criticism-guide.md`—auditing lore fidelity, pacing, narrative craft, debriefing completeness, and downstream FSO/FSIF implementability—before presenting deliverables or advancing.

#### FSIF+FCIF Writing Agent

This agent takes the detailed mission plans written by the previous agent and converts them into an exact mission specification in a custom YAML-based intermediate mission format: *FreeSpace Intermediate Format (FSIF)*. Why do we need an intermediate format?
- FSIF is much more concise than `.fs2` (the mission file format expected by FSO). `.fs2` files tend to be large, with many redundant fields and boilerplate sections; an AI agent directly creating the `.fs2` file would waste a lot of tokens and could quickly fill up its context window.
- YAML files are much more common in LLM training data than `.fs2` files.

This agent also writes the campaign definition file in a custom *FreeSpace Campaign Intermediate Format (FCIF)*. Similar to FSIF, FCIF is a concise YAML-based format that abstracts away the verbose `.fc2` syntax, making it easy for AI agents to define campaign structure, mission progression, starting loadouts, and mission success/failure logic.

The agent also adds FSO text-coloring tags to the fiction viewer files written by the previous agent and checks them for issues using a small dedicated Python script (Fiction Viewer Validator).

The agent follows a **Plan → Self-Critique → Act → Mental-Playtest** workflow that improves the performance of AI agents compared to simple immediate implementation workflows: for each mission, it first writes and adversarially self-critiques an implementation plan in `<campaign_folder>/plans/` before authoring the corresponding `.fsif` file. The plan captures mission metadata, entity lists, debriefing truth tables, mission flow, SEXP strategy, campaign unlocks, and known risks. After writing each `.fsif` or `.fcif` file, the agent validates it with `--validate-only`, resolves all errors and warnings, runs a structured 5-path mental playtest (covering happy path, premature AWOL departure, failure/partial outcomes, speaker/voice consistency, and spatial/timing/balance checks) plus a cross-mission campaign audit on `.fcif`, and iterates until zero Critical/Major defects remain before generating game-ready `.fs2` and `.fc2` files.

#### Single FSIF Mission Editing Agent

This agent is intended to write or edit single FSIF missions or FCIF campaign files outside the existing NeuralFS campaign creation workflow. It allows users to quickly make changes to existing missions or create standalone missions without going through the full campaign authoring process. Similar to the FSIF+FCIF Writing Agent, it follows a **Plan → Self-Critique → Act → Mental-Playtest** workflow, works with the FSIF and FCIF formats, and runs the converter scripts to validate its work. This agent is collaborative, not autonomous: it self-critiques plans before presenting them and makes file changes only if approved by the user (with scoped autonomous fix-and-reverify cycles permitted strictly for converter errors or clear typos within the already-approved plan). You can think of this agent as a NeuralFS FRED alternative: for the first time, you can create a playable FreeSpace mission just by talking to your editor in plain English!

#### Runtime Playtesting Agent

The fourth agent flies the generated mission in an isolated FreeSpace Open client. It makes decisions from briefing, cockpit and radio observations. Lua controls the player ship and wingman comm menu. After flight the agent compares the engine trace with scenario expectations and can replay a candidate source fix. [Runtime playtesting setup](Documentation/runtime-playtesting.md)

### Conversion Scripts

#### FSIF to FS2 Converter

A Python script that takes the intermediate FSIF representation of the mission and converts it into the FS2 format expected by FSO. During the conversion, the FSIF file is extensively validated; if any errors are found, actionable error messages are printed to the console so the AI agent can fix them and try again.

The converter provides both a command-line interface suitable for use by AI agents and a GUI for human users.

If provided with a Google Gemini, ElevenLabs, or Inworld API key, the converter can optionally generate voice files for briefings, messages, and debriefings using the respective TTS API.

FSIF 1.0 remains supported. [FSIF 1.1](Documentation/fsif/specification.md#reusable-boolean-conditions-in-fsif-11)
adds reusable Boolean conditions and scoped advisory acknowledgements.
Request [structured diagnostics or an offline map](Documentation/fsif/converter/cli.md#diagnostic-output)
with `--diagnostics-json findings.json` or `--report-html mission.html`.

For details, see `FSIF_to_FS2_Converter/README.md`.

#### FCIF to FC2 Converter

This Python script converts campaign definition files from the FCIF format into the `.fc2` campaign format expected by FSO.
The converter validates the FCIF input, generates S-expression (SEXP) logic for mission progression (success/failure conditions), and writes the final `.fc2` file.

This converter also provides both interfaces: a command-line interface suitable for use by AI agents and a GUI for human users.

For details, see `FCIF_to_FC2_Converter/README.md`.

## Requirements
- Python 3.9+
- A supported agentic AI editor or CLI with the NeuralFS checkout open:
  - Any editor/CLI supporting Agent Skills (e.g., Codex, Cursor, VS Code Copilot, Antigravity, Gemini CLI, Claude Code, Windsurf)
  - Visual Studio Code with the Zoo Code extension
  - OpenCode
- PyYAML
- pydantic>=2.0

Optional (for TTS):
- `google-genai`
- `elevenlabs`
- `requests` (for Inworld TTS)

If you want to use TTS, you need to provide an API key for your chosen provider. The simplest option is to place a file named `Gemini_API_key.txt`, `Elevenlabs_API_key.txt`, or `Inworld_API_key.txt` (containing only your key) into the `API_keys` directory.

## Developer setup and tests

See `developer_setup.md` for virtual environment setup, dependency installation, test execution, and Python syntax checks.

## Documentation for AI agents
- `Documentation/index.md` — documentation home, index, navigation, and recommended reading order.
- `Freespace Bibles/` — FreeSpace universe Bibles:
  - `Freespace Bibles/Freespace Universe Bible.txt` (full) — for the **FreeSpace Creative Writing Agent**.
  - `Freespace Bibles/FS_Universe_Bible_Condensed.txt` (condensed) — for the **FSIF+FCIF Writing Agent** and **Single FSIF Mission Editing Agent**.

## Manuals for human users

Read the manual for your chosen agentic AI engine.

- [Using NeuralFS with Agent Skills](<Documentation/User manuals/Using NeuralFS with Agent Skills.md>) — universal guide for Codex, Cursor, VS Code Copilot, Antigravity, Gemini CLI, Claude Code, Windsurf, and other skills-capable editors
- [Using NeuralFS with VS Code](<Documentation/User manuals/Using NeuralFS with VS Code.md>) — Zoo Code extension (`.roomodes`)
- [Using NeuralFS with OpenCode](<Documentation/User manuals/Using NeuralFS with OpenCode.md>) — OpenCode (`opencode.json`)

## Limitations
- Currently, only FreeSpace Port (FS1 mod for FSO) is supported.
- Some FreeSpace mission features are unsupported, simplified, or abstracted away:
  - Wings are defined using a single position argument; wing formation is fixed. All ships in a wing are defined by a single ship template.
  - Turret weapons cannot be changed.
  - Briefing icon placement is simplified and uses a top-down 2D grid with automatic camera placement.
  - Event chaining is not supported.
  - only two ships can be docked to each other (daisy chained (multiple) ship docking is not supported)
  - Branched campaigns are not supported.
- I don't recommend creating campaigns longer than around 8 missions: this results in excessive token consumption and fills a large fraction of the agents' context windows, which reduces their intelligence. I recommend 6 missions as the default length.

## Example missions
- `missions/Demo_missions/` — Demo missions (FSIF feature showcase).

## Example campaigns
- The [FCIF feature showcase](campaigns/Demo_campaigns/campaign_demo.fcif) is an authoring reference with two placeholder mission entries.
- [Ships in Company](Ships_in_Company/Ships_in_Company.fcif) and [Vega Requiem](Vega_Requiem/) include FSIF sources for every campaign mission.
