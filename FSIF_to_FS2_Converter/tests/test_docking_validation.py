import pytest

from _fsif_test_helpers import make_valid_mission, make_validator
from FSIF_to_FS2_Converter.data_models import Ship, Subsystems, Wing


def docked_pair():
    dockee = Ship.model_validate({"name": "Freighter", "class": "GTFr Chronos", "team": "Friendly"})
    docker = Ship.model_validate({
        "name": "Cargo",
        "class": "TAC 1",
        "team": "Friendly",
        "arrival_cue": "( false )\n",
        "docked_with": dockee.name,
        "docker_point": "cargo dockpoint",
        "dockee_point": "cargo dockpoint",
    })
    mission = make_valid_mission()
    mission.ships.extend((dockee, docker))
    return mission, dockee, docker


def test_dockee_can_lead_with_its_wings_conditional_cue():
    mission, dockee, _ = docked_pair()
    dockee.arrival_cue = "( false )"
    mission.wings.append(Wing(name="Convoy", count=1, ships=[dockee], arrival_cue="( has-time-elapsed 20 )"))
    validator = make_validator(mission)

    validator.validate_docking()

    assert not validator.errors


def test_conditional_docker_is_not_locked_false():
    mission, _, docker = docked_pair()
    docker.arrival_cue = "( has-time-elapsed 20 )"
    validator = make_validator(mission)

    validator.validate_docking()

    assert any("docker must use arrival_cue '( false )'" in e for e in validator.errors)


def test_empty_dockpoint_and_subsystem_sets_still_validate_references():
    mission, dockee, docker = docked_pair()
    dockee.ship_class = "Terran NavBuoy"
    docker.ship_class = "Terran NavBuoy"
    docker.subsystems = Subsystems.model_validate({"status": "custom", "list": [{"name": "engine"}]})
    validator = make_validator(mission)

    validator.validate_ships()
    validator.validate_docking()

    assert any("invalid subsystem 'engine'" in e for e in validator.errors)
    assert any("invalid docker_point" in e for e in validator.errors)
    assert any("invalid dockee_point" in e for e in validator.errors)


@pytest.mark.parametrize(("entity_index", "anchor"), [(0, "ALPHA 1"), (1, "Alpha 1"), (1, "#Command")])
def test_arrival_and_departure_anchors_exclude_self_and_command(entity_index, anchor):
    mission = make_valid_mission()
    entity = (mission.ships[0], mission.wings[0])[entity_index]
    entity.arrival_anchor = anchor
    entity.departure_anchor = anchor
    validator = make_validator(mission)

    validator.validate_anchors()

    assert any("arrival_anchor" in e for e in validator.errors)
    assert any("departure_anchor" in e for e in validator.errors)


@pytest.mark.parametrize("ship_class", ["Terran Probe", "GTI Polaris Pylon"])
def test_utility_objects_have_no_combat_weight_or_large_ship_advisory(ship_class):
    ship = Ship.model_validate({"name": "Array", "class": ship_class, "team": "Friendly"})
    mission = make_valid_mission()
    mission.ships.append(ship)
    validator = make_validator(mission)

    validator.validate_large_ship_orientation_defaults()

    assert validator._combat_weight(ship) == 0
    assert not validator.warnings
