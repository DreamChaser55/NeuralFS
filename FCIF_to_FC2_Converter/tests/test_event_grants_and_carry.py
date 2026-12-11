import logging

import pytest
import yaml

from FCIF_to_FC2_Converter.fcif_to_fc2 import StartingLoadout, process_campaign


def campaign(tmp_path, first, second, *, advance=None, starting_loadout=None):
    mission_dir = tmp_path / "fsif"
    mission_dir.mkdir(exist_ok=True)
    for name, mission in [("first", first), ("second", second)]:
        (mission_dir / f"{name}.fsif").write_text(yaml.safe_dump(mission), encoding="utf-8")
    path = tmp_path / "campaign.fcif"
    path.write_text(yaml.safe_dump({
        "fcif_version": "1.0", "campaign": {"name": "Test", "description": "Test"},
        "starting_loadout": starting_loadout or {},
        "missions": [{"filename": "first.fs2", **(advance or {})}, {"filename": "second.fs2"}],
    }), encoding="utf-8")
    return process_campaign(path, validate_only=True)


def test_only_event_actions_grant_items_to_later_missions(tmp_path, caplog):
    caplog.set_level(logging.INFO)
    grant = '( allow-weapon "Hornet" )'
    first = {
        "mission_info": {"description": grant},
        "mission_flow": {"events": [{"name": "Unlock", "formula": f"( when ( true ) ( do-nothing ) ) ; {grant}"}]},
    }
    second = {"player_setup": {"additional_weapons": ["Hornet"]}}
    assert not campaign(tmp_path, first, second)
    first["mission_flow"]["events"][0]["formula"] = f"( when ( true ) {grant} )"
    assert campaign(tmp_path, first, second)
    audits = [record.message for record in caplog.records if "Campaign unlock audit" in record.message]
    assert len(audits) == 1 and "'Unlock' grants allow-weapon: Hornet" in audits[0]
    first.update(second)
    assert not campaign(tmp_path, first, second)


@pytest.mark.parametrize("formula", [
    "( when ( false ) {grant} )",
    "( on-mission-skip {grant} )",
    "( when ( true ) ( on-mission-skip {grant} ) )",
    "( when ( true ) ( every-time ( and ( true ) ( not ( true ) ) ) {grant} ) )",
    "( cond ( ( true ) ( do-nothing ) ) ( ( true ) {grant} ) )",
    "( if-then-else ( false ) {grant} ( do-nothing ) )",
    '( when ( is-event-true-delay "Never" 0 ) {grant} )',
])
def test_unreachable_grants_do_not_cover_later_loadouts(tmp_path, caplog, formula):
    first = {"mission_flow": {"events": [
        {"name": "Never", "formula": "( when ( false ) ( do-nothing ) )"},
        {"name": "Unlock", "formula": formula.format(grant='( allow-weapon "Hornet" )')},
    ]}}
    second = {"player_setup": {"additional_weapons": ["Hornet"]}}
    assert not campaign(tmp_path, first, second)
    assert "second.fsif" in caplog.text
    assert "Grant for 'Hornet' is unreachable on the advance path in 'first.fsif' event 'Unlock'" in caplog.text


@pytest.mark.parametrize(("advance", "conditional"), [
    ({}, True),
    ({"success_event": "Release"}, False),
    ({"success_goal": "Ready"}, False),
    ({"success_goal": "Either"}, True),
])
def test_loadout_coverage_follows_the_advance_condition(tmp_path, caplog, advance, conditional):
    first = {"mission_flow": {
        "events": [
            {"name": "Unlock", "formula": '( when ( has-time-elapsed 20 ) ( allow-ship "GTF Valkyrie" ) )'},
            {"name": "Release", "formula": '( when ( is-event-true-delay "Unlock" 0 ) ( do-nothing ) )'},
        ],
        "goals": [
            {"name": "Ready", "formula": '( is-event-true-delay "Release" 0 )'},
            {"name": "Either", "formula": '( or ( is-event-true-delay "Release" 0 ) ( has-time-elapsed 5 ) )'},
        ],
    }}
    second = {"player_setup": {"additional_ship_choices": [{"class": "GTF Valkyrie", "count": 1}]}}
    assert campaign(tmp_path, first, second, advance=advance)
    assert ("has only conditional grants in 'first.fsif' event 'Unlock'" in caplog.text) is conditional


def test_alternative_advancing_events_can_each_cover_the_same_item(tmp_path, caplog):
    first = {"mission_flow": {
        "events": [
            {"name": "Left", "formula": '( when ( has-time-elapsed 5 ) ( allow-weapon "Hornet" ) )'},
            {"name": "Right", "formula": '( when ( has-time-elapsed 15 ) ( allow-weapon "Hornet" ) )'},
        ],
        "goals": [{"name": "Ready", "formula": '( or ( is-event-true "Left" ) ( is-event-true "Right" ) )'}],
    }}
    second = {"player_setup": {"additional_weapons": ["Hornet"]}}
    assert campaign(tmp_path, first, second, advance={"success_goal": "Ready"})
    assert "has only conditional grants" not in caplog.text


def test_advance_event_does_not_prove_a_nested_runtime_branch(tmp_path, caplog):
    first = {"mission_flow": {"events": [{"name": "Release", "formula": """
        ( when ( has-time-elapsed 20 )
          ( when ( has-departed-delay 0 "Transport" ) ( allow-weapon "Hornet" ) )
        )
    """}]}}
    second = {"player_setup": {"additional_weapons": ["Hornet"]}}
    assert campaign(tmp_path, first, second, advance={"success_event": "Release"})
    assert "has only conditional grants" in caplog.text
    caplog.clear()
    assert campaign(tmp_path, first, second, advance={"success_event": "Release"},
                    starting_loadout={"weapons": ["Hornet"]})
    assert "has only conditional grants" not in caplog.text


@pytest.mark.parametrize("reset_source", [None, "event", "goal"])
def test_failure_event_cannot_supply_a_grant_from_its_success_actions(tmp_path, caplog, reset_source):
    flow = {"events": [{"name": "Unlock", "formula": '( when ( has-time-elapsed 5 ) ( allow-weapon "Hornet" ) )'}]}
    if reset_source == "event":
        flow["events"].append({"name": "Reset", "formula": '( when ( has-time-elapsed 10 ) ( reset-event "Unlock" ) )'})
    elif reset_source == "goal":
        flow["goals"] = [{"name": "Reset", "formula": """
            ( functional-when ( true ) ( false ) ( has-time-elapsed 10 ) ( reset-event "Unlock" ) )
        """}]
    second = {"player_setup": {"additional_weapons": ["Hornet"]}}
    passed = campaign(tmp_path, {"mission_flow": flow}, second, advance={"failure_event": "Unlock"})
    assert passed is (reset_source is not None)
    assert ("has only conditional grants" in caplog.text) is passed


def test_failure_goal_blocks_grants_that_require_its_success(tmp_path, caplog):
    first = {"mission_flow": {
        "goals": [{"name": "Recover", "formula": "( has-time-elapsed 5 )"}],
        "events": [{"name": "Unlock", "formula": '( when ( is-goal-true-delay "Recover" 0 ) ( allow-weapon "Hornet" ) )'}],
    }}
    second = {"player_setup": {"additional_weapons": ["Hornet"]}}
    assert not campaign(tmp_path, first, second, advance={"failure_goal": "Recover"})
    assert "Grant for 'Hornet' is unreachable" in caplog.text


def test_argument_grants_are_expanded_to_each_explicit_item(tmp_path, caplog):
    first = {"mission_flow": {"events": [{"name": "Unlock", "formula": """
        ( when-argument ( number-of 1 "Hornet" "Fury" ) ( true ) ( allow-weapon "<argument>" ) )
    """}]}}
    second = {"player_setup": {"additional_weapons": ["Hornet", "Fury"]}}
    assert campaign(tmp_path, first, second)
    for weapon in ("Hornet", "Fury"):
        assert f"needs '{weapon}', which has only conditional grants" in caplog.text


@pytest.mark.parametrize("advance_field", ["success_event", "failure_event"])
@pytest.mark.parametrize(("operator", "provider"), [("every-time", ""), ("every-time-argument", "( any-of 1 )")])
def test_repeating_events_cannot_drive_campaign_advancement(tmp_path, caplog, advance_field, operator, provider):
    first = {"mission_flow": {"events": [{
        "name": "Repeat", "formula": f"( {operator} {provider} ( true ) ( do-nothing ) )",
    }]}}
    assert not campaign(tmp_path, first, {}, advance={advance_field: "Repeat"})
    assert f"repeating event 'Repeat' ({operator}) for '{advance_field}'" in caplog.text


def test_first_mission_red_alert_has_no_carry_source(tmp_path, caplog):
    assert campaign(tmp_path, {"mission_info": {"flags": ["RED_ALERT"]}}, {})
    assert "first mission 'first.fsif' has red_alert and no preceding mission" in caplog.text


def test_starting_loadout_accepts_null_lists():
    assert StartingLoadout(ships=None, weapons=None).model_dump() == {"ships": [], "weapons": []}


def test_empty_campaign_cannot_write_an_fc2(tmp_path, caplog):
    path = tmp_path / "empty.fcif"
    path.write_text(yaml.safe_dump({
        "campaign": {"name": "Empty", "description": "Empty."},
        "starting_loadout": {},
        "missions": [],
    }), encoding="utf-8")
    assert not process_campaign(path)
    assert not path.with_suffix(".fc2").exists()
    assert "at least 1 item" in caplog.text


def test_starting_wing_team_limits_loadout_check(tmp_path):
    template = {"class": "GTF Apollo", "team": "Hostile", "weapons": {"secondary": ["Hornet"]}}
    mission = {"entities": {
        "ship_templates": {"fighter": template}, "wings": [{"name": "Beta", "template": "fighter"}],
    }}
    assert campaign(tmp_path, mission, {})
    template["team"] = "Friendly"
    assert not campaign(tmp_path, mission, {})


def test_red_alert_uses_inherited_ship_flags_and_expanded_names(tmp_path, caplog):
    template = {"flags": ["red-alert-carry"]}
    first = {"entities": {
        "ship_templates": {"fighter": template},
        "ships": [{"name": "Alpha 1", "template": "fighter"}, {"name": "Alpha 2", "template": "fighter", "flags": []}],
    }}
    second = {"mission_info": {"flags": ["red_alert"]}, "entities": {
        "ship_templates": {"fighter": template}, "wings": [{"name": "Alpha", "template": "fighter", "count": 2}],
    }}
    assert campaign(tmp_path, first, second)
    warnings = [r.message for r in caplog.records if "preceding mission" in r.message]
    assert len(warnings) == 1
    assert "'Alpha 2'" in warnings[0] and "'Alpha 1'" not in warnings[0]


@pytest.mark.parametrize(("data", "field"), [
    ({"entities": {"wings": ["bad"]}}, "entities.wings.0"),
    ({"mission_flow": {"events": [{"formula": "( when"}]}}, "mission_flow.events[0].formula"),
])
def test_invalid_nested_field_names_its_mission(tmp_path, caplog, data, field):
    assert not campaign(tmp_path, {}, data)
    assert "second.fsif" in caplog.text and field in caplog.text
