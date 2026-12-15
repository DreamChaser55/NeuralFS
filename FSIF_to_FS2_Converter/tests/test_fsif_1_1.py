import json
from pathlib import Path
import pytest

from FSIF_to_FS2_Converter.fsif_to_fs2 import process_mission
from FSIF_to_FS2_Converter.mission_loader import load_mission_from_fsif
from neuralfs_playtest.campaign import mission_content
from _fsif_test_helpers import REPO_ROOT

SOURCES = REPO_ROOT / "Ships_in_Company/fsif"
ACK = """
validation:
  acknowledgements:
    - code: STANDALONE_WING_MEMBER_NAME
      field: entities.ships
      subjects: [Beta 1, Beta 2, Beta 3]
      reason: Each aircraft has an independent carrier recovery cue.
"""


def version11(stem):
    return (SOURCES / (stem+".fsif")).read_text(encoding="utf-8").replace("fsif_version: '1.0'", "fsif_version: '1.1'")


def test_scoped_acknowledgements_preserve_output(tmp_path):
    path = tmp_path / "sic_3_3.fsif"
    report = tmp_path / "diagnostics.json"
    assert process_mission(SOURCES / path.name, tmp_path / "plain.fs2")
    path.write_text(version11(path.stem)+ACK, encoding="utf-8")
    assert process_mission(path, diagnostics_json=report)
    assert mission_content(path.with_suffix(".fs2").read_bytes()) == mission_content((tmp_path/"plain.fs2").read_bytes())
    data = json.loads(report.read_bytes())
    assert data["totals"] == {"errors": 0, "warnings": 4, "acknowledged": 3}
    assert [r["subjects"][0] for r in data["diagnostics"] if not r["acknowledged"]] == [
        f"Gamma {i}" for i in range(1, 5)]
    path.write_text(version11(path.stem)+ACK.replace("Beta 2", "Beta 5"), encoding="utf-8")
    assert process_mission(path, validate_only=True, diagnostics_json=report)
    assert any(r["code"] == "STALE_ACKNOWLEDGEMENT" for r in json.loads(report.read_bytes())["diagnostics"])


@pytest.mark.parametrize("old,new", [
    ("Beta 2", "Beta 1"), ("Beta 2", "'*'"), ("reason: Each", "other: Each"),
    ("entities.ships", "mission"), ("STANDALONE_WING_MEMBER_NAME", "VALIDATION_ERROR"),
    ("STANDALONE_WING_MEMBER_NAME", "UNKNOWN"), ("'1.1'", "'1.0'"),
])
def test_reject_invalid_entries(tmp_path, old, new):
    path = tmp_path / "test.fsif"
    path.write_text((version11("sic_3_3")+ACK).replace(old, new), encoding="utf-8")
    with pytest.raises(ValueError):
        load_mission_from_fsif(str(path))
