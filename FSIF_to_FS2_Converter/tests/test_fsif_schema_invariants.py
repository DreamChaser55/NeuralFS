import pytest
import yaml

from FSIF_to_FS2_Converter.data_models import BriefingIcon
from FSIF_to_FS2_Converter.mission_loader import load_mission_from_fsif


@pytest.fixture
def authored():
    return {
        "fsif_version": "1.0",
        "mission_info": {"name": "Loadout exercise"},
        "environment": {
            "ambient_light_level": [0, 0, 0],
            "suns": [{"texture": "SunVega", "angles": [1, 0]}],
            "asteroid_field": {},
        },
        "player_setup": {"start_ship": "Alpha 1"},
        "entities": {
            "ship_templates": {
                "fighter": {
                    "class": "GTF Apollo",
                    "team": "Friendly",
                    "weapons": {"secondary": ["MX-50", "Fury"]},
                    "subsystems": {"status": "custom", "list": [{"name": "engine"}]},
                },
            },
            "ships": [{
                "name": "Relief", "template": "fighter", "position": [100, 25, 100],
                "subsystems": {"status": "custom", "list": [{"name": "engine"}]},
            }],
            "wings": [{"name": "Alpha", "template": "fighter", "position": [0, 0, 0], "count": 1}],
            "reinforcement_ships": [{"name": "Relief"}],
        },
        "mission_flow": {"briefing": {"stages": [{
            "text": "Fly to the waypoint.",
            "icons": [{"icon_type": "Waypoint", "team": "Friendly", "map_position": [1, 2]}],
        }]}},
    }


def load_authored(tmp_path, authored):
    source = tmp_path / "schema.fsif"
    source.write_text(yaml.safe_dump(authored), encoding="utf-8")
    return load_mission_from_fsif(source)


@pytest.mark.parametrize(("field", "value", "diagnostic"), [
    (("entities", "wings", 0, "position"), [0, True, 0], "Vector coordinates must be numbers"),
    (("environment", "suns", 0, "angles"), [False, 0], "Sun angle values must be numbers"),
    (("entities", "wings", 0, "orientation"), [[1, 0, 0], [0, True, 0], [0, 0, 1]], "orientation elements must be numbers"),
    (("entities", "wings", 0, "orientation"), [[1, 0], [0, 0, 1, 0], [0, 0, 1]], "three rows of three numbers"),
    (("mission_flow", "briefing", "stages", 0, "icons", 0, "map_position"), [], "two-coordinate"),
    (("mission_flow", "briefing", "stages", 0, "icons", 0, "map_position"), [1, True], "icon coordinates must be numbers"),
    (("environment", "asteroid_field", "average_speed"), -1, "greater than or equal to 0"),
    (("environment", "asteroid_field", "bounds"), {"min": [10, 0, 0], "max": [0, 10, 10]}, "bounds.min must be at or below"),
    (("entities", "wings", 0, "next_wave_threshold"), 1, "less than the wing's ship count"),
    (("entities", "reinforcement_ships", 0, "name"), "   ", "at least 1 character"),
    (("entities", "ship_templates", "fighter", "subsystems", "list", 0, "name"), "", "at least 1 character"),
    (("entities", "ships", 0, "subsystems", "list", 0, "name"), "  ", "at least 1 character"),
])
def test_malformed_authored_fields_fail_before_emission(tmp_path, authored, field, value, diagnostic):
    owner = authored
    for key in field[:-1]:
        owner = owner[key]
    owner[field[-1]] = value
    with pytest.raises(ValueError, match=diagnostic):
        load_authored(tmp_path, authored)


@pytest.mark.parametrize(("ammo", "diagnostic"), [
    ([-1, 0], "greater than or equal to 0"),
    ([0, 101], "less than or equal to 100"),
    ([1, True], "instead of a boolean"),
    ([50], "one percentage per assigned secondary bank"),
    ([50, 50, 100], "one percentage per assigned secondary bank"),
])
def test_secondary_ammo_percentages_match_the_assigned_banks(tmp_path, authored, ammo, diagnostic):
    authored["entities"]["ship_templates"]["fighter"]["weapons"]["secondary_ammo_counts"] = ammo
    with pytest.raises(ValueError, match=diagnostic):
        load_authored(tmp_path, authored)


def test_wing_delay_uses_a_fixed_minimum_without_a_maximum(tmp_path, authored):
    wing = authored["entities"]["wings"][0]
    wing["next_wave_delay_min"] = 10
    mission = load_authored(tmp_path, authored)
    assert mission.wings[0].next_wave_delay_max == 10

    wing["next_wave_delay_max"] = 5
    with pytest.raises(ValueError, match="next_wave_delay_min must be at or below"):
        load_authored(tmp_path, authored)


def test_authoring_aliases_and_nested_orientation_load_consistently(tmp_path, authored):
    template = authored["entities"]["ship_templates"]["fighter"]
    template["ship_class"] = template.pop("class")
    authored["player_setup"]["additional_ship_choices"] = [{"ship_class": "GTF Ulysses", "count": 1}]
    authored["entities"]["wings"][0]["orientation"] = [[0, 0, -1], [0, 1, 0], [1, 0, 0]]
    authored["entities"]["reinforcement_ships"][0]["name"] = " Relief "

    mission = load_authored(tmp_path, authored)

    assert mission.player_setup.additional_ship_choices[0].ship_class == "GTF Ulysses"
    assert mission.ships[0].orientation == [0, 0, -1, 0, 1, 0, 1, 0, 0]
    assert set(mission.ships[0].flags) == {"cargo-known", "player-start"}
    assert mission.reinforcements[0].name == "Relief"
    icon = mission.briefing.stages[0].icons[0]
    assert BriefingIcon.model_validate(icon.model_dump()).map_position == [1, 0, 2]
