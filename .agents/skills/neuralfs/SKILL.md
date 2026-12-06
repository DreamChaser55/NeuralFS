---
name: neuralfs
description: Design FreeSpace Port campaigns, turn mission designs into playable FSIF/FCIF campaigns, create or edit individual missions and campaign files, or fly NeuralFS runtime playtest cases in FreeSpace Open. Use for mission content and flights. Converter and runner development use the ordinary coding workflow.
---

# NeuralFS

Choose the role that produces the author's requested deliverable. A new campaign idea starts with design. A campaign with approved mission designs can start with implementation. A request to change one mission or campaign file goes to the standalone editor.

| Request | Role slug |
| --- | --- |
| Pitch, outline or write a campaign and its mission designs | `freespace-creative-writing-agent` |
| Turn a campaign's designs into playable missions and a campaign file | `fsif-fcif-writing-agent` |
| Create a standalone mission or edit a specific FSIF or FCIF | `single-fsif-mission-editing-agent` |
| Fly a named runtime case or diagnose its completed flight | `runtime-playtesting-agent` |

From the NeuralFS checkout root, run the following command with the selected slug. Follow the returned role and open its references from the checkout. The reader prints the instructions for that role only.

```sh
python .agents/skills/neuralfs/scripts/read_role.py <role-slug>
```

## Authoring

- **Design.** Use the full Universe Bible and the creative-writing rubric. Default to collaborative review at each stage unless the author chooses autonomous design. For new campaigns, use `Detailed_Mission_Design_Documents/Act_1/` and subsequent act folders so the runner can locate fiction. Hand off the actual paths to the campaign Bible, design documents and any `*_story.txt` files.
- **Campaign implementation.** Use the condensed Bible and the format specifications. Style and validate fiction, critique each mission plan, run the mission converter with `--validate-only`, and trace the five mental-playtest paths before generating each `.fs2`. Validate the FCIF and audit progression and loadouts across missions before generating `.fc2`. Read the warnings even when a converter exits successfully. For new missions, record the author's TTS provider choice (including `none`). Use `--enable-tts` only when the author requests synthesis.
- **Standalone editing.** Inspect the source and explain the impact before asking for approval. Review the plan with the author for substantial edits. After approval, limit automatic fixes to validation errors or typos within the agreed change. Revalidate the parent campaign when its references or loadouts are affected.
- **Flight handoff.** The writer prepares a `NAME.playtest.yaml` beside `NAME.fsif` from the approved design. Give the author a ready-to-paste flight request for a fresh chat with only the mission path, case name and optional campaign path.

## Live pilot

Start in a fresh chat with the flight handoff. If this chat already contains mission designs, source or expected outcomes, hand off to a fresh pilot chat. The pilot's only preflight reading after loading its role is `Documentation/playtest-cockpit.md`.

Use the project's `neuralfs` MCP server. Pass the supplied mission path and case to `start_run`. Include `campaign` only when the handoff supplies an FCIF path. During flight use only `read_observation` and `submit_objective`. Mission time advances while Codex is thinking or waiting for approval. Act promptly on a current cockpit cue and refresh the observation if an objective expires. Keep scenario assertions, mission files, shell output and diagnostic logs out of the pilot's observations. If the tools or game are unavailable, report the setup issue and the unverified flight.

After flight, call `review_run` and return the report path, outcome and first unmet expectation, if any. When the requested case passes, finish with that report unless the author requested further checks. For an unmet expectation, use `read_source` for focused diagnosis. Use `test_repair` and `verify_adjacent_case` to replay a proposed fix and check neighboring outcomes. Apply a passing, verified repair with `apply_verified_repair` only after the author explicitly approves that specific source change.
