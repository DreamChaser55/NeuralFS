import pytest
from common.sexp import SexpCache
from FSIF_to_FS2_Converter.mission_loader import load_mission_from_fsif
from FSIF_to_FS2_Converter.validator.event_index import EventIndex
from FSIF_to_FS2_Converter.validator.outcomes import coverage
from _fsif_test_helpers import REPO_ROOT, make_validator


def example(stem):
    return load_mission_from_fsif(str(REPO_ROOT / "Ships_in_Company/fsif" / (stem + ".fsif")))


@pytest.mark.parametrize("stem, combinations, stages, success", [
    ("sic_2_1", 28, 12, 4), ("sic_2_2", 28, 11, 3), ("sic_2_3", 24, 14, 6),
])
def test_act_ii_outcomes(stem, combinations, stages, success):
    mission = example(stem)
    report = coverage(EventIndex(mission, SexpCache()))
    assert not report["findings"] and not report["partial"]
    assert report["assignments"] == combinations and report["stages"] == stages
    for name, counts in report["counts"].items():
        assert set(counts) == {success if name == "Flight complete" else 1}
    mission.debriefing.stages.pop()
    validator = make_validator(mission)
    validator.validate_debriefing()
    assert any("gap" in message and "False" in message for message in validator.warnings)


def test_overlapping_results_partial_analysis_and_budget():
    mission = example("sic_2_1")
    stage = mission.debriefing.stages[5]
    stage.display_condition = f'(or {stage.display_condition} (is-event-true-delay "Ammunition lost" 0))'
    report = coverage(EventIndex(mission, SexpCache()))
    assert report["findings"][0]["stages"] == [6, 7]
    stage.display_condition = "(has-time-elapsed 10)"
    index = EventIndex(mission, SexpCache())
    assert coverage(index)["partial"]
    assert coverage(index, 4)["partial"]
    assert not coverage(index, 4)["assignments"]


def warnings(mission):
    validator = make_validator(mission)
    validator.validate_mission_logic()
    return validator.warnings


def test_reciprocal_guards_and_live_survivor():
    mission = example("sic_2_2")
    assert not warnings(mission)
    events = {e.name: e for e in mission.events}
    for name in ("High contact", "Drive charging"):
        other = "Drive charging" if name == "High contact" else "High contact"
        event = events[name]
        event.formula = event.formula.replace(f'( not ( is-event-true-delay "{other}" 0 ) )', "( true )")
    assert any("High contact then Drive charging" in w and "Drive charging then High contact" in w
               for w in warnings(mission))
    events["Last scout"].formula = '(when (is-event-true-delay "Count scouts" 1) (send-message "#Command" "High" "Breakaway"))'
    assert any("stale count" in w for w in warnings(mission))
    events["Last scout"].formula = '(when (= (num-ships-in-wing "Vishnu") 1) (send-message "#Command" "High" "Breakaway"))'
    assert any("stale count" in w for w in warnings(mission))


def test_a_hold_needs_an_exit_reset():
    mission = example("sic_2_3")
    assert not warnings(mission)
    mission.events = [e for e in mission.events if e.name != "Reset Rally check"]
    assert any("10 continuous seconds" in w and "Rally check" in w for w in warnings(mission))


def test_radio_and_travel_times():
    mission = example("sic_2_3")
    events = {e.name: e for e in mission.events}
    challenge = events["Left challenge"]
    challenge.formula = challenge.formula.replace('"No turn" 3', '"No turn" 0')
    reminder = events["Missing 2"]
    reminder.formula = reminder.formula.replace('"Position 2" 35', '"First turn" 35')
    messages = warnings(mission)
    assert any("Left challenge" in m and "No turn" in m and "0 s" in m for m in messages)
    assert any("2550 m" in m and "42.5 s" in m for m in messages)
    assert messages == warnings(mission)


def test_sensor_reveal():
    mission = example("sic_2_2")
    for ship in mission.ships:
        if ship.name in {"Upper Light", "Lower Light"}:
            ship.arrival_cue = "(true)"
    messages = warnings(mission)
    assert len([m for m in messages if "early visibility" in m]) == 2
    assert not any("Tally Bearing" in m for m in messages)


def test_structured_diagnostics_are_deterministic(tmp_path):
    import json
    from FSIF_to_FS2_Converter.fsif_to_fs2 import process_mission
    source = REPO_ROOT / "Ships_in_Company/fsif/sic_3_3.fsif"
    path = tmp_path / "report.json"
    assert process_mission(source, validate_only=True, diagnostics_json=path)
    before = path.read_bytes()
    assert process_mission(source, validate_only=True, diagnostics_json=path)
    assert path.read_bytes() == before
    report = json.loads(before)
    assert report["totals"]["warnings"] == 7
    assert len({d["line"] for d in report["diagnostics"]}) == 7


@pytest.mark.parametrize("stem, ending, goal", [("sic_1_4", "On deck", "Return to the fleet"),
                                               ("sic_3_3", "Receiving watch", "Get the fleet through")])
def test_same_frame_termination(stem, ending, goal):
    mission = example(stem)
    assert not warnings(mission)
    mission.events = [e for e in mission.events if e.name != ending]
    complete = next(e for e in mission.events if e.name == "Flight complete")
    complete.formula = complete.formula.rstrip()[:-1] + " (end-mission (false)))"
    validator = make_validator(mission)
    validator.validate_mission_logic()
    finding, = [d for d in validator.diagnostics if d.code == "GOAL_PENDING_AT_END"]
    assert finding.subjects == ("Flight complete", goal)
    target = next(g for g in mission.goals if g.name == goal)
    original = target.formula
    for formula in (f"(or {original} (true))", '(is-event-true-delay "<argument>" 0)'):
        target.formula = formula
        assert not any("GOAL_PENDING" in m for m in warnings(mission))
    target.formula, target.type = original, "Bonus"
    assert not any("GOAL_PENDING" in m for m in warnings(mission))


def test_appendices_can_share_a_failure_and_masked_unknown_stays_partial():
    mission = example("sic_2_1")
    stages = mission.debriefing.stages
    stages.append(stages[6].model_copy(deep=True))
    assert not coverage(EventIndex(mission, SexpCache()))["findings"]
    stages[-1].display_condition = '(and (false) (has-time-elapsed 3))'
    report = coverage(EventIndex(mission, SexpCache()))
    assert report["partial"] and not report["findings"]


def test_cross_event_diagnostics_have_stable_subjects_evidence_and_repairs():
    mission = example("sic_2_3")
    mission.events = [e for e in mission.events if e.name != "Reset Rally check"]
    events = {e.name: e for e in mission.events}
    challenge = events["Left challenge"]
    challenge.formula = challenge.formula.replace('"No turn" 3', '"No turn" 0')
    reminder = events["Missing 2"]
    reminder.formula = reminder.formula.replace('"Position 2" 35', '"First turn" 35')
    validator = make_validator(mission)
    validator.validate_mission_logic()
    by_code = {d.code: d for d in validator.diagnostics}
    assert by_code["INTERRUPTED_HOLD"].evidence["seconds"] == 10
    assert by_code["IMMEDIATE_RADIO_FOLLOWUP"].subjects == ("No turn", "Left challenge")
    assert by_code["SHORT_TRANSIT_WINDOW"].evidence["distance_m"] == 2550
    assert all(d.field.startswith("mission_flow.events[") and d.correction for d in by_code.values())


def test_required_dependencies_and_earlier_credit_guards():
    from FSIF_to_FS2_Converter.validator.event_checks import pending_at_end
    cache = SexpCache()

    def parse(text):
        return cache.parse(text).roots[0]

    done = parse('(when (true) (when (true) (end-mission (false))))')
    goal = parse('(is-event-true-delay "Credit" 0)')
    credit = parse('(when (is-event-true-delay "Done" 0) (do-nothing))')
    events = {"Done": done, "Credit": credit}
    assert list(pending_at_end("Done", done, "Escort", goal, events)) == [1]
    for formula in ('(or (is-event-true-delay "Done" 0) (true))', '(is-event-true-delay "Done" 1)',
                    '(is-event-true-delay "Credit" 0)', '(is-event-true-delay "Done" @time)'):
        events["Credit"] = parse(f"(when {formula} (do-nothing))")
        assert not list(pending_at_end("Done", done, "Escort", goal, events))
    guarded = parse('(when (is-event-true-delay "Credit" 0) (end-mission (false)))')
    events["Credit"] = parse('(when (is-goal-true-delay "Escort" 0) (do-nothing))')
    assert not list(pending_at_end("Done", guarded, "Escort", parse('(is-event-true-delay "Done" 0)'), events))
