"""The converter, campaign reader and playtest tools share one YAML policy."""
from pathlib import Path

import pytest
import yaml

from common.yaml_loader import UniqueKeyLoader
from FCIF_to_FC2_Converter.campaign_missions import MissionFile
from FCIF_to_FC2_Converter.fcif_to_fc2 import process_campaign
from FSIF_to_FS2_Converter.fsif_to_fs2 import process_mission
from FSIF_to_FS2_Converter.validate_sexp_scalar_styles import load_yaml_with_styles, validate_sexp_styles
from FSIF_to_FS2_Converter.validator.diagnostics import locate
from neuralfs_playtest.route import snapshot
from neuralfs_playtest.runner import load_yaml


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("key, value", [("count", "2"), ("formula", "( unknown )")])
def test_duplicate_mission_fields_preserve_output(tmp_path, key, value, caplog):
    source = tmp_path / "mission.fsif"
    text = (ROOT / "missions/Demo_missions/nebula_demo.fsif").read_text(encoding="utf-8")
    field = f"\n      {key}:"
    source.write_text(text.replace(field, f"{field} {value}{field}", 1), encoding="utf-8")
    output = source.with_suffix(".fs2")
    output.write_bytes(b"previous")
    assert not process_mission(source)
    assert output.read_bytes() == b"previous"
    reason = f"duplicate YAML key '{key}'"
    assert reason in caplog.text
    assert reason in MissionFile.read(source).error


def test_duplicate_advance_condition_preserves_campaign(tmp_path, caplog):
    source = tmp_path / "missions.fcif"
    source.write_text("""\
campaign: {name: Test, description: Test}
starting_loadout: {}
missions:
  - filename: first.fs2
    success_goal: Mandatory
    success_goal: null
""", encoding="utf-8")
    output = source.with_suffix(".fc2")
    output.write_bytes(b"previous")
    assert not process_campaign(str(source))
    assert "duplicate YAML key 'success_goal' on lines 5 and 6" in caplog.text
    assert output.read_bytes() == b"previous"


def test_duplicate_case_fails_in_both_launch_modes(tmp_path):
    source = tmp_path / "case.yaml"
    source.write_text("cases:\n  flight: {}\n  'flight': {}\n", encoding="utf-8")
    error = "duplicate YAML key 'flight' on lines 2 and 3"
    with pytest.raises(yaml.YAMLError, match=error):
        load_yaml(source)
    with pytest.raises(yaml.YAMLError, match=error):
        snapshot(source, tmp_path / "snapshot.yaml", tmp_path.resolve())


def test_merge_overrides_keep_the_winning_style_and_location():
    data, root = load_yaml_with_styles("""\
defaults: &defaults {formula: "( false )"}
mission_flow:
  events:
    - &event
      <<: *defaults
      formula: |
        ( true )
    - <<: *event
""")
    assert data["mission_flow"]["events"][1]["formula"] == "( true )\n"
    assert not validate_sexp_styles(root_node=root)
    assert locate(root, "mission_flow.events[0].formula")["line"] == 6


@pytest.mark.parametrize("text", [
    "event: {<<: {name: A, name: B}}",
    "event: {<<: {name: A}, <<: {name: B}}",
    "event: {true: 1, 1: 2}",
])
def test_duplicate_keys_in_merges_and_equivalent_scalars(text):
    with pytest.raises(yaml.YAMLError, match="duplicate YAML key"):
        yaml.load(text, Loader=UniqueKeyLoader)
