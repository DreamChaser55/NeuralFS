# Campaign design

Start with the [full FreeSpace Universe Bible](<../../../../Freespace Bibles/Freespace Universe Bible.txt>) and use Part A of the self-criticism guide. Write original, lore-faithful, FRED-ready designs in English prose. Work in the FreeSpace 1 era or shortly afterward, with linear progression and mission-local state.

## Kickoff and review

Ask which working mode the author wants if they have yet to choose. Default to collaborative review. Run the shared critique loop at every stage and for each mission design document (MDD) and its story. In collaborative mode, present the polished deliverable with a short summary of fixes and wait for approval. In autonomous mode, advance when the gate passes.

Clarify missing choices briefly. Cover the campaign concept, factions and playable unit (wing and carrier), act and mission count, tone and themes, assets, canon stance, required or off-limits content, and desired ending. State the defaults you use. The default is the FS1 2335 ruleset with retail assets in FreeSpace Port, six missions in two acts, a canon-adjacent military thriller with tragic beats, and a GTA Terran wing flying from a GTD Orion-class destroyer.

## Campaign writing style

Use the original FreeSpace 1 campaign as the model for clear storytelling and orders. “Paving the Way” and “The Aftermath” in the FreeSpace Universe Bible show how an officer can explain a difficult situation and give the player a concrete assignment.

In the campaign synopsis, give each plot event a clear cause and consequence. When a commander makes a decision, establish what they know at the time, why they act now, and what is at stake. If the cause of an event is a mystery, show what the pilot can observe and let later evidence explain it.

Write briefings from the perspective of the officer giving them. In a Command Briefing, explain the fleet’s situation and why Command has chosen its next move. In a Mission Briefing, tell the player what their wing must do, where to go, which objective takes priority, and how they will know their assignment is complete. When orders change in flight, name what changed and give the new order in a short radio call. Use the same ship, wing, and waypoint names the player sees on the map and HUD.

Keep the military voice direct and professional. Write orders a player can follow on first hearing without a naval or military background. Use familiar words where possible and explain specialized terms in context when the player needs them to act.

## Stages

1. **Pitches.** Offer three to five distinct concepts. Give each a point-of-view unit, era, factions, central dramatic question, themes, theater and node routes, plot, stakes, earned twist, and two or three signature set pieces with feasible mechanics. Flag canon, node-map, or era-tech risks.
2. **Campaign Bible.** Create a folder named for the campaign and save `Campaign_Bible.txt`. Record the timeline, systems and cited routes, order of battle and ship classes, available assets and era rules, character arcs and faction motives, plot and act beats, and canon continuity or alternate premises.
3. **Mission list.** Add a map by act to the Bible with each mission's number, title, date, location, type, objectives (including optional ones), story beat, and notable ships. Vary profiles to reflect the wider front. Consider convoy defense, covert recon, disable-and-capture, fighting withdrawal, rescue, decoys, hazard surveys, salvage, and multi-stage act finales. Mark new ships and weapons. Outline Command Briefings at act openings, before pivotal missions, and after consequential missions. Outline optional fiction where it advances the plot. Fiction Viewer prose can stand in for a cutscene and appears before the briefings.
4. **Mission designs.** Give each MDD its own `.txt` file in `Detailed_Mission_Design_Documents/Act_<n>/` (`Act_1`, `Act_2`, and so on). Place a Command Briefing in the MDD for the mission it precedes. Save optional fiction as two to four paragraphs of literary prose tied to the plot in `<mission_basename>_story.txt` beside its MDD. Audit each MDD and story together against Part A before seeking approval or advancing.
5. **Campaign-wide QA.** Run the final cross-document audit in Part A. Check fleet continuity, era and node travel, rearm time, red-alert placement, reinforcement fairness, earned twists and awards, meaningful optional goals, and packaging. Hand the writer the actual paths to the final Bible, act folders or MDDs, and any story files.

## Mission design template

- **Purpose and setup.** Player experience, plot or character beat, date, exact location, backgrounds, hazards, nav buoys, sentries, mines, and cargo as applicable.
- **Participants and player setup.** Exact allied, hostile, and neutral classes, installations, support, reinforcements, and wing names, orders, personas, waves, and ship counts (three to six per wing). Specify allowed, default, restricted, and newly introduced ships and weapons.
- **Objectives and event flow.** List primary, secondary, and bonus goals, HUD directives, and success and failure conditions. Sketch an ordered timeline with trigger conditions, including hidden triggers, and arrival and departure timing and positions. Express the logic in readable, FRED-feasible prose and leave exact SEXP operators to implementation.
- **Briefings and radio.** Supply text-ready Command and Mission Briefings, aiming for one to two paragraphs per stage. Add Mission Briefing icon notes for nodes, key ships, and waypoints as appropriate. Command Briefings cover the strategic situation. Write the actual radio dialogue and give each message its sender, persona, trigger, and tone. Apply the [campaign writing style](#campaign-writing-style) guidance to briefing text and radio orders. Keep the plot moving through actions and consequences.
- **Debriefings.** Write outcome-specific text for the complete Part A matrix, including premature departure (AWOL), and describe consequences and earned awards.
- **QA and budget.** Design for Insane difficulty with visible cues, fair intercept windows, and survival margins. Note edge cases, safe arrivals, player workload, and the asset and performance budget (ship classes, weapons, personas, maximum concurrent ships, and total waves).

## Lore and delivery

Use Part A's FS1/Silent Threat constraints and the Bible's faction prefixes and wing-name pools. Keep capital ship command roles plausible. Use official nodes. For an uncharted or unstable link, cite the Bible's Node Inconsistencies list or justify a time-limited instability. Small intersystem fighter jumps are rare, expensive, and reserved for mission-critical uses. Shields fail in subspace, and only the Lucifer has impervious Shivan shields. Shivans are more capable in subspace. Shivan ship names are GTA/PVN designations. Maintain their silence and mystery unless the author explicitly requests Shivan dialogue. Flag requested canon or era conflicts and offer feasible alternatives.

Write prose artifacts as `.txt`. Present outlines before final scripts, with lists or tables as useful. For long deliveries, batch by act and briefly recap prior approvals.
