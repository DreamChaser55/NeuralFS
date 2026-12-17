# Using NeuralFS with Agent Skills

NeuralFS provides a repository skill at `.agents/skills/neuralfs/SKILL.md` following the open [Agent Skills](https://agentskills.io) standard. Open the NeuralFS checkout in any compatible AI editor or CLI and either invoke the `neuralfs` skill explicitly or describe a FreeSpace campaign, mission edit, or playtest in plain language. The skill routes your request to the appropriate role workflow on demand.

## Supported editors

| Editor / CLI | Skill discovery | Explicit invocation | Runtime playtesting MCP |
| --- | --- | --- | --- |
| **OpenAI Codex** | Native (`.agents/skills/`) | `$neuralfs` or plain language | Automatic (`.codex/config.toml`) |
| **Cursor** (v2.4+) | Native (`.agents/skills/`) | `/neuralfs` or plain language | Automatic (`.cursor/mcp.json`) |
| **VS Code (GitHub Copilot)** | Native (`.agents/skills/`, Agent mode) | `/neuralfs` or plain language | Automatic (`.vscode/mcp.json`) |
| **Google Antigravity** | Native (`.agents/skills/`) | Automatic or mention | Manual (`~/.gemini/config/mcp_config.json`) |
| **Gemini CLI** | Native (`.agents/skills/`) | Automatic or mention | Automatic (`.gemini/settings.json`) |
| **OpenCode** | Native (`.agents/skills/`) or `opencode.json` | Skill tool or plain language | Automatic (`opencode.json`) |
| **Roo Code / Zoo Code / Cline** | Native (`.agents/skills/`) or `.roomodes` | Automatic or slash | Automatic (`.roo/mcp.json`) |
| **Claude Code** | Bridge via `scripts/link_skill.py claude` (plus `CLAUDE.md` fallback) | `/neuralfs` or plain language | Automatic (`.mcp.json`) |
| **Windsurf** | Bridge via `scripts/link_skill.py windsurf` | `@neuralfs` / slash or plain language | Manual (`~/.codeium/windsurf/mcp_config.json`) |

### Editors that use editor-specific skill folders

`.agents/skills/neuralfs/` is the single canonical source of truth. For **Claude Code** or **Windsurf** (or another editor that scans a custom folder), run the cross-platform bridge script from the repository root:

```sh
python scripts/link_skill.py claude
python scripts/link_skill.py windsurf
```

On Windows this creates a directory junction without requiring Administrator privileges or Developer Mode. On macOS and Linux it creates a relative symlink. Pass `--copy` for a static copy or `--dest PATH` for another folder. Git ignores `.claude/skills/neuralfs` and `.windsurf/skills/neuralfs`.

Use `--remove` to remove the link or an exact copy of the current skill. Cleanup stops if you added files, edited the copy or updated the original. Compare the folders and save any local work before using `--force`, which removes the whole destination.

Claude Code also reads the root `CLAUDE.md`, which points it to `.agents/skills/neuralfs/SKILL.md` even before running the bridge script. Linking `.claude/skills/neuralfs` adds native `/neuralfs` slash-command discovery.

## Set up the checkout

From the repository root, activate a Python 3.9+ environment and install NeuralFS into it:

```sh
python -m pip install -e .
```

Open the checkout root as the workspace in your editor. For a GUI editor launched outside your activated terminal, use the absolute path to the project's `.venv/Scripts/python.exe` (Windows) or `.venv/bin/python` (macOS and Linux) in your editor's personal MCP settings. [Python environment setup](../../developer_setup.md)

## Design a campaign

Describe your campaign idea (optionally invoking the skill with your editor's trigger, such as `/neuralfs` or `$neuralfs`):

```text
Help me design a three-mission FreeSpace Port campaign inspired by the convoy in missions/Demo_missions/general_demo.fsif. Save the designs in Demo_Build. I want to choose the pitch and review each stage.
```

Collaborative design is the default. The agent critiques the pitches and waits for your choice before developing the campaign Bible. You can request autonomous design to let it advance through the reviewed stages. The campaign folder holds `Campaign_Bible.txt`, mission designs grouped by act, and any `*_story.txt` fiction. Give the writer the paths from the design handoff. You can also start with your own designs.

## Build a playable campaign

Use the folder from the design handoff. This example assumes the previous step created `Demo_Build`. The [demo campaign](../../campaigns/Demo_campaigns/campaign_demo.fcif) illustrates progression rules and has two placeholder missions.

```text
Build a playable campaign in Demo_Build from its campaign Bible and mission designs. Use campaigns/Demo_campaigns/campaign_demo.fcif as a reference for advance conditions. Set the TTS provider to none.
```

Start a new chat for the writer. It validates fiction, critiques a plan for each mission, and checks the authored mission with the converter and a five-path mental playtest. It then validates progression and loadouts across the campaign. Find the `.fsif` sources and converted `.fs2` missions in the campaign's `fsif/` folder, and the `.fcif` source and converted `.fc2` beside the Bible. Voice generation is opt-in. Tell the writer which provider you want recorded in the missions and whether to synthesize audio.

## Edit a standalone mission or campaign file

```text
Make a standalone copy of missions/Demo_missions/general_demo.fsif called missions/convoy_training.fsif and change its mission title to Convoy Training.
```

The editor explains the impact and asks for your approval before changing files. For substantial edits it drafts a plan in chat. After approval, it saves the plan, edits the source, runs validation, and converts the result. It checks the parent FCIF when an edit affects campaign references or loadouts and asks again before changing the approved design or scope.

## Fly a runtime case

Live flight needs a working FSO installation, the supported mods, and a graphics context. Use `neuralfs-playtest doctor` or call `check_setup` to verify the installation. The default profile can find a Knossos.NET library on Windows, macOS or Linux. Set `NEURALFS_KNOSSOS` for an explicit library or set both `NEURALFS_FSO_BINARY` and `NEURALFS_FS2_ROOT`. [Game and mod setup](../runtime-playtesting.md#configure-the-game)

### Connect the `neuralfs` MCP server

- **Editors with checked-in project configs** (Codex, Claude Code, VS Code Copilot, Cursor, Gemini CLI, OpenCode, Zoo Code): trust the workspace and enable the project's `neuralfs` MCP server when prompted.
- For a user-global or UI MCP config, register the local stdio server with the full interpreter path and the checkout as `--root`. Use your editor’s user settings for these machine-specific paths.

```json
{
  "mcpServers": {
    "neuralfs": {
      "command": "C:/Projects/NeuralFS/.venv/Scripts/python.exe",
      "args": ["-m", "neuralfs_playtest", "tools", "--root", "C:/Projects/NeuralFS", "--static-catalog"]
    }
  }
}
```

On macOS or Linux, use paths like `/home/you/NeuralFS/.venv/bin/python` and `/home/you/NeuralFS`. Add an `"env"` block if the server needs `NEURALFS_KNOSSOS`, or `NEURALFS_FSO_BINARY` and `NEURALFS_FS2_ROOT`.

### Start a flight

The writer prepares a `NAME.playtest.yaml` scenario beside the mission. For this example, first save the [Nebula Patrol scenario](../runtime-playtesting.md#nebula-patrol-example) beside the demo mission. Open a **fresh interactive chat** with just the mission path, case name, and optional campaign path. Leave design documents, open mission files, and case expectations out of the pilot's context.

```text
Fly missions/Demo_missions/nebula_demo.fsif using the ambush-warning case.
```

For a complete campaign, give the pilot just the FCIF path and ask it to fly through the ending. The pilot uses `start_campaign` and launches from each verified briefing. Use `attach_run` to reconnect to a running campaign by its run directory name. [Campaign playthrough and resume](../runtime-playtesting.md#fly-a-complete-campaign)

The pilot flies from briefing, cockpit, and radio cues. The mission clock keeps running during tool approvals. For a timed case, allow repeated `read_observation` and `submit_objective` calls for the current pilot chat when your editor prompts, while keeping `apply_verified_repair` gated on explicit approval.

After flight, the pilot reports the outcome and first unmet expectation, if any. The report is saved under `.neuralfs-playtests/<run>/result.json`. A candidate repair is replayed in a disposable copy. Applying a verified change to your source requires your explicit approval for that edit.

## Play the finished campaign

In Knossos.NET Settings, find the library containing the retail `FS2` directory. The launcher can use locations like these. [Knossos.NET launcher](https://knossoslauncher.com/)

- Windows — `C:/Games/KnossosNET/FreespaceOpen/FS2`
- macOS — `~/Library/Application Support/io.github.KnossosNET.Knossos_NET/FreespaceOpen/FS2`
- Linux — `~/KnossosNET/FreespaceOpen/FS2`

1. In Developer, choose **Create New Mod** and select retail FreeSpace 2 as its parent. For the playable campaign built in `Demo_Build`, use a mod ID such as `demo-build` and version `1.0.0`.
2. Add a required package named `campaign`. Add FreeSpace Port MediaVPs as a dependency for that package. Use the package's **Open Folder** action. For the example ID and version, this opens `<library>/FS2/demo-build-1.0.0/campaign/`. [Knossos.NET mod folder layout](https://github.com/KnossosNET/Knossos.NET/blob/main/Knossos.NET/ViewModels/Windows/DevModCreateNewViewModel.cs)
3. Into that package, copy your `.fs2` and `.fc2` files under `data/missions/`, your Fiction Viewer `*_story.txt` files under `data/fiction/`, and any generated voice subfolders under `data/voice/`. Launch your mod from Knossos.NET and select the campaign in FSO.

For a direct FSO launch, a loose mod can live in `<library>/FS2/Demo_Build/` with the same `data/` layout. Start FSO from the `FS2` directory and put the loose mod first in the `-mod` list, followed by the installed FSPort dependencies. If the generated campaign file is `Demo_Build.fc2`, the arguments for the default playtest profile are `-mod Demo_Build,fsport-mediavps-4.7.2,fsport-3.7.3,MVPS-4.7.3,MjnMHs-1.7.3 -campaign Demo_Build`. [Verified profile and dependency order](../runtime-playtesting.md#configure-the-game)
