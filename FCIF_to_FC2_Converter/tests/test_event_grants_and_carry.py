import logging

import pytest
import yaml

from FCIF_to_FC2_Converter.fcif_to_fc2 import process_campaign


def campaign(tmp_path, first, second):
    mission_dir = tmp_path / "fsif"
    mission_dir.mkdir(exist_ok=True)
    for name, mission in [("first", first), ("second", second)]:
        (mission_dir / f"{name}.fsif").write_text(yaml.safe_dump(mission), encoding="utf-8")
    path = tmp_path / "campaign.fcif"
    path.write_text(yaml.safe_dump({
        "fcif_version": "1.0", "campaign": {"name": "Test", "description": "Test"},
        "starting_loadout": {"ships": [], "weapons": []},
        "missions": [{"filename": "first.fs2"}, {"filename": "second.fs2"}],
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
