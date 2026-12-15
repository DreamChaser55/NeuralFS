import pytest
from neuralfs_playtest.protocol import validate_objective, replay_rules, save_json


@pytest.mark.parametrize("action,options", [
    ("land", dict(target="Home", centerline="Bay", speed_mps=35)),
    ("approach", dict(target="Home", standoff_m=70)), ("face", dict(target="Home", tolerance_deg=5)),
    ("set_speed", dict(speed_mps=35)), ("match_speed", dict(target="Leader")),
    ("fly_through", dict(target="Home", radius_m=70)),
])
def test_navigation_replay(tmp_path, action, options):
    validate_objective(action, **options)
    save_json(tmp_path/"00001.json", dict(action=action, when={"kind": "cockpit"}, **options))
    assert replay_rules(tmp_path)[0]["do"] == dict(action=action, **options)


@pytest.mark.parametrize("action,options", [
    ("land", dict(target="Home")), ("land", dict(target="Home", centerline="Home")),
    ("land", dict(target="Home", centerline="Axis", speed_mps=41)),
    ("face", dict(target="Home", tolerance_deg=float("nan"))), ("face", {}),
    ("set_speed", dict(speed_mps=-5)), ("match_speed", dict(target="Leader", radius_m=10)),
    ("fly_through", dict(target="Home", radius_m=0)),
])
def test_invalid_navigation(action, options):
    with pytest.raises(ValueError):
        validate_objective(action, **options)
