import hashlib
import json
from math import dist

import pytest

from FSIF_to_FS2_Converter.mission_loader import load_mission_with_yaml_root
from FSIF_to_FS2_Converter.mission_report import model, overlay, world, write_html
from FSIF_to_FS2_Converter.validator import Validator
from _fsif_test_helpers import REPO_ROOT


def report(stem):
    source = REPO_ROOT / f"Ships_in_Company/fsif/{stem}.fsif"
    mission, root = load_mission_with_yaml_root(str(source))
    validator = Validator(mission, REPO_ROOT, source, fsif_root_node=root)
    assert validator.validate()
    return source, validator, model(validator, source)


def test_local_coordinates_and_moving_frames():
    assert world([10, 20, 30], [0, 0, -1, 0, 1, 0, 1, 0, 0], [1, 2, 3]) == [13, 22, 29]
    _, _, data = report("sic_1_4")
    assert any(m["entity"] == "Home" and "get-object-x" in m["expression"] for m in data["moves"])
    assert any(v["frame"] == "Renown" and len(v["points"]) == 8 for v in data["volumes"])


def test_arrival_and_routes():
    _, _, data = report("sic_2_2")
    lights = [e for e in data["entities"] if e["id"] in {"Lower Light", "Upper Light"}]
    assert len(lights) == 2 and all(e["phase"] == "Conditional" for e in lights)
    _, _, data = report("sic_2_3")
    points = {e["id"]: e["position"] for e in data["entities"]}
    assert dist(points["Lookout One"], points["Lookout Two"]) == 3350
    assert any("Rally check" in event["resets"] for event in data["events"])


def test_offline_render_and_trace_provenance(tmp_path):
    source, validator, data = report("sic_3_3")
    assert any(v["local"] == [152, 261, -110, -46, 198, 308] for v in data["volumes"])
    validator.mission.ships[0].name = "</script><img src=x>"
    target = tmp_path / "report.html"
    write_html(validator, source, target)
    html = target.read_text(encoding="utf-8")
    assert "</script><img" not in html and "&lt;/script&gt;" in html
    assert 'src="http' not in html and 'id="graph"' in html
    checksum = hashlib.sha256(source.read_bytes()).hexdigest()
    result = dict(files={source.name: dict(sha256=checksum)}, trace="trace.jsonl", run="recording")
    (tmp_path/"result.json").write_text(json.dumps(result), encoding="utf-8")
    with pytest.raises(ValueError, match="revision"):
        overlay(tmp_path, source, "different")
    (tmp_path/"trace.jsonl").write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="completed trace"):
        overlay(tmp_path, source, checksum)
