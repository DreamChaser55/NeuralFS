"""Reachability is advisory. Only the trigger controls whether an event can fire."""

import pytest

from FSIF_to_FS2_Converter.data_models import Event, Goal, Reinforcement
from _fsif_test_helpers import make_valid_mission, make_validator


def event(name, condition):
    return Event(name=name, formula=f"(when {condition} (do-nothing))")


def goal(name, condition):
    return Goal(name=name, formula=condition, objective_text=name)


def warnings(mission):
    validator = make_validator(mission)
    validator.validate_mission_logic()
    return validator.warnings


def test_closed_cycle_and_downstream_goal_have_distinct_actionable_warnings():
    mission = make_valid_mission()
    mission.events = [
        event("Launch", '(and (has-time-elapsed 2) (is-event-true-delay "Clear" 5))'),
        event("Clear", '(is-event-true-msecs-delay "Launch" 500)'),
        event("Depart", '(is-event-true "Clear")'),
    ]
    mission.goals = [goal("Escape", '(is-event-true-delay "Depart" 10)')]
    validator = make_validator(mission)
    assert validator.validate(), validator.errors
    cycles = [w for w in validator.warnings if "Circular" in w]
    assert len(cycles) == 1
    assert "Event 'Launch' -> Event 'Clear' -> Event 'Launch'" in cycles[0]
    assert "independent" in cycles[0]
    assert any("Goal 'Escape'" in w and "unreachable" in w and
               "Event 'Depart' -> Event 'Clear' -> Event 'Launch'" in w for w in validator.warnings)
    before = validator.warnings.copy()
    assert validator.validate()
    assert validator.warnings == before


def test_all_alternatives_blocked_even_when_they_depend_on_different_events():
    mission = make_valid_mission()
    mission.events = [
        event("Lock", '(is-event-true "Lock")'),
        event("Key", '(not (true))'),
    ]
    mission.goals = [
        goal("Open", '(or (is-event-true "Lock") (is-event-true-delay "Key" 2))'),
        goal("Fallback", '(or (is-event-true "Lock") (has-time-elapsed 90))'),
    ]
    messages = warnings(mission)
    assert any("Circular" in w and "Event 'Lock' -> Event 'Lock'" in w for w in messages)
    assert any("Goal 'Open'" in w and "Lock" in w and "Key" in w for w in messages)
    assert all("Fallback" not in w for w in messages)


@pytest.mark.parametrize("escape", [
    "(true)", "(has-time-elapsed 12)", '(is-event-false-delay "B" 0)',
    '(not (is-event-true-delay "B" 3))', '(is-event-incomplete "B")',
    '(is-event-true-delay "Independent" 2)', '(is-iff "Hostile" "Alpha 1")',
])
def test_independent_triggers_open_a_cycle_in_any_declaration_order(escape):
    mission = make_valid_mission()
    mission.events = [
        event("B", '(is-event-true-delay "A" 5)'),
        event("A", f'(or (and (is-event-true "B") (true)) {escape})'),
        event("Independent", "(has-time-elapsed 3)"),
    ]
    mission.goals = [goal("Win", '(and-in-sequence (is-event-true "A") (is-event-true "B"))')]
    assert warnings(mission) == []
    mission.events.reverse()
    assert warnings(mission) == []


def test_cycle_through_goal_with_same_name_and_double_negation():
    mission = make_valid_mission()
    mission.events = [event("Gate", '(not (not (is-goal-true-delay "Gate" 1)))')]
    mission.goals = [goal("Gate", '(is-event-true "Gate")')]
    message, = warnings(mission)
    assert "Circular" in message
    assert "Event 'Gate' -> Goal 'Gate' -> Event 'Gate'" in message


def test_an_event_can_have_more_than_one_prerequisite_before_it_opens_a_cycle():
    mission = make_valid_mission()
    mission.events = [
        event("A", '(and (is-event-true "B") (is-event-true "C"))'),
        event("B", '(has-time-elapsed 5)'),
        event("C", '(or (is-event-true "A") (is-event-true "D"))'),
        event("D", '(has-time-elapsed 10)'),
    ]
    assert warnings(mission) == []
    mission.events[-1] = event("D", '(is-event-true "C")')
    assert any("Circular" in w for w in warnings(mission))


def test_contradictory_cues_and_blocked_dependents():
    mission = make_valid_mission()
    p = '(has-arrived-delay 5 "Alpha")'
    mission.wings[0].arrival_cue = f'(and {p} (and (true) (not (has-arrived-delay 5   "Alpha"))))'
    mission.ships[0].departure_cue = '(and (is-iff "Friendly" "Alpha") (not (is-iff "Friendly" "Alpha")))'
    mission.events = [event("Signal", f"(and {p} (not {p}))")]
    mission.wings[0].departure_cue = '(is-event-true-delay "Signal" 0)'
    mission.goals = [goal("Depart", '(is-event-true "Signal")')]
    messages = warnings(mission)
    assert any("Wing 'Alpha' arrival_cue" in w and "contradict" in w and p in w for w in messages)
    assert any("Ship 'Alpha 1' departure_cue" in w and "is-iff" in w for w in messages)
    assert any("Wing 'Alpha' departure_cue" in w and "Event 'Signal'" in w for w in messages)
    assert any("Goal 'Depart'" in w and "Event 'Signal'" in w and p in w for w in messages)


@pytest.mark.parametrize("cue", [
    "(false)",  # Normal for a wing member or a disabled departure.
    '(and (has-arrived-delay 0 "Alpha") (not (has-arrived-delay 20 "Alpha")))',
    '(and-in-sequence (is-iff "Hostile" "Alpha") (not (is-iff "Hostile" "Alpha")))',
    '(or (and (is-destroyed "Alpha") (not (is-destroyed "Alpha"))) (has-time-elapsed 60))',
    '(and (is-iff "Hostile" "Alpha") (not (is-iff "Hostile" "Alpha 1")))',
    '(and (> (rand 0 1) 0) (not (> (rand 0 1) 0)))',
])
def test_valid_changing_delayed_or_optional_conditions(cue):
    mission = make_valid_mission()
    mission.ships[0].arrival_cue = "(false)"
    mission.wings[0].arrival_delay = 1
    mission.wings[0].departure_cue = cue
    assert warnings(mission) == []


def test_recurring_events_run_actions_but_do_not_report_success():
    mission = make_valid_mission()
    mission.events = [
        Event(name="Pulse", formula="(every-time (true) (do-nothing))"),
        event("Wait", '(is-event-true-delay "Pulse" 4)'),
        event("Escape", '(or (is-event-true "Pulse") (true))'),
    ]
    message, = warnings(mission)
    assert "Event 'Wait'" in message and "Pulse" in message and "every-time" in message


def test_arrival_cycle_blocks_a_goal_until_an_independent_trigger_is_added():
    mission = make_valid_mission()
    escort = mission.ships[0].model_copy(update={
        "name": "Escort", "arrival_cue": '(is-event-true-delay "Clearance" 1)',
    })
    mission.ships.append(escort)
    mission.events = [event("Clearance", '(has-arrived-delay 2 "Escort")')]
    mission.goals = [goal("Meet", '(has-arrived "Escort")')]
    messages = warnings(mission)
    assert len(messages) == 2
    assert any("Event 'Clearance' -> Ship 'Escort' arrival_cue -> Event 'Clearance'" in w for w in messages)
    assert any("Goal 'Meet' -> Ship 'Escort' arrival_cue" in w for w in messages)
    escort.arrival_cue = f'(or {escort.arrival_cue} (has-time-elapsed 60))'
    assert warnings(mission) == []


@pytest.mark.parametrize("target", ["Alpha", "Alpha 1"])
def test_member_and_wing_arrivals_use_the_wing_cue(target):
    mission = make_valid_mission()
    mission.ships[0].arrival_cue = "(false)"  # Set by the loader even for ships present at launch.
    mission.wings[0].arrival_delay = 1
    mission.events = [event("Gate", f'(has-arrived "{target}")')]
    assert warnings(mission) == []
    mission.wings[0].arrival_cue = '(is-event-true "Gate")'
    message, = warnings(mission)
    assert "Event 'Gate' -> Wing 'Alpha' arrival_cue -> Event 'Gate'" in message
    mission.reinforcements = [Reinforcement(name="Alpha")]
    assert warnings(mission) == []


def test_disabled_arrival_only_blocks_required_positive_tests():
    mission = make_valid_mission()
    escort = mission.ships[0].model_copy(update={"name": "Escort", "arrival_cue": "(false)"})
    mission.ships.append(escort)
    mission.events = [event("Wait", '(not (has-arrived "Escort"))')]
    assert warnings(mission) == []
    mission.goals = [goal("Meet", '(has-arrived "Escort")')]
    message, = warnings(mission)
    assert "Goal 'Meet' -> Ship 'Escort' arrival_cue -> arrival is disabled" in message
    escort.destroyed_before_mission_seconds = 10
    assert warnings(mission) == []
    escort.destroyed_before_mission_seconds = 0
    mission.ships[0].docked_with = "Escort"
    assert warnings(mission) == []
    mission.ships[0].docked_with = None
    escort.flags.append("reinforcement")
    assert warnings(mission) == []


def test_positive_success_and_failure_checks_are_exclusive_but_can_both_be_pending():
    mission = make_valid_mission()
    mission.events = [event("Gate", "(has-time-elapsed 10)")]
    mission.goals = [goal("Scan", '(is-event-true "Gate")')]
    mission.wings[0].arrival_cue = '(and (is-event-true "Gate") (is-event-false-delay "Gate" 5))'
    mission.wings[0].departure_cue = '(and (is-goal-true-delay "Scan" 2) (is-goal-false-delay "Scan" 0))'
    messages = warnings(mission)
    assert len(messages) == 2
    assert any("Event 'Gate' to both succeed and fail" in w for w in messages)
    assert any("Goal 'Scan' to both succeed and fail" in w for w in messages)
    mission.wings[0].arrival_cue = '(not (or (is-event-true-delay "Gate" 0) (is-event-false-delay "Gate" 5)))'
    mission.wings[0].departure_cue = '(not (or (is-goal-true-delay "Scan" 2) (is-goal-false-delay "Scan" 0)))'
    assert warnings(mission) == []


def test_opaque_action_between_two_reads_can_change_state():
    mission = make_valid_mission()
    mission.events = [event("Change", """
        (and (is-iff "Friendly" "Alpha")
             (perform-actions-bool-first (true) (change-iff "Hostile" "Alpha"))
             (not (is-iff "Friendly" "Alpha")))""")]
    assert warnings(mission) == []


@pytest.mark.parametrize(("provider", "reason"), [
    ("(for-counter 3 6 0)", "zero increment"),
    ("(for-counter 3 3)", "identical start and stop"),
    ("(for-counter 3 1)", "moves away"),
    ("(for-counter 1 4 -1)", "moves away"),
    ('(number-of 3 "Alpha 1" "Beta 1")', "3 matches from only 2"),
])
def test_impossible_argument_providers_block_dependent_goals(provider, reason):
    mission = make_valid_mission()
    mission.events = [Event(name="Count", formula=f"(when-argument {provider} (true) (do-nothing))")]
    mission.goals = [goal("Result", '(is-event-true-delay "Count" 0)')]
    messages = warnings(mission)
    assert len(messages) == 2
    assert all(reason in w for w in messages)
    assert any("Goal 'Result' -> Event 'Count'" in w for w in messages)


@pytest.mark.parametrize("provider", [
    "(for-counter 3 1 -1)", "(for-counter 1 3)", "(for-counter 2 (rand 3 5))",
    '(number-of 1 "A" "B")', '(number-of 3 "&Dynamic&")', '(first-of 4 "A" "B")',
])
def test_possible_or_runtime_argument_provider(provider):
    mission = make_valid_mission()
    mission.events = [Event(name="Count", formula=f"(when-argument {provider} (true) (do-nothing))")]
    assert warnings(mission) == []


def test_impossible_percentage_only_blocks_required_paths():
    mission = make_valid_mission()
    test = '(percent-ships-arrived 101 "Alpha")'
    mission.events = [event("Never", test), event("Inverse", f'(not {test})')]
    mission.goals = [
        goal("Option", f'(or {test} (percent-ships-arrived 100 "Alpha"))'),
        goal("Variable", '(percent-ships-arrived (rand 10 100) "Alpha")'),
    ]
    message, = warnings(mission)
    assert "Event 'Never'" in message and "101%" in message


def test_action_references_dynamic_names_and_invalid_fields_do_not_close_cycles():
    mission = make_valid_mission()
    mission.events = [
        Event(name="A", formula='(when (true) (when (is-event-true "A") (do-nothing)))'),
        Event(name="B", formula='(when-argument (random-of "A" "B") (is-event-true "<argument>") (do-nothing))'),
        event("C", '(is-event-true "Missing")'),
        Event(name="D", formula='(when (is-event-true "D")'),
        event("Dependent", '(is-event-true "D")'),
    ]
    mission.wings[0].arrival_cue = "(and)"
    mission.goals = [goal("Malformed", "(not)")]
    assert warnings(mission) == []


def test_initial_presence_is_not_a_logged_arrival():
    mission = make_valid_mission()
    wing = mission.wings[0]
    wing.name = "Vishnu"
    wing.ships[0].name = "Vishnu 1"
    wing.ships[0].arrival_cue = "(false)"
    mission.ships.append(mission.ships[0].model_copy(update={
        "name": "Bulwark", "arrival_delay": 5, "arrival_cue": "(true)"}))
    mission.events = [
        event("Vishnu 1 on sweep", '(has-arrived-delay 0 "Bulwark" "Vishnu 1")'),
        event("Charge", '(has-arrived-delay 360 "Bulwark")'),
        event("Inverse", '(not (has-arrived "Vishnu"))'),
        event("Alternative", '(or (has-arrived "Vishnu") (has-time-elapsed 20))'),
        event("Second order", '(is-event-true "Vishnu 1 on sweep")'),
    ]
    mission.goals = [goal("Convoy", '(is-event-true "Second order")')]
    messages = warnings(mission)
    assert len(messages) == 2
    assert all("Wing 'Vishnu'" in m and "is-in-mission" in m for m in messages)
    assert "Convoy" in messages[-1]
    wing.wave_count = 3
    assert not warnings(mission)
    mission.ships[-1].arrival_delay = 0
    assert any("Ship 'Bulwark'" in w for w in warnings(mission))


@pytest.mark.parametrize("name,reason", [
    ("Asteroid", None), ("Asteriod", "Unknown spelling"),
    ("GTD Orion#Galatea", "catalog base class 'GTD Orion'"),
])
def test_class_diagnostics_agree_with_sexp(name, reason):
    from FSIF_to_FS2_Converter.Advanced_SEXP_Validator.advanced_sexp_validator import MissionContext, SexpValidator
    mission = make_valid_mission()
    mission.ships.append(mission.ships[0].model_copy(update={"name": "Rock", "ship_class": name}))
    validator = make_validator(mission)
    validator.validate()
    errors = [m for m in validator.errors if "invalid class" in m]
    sexp = SexpValidator(MissionContext.from_mission(mission))
    diagnostics = sexp._validate_ship_class_name(name, "Class argument", None)
    if reason:
        assert reason in errors[0] and reason in diagnostics[0]
    else:
        assert errors == diagnostics == []
