# FSIF and FCIF authoring reference

Use the [condensed FreeSpace Universe Bible](<../../../../Freespace Bibles/FS_Universe_Bible_Condensed.txt>) for lore. Before authoring or editing, read the relevant parts of the schema, CLI, and references below. Use Part B of the self-criticism guide for the applicable gates and Part C for targeted anti-pattern and runtime checks.

- **FSIF.** [Mission specification](../../../../Documentation/fsif/specification.md), [authoring guide](../../../../Documentation/fsif/authoring-guide.md), [mission converter CLI](../../../../Documentation/fsif/converter/cli.md).
- **FCIF.** [Campaign specification](../../../../Documentation/fcif/specification.md), [campaign converter CLI](../../../../Documentation/fcif/converter/cli.md).
- **FSO logic.** Verify token spellings, exact SEXP signatures, and ship/wing applicability. [Token reference](<../../../../Documentation/FSO and fs2 format/FSO_Tokens_Reference.md>), [SEXP index and operator docs](<../../../../Documentation/FSO SEXPs/INDEX.md>).
- **Fiction.** For `<mission_basename>_story.txt`, consult the styling and validator guides when writing or validating tags. [Text styling](<../../../../Documentation/FSO and fs2 format/text_styling_guide.txt>), [Fiction Viewer Validator](../../../../Fiction_Viewer_Validator/README.md).
- **Examples and setup.** Consult these when you need a worked example, installation help, or another reference. [FSIF demo](../../../../missions/Demo_missions/general_demo.fsif), [FCIF demo](../../../../campaigns/Demo_campaigns/campaign_demo.fcif), [project README](../../../../README.md), [documentation index](../../../../Documentation/index.md), [FSIF converter README](../../../../FSIF_to_FS2_Converter/README.md), [FCIF converter README](../../../../FCIF_to_FC2_Converter/README.md).

## Plan and campaign contents

For a written plan, record source and output paths, metadata and environment, player setup and loadout, ships, wings, waypoints, jump nodes, and reinforcements. Describe Command and Mission Briefings, messages, the debriefing truth table including AWOL, mission flow, event/goal and SEXP strategy with the operator references to consult, campaign advance conditions and unlocks as applicable, and risks and mitigations. Use the reviewed plan as the implementation checklist.

For new FCIF, derive the campaign name and description from the Bible. List mission filenames in order, derive starting loadout from the Bible and early missions, and define the relevant advance conditions. Use `allow-ship` and `allow-weapon` to grant later ships and weapons before they are needed. Check first-sortie loadouts and guaranteed advance-path unlocks when editing affected campaign data.

## Validation and conversion

Run the relevant command from the checkout root during iteration.

```text
python FSIF_to_FS2_Converter/fsif_to_fs2.py PATH.fsif --validate-only
python FCIF_to_FC2_Converter/fcif_to_fc2.py PATH.fcif --validate-only
```

Read diagnostics even on a successful exit. Fix all errors and resolve warnings. For a deliberate FSIF warning that the applicable gate permits, record the mission-design rationale. Include Insane-difficulty fairness in the spatial, timing, visual, and balance playtest. After the applicable audit passes, run the converter without `--validate-only` to generate `.fs2` or `.fc2`. Use authored source and converter diagnostics to resolve conversion issues. Reserve generated-file inspection for focused post-flight diagnosis.

## TTS

Before authoring a new mission, ask which provider to record if the author has yet to say. Set `audio.tts_provider` to the author's choice of `google`, `elevenlabs`, `inworld`, or `none`. Use `none` for unvoiced missions. Read only the selected provider's voice catalog, use its voice names, and keep the provider and recurring cast consistent across the campaign. Pass `--enable-tts` only if the author asks for synthesis. [Google male voices](<../../../../Documentation/Google TTS/male_voices.txt>), [Google female voices](<../../../../Documentation/Google TTS/female_voices.txt>), [ElevenLabs voices](<../../../../Documentation/ElevenLabs TTS/voices.txt>), [Inworld voices](<../../../../Documentation/Inworld TTS/voices.txt>).

## Runtime handoff

Give the author a ready-to-paste request for a fresh pilot chat with only the mission path, case name, and optional FCIF path. For a full campaign request, give only the FCIF path. Keep designs, source excerpts, and results expected by the verifier out of the handoff.
