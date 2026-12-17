# NeuralFS: FSIF & FCIF Documentation Home

This is the index for all available documentation on FSIF, FCIF, FSO, and the converters.

## Where to Begin

Follow the [project quickstart](../README.md#quickstart) to convert the three [standalone demo missions](#demo-missions-fsif-feature-showcases) and the [demo campaign](#demo-campaign-fcif-feature-showcase). To try a flight in FreeSpace Open, set up the [Nebula Patrol scenario](runtime-playtesting.md#nebula-patrol-example).

## Developer Setup and Tests

[Python setup and test commands](../developer_setup.md)

## AI Agent Workflow & Self-Criticism

- [Runtime playtesting setup and replay](runtime-playtesting.md)
- [Scenario authoring format](runtime-playtesting.md#author-a-scenario)
- [Cockpit controls and receipts](playtest-cockpit.md)
- [Authoring review rubrics and playtest checks](agent-self-criticism-guide.md)

## FSIF Core Docs

- [FSIF specification](fsif/specification.md)
- [FSIF authoring guide](fsif/authoring-guide.md)
- [FSIF version and migration](fsif/migration-guide.md)

## FSIF Converter Docs

- [FSIF converter README](../FSIF_to_FS2_Converter/README.md)
- [FSIF converter CLI](fsif/converter/cli.md)
- [FS2 output and validation details](fsif/converter/implementation_details.md)

## FCIF Core Docs

[FCIF specification](fcif/specification.md)

## FCIF Converter Docs

- [FCIF converter README](../FCIF_to_FC2_Converter/README.md)
- [FCIF converter CLI](fcif/converter/cli.md)
- [FC2 output and campaign formulas](fcif/converter/implementation_details.md)

## Fiction Viewer Validator Docs

[Fiction Viewer Validator README](../Fiction_Viewer_Validator/README.md)

## Parsers and Generators Docs

[Data generation and ship metadata](../common/parsers_and_generators/parsers_and_generators.md)

## References

- [FSO token reference](<FSO and fs2 format/FSO_Tokens_Reference.md>)
- [SEXP operators by category](<FSO SEXPs/INDEX.md>)
- [FS2 file format](<FSO and fs2 format/FS2-File-Format-Analysis.md>)
- [Spacecraft classes](<FSO and fs2 format/spacecraft-classes.md>)
- [Ship bounding boxes](<FSO and fs2 format/ship_bounding_boxes.md>)
- [Ship subsystem names](<FSO and fs2 format/Ship subsystems/>)
- [Ship dock points](<FSO and fs2 format/ship-dockpoint-names.md>)
- [Fighter and bomber hardpoints](<FSO and fs2 format/fighter_bomber_hardpoints.md>)
- [Text styling guide](<FSO and fs2 format/text_styling_guide.txt>)

## User Manuals (for humans)

- [Using NeuralFS with Agent Skills](<User manuals/Using NeuralFS with Agent Skills.md>)
- [Using NeuralFS with VS Code](<User manuals/Using NeuralFS with VS Code.md>)
- [Using NeuralFS with OpenCode](<User manuals/Using NeuralFS with OpenCode.md>)

## Voice Names

- [Google TTS male voices](<Google TTS/male_voices.txt>)
- [Google TTS female voices](<Google TTS/female_voices.txt>)
- [ElevenLabs TTS voices](<ElevenLabs TTS/voices.txt>)
- [Inworld TTS voices](<Inworld TTS/voices.txt>)

## Demo Missions (FSIF feature showcases)

- [General demo](../missions/Demo_missions/general_demo.fsif)
- [Nebula demo](../missions/Demo_missions/nebula_demo.fsif)
- [Subspace demo](../missions/Demo_missions/subspace_demo.fsif)

## Demo Campaign (FCIF feature showcase)

The [FCIF feature showcase](../campaigns/Demo_campaigns/campaign_demo.fcif) pairs each of the four advance conditions with a [mission source](../campaigns/Demo_campaigns/fsif/). The last two entries are placeholders, so the campaign is an authoring reference only.
