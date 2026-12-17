import json
from pathlib import Path

import pytest

from Fiction_Viewer_Validator.fiction_viewer_validator import FictionViewerValidator
from FSIF_to_FS2_Converter.fsif_to_fs2 import process_mission
from neuralfs_playtest.runner import stage_assets


DEMO = Path(__file__).resolve().parents[1] / "missions/Demo_missions/nebula_demo.fsif"


def mission(tmp_path, name):
    source = tmp_path / "campaign" / "fsif" / "story.fsif"
    source.parent.mkdir(parents=True)
    text = DEMO.read_text(encoding="utf-8").replace(
        "mission_flow:\n", f"mission_flow:\n  fiction_viewer: {json.dumps(name)}\n")
    source.write_text(text, encoding="utf-8")
    return source


@pytest.mark.parametrize("name", [
    "x" * 27 + ".txt", "folder/story.txt", r"..\story.txt", "C:story.txt", "story.md", "", "é.txt", "*.txt",
])
def test_invalid_story_name_never_reaches_writer_or_staging(tmp_path, name):
    source = mission(tmp_path, name)
    report = tmp_path / "report.json"
    assert not process_mission(source, diagnostics_json=report)
    error, = json.loads(report.read_bytes())["diagnostics"]
    assert error["code"] == "FICTION_FILENAME" and error["line"]
    assert not source.with_suffix(".fs2").exists()
    with pytest.raises(ValueError):
        stage_assets(source, tmp_path, {"mission_flow": {"fiction_viewer": name}})


@pytest.mark.parametrize("layout", ["missing", "ambiguous", "design", "beside", "fiction", "data/fiction"])
def test_story_lookup_matches_the_staged_file(tmp_path, layout):
    name = "story[1].TXT"
    source = mission(tmp_path, name)
    campaign = source.parent.parent
    design = campaign / "Detailed_Mission_Design_Documents"
    locations = {"missing": [], "ambiguous": [design / "Act_1", design / "Act_2"],
                 "design": [design / "Act_1"], "beside": [source.parent]}
    story = b'The captain said "Ready."\n'
    for folder in locations.get(layout, [campaign / layout]):
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / name
        path.write_bytes(story)
        assert FictionViewerValidator(path).validate()

    report = tmp_path / "notes.json"
    assert process_mission(source, diagnostics_json=report)
    assert f"$File: {name}" in source.with_suffix(".fs2").read_text(encoding="utf-8")
    findings = json.loads(report.read_bytes())["diagnostics"]
    warning = stage_assets(source, tmp_path, {"mission_flow": {"fiction_viewer": name}})
    staged = tmp_path / "fiction" / name
    if layout in {"missing", "ambiguous"}:
        finding, = findings
        assert finding["code"] == "FICTION_LOOKUP" and finding["line"]
        assert warning == finding["message"] and layout in warning.lower()
        assert not staged.exists()
    else:
        assert not findings and warning is None
        assert staged.read_bytes() == story
