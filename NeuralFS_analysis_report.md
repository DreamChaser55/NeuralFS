# NeuralFS project review

Reviewed on 17 December 2026 against `43aea5e0611d87bd924a678736ad6d3535155e93` on `main`. This report tracks remaining findings. Measurements, test results and line references describe that review revision. All reproductions used disposable output or test directories.

## Decisions for maintainers

The first changes I would ship are duplicate-key detection, protection against cross-mission voice collisions, and a repair gate that checks the promised evidence. Each addresses a case in which a successful operation can leave the author with the wrong result. The smallest immediate fix is updating two stale native test parameters. The largest context saving is to change which files the editor attaches to a small edit.

**Test results.** All 1,262 tests that ran in the default suite passed. Of 14 opt-in native tests, 12 passed and two failed before launch. Both missions passed separately with the current scenario name. All 33 example inputs converted or validated successfully. A local loader experiment reduced median validation time for 24 missions by about 49%. A smaller reference set cut the measured initial reference text for a localized edit by about 77% before task-specific reads.

[Findings](#findings-by-impact) · [Code and performance](#code-organization-maintainability-and-cost) · [Comments and names](#comments-docstrings-and-naming) · [Documentation](#documentation-corrections) · [Agent prompts](#agent-prompts-and-context-cost) · [Verification](#verification-and-limits) · [Suggested sequence](#suggested-sequence)

| Priority | What an author would notice | Evidence | First change |
| --- | --- | --- | --- |
| [High · 1](#1-duplicate-yaml-keys-silently-discard-authored-data) | An unintended edit can silently change progression, wing size or formulas | Reproduced in FSIF and FCIF | Reject duplicate keys before constructing a mapping |
| [High · 2](#2-voice-filenames-can-bind-multiple-missions-to-different-dialogue) | The wrong dialogue can play across multiple missions in `keep` or `overwrite` mode | 33 conflicting names across two campaign folders | Scope filenames to the mission and detect conflicting identities before synthesis |
| [High · 3](#3-the-repair-tool-and-the-pilots-verification-promise-diverge) | A verified repair can be applied on less evidence than the pilot workflow requires | Reproduced with disposable files | Require the baseline case and the promised neighboring check, and recheck relevant inputs |
| [High · 4](#4-skill-cleanup-can-remove-a-modified-copy) | Removing a copied skill can also delete unrelated work | Code inspection, no removal performed | Refuse removal of a modified or unrecognized directory by default |
| [High · 13](#13-player-start-and-selection-pools-accept-non-player-classes) | A player can be assigned a class the profile marks as unplayable | Reproduced with a navigation buoy | Check player-specific class metadata and establish profile exceptions |
| [Medium · 5](#5-scenario-assertions-need-stronger-preflight-checks) | An invalid scenario can pass trivially or break evaluation after a flight | Reproduced with synthetic cases | Validate assertions and optional conditions before launching |
| [Medium · 6](#6-the-native-test-matrix-points-to-two-removed-cases) | Two native tests cannot reach the engine | Reproduced using the installed profile | Update the case references and test all references offline |
| [Medium · 10](#10-structured-reports-can-omit-important-information-or-overwrite-one-another) | Authoring diagnostics disagree with the output or omit source locations | Reproduced on modified demos and measured across examples | Normalize once, report all corrections and carry YAML paths through validation |

**Reading guide.** The findings below give the affected code, evidence, and a suggested regression test. “Reproduced” means I observed the behavior locally. Code inspection identifies a path worth fixing or testing, without claiming an engine failure. Proposals are design choices for maintainers. The review concerns engineering and documentation. It does not certify narrative continuity, every engine operator, or every possible flight.

## What already works well

- The [README](README.md) provides commands that exercise real mission and campaign files, and clearly identifies the two unplayable demo slots. The four real FCIF demo sources, two longer campaigns and native fixtures are useful regression material.
- [The shared output helper](common/utils.py#L51) uses a sibling temporary file and replacement. The converters guard the source against an identical destination. Keep the tests for aliases, partial writes and Windows retries. Retain the separation between validation and paid synthesis.
- [The S-expression parser](common/sexp.py#L59) retains quoted atoms and source offsets. A per-validation cache, typed argument checks, bounded condition expansion and a bounded debrief analysis are all justified by the problem. Keep the distinction between an unknown outcome and a proven false condition.
- [Campaign analysis](FCIF_to_FC2_Converter/campaign_unlocks.py#L125) distinguishes guaranteed, conditional and unreachable grants. [Runtime verification](neuralfs_playtest/campaign.py#L169) checks actual FCIF advancement separately from primary goals. Preserve that distinction for failure gates and campaigns that intentionally advance on partial success.
- The [runtime protocol](neuralfs_playtest/protocol.py#L132) separates player-visible observations from verifier evidence and handles partial JSONL writes. The [pilot](neuralfs_playtest/pilot.lua#L1114) avoids evaluating unrecognized debrief expressions. Preserve the fresh-chat boundary, receipt checks, checkpoint hashes and disposable candidates.

## Findings by impact

### 1. Duplicate YAML keys silently discard authored data

**High · Reproduced.** [FSIF loading](FSIF_to_FS2_Converter/validate_sexp_scalar_styles.py#L17) builds a plain safe-loader document, [FCIF loading](FCIF_to_FC2_Converter/fcif_to_fc2.py#L269) calls `yaml.safe_load`, and [single-case loading](neuralfs_playtest/runner.py#L52) does likewise. Pydantic sees the last value after the earlier value has disappeared. FSIF 1.1 has local checks for duplicates under `conditions` and for repeated extension sections. [Route snapshots](neuralfs_playtest/route.py#L17) already have a stricter loader. The same sidecar can therefore receive different treatment depending on how it is launched.

- In a copy of `nebula_demo.fsif`, adding a second `count: 2` immediately after Alpha's `count: 4` generated two members with zero findings. Putting an invalid first `formula` immediately before the valid one in `MissionStart` also passed.
- A minimal FCIF with successive `success_goal: Mandatory` and `success_goal: null` in one slot loaded with all four gates unset. It passed validation with warnings, even with no mission source. [Formula generation](FCIF_to_FC2_Converter/fcif_to_fc2.py#L347) then advances unconditionally.
- [Style lookup](FSIF_to_FS2_Converter/validate_sexp_scalar_styles.py#L30) searches in reverse, whereas [location lookup](FSIF_to_FS2_Converter/validator/diagnostics.py#L31) uses the first match. A finding can point at a discarded value.

**Fix and test.** Put a small safe loader in `common` and reuse it for both formats, single cases and routes. Report the key and both line numbers before construction. Decide how explicit YAML merge overrides should behave and test that separately from accidental repeated keys. Retain the composed node for style checks. Add the above cases and a duplicate scenario check to the non-native suite. Assert nonzero exit and unchanged pre-existing output.

### 2. Voice filenames can bind multiple missions to different dialogue

**High · Reproduced offline.** [VoiceManager](FSIF_to_FS2_Converter/voice_manager.py#L55) distinguishes section, speaker, style and text within one invocation. A message's filename comes from its name, and a stage's filename comes from truncated text. Each mission begins with a fresh reservation table. The on-disk lookup stores names, without the prior speaker or transcript. [Folder conversion](FSIF_to_FS2_Converter/fsif_converter_gui.py#L335) invokes the converter once per file with a shared `voice` directory. [Synthesis](FSIF_to_FS2_Converter/tts_provider_base.py#L263) skips an existing destination in `keep` mode.

I grouped the assigned names by section and filename within each campaign, counting a conflict only when the spoken text differed. There were **19** in `Ships_in_Company/fsif` and **14** in `Vega_Requiem/fsif`. For example, [mission 1](Vega_Requiem/fsif/Mission_1_1.fsif#L377) and [mission 2](Vega_Requiem/fsif/Mission_1_2.fsif#L571) both use `Msg1`. Schedar and Laomedeia deliver different lines. Both map to `voice/special/msg1.wav` in `keep` and `overwrite`. The earlier audio would be reused or replaced. With a placeholder for the first file present, `unique` chose `msg1_1.wav` for the second.

**Immediate guidance.** Use the default `unique` for a real multi-mission build. It avoids existing names, although repeated builds can accumulate suffixed files. Previewing a folder without writing WAVs cannot reserve names across processes.

**Fix and test.** Use a short mission prefix and a stable short suffix derived from section, provider, model, voice, style and spoken text within the existing filename budget. Alternatively, keep the current naming contract and preflight a folder-wide map that rejects conflicting reuse. Explain what happens to existing voice packs before changing the scheme. Use two missions with the same message name, different dialogue and a mock provider. Assert each emitted FS2 still resolves to its own line after both conversions and a rerun. Cover identical lines, long stems, changed providers and case variants. Never require real API calls for this test.

### 3. The repair tool and the pilot's verification promise diverge

**High · Reproduced with a synthetic report.** The [runtime skill](.agents/skills/neuralfs/references/runtime-playtesting.md) tells the pilot to apply a specific authorized edit only after the trial and adjacent check pass. [Tool availability](neuralfs_playtest/tools.py#L169) offers apply for any completed trial. [The apply operation](neuralfs_playtest/tools.py#L464) checks `authorized is True`, a nonempty run dictionary, all recorded statuses and two file digests. Calling `apply_verified_repair` with explicit authorization and only one synthetic passing run replaced the disposable source with the candidate. No adjacent run was recorded. `verify_adjacent_case` accepts the baseline case again, and [assigning by case name](neuralfs_playtest/tools.py#L334) replaces the earlier run record. A live full-campaign trial without a scripted route does not even offer the adjacent-case tool.

[Candidate launch](neuralfs_playtest/tools.py#L267) verifies the broader baseline before flight. If a sibling mission or campaign changes after the last trial, apply only rechecks the target and candidate. The earlier verdict can be stale. This is a consistency defect in the authoring workflow. The explicit authorization check is present and should stay.

**Fix and test.** Record the baseline case and distinct adjacent case explicitly. Offer and accept apply only once both results refer to the current candidate and pass. Share the baseline revision check between launch and apply. Define an explicit review path for a campaign without an adjacent case, and keep it review-only until the author and workflow have a way to resolve the gap. Extend [the repair test](tests/test_runtime_playtest.py#L637) with baseline-only, repeated-same-case, changed sibling, failed adjacent and revoked authorization cases. Confirm unchanged source bytes for every rejected application.

### 4. Skill cleanup can remove a modified copy

**High · Code inspection.** [`looks_like_neuralfs_copy`](scripts/link_skill.py#L59) accepts any directory whose `SKILL.md` contains the text `name: neuralfs` in the first 512 characters. [Removal](scripts/link_skill.py#L126) treats it as safe and [recursively removes the directory](scripts/link_skill.py#L47), including user additions or edits. The canonical overlap check and different handling for links are valuable, but the substring test does not establish ownership. This matters for the documented `--copy`, `--dest` and `--remove` combination.

**Fix and test.** For a physical copy, compare its relative file set and bytes with the canonical tree, or write a small manifest at copy time if older clean copies must remain removable. Refuse default removal on unexpected files, changed bytes or unrecognized copies. Keep explicit force separate. Use temporary folders to test an extra note, an edited reference, a similarly named skill, an unchanged copy and a junction. I did not remove a user directory.

### 5. Scenario assertions need stronger preflight checks

**Medium · Reproduced with synthetic inputs.** [`load_policy`](neuralfs_playtest/runner.py#L315) validates `after`, `expect` or `forbid` and the time window. It skips `unless_seen`. A string such as `unless_seen: yes-please` passes setup, then [`evaluate`](neuralfs_playtest/protocol.py#L491) calls `matches` on the string if there is an earlier row. I observed `AttributeError` from `.items()`. The [runner exception list](neuralfs_playtest/runner.py#L735) does not handle this, and route reconciliation can also invoke evaluation during finalization.

[`validate_condition` and `matches`](neuralfs_playtest/protocol.py#L75) also accept an empty mapping. `expect: {}` passed using only the precondition record. An absent field compares equal to a requested null value. A misspelled field under `forbid` can make the negative check vacuously pass when the window closes.

**Fix and test.** Validate every supplied condition, including `unless_seen`, before starting the process. Require a nonempty assertion pattern and distinguish a missing field from a present JSON null. Retain unconditional rule triggers if intended. Document that the `after` row is included in the window. Test malformed exclusions, missing versus explicit null, a zero-second window, empty patterns and an uninspected stage. Use synthetic traces so these cases stay in the default suite.

### 6. The native test matrix points to two removed cases

**Medium · Reproduced.** [The opt-in parameter table](tests/test_runtime_playtest.py#L786) requests `cover-the-lift` for `sic_1_1` and `cover-the-rescue` for `sic_1_3`. Both stop with “Unknown playtest case” before a sortie. The corresponding sidecars now provide `early-jump` and `on-station`. The latter covers [the transfer](Ships_in_Company/fsif/sic_1_1.playtest.yaml#L50) and [the rescue](Ships_in_Company/fsif/sic_1_3.playtest.yaml#L38), and the [campaign manifest](Ships_in_Company/Ships_in_Company.playtest.yaml#L9) selects it for both.

**Fix and test.** Use `on-station` for those two parameters if the current transfer and rescue assertions are the intended coverage. I reran both missions with the same native test helper and only the case name changed. Both passed in FSO. The checked-in suite still contains the two failing parameters. Keep the pairings in a single test constant and add an ordinary parametrized test that resolves every named scenario and runs `load_policy` without FSO. The existing route snapshot test checks the manifest, while these two names are independent literals.

### 7. Normalize typed values before using them to derive other fields

**Medium · Reproduced.** [The loader](FSIF_to_FS2_Converter/mission_loader.py#L28) uses Pydantic's field set for null handling and aliases, then returns the original scalar. [Nebula flag injection](FSIF_to_FS2_Converter/mission_loader.py#L240) tests the truthiness of the raw `enabled` value. A nonempty string `"false"` is truthy there. The runtime model subsequently converts it to Boolean false. In both FSIF versions the modified Nebula Patrol demo emitted `+Flags: 4` with no nebula block. Unquoted `false` emitted `+Flags: 0`. Both conversions succeeded. Supplying `fullneb` manually with a disabled nebula also produces inconsistent output.

**Fix and test.** Derive the flag from the validated Boolean, and diagnose or normalize contradictory manual flags. Decide whether coercible strings remain supported. If changing the generic helper, test aliases, omitted versus explicit null, shallow template replacement, author-supplied icon fields and matrix expansions before replacing raw values wholesale. Start with the narrow fix. Test both YAML spellings, `null`, disabled with an explicit flag, and enabled with the bitmap override.

### 8. Invalid or misleading ship data survives too long

| Finding | Evidence | Minimal correction and regression |
| --- | --- | --- |
| Wing size is checked after expansion | [Raw wing count](FSIF_to_FS2_Converter/data_models.py#L489) is an unconstrained integer. [The loader](FSIF_to_FS2_Converter/mission_loader.py#L388) constructs every ship. [The validator](FSIF_to_FS2_Converter/validator/ship_wing_checks.py#L272) enforces six later, after spatial checks. `count: true` generated a single member without a warning. A count of seven eventually failed. | Reuse a bounded 1–6 type that rejects booleans in FSIF and [FCIF's projection](FCIF_to_FC2_Converter/campaign_missions.py#L22). Test invalid counts before ship construction. Avoid large allocations for a typo. |
| Required names can be empty | [Name checks](FSIF_to_FS2_Converter/validator/misc.py#L21) skip falsy names. A demo with a blank unreferenced standalone ship and its old references redirected emitted `$Name:` followed only by an object comment. The blank mission title also passed. | Reject empty or whitespace-only required identifiers and campaign titles, and define a policy for surrounding spaces. Keep omitted event names legal. Test required names and a nameless event independently. |
| A singular orientation is accepted | [Matrix conversion](FSIF_to_FS2_Converter/data_models.py#L120) checks shape and numbers. Nine zeros on Nav Buoy passed cleanly and were emitted verbatim. [Spatial calculations](FSIF_to_FS2_Converter/validator/spatial.py#L293) rely on usable axes. | Reject a zero basis or collinear axes. Warn about materially non-unit or non-orthogonal matrices with tolerance for rounding. Include valid hand-rounded and target-derived examples. |
| Same-wing spacing can be arbitrarily small | [Placement](FSIF_to_FS2_Converter/mission_loader.py#L403) offsets members along X. [The collision pass](FSIF_to_FS2_Converter/validator/spatial.py#L251) intentionally excludes same-wing pairs. A four-fighter Alpha wing with `member_spacing: 0.1` passed cleanly. | Keep the pair exclusion for speed. Add one advisory for obviously overlapping adjacent members using the existing bounds. Check normal defaults and rotated craft. I verified the geometry only. |
| Authored Pilot health is dropped | [Validation](FSIF_to_FS2_Converter/validator/ship_wing_checks.py#L173) exempts `Pilot`. [The writer](FSIF_to_FS2_Converter/fs2_writer.py#L539) skips it. A custom entry with `health: 25` passed with no findings and no corresponding damage line. | If the synthetic Pilot block is reserved for banks, reject this authoring input with an explanation. Test a real subsystem and the reserved entry side by side. |

[`MissionLoader.load`](FSIF_to_FS2_Converter/mission_loader.py#L63) also keeps `all_ships` and `all_wings` across calls. Loading Nebula Patrol twice through one loader produced **13 then 26 ships**. The public helpers create a fresh loader, so this is lower priority. Reset per-load state at entry or make the object explicitly single-use. Test a second load and a retry after an error.

### 9. Campaign inspection and mission validation disagree on some inputs

**Medium · Reproduced.** [`MissionFile.read`](FCIF_to_FC2_Converter/campaign_missions.py#L111) intentionally loads a small projection. [`_cond_grants`](FCIF_to_FC2_Converter/campaign_unlocks.py#L74) analyzes clause containers, while [the advanced validator](FSIF_to_FS2_Converter/Advanced_SEXP_Validator/advanced_sexp_validator.py#L608) rejects a nested container in an FSIF event. Adding this event formula to the demo produced a guaranteed Apollo grant in the campaign reader and two `SEXP_ARGUMENT` errors in mission validation.

```lisp
( when ( true ) ( cond ( ( true ) ( allow-ship "GTF Apollo" ) ) ) )
```

An ordinary `when` grant and a corresponding `if-then-else` passed both paths. This establishes a tool discrepancy. It does not establish that FSO accepts the disputed expression in an event. [The campaign documentation](Documentation/fcif/converter/implementation_details.md#L162) presents `cond` as understood, and a [campaign unit test](FCIF_to_FC2_Converter/tests/test_event_grants_and_carry.py#L45) exercises it.

**Fix and test.** Decide whether that clause form is supported in mission events using a native fixture. If supported, validate the clause's Boolean head and action tail in that operator's context only. Otherwise document the restriction and avoid presenting grant inference as proof that the mission converts. Preserve the lightweight campaign projection for incomplete projects. Run both converters on every grant fixture intended to be playable.

### 10. Structured reports can omit important information or overwrite one another

**Medium · Reproduced.**

- An active debris field was changed to passive by [the loader](FSIF_to_FS2_Converter/mission_loader.py#L256). The converter logged a warning but JSON showed zero warnings. Acknowledgements have the inverse presentation issue. [The validator](FSIF_to_FS2_Converter/validator/core.py#L185) marks a diagnostic acknowledged, then prints every original warning and [the CLI](FSIF_to_FS2_Converter/fsif_to_fs2.py#L236) bases its success suffix on that unfiltered list. A human or an agent parsing the console can count a resolved issue again.
- Across 24 example missions the diagnostic objects contained **42 warnings**, of which **18** had line information. Fourteen were generic `VALIDATION_WARNING` findings, and ten were mission-wide balance findings. An unknown operator in `AllHostilesClear` gave `field = "Event 'AllHostilesClear' formula"` with no line. [The advanced pass](FSIF_to_FS2_Converter/Advanced_SEXP_Validator/advanced_sexp_validator.py#L1524) provides a display label where [`locate`](FSIF_to_FS2_Converter/validator/diagnostics.py#L27) expects a YAML path.
- `-o same.json --diagnostics-json same.json` succeeded with `#Mission Info` at the start of the named JSON file. The FS2 writer replaced the diagnostic report. The output helper only checks source identity. A diagnostic path beneath an ordinary file raised an uncaught `FileExistsError`. [Both JSON writes](FSIF_to_FS2_Converter/fsif_to_fs2.py#L159) occur outside a dedicated output error handler, including [the main path](FSIF_to_FS2_Converter/fsif_to_fs2.py#L221). An unexpected advanced-validation exception can also leave the JSON error count at zero even when conversion fails.

**Fix and test.** Check all requested destinations pairwise before writing. Compare normalized paths for destinations that do not yet exist and file identity for existing ones. Report I/O failures once and return failure. Use a single collection of diagnostics for loader corrections, core and advanced validation, with explicit internal-error records when appropriate. Keep the display label separate from a machine-readable path. Derive counts from the same totals for JSON, HTML, GUI and console. Test an unwritable path, colliding report names, a bad event operator, an acknowledged-only mission and a forced advanced-pass exception.

### 11. Runtime evidence and queue ownership have edge cases

| Area | Observation | Recommended change |
| --- | --- | --- |
| Attaching a second client | [`FlightTools.close`](neuralfs_playtest/tools.py#L230) unlinks `queue.json` before checking whether the connection owns the process. [Server shutdown](neuralfs_playtest/tools.py#L568) always calls it. A temporary run lost its queue when I closed an attached client with no owned process. | Let the runner or owning process clean up. Detaching an observer should preserve queued actions. Test two clients and an explicit cancellation. |
| Completion setting | [`Route`](neuralfs_playtest/route.py#L64) accepts `require_campaign_completion: false`. [`run_case`](neuralfs_playtest/runner.py#L724) makes every nonterminal campaign inconclusive. [`reconcile`](neuralfs_playtest/route.py#L158) never restores a pass for this option. Both shipped manifest cases use true. | Remove or reject false until partial-route success has a defined endpoint. If supporting partial routes, require explicit evidence of that endpoint. Never turn timeout or loss into success just by removing the guard. |
| Player slot | [Lua inventory](neuralfs_playtest/pilot.lua#L993) treats `Loadout_Ships[1]` and `Loadout_Wings[1][1]` as the player and uses those locks to compute availability. [FSIF validation](FSIF_to_FS2_Converter/validator/ship_wing_checks.py#L565) allows other members of Alpha, Beta and Gamma. | Verify a native `Beta 2` start with different slot locks. Check whether FSO remaps the player to index 1. If so, document that invariant. Otherwise use the actual slot. This is an unverified risk. |
| Optional evidence | [The runner](neuralfs_playtest/runner.py#L753) collects latency, decisions, inventory verdicts, warp history and diagnosis in one `try`. An unreadable metric or malformed decision can skip the subsequent inventory audit and leave the earlier status intact. | Run mandatory inventory checks before best-effort analytics. Simulate a bad metric with a missing permission. The missing permission must still affect the verdict. |
| Trace integrity | [`records`](neuralfs_playtest/protocol.py#L51) correctly waits for a complete line but silently discards malformed complete rows. [Negative assertions](neuralfs_playtest/protocol.py#L505) can pass on a closed window when a forbidden row was discarded. | Count discarded rows and expose degraded evidence. Keep live polling tolerant. At final verification, mark affected absence checks inconclusive. Test a partial line later completed and a permanently invalid line separately. |

### 12. Fiction files have three different validation boundaries

**Medium · Reproduced.** The [fiction CLI](Fiction_Viewer_Validator/fiction_viewer_validator.py#L37) checks the 30-character filename limit, bytes and spans. [FSIF](FSIF_to_FS2_Converter/validator/ascii_checks.py#L48) checks only the reference as an identifier. A 42-character filename and an absent `absent.txt` both passed conversion. The longer reference was written as `$File`. [Staging](neuralfs_playtest/runner.py#L241) takes the basename, silently skips a missing file and picks the first match across several locations. [Lua](neuralfs_playtest/pilot.lua#L1168) skips the viewer, so a successful flight cannot prove that the story was deployed or rendered.

**Fix and test.** Share a bare `.txt` filename check between the two validators. Warn on missing or ambiguous files where the packaging layout is known, while allowing conversion from a source-only folder. Test an overlong name, path component, absent story, duplicate basenames in two acts and a valid story stored beside its MDD. Keep the fiction text validator independent of the FS2 XSTR escape rules.

### 13. Player start and selection pools accept non-player classes

**High · Reproduced at conversion.** The [metadata generator](common/parsers_and_generators/generate_fs_data.py#L347) records the table's `player_ship` flag as `playable`. Only 19 of the 85 authoring classes have this flag. [Player setup](FSIF_to_FS2_Converter/validator/ship_wing_checks.py#L492) checks class existence for extra ships, and checks starting wing and team for the player. [Campaign starting ships](FCIF_to_FC2_Converter/fcif_to_fc2.py#L89) also use the entire class list.

In the [minimal skeleton](Documentation/fsif/authoring-guide.md#L16), I changed Alpha's class to `Terran NavBuoy` and omitted its weapons. Conversion succeeded with the same three general warnings as the original. Replacing the additional Hercules choice in Nebula Patrol with the buoy emitted `"Terran NavBuoy" 4` in the ship choices with zero findings. I did not fly the modified loadouts.

**Fix and test.** Check the actual player class and player-selectable pools against the chosen profile. Begin with a targeted warning while verifying any intentional exceptions with FSPort. Keep NPCs, scenery and scripted grants distinct. Test a valid fighter, a non-player start, a non-player selectable class and a legitimate NPC of the same class. Explain the difference between a recognized token and a flyable choice in the loadout docs.

### 14. Standalone audit success can mean no checks ran

**Medium · Reproduced.** [The audit command](scripts/ships_regression.py#L96) returned 0 and printed `[]` for a temporary `result.json` containing only `{"status":"runner error","reason":"test failure"}`. It tests only the supplemental [Act II checks](scripts/ships_regression.py#L15), which cover three specific mission/case pairs. A missing trace also yields no checks. Batch mode inspects the run status, but [reuses prior results by folder name](scripts/ships_regression.py#L108) even if the source, scenario or speed has changed. Its 32 standalone cases cover 162 standalone assertions. Nine additional campaign assertions need a campaign run.

**Fix and test.** Distinguish a failed run, insufficient evidence, no applicable extra checks and all checks passed. Include the run verdict in the default audit output and document exit codes. Require a fresh batch folder or verify saved input hashes and run options before reuse. Test a runner error, absent trace, unrelated mission, passing Act II trace and stale result. Similarly, [the example manifest](scripts/example_manifest.py#L49) prints comparison differences but exits according to conversion failures alone. Document that behavior or add an explicit `--fail-on-change` for CI.

### 15. Align small validation and diagnostics contracts

- **TTS delay.** [The GUI](FSIF_to_FS2_Converter/fsif_converter_gui.py#L354) rejects negative and non-finite delays. [The CLI](FSIF_to_FS2_Converter/fsif_to_fs2.py#L353) accepts any float. Infinity can reach [sleep](FSIF_to_FS2_Converter/tts_provider_base.py#L241) after an API call. Validate once before the first billable operation for both interfaces. Test negative, NaN, infinity, zero and a small delay with a mock provider.
- **Evidence references.** [Diagnosis](neuralfs_playtest/diagnosis.py#L51) numbers parsed records. After a discarded row that number may differ from the physical JSONL line. Carry a line number or byte offset from the reader for citations, or label it a record index.
- **Debrief interpretation.** [Outcome analysis](FSIF_to_FS2_Converter/validator/outcomes.py#L66) is advisory. Two unconditional stages in a modified demo produced two matches in the no-goals case, with `partial=false` and no coverage warning. This can be correct for an intentional appendix. Describe what coverage proves and show the matched stages in the report. Require exclusivity only where the author specifies mutually exclusive outcomes.

## Code organization, maintainability and cost

These changes can be made in small patches behind the current commands and output formats. Fix the incorrect behavior first. Preserve golden outputs for inputs whose semantics are unchanged.

| Area | What to simplify | Guard against regressions |
| --- | --- | --- |
| [Mission conversion](FSIF_to_FS2_Converter/fsif_to_fs2.py#L95) | `process_mission` spans 213 lines. Extract validation/reporting and synthesis into named functions with explicit inputs. Leave the orchestration in one place. Both GUI and CLI should use it. | Fail validation and destination checks before spending money. Preserve validation-only, dry run, voice assignment before FS2 serialization, and atomic replacement. |
| [FSIF loading](FSIF_to_FS2_Converter/mission_loader.py#L66) | [Condition expansion](FSIF_to_FS2_Converter/conditions.py#L36) validates the entire 1.1 schema and then the loader validates it again. Label the pre-expansion and post-expansion invariants. Retain the validated values and YAML node locations where possible. Measure before dropping a pass. | Campaign inspection also calls normalization. Keep raw authoring models distinct from expanded game objects. Preserve alias, omission, null and template semantics. |
| [Validator](FSIF_to_FS2_Converter/validator/core.py#L25) | Eight mixins share mutable state. Keep the explicit pass order. Move pure calculations out of the largest passes as they change. Avoid another dispatch system. Schedule cheap validity and size checks before expensive geometry. | [The event index](FSIF_to_FS2_Converter/validator/event_index.py#L73) infers field kind from iteration position. Add kind, index and source path to [the existing field record](FSIF_to_FS2_Converter/Advanced_SEXP_Validator/advanced_sexp_validator.py#L1513). Test a reordered field list. This also addresses finding 10. |
| [Geometry](FSIF_to_FS2_Converter/validator/spatial.py#L376) | The 179-line waypoint pass builds boxes, chooses obstacles, checks paths and formats warnings. Extract box construction and per-path analysis. Reuse vector math and axis conventions. | [The HTML report](FSIF_to_FS2_Converter/mission_report.py#L22) clips a center line. The validator uses swept boxes with formation padding. Keep these questions separate and label the difference. Test rotated boxes and zero-length legs. |
| [Campaign conversion](FCIF_to_FC2_Converter/fcif_to_fc2.py#L171) | The four gate names reappear in mutual exclusion, [formula writing](FCIF_to_FC2_Converter/fcif_to_fc2.py#L287) and [reference lookup](FCIF_to_FC2_Converter/fcif_to_fc2.py#L508). One small table of field, kind, expected outcome and operator would keep them aligned. | Exercise all four gates, the ungated case and the last mission. Keep inventory inference and runtime advancement separate. |
| [Runtime](neuralfs_playtest/runner.py#L363) | Separate profile discovery, staging, supervision and result assembly at existing boundaries. Extract repair handling from [the 137-line tool dispatcher](neuralfs_playtest/tools.py#L337). Keep one operation responsible for checking and applying the candidate. | Retain isolation, session ownership, receipts and failure cleanup. Keep `pilot.lua` as one packaged asset with small local functions for state transitions. Test timeouts, retries and stale attempts. |
| [GUI](common/converter_gui_base.py#L159) | Both GUI classes implement `_set_state_recursive`. Move it into their base. Replace process-wide stream redirection with converter loggers as the remaining print calls are removed. A background conversion can otherwise capture unrelated output. | Preserve the worker queue and Tk-thread reads. Test handler restoration after an exception and multiple consecutive runs. |
| [Speech](FSIF_to_FS2_Converter/tts_provider_base.py#L146) | Share the small step that prepares a text, style and output path for both collectors. Keep provider-specific payload, encoding, retries and errors close to each provider. | Test tag stripping, missing voices, generated names and failed writes for messages and all three stage types. |
| [Table generation](common/parsers_and_generators/parse_tables.py#L38) | Share the ship header iterator with [weapon compatibility](common/parsers_and_generators/generate_weapons_compatibility.py#L5). The latter searches whole name blocks while the former excludes subsystems. | Add a turret with different bank flags. Fail the process on missing input in [hardpoints](common/parsers_and_generators/extract_hardpoints.py#L15) and [SEXP generation](FSIF_to_FS2_Converter/Advanced_SEXP_Validator/generation_tools/generate_sexp_db.py#L60). Printing an error and returning normally can leave stale output in place. |

**Small cleanup candidates.** I found no in-tree consumer for [`XYInt`](FSIF_to_FS2_Converter/data_models.py#L789) or [`Validator.documentation_dir`](FSIF_to_FS2_Converter/validator/core.py#L67). Check external imports before deleting public names. Remove the unused `INT_MAX` import in the advanced validator and its [generated import](FSIF_to_FS2_Converter/Advanced_SEXP_Validator/generation_tools/generate_argument_logic.py#L121) at the generator. The demo-specific `.fc2` ignore rule is redundant under `*.fc2`. Keep generated lookup tables, explanatory FSO excerpts, fixture missions and the parser import used by existing clients. Size alone is a poor reason to remove reproducible reference material.

### Measured performance opportunity

In a profile of 24 example missions in one process, [`load_yaml_with_styles`](FSIF_to_FS2_Converter/validate_sexp_scalar_styles.py#L17) accounted for about 57% of cumulative validation time. Spawn collision checks accounted for 5.7%, schema validation 1.2% and waypoint collision checks 0.1%. Profiling adds overhead. I used separate unprofiled runs to measure elapsed time.

After one warm-up per loader, I called `process_mission(..., validate_only=True)` over all 24 examples three times per configuration with logging suppressed. The stock loader took 1.66, 1.70 and 1.70 seconds. Selecting `yaml.CSafeLoader` in memory took 0.84, 0.86 and 0.87 seconds. The medians were **1.697 and 0.865 seconds**, about **49% less elapsed time**. The resulting diagnostic JSON matched byte for byte for every example. All FS2 bodies matched using [the existing comparison helper](neuralfs_playtest/campaign.py#L25), which removes creation and modification timestamps. All 24 examples were FSIF 1.0.

A separate run of the FSIF test directory with the C loader selected inside the pytest process passed 847 tests and 406 subtests. Child processes still used the project's defaults. This is a local experiment on Windows with PyYAML 6.0.3. Production code was unchanged.

**Recommendation.** After fixing duplicate keys, derive the shared safe loader from `getattr(yaml, "CSafeLoader", yaml.SafeLoader)` and test both bases. Include FSIF 1.1 aliases, style markers, line numbers, malformed input, nested duplicates, merges and non-ASCII text. Keep the pure Python fallback. The measurements give little reason to complicate spatial indexing or remove schema checks for speed on this corpus.

## Comments, docstrings and naming

I counted Python definitions with the AST, including methods and nested helpers. The sample covers 68 handwritten files and 17,746 lines. It excludes tests, generated code and the two generated data tables. Of 613 functions, **353 have no docstring** and 128 have a single-line docstring. Of the 221 definitions spanning at least 20 source lines, **86 lack a docstring**. Length includes any existing docstring. This is a prioritization aid. A short helper can have an important contract too.

| Area | Definitions | Without a docstring | At least 20 lines and undocumented |
| --- | ---: | ---: | ---: |
| FSIF and advanced validator | 351 | 167 | 29 |
| FCIF | 43 | 24 | 3 |
| Shared code | 55 | 26 | 4 |
| Fiction validator | 10 | 2 | 0 |
| Runtime | 107 | 97 | 30 |
| Generators | 30 | 25 | 15 |
| Repository scripts | 17 | 12 | 5 |

**Standard for important functions.** Put a docstring directly under the signature. State the purpose, outline the decision or transformation, name the inputs with relevant units and defaults, and describe the return value including a meaningful `None`. Include mutations, I/O, failure behavior and ordering assumptions when relevant. Type annotations can carry ordinary types. An example for [the current evaluator](neuralfs_playtest/protocol.py#L491) follows.

```python
def evaluate(checks, trace):
    """Evaluate scenario assertions against one ordered attempt.

    For each check in checks, find its first 'after' row in trace. A prior
    'unless_seen' match suppresses that start. Search from the start row
    through the inclusive deadline in mission seconds. Treat missing evidence
    as inconclusive while the window is open or a stage was uninspected.

    Return one result dictionary per check in input order, including status,
    the precondition and observed evidence. Raise ValueError for invalid windows.
    """
```

| Document first | What a caller needs to know |
| --- | --- |
| [`normalize`](FSIF_to_FS2_Converter/conditions.py#L36) and `Expansion.render` | Input map versus composed YAML root, 1.0 pass-through, copied 1.1 document, source map mutation, Boolean positions, byte and node bounds, and invalid cycles. |
| [`process_mission`](FSIF_to_FS2_Converter/fsif_to_fs2.py#L95), `process_campaign` and the writer | Explain `diagnostics_json`, `report_html` and `report_trace`, the Boolean result, when each file is written, and which options can make paid calls. The existing mission docstring omits these report arguments. |
| [`analyze_unlocks`](FCIF_to_FC2_Converter/campaign_unlocks.py#L125), `MissionFile.read` and `coverage` | Distinguish inferred and guaranteed grants, missing sources, unknown runtime facts and incomplete enumeration. State what each collection in the result represents. |
| [`setup_run`](neuralfs_playtest/runner.py#L363), `supervise`, `run_case`, [`submit`](neuralfs_playtest/protocol.py#L362), [`Route.close`](neuralfs_playtest/route.py#L127) and `FlightTools.call` | Specify ownership of files and processes, cursor validity, clock units, authorization, return status and cleanup. Explain why destination evidence is copied onto the prior debrief's clock. |
| [`transpile_cpp_to_python`](FSIF_to_FS2_Converter/Advanced_SEXP_Validator/generation_tools/generate_argument_logic.py#L20), `generate_file` and `trace_checks` | Identify the supported input subset, unsupported constructs, output files, overwrite policy and the meaning of an empty result. |

**Keep comments that explain constraints.** Good examples are [the swapped dock points](FSIF_to_FS2_Converter/fs2_writer.py#L586), [the deliberately false member cue](FSIF_to_FS2_Converter/mission_loader.py#L416), [unknown predicates in the dependency analysis](FSIF_to_FS2_Converter/validator/mission_logic.py#L303), [zero as an FSO positive number](FSIF_to_FS2_Converter/Advanced_SEXP_Validator/advanced_sexp_validator.py#L1424) and [ownership of the native debrief lifecycle](neuralfs_playtest/pilot.lua#L1096). Lua also benefits from short header comments on receipt creation, retry identity and loadout snapshots. Avoid narrating every frame update.

**Trim obvious narration.** Remove `# Setup basic module logger` and `# Default TTS settings` in the converter, `# Load Dynamic Data` in validator setup, and `# Voice Name` above the corresponding field check. Condense [the long campaign model commentary](FCIF_to_FC2_Converter/fcif_to_fc2.py#L103) to local invariants and refer readers to the FCIF specification for policy and full examples. A test and one sentence on why a rule exists age better than repeated schemas.

| Current name | Suggested internal name | Reason |
| --- | --- | --- |
| `ip`, `op` in `process_mission` | `source_path`, `destination_path` | Distinguishes two paths from SEXP operators and report destinations. |
| `MissionData` in `campaign_missions.py` | `CampaignMissionView` | Signals the deliberately partial mission model. |
| `sources` in `conditions.normalize` | `condition_origins` | Indicates the optional map populated for diagnostics. |
| `Expansion.size`, `Expansion.length` | `expanded_node_count`, `expanded_utf8_bytes` | Makes the two independent limits visible in calculations. |
| `event_index.Entry` | `IndexedFormula` | Covers both event and goal formulas. |
| `safe_stages` | `inspectable_debrief_mask` | Indicates that each element is an eligibility flag. |
| `PublicReader.after` | `rows_after` | Makes the exclusive cursor and returned records easier to discover. |
| `protocol.evaluate` and `outcomes.evaluate` | `evaluate_assertions` and `evaluate_display_condition` | Separates runtime assessment from symbolic evaluation. |

Apply renames as the relevant code changes. Preserve YAML keys, SEXP vocabulary, persisted JSON fields, CLI and MCP tool names. For public Python names, check imports and provide a transition if they are used externally.

## Documentation corrections

| Priority and location | Discrepancy and suggested wording or change |
| --- | --- |
| High · [Environment rule](Documentation/fsif/specification.md#L181) | “Subspace missions require an empty background bitmap list. In a full nebula, a nonempty list requires `fullneb_background_bitmaps`.” [Validation](FSIF_to_FS2_Converter/validator/environment.py#L37), [writing](FSIF_to_FS2_Converter/fs2_writer.py#L755) and [the flag reference](<Documentation/FSO and fs2 format/FSO_Tokens_Reference.md#L142>) agree. |
| High · [Voice identity](Documentation/fsif/converter/implementation_details.md#L76) and [mode selection](Documentation/fsif/converter/cli.md#L35) | Limit the identity guarantee to a single conversion. Existing files are matched by name. Add the two-mission `Msg1` example and recommend `unique` for a shared voice directory. Keep the existing warning that a TTS dry run still writes the FS2. |
| High · [Campaign loadouts](Documentation/fcif/specification.md#L52) | Replace “any ship or weapon used in the campaign” with “items in player loadouts and selection pools,” as detailed in the next paragraph. An enemy cruiser needs no player unlock. Clarify that [FCIF version](FCIF_to_FC2_Converter/fcif_to_fc2.py#L211) defaults to `1.0` and accepts numeric `1.0` through string conversion. Prefer quoted versions in examples of both formats. |
| Medium · [Expansion bounds](Documentation/fsif/specification.md#L228) and [verbatim output](Documentation/fsif/converter/implementation_details.md#L33) | The aggregate text limit is **16,000,000 UTF-8 bytes**. [The expansion code](FSIF_to_FS2_Converter/conditions.py#L120) counts encoded bytes. State that expression text is preserved outside replaced condition spans, with [initial orders](FSIF_to_FS2_Converter/mission_loader.py#L326) trimmed and wrapped in `goals` by the converter. |
| Medium · [Advanced validator example](<FSIF_to_FS2_Converter/Advanced_SEXP_Validator/README and Documentation.md#L12>) | The bare `advanced_sexp_validator` import failed from the project root. Import `SexpParser` from `common.sexp` and `MissionContext`, `SexpReturnType` and `SexpValidator` from `FSIF_to_FS2_Converter.Advanced_SEXP_Validator.advanced_sexp_validator`. Remove unused `OperatorDef`. The corrected example validated successfully. |
| Medium · [Review guide](Documentation/agent-self-criticism-guide.md#L119) | “When the **receiving** mission has `red_alert`, check its carry names against the immediately preceding mission.” [The converter](FCIF_to_FC2_Converter/fcif_to_fc2.py#L705) warns if the first mission has the flag and compares the receiver with its predecessor. Label scale targets in Gate 2 as design guidance. |
| Medium · [Workflow summary](README.md#L56) and [the review gates](Documentation/agent-self-criticism-guide.md#L98) | Define “resolved” once. Fiction requires zero errors and warnings. Gate 3 permits a remaining advisory with written, intentional design justification. Gate 4 calls for resolution of all FCIF warnings. A successful process exit by itself satisfies none of these review requirements. Link the [allowed codes and subjects](Documentation/fsif/specification.md#L196) to the editor's waiver approval rule. |
| Low · [Documentation home](Documentation/index.md#L20), [developer guide](developer_setup.md) and editor manuals | Add a direct link to [AI orders](Documentation/fsif/ai-orders.md) next to the FSIF guide. List the fourth installed command, `neuralfs-playtest`. Keep interpreter setup and shared MCP troubleshooting in one place. Link from each editor manual and keep its specific config example nearby. |

### S-expression discovery deserves a separate correction

[The FSIF spec](Documentation/fsif/specification.md#L189) calls [the index](<Documentation/FSO SEXPs/INDEX.md>) exhaustive. I counted 659 bullet rows and 658 distinct labels. `ai-chase-any` appears twice. Thirteen labels are player orders such as `Attack Target`, leaving 645 distinct operator names. The [generated definitions](FSIF_to_FS2_Converter/Advanced_SEXP_Validator/generated_code/sexp_definitions.py) contain 678. The 33 absent names include `is-event-true`, `is-destroyed`, `ai-guard-wing`, `end-of-campaign`, `cond` and `goals`. This is a comparison of names. Some entries are wrappers, campaign-only or otherwise context-specific.

Call the index a guide to documented operators. Give player orders their own label. Compare its names against generated definitions in a test with an explicit, reviewed list of intentional omissions. Start with `ai-guard-wing`. Among the missing names, it was the only one I found in parsed FSIF expressions in this checkout, with three uses in [Ships in Company](Ships_in_Company/fsif/sic_1_2.fsif#L687) and one in [Vega Requiem](Vega_Requiem/fsif/Mission_2_1.fsif#L257). [AI orders](Documentation/fsif/ai-orders.md#L54) already documents it. Link each supported operator to its category, applicable context and tested example. For a machine-generated entry with only arity and return type available, say so. Agents should never have to guess argument semantics from the name.

## Agent prompts and context cost

I compared the four roles in [OpenCode](opencode.json), [Zoo Code](.roomodes), the [VS Code starters](<VS Code prompts/>) and the [NeuralFS skill](.agents/skills/neuralfs/SKILL.md), including the workflow references, manuals, review rubric, lore, examples, schema, CLI and cockpit inputs. The largest saving for small edits comes from **loading fewer unrelated files**. The full guidance should remain available.

### Measured prompt sizes

I decoded each OpenCode prompt, normalized newlines to LF and replaced each `{file:./…}` with the referenced file text once. I used `tiktoken` 0.14.0 locally with `encode_ordinary`. Both encodings are illustrative. These are counts of the supplied text, excluding host instructions, tools, author messages, mission sources, later retrieval, caching and outputs. Host expansion and billing can vary.

| OpenCode role | Files | Role before expansion, o200k_base | Expanded characters | Expanded o200k_base | Expanded cl100k_base |
| --- | ---: | ---: | ---: | ---: | ---: |
| Runtime pilot | 1 | 402 | 8,213 | 1,772 | 1,778 |
| Creative writer | 2 | 4,340 | 217,275 | 48,996 | 49,296 |
| Campaign implementer | 17 | 3,160 | 232,500 | 59,423 | 59,431 |
| Single-file editor | 17 | 3,470 | 234,330 | 59,733 | 59,740 |

The [campaign](<VS Code prompts/fsif+fcif writing agent.txt>) and [editor](<VS Code prompts/single fsif mission editing agent.txt>) starters reference the same 17 documents as those two OpenCode roles. With one LF between files, the references alone measure **56,505 tokens** on `o200k_base`. The authoring guide contributes 15,000, the general demo 5,641, FSIF specification 5,386, tokens reference 5,317 and SEXP index 4,826. The creative role's full universe Bible alone contributes 41,149.

**A measured alternative for a localized FSIF edit.** Combine `SKILL.md`, [standalone editing](.agents/skills/neuralfs/references/standalone-editing.md), [shared authoring rules](.agents/skills/neuralfs/references/fsif-fcif.md), the complete self-criticism guide, FSIF specification and FSIF CLI. Those six files total **13,218 tokens**, a **76.6% reduction** in initial reference text. Including the condensed Bible gives **17,789 tokens**, a **68.5% reduction**. Keep the condensed Bible whenever lore is relevant or the role requires it. The applicable source, linked documents and necessary checks still add to the total. These estimates compare documents only, before adding any host-specific instructions. I did not run a model quality experiment.

### How to preserve guidance while reducing repetition

| Role | Load first | Retrieve at the point of use |
| --- | --- | --- |
| Creative | [Design workflow](.agents/skills/neuralfs/references/design.md), user concept, collaboration mode, review loop and the required lore baseline | Keep the full Bible authoritative. Add stable section headings for factions, chronology, capabilities and names. Where a role requires a full read, retain it. Reopen relevant sections when checking continuity. Defer converter references until implementation. |
| Campaign | [Campaign workflow](.agents/skills/neuralfs/references/campaign-writing.md), shared rules, campaign Bible, design inventory, continuity and unlock dependencies | Review all designs as required. Keep a compact ledger of cast, voices, player pools, carry names, gates, intentional warnings and paths back to the sources. Reopen the current MDD, its story and affected neighbors for implementation. Reconcile against all sources at Gate 4. The Ships in Company and Vega design folders alone measured 62,507 and 37,209 tokens respectively, joined by LF. |
| Editor | Scope, approval rules, target, related story and parent references, relevant spec, CLI and checks | For a typo, avoid preloading the general demo and campaign implementation examples. For an event edit, retrieve exact operator signatures and affected references. For loadouts, fetch the ship and weapon data, starting pool and guaranteed grants. For FCIF-only work, start with the FCIF contract. |
| Pilot | [Pilot workflow](.agents/skills/neuralfs/references/runtime-playtesting.md), [cockpit guide](Documentation/playtest-cockpit.md), minimal fresh-chat handoff | No design, source, expected outcomes, scenario contents or verifier logs in a fresh preflight context. Retrieve focused evidence after a completed flight. Keep a scripted route observation-only. For a live campaign use briefing IDs, launch readiness and receipts. |

**Example replacement for the editor starter**, assuming the detailed role instructions and linked workflow remain available in the host.

> Use the NeuralFS standalone editing workflow for `<target>`. The requested change is `<change>`. Read the source, relevant parent and story references, and the applicable schema and review gates. Check impact before proposing edits. List affected paths, checks and risks and wait for approval before writing. Follow the workflow's plan, validation, conversion and handoff rules. Load the exact operator, token, lore or voice references needed for this change. Report fixes, remaining advisories and what was verified.

### Resolve ambiguities before shortening the prompts

1. **Plan ownership.** [The campaign workflow](.agents/skills/neuralfs/references/campaign-writing.md#L3) directs deletion of stale plans at startup. [Standalone editing](.agents/skills/neuralfs/references/standalone-editing.md#L12) needs explicit confirmation. Both can use the same folder and naming pattern. Identify files created by the active build. Automatically clean up only its transient plans where that role allows it. Preserve an earlier handoff or a user's plan until its disposition is explicit.
2. **Handoff variants.** [The shared reference](.agents/skills/neuralfs/references/fsif-fcif.md#L34) says to provide only an FCIF path for a full campaign. The [cockpit guide](Documentation/playtest-cockpit.md#L9) also supports scripted routes. Specify three forms in every host. A mission needs path, case and optional FCIF. A live campaign needs FCIF. A scripted campaign needs FCIF, case and optional scenario path. Put “observe only” in the scripted branch. Give reconnect its own run name and cursor.
3. **Costs and scope.** Preserve provider selection separately from authorization for paid synthesis. Load only the chosen voice catalog. Add the exact `fiction-validate <story.txt>` command beside the other two in the shared reference. Limit OpenCode authoring roles' blanket shell allowance if the host can distinguish validation, destructive operations and paid synthesis. Preserve Codex's [explicit repair prompt](.codex/config.toml#L7) and the separate verification checks in finding 3.
4. **Review policy.** Keep zero Critical and Major defects, the three-cycle cap, the editor's two pre-proposal cycles, its limited post-approval fixes, and escalation of gameplay changes and waivers. Keep the five major-edit paths covering success, early withdrawal, failure or partial success, speaker consistency, and spatial timing and balance on Insane. Keep fiction checks, Gate 4 and explicit author approval for the specific repair. Reuse a single warning-policy table across the README, workflows and examples.
5. **Maintenance.** Make the small role references the shared policy source. Retain the native host wrappers, paths and permission settings. Extend [the sync tests](tests/test_agent_prompts_sync.py) with an expansion-size snapshot and scenario-based checks for a typo, branch change, paid voice request, scripted route and single-trial repair. Compare required reads, proposed writes, gates and evidence before accepting shorter prompts. Keep a simple character budget in ordinary CI if a tokenizer adds unwanted dependencies.

## Verification and limits

I started from the root README and inventoried 333 tracked files. The review followed both authoring formats through parsing, normalization, reference data, semantic checks, conversion, outputs and runtime evidence. It included the CLI and Tk entry points, shared helpers, speech providers, fiction validator, HTML report, native Lua pilot, MCP handlers, generators, tests, editor configuration, agent instructions, examples and human-facing docs. I used the supplied engine excerpts and campaign materials as local references. I sampled the large lore, table and story collections for integration and consistency. The review did not independently verify every lore claim or external engine behavior.

| Check | Result and scope |
| --- | --- |
| Environment | Windows, Python 3.14.3, Pydantic 2.12.5, PyYAML 6.0.3 and pytest 9.0.3. `compileall` succeeded for the six directories in [developer setup](developer_setup.md). All 145 tracked Python files parsed under the Python 3.9 grammar. This checks syntax only. |
| Default suite | `python -m pytest -q -rsf --tb=short` yielded **1,262 passed, 15 skipped and 748 subtests passed**. Skips were 14 opt-in native cases and one POSIX-specific case. The first sandboxed run hit Windows link restrictions. The rerun with link access passed. An optional coverage run hit a Windows temporary-file permission error, so no coverage percentage is claimed. |
| Dependency notices | Two third-party warnings appeared on this interpreter. ElevenLabs loaded the Pydantic v1 compatibility layer and Google Gen AI referenced a deprecated typing alias. Track with optional-dependency tests before promising provider compatibility on Python 3.14. |
| Native FSO | `python -m neuralfs_playtest doctor` reported the `fsport25` profile ready with FSO 25.0.0, Windows x64 AVX FastDebug. I enabled `NEURALFS_RUN_FSO_TESTS=1` and exercised all 14 opt-in tests in [the runtime suite](tests/test_runtime_playtest.py#L771) across two runs. **12 passed, 2 failed** as described in finding 6. The separate `on-station` trials used the same helper at speed 2, with campaign context for mission 1 and standalone for mission 3. Both passed, including the public-feed assertions. |
| Example conversion | `python scripts/example_manifest.py <temporary-output.json>` processed 24 FSIFs, three FCIFs and six stories. All 33 exited successfully. The three standalone demos were clean. Sixteen FSIFs produced 42 warnings. The demo FCIF added four expected warnings for two ungated placeholder slots and two missing mission sources. |
| Scenarios | Parsed 38 mission cases with `load_policy`, including 32 Ships in Company, four Vega and two fixtures. Reviewed the separate two-case [campaign manifest](Ships_in_Company/Ships_in_Company.playtest.yaml) with the route tests. These checks cover configuration. Only the native runs above establish flight results. |
| Docs and prompts | A local path and heading check resolved 154 internal Markdown links in the tracked material. All 33 YAML blocks in `Documentation` parsed. Both [FSIF skeletons](Documentation/fsif/authoring-guide.md#L16) converted with three and five warnings respectively. Label these teaching examples as minimal and point to a clean demo. The FCIF schema block contains placeholders. The prompt-sync tests also cover roles, markers, links, approval language and expected example warnings. |
| Reproducibility | Reran `extract_hardpoints`, `parse_tables`, `generate_weapons_compatibility`, `generate_fs_data`, `generate_opf_constants`, `generate_sexp_db` and `generate_argument_logic` in a temporary copy. All seven succeeded and reproduced the tracked text after newline normalization. The generated data includes 678 operators and 114 OPF constants. Synthetic arity probes found no uncaught validator exceptions. This does not certify FSO parity. |
| Packaging | Built the 1.0.0 wheel in a temporary tree and checked its contents, including `pilot.lua` and `mission_report.html`. Called all four declared entry-point functions from the extracted wheel outside the checkout. FSIF conversion with HTML output, FCIF validation, fiction validation and playtest help all succeeded. |

**Interpreting the sample warnings.** The 42 FSIF warnings comprised 14 generic warnings, 13 standalone ships with wing-like names, ten balance warnings, four hidden friendly cargo warnings and one missing escort listing. [Ships in Company 3.3](Ships_in_Company/fsif/sic_3_3.fsif) accounts for seven wing-like names. [Vega Requiem 1.2](Vega_Requiem/fsif/Mission_1_2.fsif) has three hidden friendly cargo advisories and one balance advisory. Check whether each design depends on independent arrivals, scan requirements or asymmetric forces before changing it. Preserve justified examples with documented rationale. Avoid blanket suppression or automatic rebalancing.

**Limits.** No billable voice synthesis, visual GUI walkthrough, cross-platform runtime matrix or full end-to-end flight of both long campaigns was performed. The speech collision test examined filename assignment and existing-file behavior. The repair test used synthetic evidence and disposable files. Native outcomes can vary by build, profile and timing. The prompt comparison measures input size, with agent behavior still to be evaluated on equivalent tasks.

## Suggested sequence

1. **Restore reliable checks.** Update the two test names, add offline scenario resolution and clarify audit exit behavior. Add focused failing tests for duplicate keys, invalid assertions, cross-mission voice collisions and repair evidence.
2. **Protect authored work.** Implement duplicate-key detection, repair and copy ownership safeguards, output-path checks and shared-folder voice preflight. Confirm rejected operations preserve every pre-existing file.
3. **Align authoring behavior.** Address typed flags, player classes, count bounds, fiction references and diagnostic paths. Update the environment, campaign and voice docs with each fix. Give the 1.1 features a small runnable example.
4. **Reduce ongoing cost.** Test both safe loaders, document the important runtime contracts and trial the smaller editor reference set. Compare the same typo, mission logic, loadout and campaign tasks before and after the change.
5. **Keep the checks inexpensive.** Run converters, default tests, prompt consistency, example comparisons, regeneration and a wheel smoke test on Windows and Linux in CI. Include the declared minimum Python and a recent interpreter. Keep installed-engine tests opt-in on a prepared host. Retain reports for failures with the profile, case, input revision and first unmet check.
