# NeuralFS implementation plan after Ships in Company Act III

**Baseline** · 14 December 2026 · commit `30cadf5` · FreeSpace Open 25.0.0 · `fsport25`

[Evidence and first change](#1-baseline-and-evidence) · [Delivery order](#2-delivery-order-and-shared-constraints) · [Act II integration](#8-f--integrate-static-analysis-with-the-act-ii-plan) · [Verification and rollout](#12-verification-and-rollout)

The first deliverable is a repeatable, unattended flight of [Ships in Company](Ships_in_Company/Ships_in_Company.fcif) from the opening briefing through the native ending. A developer should be able to change a mission, rerun the campaign, and see which observation, action, goal or transition first diverged. The second deliverable is earlier detection of mission defects, including the case where a successful landing leaves a primary goal failed.

This plan extends the [Act II static analysis plan](act_ii_static_analysis_plan.md) and [earlier validator plan](validator_enhancement_plan.md). Those documents retain their fixtures and rule details. The interfaces, identifiers, limits and performance targets proposed below are design decisions to test. Commands marked **proposed** require implementation.

## 1. Baseline and evidence

Use small, deterministic fixtures for automated regressions. Use the checked-in missions as positive controls and native flights to settle questions about FSO behavior. Historical run directories are local and ignored by Git. Tests must work on a fresh checkout.

| Observation | Evidence from development | Regression to build |
| --- | --- | --- |
| A full campaign needed external scripting | The live pilot completed 10 missions in 15 sorties, with 9 advances to new missions, 5 replays and 22 primary goals credited across the successful sorties. The report contained native progression evidence and zero named scenario checks. | Execute the existing mission policies locally and evaluate their checks in the correct sortie. |
| A successful debrief could hide a failed goal | In [Close the List](Ships_in_Company/fsif/sic_3_3.fsif) at 791.41 s, the success stages appeared while `Get the fleet through` changed from incomplete to failed. [The Last Way Out](Ships_in_Company/fsif/sic_1_4.fsif) used the same termination pattern. | Restore immediate termination in a fixture. Compare it with the corrected `Receiving watch` and `On deck` events. |
| A command could arrive too late | At 4× speed the median observation-to-receipt delay was 10.1 simulation seconds over 80 non-launch commands. The maximum was 40.1 s. [By Hand](Ships_in_Company/fsif/sic_3_1.fsif) needed four retries. Taking the two-minute bearing led to identification at 189.09 s, before the 240 s deadline. | Replay the public observations with both cue choices. Measure reader, policy, publication and engine delays separately. |
| A jump could go unconfirmed | In [False Bearing](Ships_in_Company/fsif/sic_3_2.fsif), FSO received a jump request at 233.18 s. There was no `warp_started` before timeout at 735.01 s. The same source later passed. | Feed a missing start, a delayed start and a normal departure into the warp monitor. The reason for the original failure remains unknown. |
| The first failed check could be secondary | A blocked inspection at 234.59 s in a standalone By Hand run surfaced as missing debrief text. Two early finale runs ended in pilot death before later events could fire. | Keep assertion evidence and identify the earliest supported explanation separately. |
| The pilot needed extra navigation aids | Both carrier recoveries used escort-list handoffs to steer from Home to the bay. Standard `approach` stops at 240 m. | Fly a disposable approach with visible references, verify speed and heading, and exercise a missed approach. |

### First change — restore a trustworthy test baseline

1. Run `python -m pytest -q` with native tests disabled. At this revision 1,162 tests passed and 15 skipped in the reference Windows run. Three example subtests failed on Act III warnings. Two unrelated Windows junction tests failed inside the sandbox and passed when rerun with junction creation available. Record environment limitations separately.
2. Update only the example expectations in [test_agent_prompts_sync.py](tests/test_agent_prompts_sync.py) first. Commit `6551e86` already accounts for the two Act II exceptions mentioned in the earlier plan. Replace the single-warning assumption with an exact per-file list of warning subjects and counts. Check each bullet, independently of the shared warning header.
3. Preserve the existing one-warning fixtures for 1.4, 2.2 and 2.3. Add three for 3.1 (Sounder cargo, the missing initial escort listing for Sounder and Lamia, force balance), one for 3.2 (force balance) and seven for 3.3 (Beta 1–3 and Gamma 1–4). Fail on a new, missing, duplicated or misattributed warning. Keep all other clean examples and the FCIF clean.
4. Save a reproducible manifest of example paths, hashes, diagnostics and conversion results in test output. Compare new changes with `30cadf5` while retaining the historical Act II comparisons against `608d53a`. Avoid requiring a Git history checkout in unit tests.

**Exit check.** The three previously failing example subtests pass. Injecting an extra warning into a copy of any fixture still fails the test. No campaign or game file changes are needed for this step.

## 2. Delivery order and shared constraints

| Slice | Work | Prerequisite | Independently demonstrable result |
| --- | --- | --- | --- |
| A | [Scripted campaign execution and assertion isolation](#3-a--scripted-full-campaign-playthroughs) | Baseline | A two-mission fixture retries, advances, resumes and terminates. |
| B | [Incremental cockpit reads and bounded cue handling](#4-b--cockpit-latency-and-reliable-command-delivery) | Existing protocol tests | Old and new readers agree across 11,059 public records. |
| C | [Failure explanations and warp confirmation](#5-c--failure-diagnosis-and-warp-confirmation) | Existing trace schema | A missing warp start is reported promptly with its original decision. |
| D | [Campaign inventory and save verification](#6-d--campaign-equipment-and-persistence) | A for whole campaigns | The Medusa grant survives reopening the 1.2 briefing. |
| E | [Precise flight controls and recovery](#7-e--precise-navigation-and-carrier-recovery) | B and C for timing and diagnostics | Both carrier recoveries can be flown through ordinary controls. |
| F | [Act II analysis and mission termination timing](#8-f--integrate-static-analysis-with-the-act-ii-plan) | Baseline, then Act II rule dependencies | Immediate termination raises a targeted warning. Corrected missions stay clean of that warning. |
| G | [Structured diagnostics and acknowledgements](#9-g--structured-diagnostics-and-intentional-warnings) | Baseline | Intentional warnings stay visible and unexpected ones fail the example audit. |
| H | [Reusable conditions](#10-h--reusable-fsif-conditions) | Shared parsed expressions and source locations from F and G | Inline and expanded missions generate equivalent FSO content. |
| I | [Spatial and event visualization](#11-i--offline-mission-visualization) | Existing geometry for the first view, F for dependency overlays | An offline report explains positions, uncertain timing and dependencies. |

Start A and the first Act II rule immediately after the baseline. B, C and diagnostic identifiers in G can proceed independently. Ship each change with its own tests. The full campaign run is the integration check for A–E. Keep the two authoring features H and I optional.

- Preserve `run`, live `playthrough`, `--replay`, existing MCP calls and the current process exit codes. Keep default operation compatible with Python 3.9 and the [declared package dependencies](pyproject.toml).
- The pilot consumes only public observations from `cockpit.jsonl`. Private scenario checks, internal events, source, full traces and diagnostic conclusions stay with the verifier. Test this boundary in both local and MCP modes.
- Use isolated pilots and disposable candidate missions. Preserve the expected assertions during a repair trial. Keep existing scenario deadlines and success criteria unless a separate mission-design change explicitly revises them.
- Use simulation time for flight deadlines and monotonic wall time for process stalls and transport measurements. Record the time domain on every new metric.

## 3. A — scripted full-campaign playthroughs

### Public interface

Add an optional `--case` selector and `--scenario` override to `playthrough` in [the CLI](neuralfs_playtest/__main__.py). With no selector, retain live operation. Resolve the default scenario by replacing the FCIF suffix with `.playtest.yaml`. An explicit scenario requires a case. Reject scripted selection together with `--replay`. Permit `--resume-run` only after revision and policy checks.

**Proposed** `Ships_in_Company/Ships_in_Company.playtest.yaml`

```yaml
version: 1
campaign: Ships_in_Company.fcif
cases:
  complete-campaign:
    max_attempts_per_mission: 5
    require_campaign_completion: true
    require_all_primary_goals: true
    missions:
      sic_1_1: on-station
      sic_1_2: on-station
      sic_1_3: on-station
      sic_1_4: on-station
      sic_2_1: quiet-passage
      sic_2_2: rear-guard
      sic_2_3: observe
      sic_3_1: by-hand
      sic_3_2: false-bearing
      sic_3_3: close-the-list
```

```sh
python -m neuralfs_playtest playthrough Ships_in_Company/Ships_in_Company.fcif --case complete-campaign --speed 4
```

The FCIF owns mission order and advance conditions. The scenario selects case names from adjacent mission sidecars. Resolve `campaign` relative to the scenario, require it to match the supplied FCIF, and reject duplicate YAML keys, ambiguous normalized stems, missing slots, unknown cases, invalid limits and extra entries before starting FSO. Use the same workspace path restrictions as existing MCP calls.

For a deliberate replay test, let a mission entry also accept a mapping such as `{first_attempt: early-jump, subsequent: on-station, expect_first_replay: true}`. Validate both cases up front. Use each case's own assertions and persist which attempt is next. Count a requested replay as covered only when FSO actually repeats that mission and the selected failure-path checks pass.

### Implementation

1. Extract the parsing and validation in [runner.py](neuralfs_playtest/runner.py) `case_policy` into a reusable loader. Keep single-mission snapshot behavior. For campaigns, snapshot the manifest and each selected sidecar separately, with hashes, relative paths and selected names. Preserve their original checks, including `campaign_checks`.
2. Replace the single global watch list, marker filter, timeout and sampling interval in scripted campaign setup with per-mission settings. Use the existing `briefing_markers` and `safe_stages` filters. Reset settings, rule position, pending cues, action state and watched-event history at every attempt in [pilot.lua](neuralfs_playtest/pilot.lua) and the supervisor. Retain the current defaults for live flights.
3. Keep [CampaignProgress](neuralfs_playtest/campaign.py) responsible for native advancement, replay, checkpoints and ending. Wait for the verified briefing gate. Publish exactly one `launch` using its observation ID and wait for its receipt. A wrong briefing blocks launch. Drive subsequent objectives with the existing ordered public-cue policy, including preemption by later recall cues.
4. Partition evidence by `(run, attempt, mission)` before calling [evaluate](neuralfs_playtest/protocol.py). Project `mission_debrief` to the existing `debrief` check shape. Associate the next verified handoff and briefing inventory with the preceding attempt using explicit source and destination keys. Use the preceding debrief time for the transition in that check window and retain the original timestamps. A new sortie resets mission time to zero.
5. Keep separate results for native progression, primary goals and scenario assertions. Apply the primary-goal requirement only to advancing sorties. Leave the authored FCIF condition authoritative. Require a native terminal record after the last advance. Preserve inconclusive results for missing prerequisites and uninspected stages.
6. Count the initial launch against the attempt limit. Allow a retry only after a native replay request and a verified return to the same briefing. Keep unsuccessful attempts in the report. An expected replay passes only if its own checks pass. An unexpected replay is recorded as a retry, with the case result and cause retained. Never erase a confirmed assertion failure, accept a wrong advance or retry a runner error until it looks successful. On exhaustion, stop at the briefing with the checkpoint and diagnosis.
7. Save case selection, assertion summaries, per-mission attempt counts and scenario hashes with the existing checkpoint. Continue checking mission and campaign revisions, including the current narrow timestamp exception. Restore only from a verified checkpoint. Reject changed policies on a scripted resume. Preserve live resumes of old checkpoints. Keep replay decisions scoped to their original attempt.
8. Add an optional case selector to `start_campaign` in [tools.py](neuralfs_playtest/tools.py). Expose progress and the terminal review. Prevent live and scripted publishers from controlling the same flight concurrently. Preserve attachment, observation and read-only review of scripted runs.

**Result policy**

| Observation | Result |
| --- | --- |
| Native ending reached, required route checks passed, only expected replays | Passed |
| Unexpected replay followed by success | Keep the successful progression and report the retry. Preserve any failed assertion. Unresolved required evidence keeps the result inconclusive. |
| Wrong briefing, missing required advance, proven check mismatch or failed primary on a required advancing flight | Mission assertion failed |
| Pilot loss before verification, exhausted attempts or unavailable required observations | Inconclusive unless a definite failure was already observed |
| Invalid setup, corrupt run state or infrastructure failure | Runner error with the last verified checkpoint, if any |

**Acceptance.** Extend [campaign tests](tests/test_campaign_playthrough.py) with repeated mission names across attempts, stale receipts, missing debrief, invalid next briefing, premature ending, checkpoint tampering and a resumed success. Include a fixture where a later success would incorrectly satisfy a prior failed check if the trace were pooled. At the current revision the ordinary route selects 99 mission checks and four campaign checks across ten advancing attempts. Report their individual verdicts and native progression separately. Add a dedicated replay fixture selecting `early-jump` once and `on-station` on the next attempt. Verify that only the second attempt releases the flight.

## 4. B — cockpit latency and reliable command delivery

### Incremental reads

[protocol.py](neuralfs_playtest/protocol.py) already implements `records(path, offset)`. The supervisor uses it incrementally, while `observe` and `submit` reread the entire public file. A late observation on the 10 MB campaign log took about 135 ms locally. This explains part of the overhead. The measured 10.1 seconds includes policy decisions, tool transport and game scheduling.

1. Add a public-record reader owned by the active run. Track file identity, byte offset, last complete record ID, phase, current attempt, latest cockpit sample, receipts by decision and a bounded index of recent events. Keep the public `after` argument an observation ID. Keep byte offsets internal.
2. Consume complete newline-terminated records only. Handle partial UTF-8 lines, malformed complete rows, rotation, truncation, run changes and reattachment. Rebuild on inconsistent identity or ID regression. For an older cursor, seek from a sparse index or rescan on demand. Never silently omit radio messages or objective receipts.
3. Refresh inside `publish_lock` immediately before validating a submission. Retain stale-attempt rejection, briefing authorization, immutable decision slots, expiration, previous-receipt checks and idempotent retry. Separate processes must agree without sharing memory. Keep the existing disk format readable.
4. Record observation ID, action, receipt, mission-time delta and local monotonic timings for reading, matching and publishing. Report p50, p95, maximum and expired actions by mission and speed. Mark missing timestamps unknown. Exclude launches from flight-latency comparisons.

**Tests and targets.** Generate a deterministic public stream of at least 11,059 rows with multiple attempts. Compare the incremental result with a reference full scan at every phase boundary, selected historic cursors, and every split point of a short stream. A warm read with no appended data must parse zero old rows. Use bytes read and records parsed as stable CI checks. On the reference machine target at least a 5× median improvement for warm late-run polls over 30 iterations. Publish the machine, file size and timings. Keep wall-time benchmarks out of pass/fail unit tests.

### Bounded cue handling and speed

- Start with the local rule scheduler in A. For live pilots, add an opt-in queue of at most eight validated `when`/`do` pairs, scoped to one attempt. Reuse public condition matching and objective validation. Give each rule an expiry and cancellation ID. An explicit manual objective cancels pending automatic actions. Clear the queue at debrief, death, disconnect or attempt change. Record the triggering public cue and ordinary receipt so replay remains possible.
- Add an optional speed request using the existing 1×, 2× and 4× choices. Validate the FSO control in a disposable flight before exposing it through the CLI and MCP. Record requested and observed changes. Restore the configured default at the next launch. Treat an unsupported change as blocked. Never rescale mission timers or extend assertion windows.
- Compare By Hand at 1× and 4× with fixed cue streams. Test the original last-minute cue and the earlier bearing separately. Keep the original deadline and require actual identification. Measure the effect of scheduling independently from choosing a better cue.

## 5. C — failure diagnosis and warp confirmation

### Explain the first divergence

Add a post-flight analysis pass after `evaluate` and campaign reconciliation in [runner.py](neuralfs_playtest/runner.py). Preserve `status`, `checks`, `first_unmet`, exit codes and raw traces. Add a versioned `diagnosis` object to `result.json` and a concise summary to `review_run`.

| Field | Contract |
| --- | --- |
| `category` | `mission_logic`, `pilot_capability`, `pilot_execution`, `engine_action`, `assertion`, `infrastructure` or `unknown` |
| `confidence` | `observed` for direct evidence, `inferred` for a plausible link and `unknown` when evidence is insufficient |
| `evidence` | Run, attempt, mission, simulation time, event or observation ID, decision ID and relevant trace references |
| `effect` | First affected expectation, subsequent missed checks and terminal result |
| `source` | Authored field or named event and generated location where available, with revision hashes |

Build a chronological chain from public cue through decision, receipt, observed action and expected result. First identify hard stops such as process errors, pilot loss or a deadline. Trace back only through related decisions and prerequisites. A blocked action superseded by a successful action is weak evidence. Keep multiple plausible explanations when the trace cannot distinguish them. A late stage assertion alone cannot establish faulty mission logic.

**Acceptance.** Use synthetic traces for a failed inspection followed by a missed deadline, pilot loss before rescue, missing warp start, a genuine missing success stage, a wrong campaign transition and a harmless target change. Keep the original assertion verdict visible in every case. Verify that `read_source` selects the failed sortie after later retries. The live observation surface must never expose the analysis.

### Confirm warp progress

In [pilot.lua](neuralfs_playtest/pilot.lua), an objective currently receives `sent` after the warp input. Preserve that receipt. Track the outstanding request beyond the lifetime of the input action, using its original decision and attempt.

| State | Evidence and next step |
| --- | --- |
| Requested | Record the input once. Wait for `warp_started` or a directly observed later phase. |
| Started | Wait for `warp_departed`, a native debrief or a confirmed cancellation. |
| Departed | Stop issuing flight controls. Wait for the debrief under the existing transition and process timeouts. |
| Unconfirmed or interrupted | Publish one actionable receipt, retain evidence and let the policy reassess. Suppress duplicate input while departure is active. |
| Closed | Clear state on debrief, death or new attempt. A bay recovery can reach debrief without a warp. |

Start with a configurable 15 simulation-second warning for a missing start. Calibrate against successful flights at each supported speed. Track a separate start-to-departure limit and use wall time when the simulation clock is stopped during transitions. A late start closes an outstanding warning. Never infer the engine's reason from missing evidence alone. Automatic retries default to zero. A scenario may allow one fresh request after a new observation confirms the pilot is still in flight and warp has not started.

**Acceptance.** Replay the 233.18 s request followed by silence. With the proposed threshold the diagnostic should appear near 248.18 s, well before the 735 s case deadline. Test a normal 237.94 s start and 242.65 s departure from the passing flight, a skipped intermediate sample, a late start, an interrupted jump, a duplicate request and a direct landing. Keep “requested” distinct from “departed” in all reports.

## 6. D — campaign equipment and persistence

The [FCIF unlock analysis](FCIF_to_FC2_Converter/campaign_unlocks.py) proves which grants are guaranteed on an advance path. The current native `next_ship` probe inspects one class at the following briefing of a single-mission test. Extend this into a per-briefing inventory check for a full campaign.

1. Probe the installed FSO build for readable ship and weapon permissions, pools, assigned slots and locked wings. Document which values are available for the supported profile. Report unsupported values as unknown. Do not equate an equipped weapon with permission to select it.
2. Extract the existing single-handoff probe in `atBriefing` into a reusable reader. Emit a private inventory record before each `briefing_ready` and retain the actual launch loadout for every sortie. Keep the legacy `selectable_ship` record for existing scenarios. Add a weapon equivalent where supported.
3. Compare the initial inventory with the FCIF starting set, the next briefing with guaranteed grants and the launch with the mission's allowed equipment. Account for optional grants, locked slots, exhausted pools and authored carryover. Use [campaign_missions.py](FCIF_to_FC2_Converter/campaign_missions.py) to resolve mission context. Report permission, spare count, equipped slots and selectability separately.
4. Save the verified snapshot and its provenance with the checkpoint. Reopen an isolated copy of the pilot and compare the same briefing before launch. Show added, missing and changed items. Fail a proven mismatch. Mark a requested but unobservable property inconclusive. Keep static guarantees and native evidence in separate report fields.

**Acceptance.** For 1.1 verify the Apollo, Avenger, Interceptor and Fury starting inventory. An early departure repeats 1.1 with the Medusa locked. Successful clearance grants the Medusa and Tsunami for 1.2. Verify a Medusa with zero spares can be unlocked while unavailable to Alpha. Check persistence after reopening. Test an optional grant, an exhausted pool, an intentionally altered save and unsupported weapon evidence. Retain the existing [conditional campaign grant tests](tests/test_runtime_playtest.py).

## 7. E — precise navigation and carrier recovery

Extend the pilot in two increments. First expose ordinary flight controls, then compose them into a recovery procedure. Preserve the current `approach` default and existing `escort` options so recorded decisions remain usable.

| Proposed control | Behavior | Completion or blocked evidence |
| --- | --- | --- |
| `approach` with `standoff_m` | Brake toward a chosen radius around a charted, visible marker. Default to 240 m. | Measured range and speed, or lost reference |
| `face` | Rotate toward a visible target with a configurable angular tolerance. | Heading error held within tolerance for a short interval |
| `set_speed` | Request a forward speed in m/s within the aircraft's available range. | Measured speed, sustained limitation or timeout |
| `match_speed` | Follow a visible target's movement without requiring an escort-list slot. | Relative speed and separation, or lost contact |
| `fly_through` | Cross a visible mark along the approach direction without braking at the center. | Directional plane crossing within a specified radius |
| `land` | Fly the approach mark, turn onto a visible centerline and decelerate for the threshold. | Native recovery and debrief, wave-off, lost reference or timeout |

- Update [protocol validation](neuralfs_playtest/protocol.py), [CLI options](neuralfs_playtest/__main__.py), [MCP schemas](neuralfs_playtest/tools.py), Lua input parsing and dispatch, replay serialization and [cockpit documentation](Documentation/playtest-cockpit.md) together. Reject invalid combinations, non-finite numbers, missing targets and out-of-range values before publishing. Negotiate new controls through a protocol capability or version check.
- Use only charted references, legitimate target selection and visible cues. Apply normal steering and throttle. Never teleport the fighter, query hidden mission triggers, mark a goal complete or force a debrief. Track braking distance, target-relative motion and alignment. Release controls on interruption or expiry. Abort an unsafe or lost approach and allow a fresh attempt.
- Verify distance, speed and facing independently in the private trace. Use the existing ship-relative approach and threshold checks in 1.4 and 3.3 as acceptance evidence. The player-facing limit remains 40 m/s. Do not hard-code Renown's geometry or marker names into the runner.

**Acceptance.** Exercise overshoot, moving targets, a receding reference, occlusion, high entry speed, wrong heading, early approach, go-around, deadline and a solo jump after recall. Fly both current landing scenarios unchanged. Then test a disposable variant without the escort-list workaround while retaining visible player cues. Require credited landing goals and the correct campaign handoff or ending before considering any cleanup of the authored missions.

## 8. F — integrate static analysis with the Act II plan

Use one event index for both plans. Build it from [SexpCache](common/sexp.py) and [iter_mission_sexps](FSIF_to_FS2_Converter/Advanced_SEXP_Validator/advanced_sexp_validator.py). Store field path, owner, prerequisites, branch polarity, delays and units, actions, resets and reference edges. Preserve unknowns. Keep operator type checking in the advanced validator and cross-event checks in [mission_logic.py](FSIF_to_FS2_Converter/validator/mission_logic.py) through [sexp_checks.py](FSIF_to_FS2_Converter/validator/sexp_checks.py). Run the same checks in normal conversion and `--validate-only`.

### Sequence and ownership

| Order | Existing work to retain | New use in this plan |
| --- | --- | --- |
| F1 | [Act II step 1](act_ii_static_analysis_plan.md#1-distinguish-initial-presence-from-logged-arrival) on initial presence and logged arrivals | Keep the Vishnu launch regression first. Record cue ownership in the shared index. Retain the delayed-entry and multi-wave counterexamples. |
| F2 | [Act II step 2](act_ii_static_analysis_plan.md#2-check-debriefing-coverage-by-outcome) on debrief truth tables | Preserve 80 fixture combinations, 37 stages, the no-result path, shared appendices and the 4,096-assignment bound. Reuse its outcome facts when available. |
| F3 | [Act II step 3](act_ii_static_analysis_plan.md#3-check-changing-state-across-events) on changing state | Preserve competing-report, survivor and continuous-hold checks. Record prerequisites for goal settlement at mission end. |
| F4 | [Act II step 4](act_ii_static_analysis_plan.md#4-add-conservative-timing-and-visibility-advisories) on timing and visibility | Retain radio spacing, travel time and early reveal. Add the separate termination rule below. Share geometry with the viewer. |
| Independent | [Class diagnostics](act_ii_static_analysis_plan.md#independent-improvement-for-class-diagnostics) | Keep curated classes authoritative. Distinguish an excluded variant from a typo in both ship and SEXP diagnostics. |

Ship these as separate reviews. The termination fixture can be written immediately. Its analysis can follow F3 as soon as the dependency index exists. Do not duplicate the Act II truth-table evaluator or infer success from the spelling of an event name.

### New rule — ending before a goal is credited

1. Index primary goal formulas and each reachable `end-mission` action. Start with one-shot event `E` whose own action terminates the mission and a primary goal `G` requiring `is-event-true-delay E 0`. Distinguish required dependencies from alternatives. An unrelated `or` branch may already have satisfied the goal.
2. Follow action guards and prerequisite paths. Identify whether the terminating branch can establish the last condition for `G` during that same evaluation. Check for an earlier guaranteed goal-success guard. Treat resets, unresolved variables, optional paths and unknown operators conservatively. Do not warn on every forced ending or on an intentional failure exit.
3. Issue one advisory per termination site and affected goal under the proposed code `GOAL_PENDING_AT_END`. Include the event, goal, source location, dependency and a repair suggestion. During FCIF validation, add context if that event also controls advancement. Never assume every campaign requires every primary goal.
4. Recommend a separate completion event followed by a termination event guarded by goal success. Check that the added guard itself is reachable and cannot deadlock the mission. Keep the existing corrected timing for 1.4 and 3.3. Never insert an arbitrary sleep or silently rewrite authored logic.

**Regression pair.** In copies of 1.4 and 3.3 move `end-mission` into `Flight complete` and remove the separate termination event. Expect a warning naming `Return to the fleet` or `Get the fleet through`. Restore the originals and expect the warning to disappear. Include independent alternatives, separate failure exits, optional goals, explicit goal confirmation and unknown dynamic references. Recheck the native debrief, credited primary and next briefing or ending. A successful debrief stage alone is insufficient.

### Evidence for the earlier rules

Retain the 12 Act II scenarios and their original 78 mission assertions. Add distinct checks for a single contact report, no late survivor call, first visible buoy ranges and an uninterrupted Rally hold. Use the same timestamp and observation conventions as B and C. Keep combat balance, pilot survival, delivery order and actual sensor exposure subject to flight tests. A partial static analysis must report its limits.

## 9. G — structured diagnostics and intentional warnings

Start with stable identifiers and source locations. Introduce new FSIF authoring fields only after the diagnostic representation is dependable.

1. Extend [validator/core.py](FSIF_to_FS2_Converter/validator/core.py) with a diagnostic record carrying code, severity, authored field, canonical subjects, message, optional evidence and suggested correction. Preserve the existing text output and warning/error lists during migration. Assign identifiers first to balance, detached wing-style names, cargo visibility, escort-list warnings and the new timing rule.
2. Emit a machine-readable report on explicit request. Sort deterministically by source location, code and subject. Deduplicate identical findings without merging different ships. Check that two successive validations agree. Update the example test to compare identifiers and exact subjects once available.
3. Gate new `validation` and `conditions` fields behind a proposed opt-in FSIF 1.1 revision. [The current loader](FSIF_to_FS2_Converter/mission_loader.py) accepts only 1.0 and [FSIFDocument](FSIF_to_FS2_Converter/data_models.py) forbids unknown fields. Preserve strict 1.0 behavior and keep FCIF 1.0 unchanged. Introduce separate versioned input models and tests before using either extension in a shipping mission.
4. Allow an acknowledgement only for an explicitly eligible advisory with an exact code, authored scope, subject and nonblank rationale. In the proposed syntax, expand a subject list to individual matches. For a mission-level warning use an explicit mission scope. Never allow a wildcard, an error acknowledgement or a global warning switch.

**Proposed** FSIF 1.1 excerpt

```yaml
validation:
  acknowledgements:
    - code: STANDALONE_WING_MEMBER_NAME
      field: entities.ships
      subjects: [Beta 1, Beta 2, Beta 3]
      reason: Each aircraft has an independent carrier recovery cue.
```

Keep acknowledged diagnostics in both human and structured output, with separate totals. An unknown code, forbidden severity or malformed scope is a schema or validation error. An unmatched acknowledgement is a stale-entry warning. CI should flag stale entries and unexpected warnings. Keep an exact warning baseline for all existing 1.0 missions. Do not migrate all missions just to silence output.

**Acceptance.** Acknowledging the three Beta aircraft leaves all four Gamma diagnostics visible and unacknowledged. Rename one ship, duplicate an entry, omit the reason, add another warning and attempt to acknowledge an error. Verify each outcome. Require the same generated game content with and without acknowledgement metadata.

## 10. H — reusable FSIF conditions

Start with named, parameterless Boolean expressions. Defer parameters, action macros and external includes until expansion, source mapping and compatibility are proven.

**Proposed** FSIF 1.1 excerpt

```yaml
conditions:
  flight_active: |-
    ( not ( or ( is-cargo "Cleared" "Home" )
               ( is-cargo "Recalled" "Home" ) ) )
```

An authored expression can use `( fsif-condition "flight_active" )` in a Boolean position. The reference is an authoring construct. Only ordinary FSO expressions may reach engine files.

1. Retain the YAML root and source spans. Extend [scalar-style validation](FSIF_to_FS2_Converter/validate_sexp_scalar_styles.py) to definitions. Validate unique names and reject case-folded collisions, undefined references, non-Boolean expressions and side effects. Keep literal block scalars for SEXP fields.
2. Parse using the shared expression parser. Build a dependency graph, report the full cycle on recursion and expand in topological order. Start with limits of 32 nested references and 10,000 expanded nodes per field. Enforce a total expansion budget per mission before allocation. Include both definition and use locations in errors.
3. Implement a shared normalization function for the mission loader, `MissionFile.read` in the FCIF converter and the runner's `safe_stages` path. These currently read mission YAML independently. Ensure the advanced validator, mission logic, unlock audit, game writer and viewer consume equivalent expanded trees. Preserve original text and hashes for repair evidence. Never mutate cached source trees.
4. Revalidate expanded operators and arguments normally. Ensure quoted strings, comments and similarly named entities remain untouched. Detect leftover authoring operators before writing. Retain the original path for 1.0 inputs.

**Acceptance.** Compare inline and factored versions of the repeated `flight_active` guard in a temporary 1.4 fixture. Compare parsed expressions, diagnostics, debrief visibility, FCIF advancement and unlock results, and generated files after excluding only generated mission timestamps. Test a nested condition, two uses in different events, a cycle, an action in a definition, unknown names, malformed scalar styles and budget exhaustion.

## 11. I — offline mission visualization

Add a read-only, opt-in report using the normalized mission model and the geometry from [spatial.py](FSIF_to_FS2_Converter/validator/spatial.py). Keep normal conversion and validation free of visualization side effects.

**Proposed command**

```sh
python -m FSIF_to_FS2_Converter.fsif_to_fs2 Ships_in_Company/fsif/sic_3_3.fsif --validate-only --report-html close-the-list.html
```

1. Export a small versioned data model with entity IDs, team, position, orientation, waypoint order, jump nodes, known bounds, arrival method and source location. Include ship-local trigger volumes with their reference frame. Label unknown geometry and approximate radii explicitly.
2. Render a self-contained HTML file with plan and elevation views, pan, zoom, filters and a selectable entity list. Add an orbitable 3D view after verifying axis conventions against known positions. Highlight routes, intersections, bay approaches and trigger volumes. Distinguish the launch configuration from later scripted moves and uncertain arrival positions.
3. Add a dependency graph using F's event index. Show known prerequisite delays, conditional branches, goals, reset edges and terminal actions. Place fixed times on a timeline. Label conditional times as relative or unknown. Never imply that an unresolved route has a predicted arrival time.
4. Allow an optional completed trace overlay only when mission revisions match. Distinguish observed motion from authored paths. If the trace lacks positions, show event times and observed ranges only. Keep verifier data out of active pilot tools. Escape authored text and embedded JSON, avoid external network requests and provide a keyboard-accessible tabular fallback.

**Acceptance.** Use 1.4 for moving reference frames, 2.2 for delayed visibility, 2.3 for lookout distances and 3.3 for landing volumes. Test a rotated and translated carrier, a conditional arrival, a reset edge, hostile HTML in a label and a mismatched trace. Check extracted geometry numerically and review the rendered report offline. No browser dependency should be required for ordinary conversion.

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
