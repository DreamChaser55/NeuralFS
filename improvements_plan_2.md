# NeuralFS verification after Act III

## 12. Verification and rollout

### Run from the repository root

These commands work on the baseline. The example audit in the full suite should turn green after the first change. Use [developer setup](developer_setup.md) for the development environment.

```sh
python -m pytest -q tests/test_runtime_playtest.py tests/test_campaign_playthrough.py
python -m pytest -q FSIF_to_FS2_Converter/tests/test_mission_logic.py FSIF_to_FS2_Converter/tests/test_validate_only_mode.py FCIF_to_FC2_Converter/tests
python -m FSIF_to_FS2_Converter.fsif_to_fs2 Ships_in_Company/fsif/sic_3_3.fsif --validate-only
python -m FCIF_to_FC2_Converter.fcif_to_fc2 Ships_in_Company/Ships_in_Company.fcif --validate-only
python -m pytest -q
```

Run native tests separately on a [configured FSO installation](Documentation/runtime-playtesting.md#configure-the-game). The following PowerShell commands exercise the existing grant test and representative missions. Keep ordinary CI independent of native game availability.

```powershell
python -m neuralfs_playtest doctor
$env:NEURALFS_RUN_FSO_TESTS = '1'
python -m pytest -q tests/test_runtime_playtest.py::test_conditional_campaign_grant_in_real_game
python -m neuralfs_playtest run Ships_in_Company/fsif/sic_1_1.fsif --case on-station --campaign Ships_in_Company/Ships_in_Company.fcif --speed 4
python -m neuralfs_playtest run Ships_in_Company/fsif/sic_1_4.fsif --case jump-on-recall --speed 4
python -m neuralfs_playtest run Ships_in_Company/fsif/sic_3_1.fsif --case by-hand --speed 4
python -m neuralfs_playtest run Ships_in_Company/fsif/sic_3_2.fsif --case false-bearing --speed 4
python -m neuralfs_playtest run Ships_in_Company/fsif/sic_3_3.fsif --case close-the-list --speed 4
```

### Acceptance matrix

| Level | Required evidence |
| --- | --- |
| Each change | Reproducible failing fixture before the fix, corrected counterpart, focused tests and a compatibility test. Verify current live, scripted single-mission and recorded replay behavior. |
| Converter releases | Run the complete Python suite, validate all examples twice, compare precise diagnostic deltas and compare generated files with the baseline. Ignore only the generated FS2 creation and modification headers. FC2 must remain byte-identical for unchanged input. |
| Native runner releases | Exercise the 32 current standalone scenarios with their 162 mission checks and run campaign-specific checks in context. Record each pass, failed assertion, inconclusive result and runner error. Investigate variation with unchanged expectations and repeated runs. |
| Campaign integration | Run the new complete route at 1× and 4×. Require ten advancing debriefs, nine verified transitions to new missions, all 22 primary goals on advancing sorties, no unexplained assertion failures, and the final native ending. Run a forced first-mission replay and a checkpoint restore separately. Historical retry counts and exact combat timings are observations only. |
| Public-data boundary | Test that internal events, hidden targets, unrevealed stages, verifier inventory and assertions never enter the pilot feed. Check that author-only HTML, diagnosis and evidence are unavailable during active flight. |

Archive machine-readable summaries with source, scenario, generated-file and engine hashes, profile, difficulty, speed changes, run and attempt IDs, first unmet check, diagnosis and timing metrics. Link native traces locally. Commit compact synthetic fixtures and documented expectations. Keep game binaries, private pilots and machine-specific logs out of the repository.

### Release boundaries

1. **Runner.** Ship scripted campaigns behind `--case`, preserving live operation by default. Keep a reference full-scan path while validating incremental reads. On reader inconsistency, rebuild from the public log and record the fallback. Gate new actions on protocol support.
2. **Validator.** Release each advisory with its regression pair and example comparison. Promote warnings to errors only with evidence that every required completion path is blocked. A new rule must not change generated gameplay.
3. **Authoring.** Publish the versioned schema, migration examples, downgrade guidance and equivalence tests before enabling 1.1 authoring. Keep 1.0 examples usable. The viewer remains opt-in.
4. **Documentation.** Update [runtime playtesting](Documentation/runtime-playtesting.md), the [cockpit guide](Documentation/playtest-cockpit.md), [FSIF specification](Documentation/fsif/specification.md), [authoring guide](Documentation/fsif/authoring-guide.md), [converter CLI](Documentation/fsif/converter/cli.md) and [README](README.md) with the features as they ship. Keep the agent skill, editor instructions and synchronization tests aligned with the supported interfaces.
