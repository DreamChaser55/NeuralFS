# NeuralFS static analysis after Ships in Company Act II

Start with the bug that stopped the convoy in [Inside Passage](Ships_in_Company/fsif/sic_2_1.fsif). An event waited for an arrival that FreeSpace Open (FSO) never logged. Both validators accepted it. The next priorities are debriefing coverage, conflicting orders and reports, then timing and visibility.

This extends [the earlier validator plan](validator_enhancement_plan.md). The converter already checks SEXP types, references, contradictory conditions and closed dependency cycles. Keep those checks and add the following rules to normal conversion and `--validate-only`.

## Evidence and regression cases

The observations below come from earlier revisions flown in FSO 25.0.0 with the `fsport25` profile. The checked-in missions contain the corrections. Reproduce each defect in a small test fixture and keep the playable mission as a positive control.

| Mission and case | Observed failure | Regression target |
|---|---|---|
| [Inside Passage](Ships_in_Company/fsif/sic_2_1.fsif), `quiet-passage` | `Node recorded` fired at 24.46 s. The sweep never started and the watch expired at 540.37 s. | Restore `(has-arrived-delay 0 "Vishnu 1")` as a required condition of `Vishnu 1 on sweep`. Identify why the order is blocked. |
| [Cloud Base](Ships_in_Company/fsif/sic_2_2.fsif), `rear-guard` | Bulwark reported contact at 233.95 s and Control reported it again at 257.61 s. | Remove the cross-checks between `High contact`, `Drive charging` and `Drive available`. Show how two reports can fire at different times. |
| Cloud Base, `rear-guard` | The last scout died at 260.47 s. The one-scout warning played at 261.43 s. | Flag an immediate report based on a count of one without a fresh check for a surviving ship. Check delivery time separately in FSO. |
| Cloud Base, `rear-guard` | Lower Light and Upper Light appeared at launch at 2,693 m and 4,927 m with a 2,000 m sensor setting. | Restore unconditional buoy arrivals. Flag the early reveal risk and measure the first visible ranges in flight. |
| [Automatic Reply](Ships_in_Company/fsif/sic_2_3.fsif), `observe` | `No turn` played at 118.57 s and the next challenge at 118.62 s. | Reduce the dependency delay from three seconds to zero. Identify both messages and the missing gap. |
| Automatic Reply, `observe` | The pilot received a missed-lookout reminder while still making a normal crossing. | Start the 35 s timer at `First turn` instead of `Position 2`. Compare the time available with the travel distance. |

## Implementation order

### 1. Distinguish initial presence from logged arrival

The [operator reference](Documentation/FSO%20SEXPs/Objectives.txt) describes the launch exception. A separate FSO test evaluated each predicate ten seconds into a mission. The delayed ships entered at about four seconds.

| Target | `is-in-mission` | `has-arrived` | `has-arrived-delay` with 0 or 2 s |
|---|---|---|---|
| Starting standalone ship, player wing, other starting wing and their first members | True | Never fired | Never fired |
| Delayed standalone ship, delayed wing and its first member | True | True | True |

Extend [mission_logic.py](FSIF_to_FS2_Converter/validator/mission_logic.py) in a focused first change.

1. Use the loader's wing membership in `_arrival_sources`. Classify an ordinary single-wave object with a literal true effective cue and zero delay as present at launch. Check the owning wing's cue and delay for a member. Its generated ship cue can be false.
2. Keep positive delays and conditional arrivals separate. Preserve the existing exclusions for docked groups, reinforcements and pre-destroyed ships. Leave multiple waves, scripted spawns, re-entry and unresolved arguments unknown unless the lifecycle can be proved.
3. In `_blockers`, account for every literal target of arrival predicates. A required launch-only target can block a multi-target test. Preserve negation, independent `or` branches and the existing dependency explanation. Report the first blocked trigger and affected goals once. An unreachable action alone does not make the entire event unreachable.
4. Start with a warning. Reserve errors for cases where all completion paths for a required objective are demonstrably blocked. An intentionally impossible optional branch should never stop conversion.

Example diagnostic

```text
Event 'Vishnu 1 on sweep' waits for a logged arrival of 'Vishnu 1'.
Wing 'Vishnu' starts in the mission and has one wave.
Use is-in-mission for current presence or has-time-elapsed for a launch timer.
```

In [test_mission_logic.py](FSIF_to_FS2_Converter/tests/test_mission_logic.py), separate tests of cue ownership from assumptions about logged arrivals. Keep the cycle fixture focused on its delayed escort. Add positive controls for Bulwark's five-second entry and 360-second charge, a negated predicate and a valid alternate trigger. A scan of 21 example missions found 212 `has-arrived-delay` expressions. The only literal launch candidate was [DurgaWarning](missions/battle_of_endor_style.fsif), whose wing has three waves. Keep it as a counterexample to a blanket warning.

### 2. Check debriefing coverage by outcome

[validate_debriefing](FSIF_to_FS2_Converter/validator/briefing.py) already checks unconditional stages and single-stage debriefings. Add a bounded evaluation of the display conditions. Start with Boolean connectives and zero-delay event success tests. Reuse the parsed trees and keep unknown values distinct from false.

Infer a mutually exclusive group only when every terminal event tests the same unset state, writes a terminal value and no other action can reopen it. The Act II missions use cargo values on a buoy for this purpose. Include the case where no terminal event fired, as happens on an unauthorized jump. Treat the names below as fixture data.

| Fixture | Terminal events plus no result | Two other flags | Combinations | Stages | Stages on success |
|---|---:|---|---:|---:|---:|
| Inside Passage · Far Exit | 6 + 1 | Column moving, Detected | 28 | 12 | 4 |
| Cloud Base · Deck Light | 6 + 1 | Handover, Hull breach | 28 | 11 | 3 |
| Automatic Reply · Rally | 5 + 1 | Both turns, Detected | 24 | 14 | 6 |

Reproduce the authoring audit of 80 combinations and 37 stages in tests. These are logical inputs. Some combinations may never occur in flight. Require one applicable failure or departure report in these fixtures and allow the shared success appendices. Remove one departure stage and broaden one competing result to exercise gap and overlap diagnostics. Print a witness assignment and stage numbers. Avoid diagnosing arbitrary pairs of simultaneous stages as contradictory.

Bound enumeration per mission, initially at 4,096 assignments. On unsupported expressions, resets or budget exhaustion, retain only conclusions independent of the unknowns and expose partial coverage in diagnostic output. Never certify exhaustive coverage after skipping a condition.

### 3. Check changing state across events

Build a small index of event prerequisites, delays, actions and resets from [the shared SEXP cache](common/sexp.py) and [iter_mission_sexps](FSIF_to_FS2_Converter/Advanced_SEXP_Validator/advanced_sexp_validator.py). Use [the existing validation entry points](FSIF_to_FS2_Converter/validator/sexp_checks.py). Keep type checking in the advanced validator. Avoid parsing formulas with regular expressions.

* **Competing reports.** Find one-shot message events sharing a prerequisite and complementary comparisons of the same changing value. For Cloud Base, crossing 1,900 m can satisfy both branches over time. Check both firing orders for a missing exclusion. Recognize reciprocal guards and shared terminal state. Keep intentional sequential reports and repeatable events as negative tests.
* **Survivor reports.** Inspect actions that depend on an exact wing count, especially after casualties. Warn when the report or assignment can use an old count. Accept the corrected `Count scouts` and `Last scout` sequence, which waits one second, recounts and checks positive hull. A delay alone cannot establish survival. Test simultaneous losses, a survivor leaving and later waves.
* **Continuous holds.** Compare a timer's start conditions with its completion and reset conditions. Remove `Reset Rally check` in a fixture. A pilot leaving the 500 m circle and returning must earn ten continuous seconds again. Limit the advisory to recognizable hold patterns. Ordinary elapsed-time orders can legitimately survive a change of position.

### 4. Add conservative timing and visibility advisories

| Check | Static evidence | Control and runtime follow-up |
|---|---|---|
| Radio spacing | Follow direct dependencies between message sends, including explicit delays and units. Report a possible immediate follow-up when no other condition enforces separation. | Preserve intentional caption and sound pairs. Check actual delivery, priority, queueing and speech duration in flight. |
| Navigation reminders | For static lookouts, subtract both acceptance radii from the centre distance. At 60 m/s, 3,350 m between centres takes about 56 s. Even the shortest 2,550 m crossing between the two 400 m circles takes 42.5 s at cruise. | Read forward speed from the ship table through the generator if needed. Skip unknown routes and account for alternative loadouts or boosts. The corrected reminder starts when the probe reaches its second stop. |
| Early visibility | Compare full-nebula range, starting geometry, effective arrival cues, hotkeys and reveal actions for charted markers. Look for an intended reveal with no range guard. | Cloud Base delays the two lights until 2 km. Its deliberate long-range `Tally Bearing` must remain available. Verify the first visible return through [the cockpit](neuralfs_playtest/pilot.lua), including shared friendly sensors. |

Keep all three advisory. A nominal speed, sensor radius or message timestamp cannot establish exactly what a pilot experiences.

### Independent improvement for class diagnostics

The original request for four fixed rocks in Inside Passage exposed a difference between the engine table and the [authoring catalog](Documentation/FSO%20and%20fs2%20format/spacecraft-classes.md). Commit `608d53a` admitted `Asteroid` and 18 other classes. Keep the curated list authoritative. In [ship validation](FSIF_to_FS2_Converter/validator/ship_wing_checks.py), distinguish an excluded class present in `SHIP_CLASS_METADATA` from an unknown spelling. Reuse that distinction for [SEXP class arguments](FSIF_to_FS2_Converter/Advanced_SEXP_Validator/advanced_sexp_validator.py).

Test `Asteroid` as a valid object, `GTD Orion#Galatea` as a known variant outside the catalog and `Asteriod` as a typo. Both invalid inputs remain errors. Only suggest a base class when the catalog contains that exact base name. Never substitute it silently.

## Verification and release

* Add a failing example and a valid counterexample per rule, then exercise [validation-only mode](FSIF_to_FS2_Converter/tests/test_validate_only_mode.py). Include the authored field, relevant object or event, reason and correction in each diagnostic. Validate twice to check stable ordering and deduplication.
* Run `python -m pytest` and compare every example with the baseline at `608d53a`. [The example test](tests/test_agent_prompts_sync.py) already fails on the detached Gamma 4 naming warning and the six-against-three balance warning. Address those expectations separately with exact mission and warning checks. Preserve detection of unexpected warnings.
* Rerun the four cases in [Inside Passage](Ships_in_Company/fsif/sic_2_1.playtest.yaml), three in [Cloud Base](Ships_in_Company/fsif/sic_2_2.playtest.yaml) and five in [Automatic Reply](Ships_in_Company/fsif/sic_2_3.playtest.yaml). Keep the original 78 assertions. Add trace checks for one contact report, no late survivor call, first buoy ranges and the uninterrupted Rally hold. The original cases could pass while these details were wrong.
* Follow [the runtime workflow](Documentation/runtime-playtesting.md) for disputed engine behavior. Record the FSO version, input hashes, difficulty and first unmet expectation. Keep pilot death, missing warp, pursuit survival, formation damage and combat balance in flight testing. A validator change should leave generated missions unchanged.

Run the first regression from the repository root. The first two commands need only the development environment. The last requires the configured FSO installation.

```sh
python -m pytest -q FSIF_to_FS2_Converter/tests/test_mission_logic.py FSIF_to_FS2_Converter/tests/test_validate_only_mode.py
python -m FSIF_to_FS2_Converter.fsif_to_fs2 Ships_in_Company/fsif/sic_2_1.fsif --validate-only
python -m neuralfs_playtest run Ships_in_Company/fsif/sic_2_1.fsif --case quiet-passage --speed 4
```

Ship each phase independently once its fixtures discriminate between the two cases, the corrected missions gain no unexplained warnings and the example comparison shows no new failures.
