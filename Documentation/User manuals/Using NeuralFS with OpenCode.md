# Using NeuralFS with OpenCode

This guide will walk you through the campaign creation process with NeuralFS using the OpenCode agentic AI engine.

## Phase 1: Creative Writing
1. Open your terminal and navigate to the NeuralFS folder.
2. Start an OpenCode session by running `opencode`. OpenCode will automatically load the four AI agent definitions (defined in `opencode.json`).
3. Use the **Tab** key to switch to the "Freespace Creative Writing Agent".
4. Tell the agent about your campaign concept. The agent will ask how you would like to collaborate: choose `Collaborative mode` (the agent self-critiques and polishes each stage before pausing for your approval, which is the default) or `Autonomous mode` (the agent runs the full self-criticism loop at each gate until zero Critical/Major defects remain and proceeds automatically).
5. Send the prompt and wait until the FreeSpace Creative Writing Agent finishes its work. When it is done, there should be a new folder named after your campaign, containing the Campaign Bible and another folder with detailed mission design documents in natural language. If there is any fiction viewer content, it will be in separate text files in the same folder, using the naming pattern `missionname_story.txt`.

Note: Using AI for this phase is optional. If you prefer to write your own Campaign Bible and mission design documents, you can skip this phase and proceed to the next one.

## Phase 2: FSIF and FCIF Writing and Converting
1. Start a new OpenCode session to clear the context window. Use the **Tab** key to switch to the "FSIF+FCIF Writing Agent".
2. Reference the campaign folder created by the creative writing agent using an `@` mention and ask the agent to write the FSIF and FCIF files based on the existing documents.
3. Send the prompt and wait until the agent finishes its work. For each mission, it plans, self-critiques the plan, writes `.fsif`, runs `--validate-only` plus a 5-path mental playtest, converts to `.fs2`, and cleans up the transient plan file; after all missions convert, it writes and cross-audits the `.fcif` campaign file. When it is done, there should be:
   - A new `/fsif/` folder inside your campaign folder, containing the `.fsif` files and converted `.fs2` files for all the missions.
   - A `.fcif` campaign definition file and a converted `.fc2` campaign file inside your campaign folder.

Note: You can optionally do a final conversion pass using the GUI converter with voice generation enabled.

## Alternative Workflow: Editing Single Missions
If you want to edit an existing FSIF mission or create a single standalone mission without going through the full campaign creation process:
1. Start a new OpenCode session. Use the **Tab** key to switch to the "Single FSIF Mission Editing Agent".
2. Provide your instructions (e.g. what mission to edit and how, or the details for a new mission). If you have reference documents or notes, you can point the agent to them using the `@` mention feature.
3. Send the prompt and wait until the agent finishes its work. It will write the FSIF file and run it through the converter to validate it and convert it to `.fs2`.

## Runtime playtesting

Use the Runtime Playtesting Agent to fly a generated mission in FreeSpace Open. Activate the project Python environment and configure the local game installation before opening the editor. Start a fresh playtester chat with the FSIF path, scenario name and optional FCIF campaign path. The local NeuralFS MCP server supplies the flight tools. After the run the agent can review the trace, test a scoped repair in a disposable copy and present the before/after reports. [Setup, cases and replay](../runtime-playtesting.md)

## Phase 3: Final Steps
1. Move the `.fs2` and `.fc2` files into your `/FSO/fsport-mediavps/data/missions/` folder.
2. If there are any fiction viewer files created by the first agent (located alongside the mission design documents, named as `missionname_story.txt`), move them into your `/FSO/fsport-mediavps/data/fiction/` folder.
3. If you enabled voice generation, move the created `voice` folder to `/FSO/fsport-mediavps/data/`.
4. You can now play the campaign.
