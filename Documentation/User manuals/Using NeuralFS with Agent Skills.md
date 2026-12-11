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

On Windows this creates a directory junction (no Administrator privileges or Developer Mode required); on macOS and Linux it creates a relative symlink. Pass `--copy` if you prefer a static copy, `--dest PATH` for another folder, or `--remove` to clean up. `.claude/skills/neuralfs` and `.windsurf/skills/neuralfs` are ignored by `.gitignore` so local links do not dirty the repository or create duplicate skill entries for other editors.

Claude Code also reads the root `CLAUDE.md`, which points it to `.agents/skills/neuralfs/SKILL.md` even before running the bridge script. Linking `.claude/skills/neuralfs` adds native `/neuralfs` slash-command discovery.

## Set up the checkout

From the repository root, activate a Python 3.9+ environment and install NeuralFS into it:

```sh
python -m pip install -e .
```

Open the checkout root as the workspace/project in your editor, or start your CLI from that directory. Make sure the same Python environment is available to your editor for the converters and the playtest MCP server. If you launch a GUI editor (such as VS Code, Cursor, Antigravity, Windsurf, or the Codex desktop app) outside an activated terminal, either start it from an activated shell or point the MCP config's `command` to `.venv/Scripts/python.exe` (Windows) or `.venv/bin/python` (macOS/Linux). [Python environment setup](../../developer_setup.md)

## Design a campaign

Describe your campaign idea (optionally invoking the skill with your editor's trigger, such as `/neuralfs` or `$neuralfs`):

```text
Help me design a six-mission FreeSpace Port campaign about a relief convoy following a distress beacon. I want to choose the pitch and review each stage.
```

Collaborative design is the default. The agent critiques the pitches and waits for your choice before developing the campaign Bible. You can request autonomous design to let it advance through the reviewed stages. The campaign folder holds `Campaign_Bible.txt`, mission designs grouped by act, and any `*_story.txt` fiction. Give the writer the paths from the design handoff. You can also start with your own designs.

## Build a playable campaign

```text
Use the campaign Bible and mission designs in Vega_Requiem to build a playable campaign in a new Vega_Requiem_Build folder. Set the TTS provider to none.
```

Start a new chat for the writer. It validates fiction, critiques a plan for each mission, and checks the authored mission with the converter and a five-path mental playtest. It then validates progression and loadouts across the campaign. Find the `.fsif` sources and converted `.fs2` missions in the campaign's `fsif/` folder, and the `.fcif` source and converted `.fc2` beside the Bible. Voice generation is opt-in. Tell the writer which provider you want recorded in the missions and whether to synthesize audio.

## Edit a standalone mission or campaign file

```text
Make a standalone copy of missions/Demo_missions/general_demo.fsif called missions/convoy_training.fsif and change its mission title to Convoy Training.
```

The editor explains the impact and asks for your approval before changing files. For substantial edits it reviews a written plan with you. After approval, it validates and converts the edited source. It also checks the parent FCIF when an edit affects campaign references or loadouts.

## Fly a runtime case

Live flight needs a working FSO installation, the supported mods, and a graphics context. Use `neuralfs-playtest doctor` or call `check_setup` to verify the installation. Windows Knossos.NET library discovery works with the default profile. Set `NEURALFS_KNOSSOS` for an explicit library or set both `NEURALFS_FSO_BINARY` and `NEURALFS_FS2_ROOT`. [Game and mod setup](../runtime-playtesting.md#configure-the-game)

### Connect the `neuralfs` MCP server

- **Editors with checked-in project configs** (Codex, Claude Code, VS Code Copilot, Cursor, Gemini CLI, OpenCode, Zoo Code): trust the workspace and enable the project's `neuralfs` MCP server when prompted.
- **Editors with user-global or UI MCP configs** (such as Antigravity `~/.gemini/config/mcp_config.json`, Windsurf `~/.codeium/windsurf/mcp_config.json`, or Cline): register the local stdio server with the NeuralFS checkout as its working directory:

```json
{
  "mcpServers": {
    "neuralfs": {
      "command": "python",
      "args": ["-m", "neuralfs_playtest", "tools", "--static-catalog"]
    }
  }
}
```

If needed, add an `"env"` block for `NEURALFS_KNOSSOS` (or `NEURALFS_FSO_BINARY` and `NEURALFS_FS2_ROOT`), or replace `"python"` with the path to your virtual environment's Python executable.

### Start a flight

The writer prepares a `NAME.playtest.yaml` scenario beside the mission. Open a **fresh interactive chat** with just the mission path, case name, and optional campaign path. Leave design documents, open mission files, and case expectations out of the pilot's context.

```text
Fly Vega_Requiem/fsif/Mission_1_1.fsif using the early-jump case.
```

For a complete campaign, give the pilot just the FCIF path and ask it to fly through the ending. The pilot uses `start_campaign` and launches from each verified briefing. Use `attach_run` to reconnect to a running campaign by its run directory name. [Campaign playthrough and resume](../runtime-playtesting.md#fly-a-complete-campaign)

The pilot flies from briefing, cockpit, and radio cues. The mission clock keeps running during tool approvals. For a timed case, allow repeated `read_observation` and `submit_objective` calls for the current pilot chat when your editor prompts, while keeping `apply_verified_repair` gated on explicit approval.

After flight, the pilot reports the outcome and first unmet expectation, if any. The report is saved under `.neuralfs-playtests/<run>/result.json`. A candidate repair is replayed in a disposable copy. Applying a verified change to your source requires your explicit approval for that edit.

## Play the finished campaign

1. Move the generated `.fs2` and `.fc2` files into your `/FSO/fsport-mediavps/data/missions/` folder.
2. If your campaign includes Fiction Viewer files (`*_story.txt`), move them into `/FSO/fsport-mediavps/data/fiction/`.
3. If you enabled voice generation, move the generated `voice/` folder into `/FSO/fsport-mediavps/data/`.
4. Launch FreeSpace Open with FreeSpace Port MediaVPs and select your campaign.
