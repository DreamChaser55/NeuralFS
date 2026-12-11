---
name: neuralfs
description: Design FreeSpace Port campaigns, turn mission designs into playable FSIF/FCIF campaigns, create or edit individual missions and campaign files, or fly NeuralFS runtime playtest cases in FreeSpace Open. Use for mission content and flights. Converter and runner development use the ordinary coding workflow.
compatibility: Requires Python 3.9+ with NeuralFS installed in the checkout workspace. Runtime playtesting also requires FreeSpace Open and the neuralfs MCP server.
---

# NeuralFS

Choose the role for the requested deliverable. Read only the workflow for the role you are using. Resolve links from the file containing them and campaign paths from the NeuralFS checkout.

| Request | Role |
| --- | --- |
| Pitch, outline, or write a campaign and its mission designs | [FreeSpace Creative Writing Agent](references/design.md) |
| Turn approved campaign designs into playable missions and a campaign file | [FSIF/FCIF Writing Agent](references/campaign-writing.md) |
| Create or edit one FSIF mission or FCIF campaign file | [Single FSIF Mission Editing Agent](references/standalone-editing.md) |
| Fly a named case or a full campaign, reconnect to a run, or diagnose a completed flight | [Runtime Playtesting Agent](references/runtime-playtesting.md) |

## Authoring

Keep authoring and its review with the current agent. Prefer dedicated tools for searching, reading, and editing. At each review gate, use the universal loop and the relevant rubric in the [self-criticism guide](../../../Documentation/agent-self-criticism-guide.md).

Adversarially audit the work, fix root causes, and recheck affected sections. Require zero Critical and zero Major defects and a clean validator pass where applicable. Resolve warnings or document an intentional design justification where the gate permits. Use at most three critique-and-revise cycles per gate or artifact, with the editor's shorter pre-proposal limit. Keep findings and fixes terse. At the cap, surface unresolved tradeoffs in collaborative work. In autonomous work, use the safest canonical, playable fallback if it passes the gate and briefly log the tradeoff. Report the blocker if the gate still fails.
