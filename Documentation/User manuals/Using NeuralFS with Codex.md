# Using NeuralFS with Codex

Open the NeuralFS checkout in local Codex to use the `$neuralfs` skill. You can mention it explicitly or describe a FreeSpace campaign, mission edit or playtest in plain language. Codex selects the role for that task.

## Set up the checkout

From the repository root, activate a Python 3.9+ environment and install NeuralFS into it.

```sh
python -m pip install -e .
```

Start `codex` from that directory, or open the checkout root as the project in the Codex app. Make the same Python environment available to Codex for the converters and playtest server. In the CLI, `/skills` lists the repository skill. [Python environment setup](../../developer_setup.md)

## Design a campaign

```text
$neuralfs Help me design a six-mission FreeSpace Port campaign about a relief convoy following a distress beacon. I want to choose the pitch and review each stage.
```

Collaborative design is the default. Codex critiques the pitches and waits for your choice before developing the campaign Bible. You can request autonomous design to let it advance through the reviewed stages. The campaign folder holds `Campaign_Bible.txt`, mission designs grouped by act and any `*_story.txt` fiction. Give the writer the paths from the design handoff. You can also start with your own designs.

## Build a playable campaign

```text
$neuralfs Use the campaign Bible and mission designs in Vega_Requiem to build a playable campaign in a new Vega_Requiem_Codex folder. Set the TTS provider to none.
```

Start a new chat for the writer. It validates fiction, critiques a plan for each mission and checks the authored mission with the converter and a five-path mental playtest. It then validates progression and loadouts across the campaign. Find the `.fsif` sources and converted `.fs2` missions in the campaign's `fsif/` folder, and the `.fcif` source and converted `.fc2` beside the Bible. Voice generation is opt-in. Tell the writer which provider you want recorded in the missions and whether to synthesize audio.

## Edit a standalone mission or campaign file

```text
$neuralfs Make a standalone copy of missions/Demo_missions/general_demo.fsif called missions/convoy_training.fsif and change its mission title to Convoy Training.
```

The editor explains the impact and asks for your approval before changing files. For substantial edits it reviews a written plan with you. After approval, it validates and converts the edited source. It also checks the parent FCIF when an edit affects campaign references or loadouts.

## Fly a runtime case

Live flight needs a working FSO installation, the supported mods and a graphics context. Use `neuralfs-playtest doctor` or `check_setup` to verify the installation. Windows Knossos.NET library discovery works with the default profile. Set `NEURALFS_KNOSSOS` for an explicit library or set both `NEURALFS_FSO_BINARY` and `NEURALFS_FS2_ROOT`. Trust the checkout in Codex so its project MCP configuration can start the local `neuralfs` server. In the CLI, `/mcp` shows the connected tools. [Game and mod setup](../runtime-playtesting.md#configure-the-game)

The writer prepares a `NAME.playtest.yaml` scenario beside the mission. Open a **fresh interactive chat** with just the mission path, case name and optional campaign path. Leave design documents, open mission files and case expectations out of the pilot's context.

```text
$neuralfs Fly Vega_Requiem/fsif/Mission_1_1.fsif using the early-jump case.
```

For a complete campaign, give the pilot just the FCIF path and ask it to fly through the ending. The pilot uses `start_campaign` and launches from each verified briefing. Use `attach_run` to reconnect to a running campaign by its run directory name. [Campaign playthrough and resume](../runtime-playtesting.md#fly-a-complete-campaign)

The pilot flies from briefing, cockpit and radio cues. The mission clock keeps running during tool approvals. For a timed case you can allow repeated `read_observation` and `submit_objective` calls for the current pilot chat when Codex prompts.

After flight the pilot reports the outcome and first unmet expectation, if any. The report is saved under `.neuralfs-playtests/<run>/result.json`. A candidate repair is replayed in a disposable copy. Applying a verified change to your source requires your approval for that edit.
