# NeuralFS validator enhancement plan

Catch mission errors during `fsif-convert --validate-only` whenever the mission data and known FreeSpace Open (FSO) rules are enough to prove the error. Start with a formation order that passed both NeuralFS validators and triggered an engine assertion in *Ships in Company*.

## Phase 1 — Detect self-targeting formation orders

### Reproduce the failure

In the original version of mission 1.1, Alpha wing had four ships, including the player's ship, Alpha 1. The wing received this initial order.

```yaml
initial_orders: |-
  ( ai-form-on-wing "Alpha 1" )
```

Alpha 1 received an order to form on itself. The FSO 25.0.0 debug build stopped at `aicode.cpp:3663` with the assertion `objp != goal_objp`. The [corrected mission](Ships_in_Company/fsif/sic_1_1.fsif) assigns the order to Alpha 2, 3, and 4 individually in the `Form up` event. The same rule should protect AI-controlled ships, regardless of which ship the player flies.

### Close the gaps in the Advanced SEXP Validator

The [Advanced SEXP Validator](FSIF_to_FS2_Converter/Advanced_SEXP_Validator/advanced_sexp_validator.py) checks formation orders for ship class compatibility. Its self-targeting check currently runs only for guard and attack orders and compares the subject and target names directly. The names `Alpha` and `Alpha 1` differ, so adding formation orders to that check alone would miss the original failure.

1. In `MissionContext.from_mission()`, store each wing's member names from `wing.ships`. Use the membership established by the mission loader. Do not infer it from ship names.
2. Separate self-targeting rules from team affiliation checks in `_validate_ai_logic()`. For `ai-form-on-wing`, reject a literal target that is the receiving ship or a member of the receiving wing. Preserve existing guard and attack checks.
3. Use the same rule for ship and wing `initial_orders` and for `add-goal`, `add-ship-goal`, and `add-wing-goal` in events. Distinguish assignments from `remove-goal`, which also supplies a subject but issues no order.
4. Report the field or event, operator, recipient, conflicting member, and a suggested correction. If the recipient or target depends on a runtime expression, issue a blocking error only when the conflict can be proven.

Example diagnostic

```text
[ERROR] Wing 'Alpha' initial_orders
  ai-form-on-wing would order 'Alpha 1' to form on itself because
  it belongs to 'Alpha'. Assign the order to the other members individually.
```

### Regression tests and acceptance criteria

Add focused [validator tests](FSIF_to_FS2_Converter/Advanced_SEXP_Validator/tests/test_advanced_sexp_validator.py) and a [validation-only integration test](FSIF_to_FS2_Converter/tests/test_validate_only_mode.py) using a minimal FSIF fixture. Keep the playable mission intact.

| Test case | Expected result |
|---|---|
| Alpha wing initially forms on Alpha 1 | Error identifying the wing and member |
| An event orders Alpha to form on Alpha 1 through either wing assignment operator | Error identifying the event and member |
| Alpha 1 forms on itself through initial orders or an event | Error identifying the ship |
| Alpha 2, 3, and 4 individually form on Alpha 1 | Pass |
| A different wing forms on Alpha 1 | Pass |
| An event removes a formation goal | No assignment error |
| A dynamic target cannot be resolved statically | No unsupported self-targeting error |

Phase 1 is complete when the invalid fixture fails validation before FSO launches, the valid cases pass, and the full test suite and all four Act I missions validate without new failures.

```sh
python -m pytest
fsif-convert Ships_in_Company/fsif/sic_1_1.fsif --validate-only
fsif-convert Ships_in_Company/fsif/sic_1_2.fsif --validate-only
fsif-convert Ships_in_Company/fsif/sic_1_3.fsif --validate-only
fsif-convert Ships_in_Company/fsif/sic_1_4.fsif --validate-only
```

## Phase 2 — Audit other AI orders

Review each operator's FSO behavior before extending the rule. Record the allowed recipient classes, the target argument and type, and how FSO handles a target that belongs to the receiving wing. Check whether the engine skips the affected member. Add a failing case and a valid counterexample for each confirmed restriction.

Prioritize orders that can trigger engine assertions, then check for gaps in existing ship class and team restrictions. Preserve valid orders to friendly ships and wings.

## Phase 3 — Analyze mission logic across events

Build on the [mission SEXP checks](FSIF_to_FS2_Converter/validator/sexp_checks.py) and reuse parsed expressions. Begin with warnings that explain the relevant dependency chain. Promote a warning to an error only when the analysis rules out every valid path.

| Candidate check | Static detection potential | First case to investigate |
|---|---|---|
| Circular event dependencies | Moderate to high | Two events each require the other to succeed first, with no independent trigger |
| Contradictory arrival or departure conditions | Moderate | A cue requires a condition and its negation at the same time |
| Unreachable mission objectives | Moderate | Every success path requires an event that cannot fire |

Test each check against missions with alternative triggers, delayed conditions, and changing state. An independent trigger can make a dependency cycle valid.

## Use runtime failures to guide future checks

For each new engine failure, capture the FSO version, diagnostic, and smallest reproducing mission. Identify what the validator could know before launch. If the failure follows from those facts, add a regression test, implement the rule, and verify the corrected mission in FSO.

Expand the validator incrementally using real runtime failures as regression cases. Every deterministic engine assertion encountered during playtesting is a candidate for a permanent static validation rule. This would make NeuralFS progressively more reliable and reduce the number of expensive runtime playtest cycles required during mission development.

Keep runtime playtests for timing, emergent AI behavior, and combat difficulty. Static balance estimates can flag missions for review, but playtests establish how they actually play.