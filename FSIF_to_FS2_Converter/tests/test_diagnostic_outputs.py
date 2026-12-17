"""The CLI and GUI share validation and must protect every requested destination."""
import json
import logging
import os
from unittest.mock import patch

import pytest

from common.sexp import SexpCache
from FSIF_to_FS2_Converter import fsif_to_fs2 as converter
from FSIF_to_FS2_Converter.mission_loader import load_mission_from_fsif
from FSIF_to_FS2_Converter.validator import event_index
from _fsif_test_helpers import REPO_ROOT


DEMOS = REPO_ROOT / "missions/Demo_missions"
NEBULA = DEMOS / "nebula_demo.fsif"


@pytest.mark.parametrize("output,diagnostics,html", [
    ("same.json", "same.json", "map.html"),
    ("same.json", "new/../same.json", "map.html"),
    ("map.html", "findings.json", "map.html"),
    ("mission.fs2", "findings.json", "findings.json"),
    ("mission.fs2", "mission.fs2/findings.json", "map.html"),
])
def test_output_conflicts_precede_all_writes_and_audio(tmp_path, output, diagnostics, html):
    with patch.object(converter, "VoiceManager") as audio:
        assert not converter.process_mission(
            NEBULA, tmp_path / output, tts_settings={"enabled": True, "provider": "google"},
            diagnostics_json=tmp_path / diagnostics, report_html=tmp_path / html,
        )
        audio.assert_not_called()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("alias", ["source", "fs2", "html"])
def test_reports_reject_existing_aliases(tmp_path, alias):
    source, output = tmp_path / "input.fsif", tmp_path / "output.fs2"
    diagnostics, html = tmp_path / "notes.json", tmp_path / "view.html"
    source.write_bytes(NEBULA.read_bytes())
    output.write_bytes(b"old")
    html.write_bytes(b"old map")
    try:
        os.link({"source": source, "fs2": output, "html": html}[alias], diagnostics)
    except PermissionError:
        pytest.skip("This sandbox disallows hard links")
    before = {p: p.read_bytes() for p in tmp_path.iterdir()}
    assert not converter.process_mission(source, output, diagnostics_json=diagnostics, report_html=html)
    assert {p: p.read_bytes() for p in tmp_path.iterdir()} == before


@pytest.mark.parametrize("invalid", [False, True])
def test_failed_json_write_is_reported_once_and_stops_conversion(tmp_path, caplog, invalid):
    source = tmp_path / "test.fsif"
    source.write_bytes(b"fsif_version: invalid" if invalid else NEBULA.read_bytes())
    report = tmp_path / "report.json"
    report.write_bytes(b"previous")
    with patch.object(converter, "write_report", side_effect=PermissionError("read-only")):
        assert not converter.process_mission(source, diagnostics_json=report)
    assert caplog.text.count("Cannot write diagnostics") == 1
    assert not source.with_suffix(".fs2").exists()
    assert not converter.process_mission(source, diagnostics_json=report / "blocked.json")
    assert report.read_bytes() == b"previous"


@pytest.mark.parametrize("method", ["validate_mission", "SexpValidator.validate"])
def test_advanced_exception_is_a_structured_failure(tmp_path, method):
    report = tmp_path / "report.json"
    with patch(converter.advanced_sexp_validator.__name__ + "." + method, side_effect=RuntimeError("crash")):
        assert not converter.process_mission(NEBULA, validate_only=True, diagnostics_json=report)
    data = json.loads(report.read_bytes())
    assert data["totals"]["errors"] > 0
    assert any(d["code"] == "SEXP_INTERNAL_ERROR" and "crash" in d["message"] for d in data["diagnostics"])


@pytest.mark.parametrize("version", ["1.0", "1.1"])
def test_schema_error_preserves_yaml_path_and_line(tmp_path, version):
    source, report = tmp_path / "source.fsif", tmp_path / "errors.json"
    text = NEBULA.read_text(encoding="utf-8").replace('fsif_version: "1.0"', f'fsif_version: "{version}"')
    source.write_text(text.replace("count: 4", "count: many"), encoding="utf-8")
    assert not converter.process_mission(source, diagnostics_json=report)
    errors = json.loads(report.read_bytes())["diagnostics"]
    assert {e["field"] for e in errors} == {
        "player_setup.additional_ship_choices[0].count", "player_setup.additional_ship_choices[1].count",
        "entities.wings[0].count", "entities.wings[2].count",
    }
    assert all("count: 4" in text.splitlines()[e["line"]-1] for e in errors)


def test_trace_result_is_an_input(tmp_path):
    result = tmp_path / "result.json"
    original = b'{"trace": "private.jsonl"}'
    result.write_bytes(original)
    assert not converter.process_mission(NEBULA, validate_only=True, diagnostics_json=result,
                                         report_html=tmp_path / "map.html", report_trace=tmp_path)
    assert result.read_bytes() == original


@pytest.mark.parametrize("old,new,field,label", [
    ("percent-ships-destroyed", "bad-op", "mission_flow.events[3].formula", "Event 'AllHostilesClear'"),
    ('< ( distance "Alpha 1"', 'bad-op ( distance "Alpha 1"', "entities.ships[1].arrival_cue", "Ship 'SC Dakini'"),
    ("ai-chase-any 89", "bad-op", "entities.wings[0].initial_orders", "Wing 'Alpha'"),
])
def test_field_paths_locate_authored_expressions(tmp_path, old, new, field, label):
    report = tmp_path / "report.json"
    path = tmp_path / "source.fsif"
    text = NEBULA.read_text(encoding="utf-8").replace(old, new)
    path.write_text(text, encoding="utf-8")
    assert not converter.process_mission(path, diagnostics_json=report)
    diagnostic, = [d for d in json.loads(report.read_bytes())["diagnostics"] if d["code"] == "SEXP_ARGUMENT"]
    assert diagnostic["field"] == field and label in diagnostic["message"]
    assert text.splitlines()[diagnostic["line"]-1][diagnostic["column"]-1] == "|"


def test_index_uses_explicit_field_kinds_and_indices(monkeypatch):
    mission = load_mission_from_fsif(NEBULA)
    fields = list(event_index.iter_mission_sexps(mission))
    expected = event_index.EventIndex(mission, SexpCache())
    monkeypatch.setattr(event_index, "iter_mission_sexps", lambda _: reversed(fields))
    actual = event_index.EventIndex(mission, SexpCache())
    assert {n: e.path for n, e in actual.events.items()} == {n: e.path for n, e in expected.events.items()}
    assert {n: e.path for n, e in actual.goals.items()} == {n: e.path for n, e in expected.goals.items()}
    assert list(map(repr, actual.stages)) == list(map(repr, expected.stages))


def test_debris_correction_is_located_and_visible_in_both_reports(tmp_path, caplog):
    path = tmp_path / "debris.fsif"
    report, html = tmp_path / "notes.json", tmp_path / "map.html"
    text = (DEMOS / "general_demo.fsif").read_text(encoding="utf-8")
    path.write_text(text.replace('object_type: "asteroid"', 'object_type: "debris"'), encoding="utf-8")
    assert converter.process_mission(path, diagnostics_json=report, report_html=html)
    data = json.loads(report.read_bytes())
    correction, = [d for d in data["diagnostics"] if d["code"] == "PASSIVE_DEBRIS"]
    assert "behavior:" in text.splitlines()[correction["line"]-1]
    assert correction["correction"] and caplog.text.count("coercing to passive") == 1
    payload = html.read_text(encoding="utf-8").split('id="data">')[1].split("</script>")[0]
    assert json.loads(payload)["validation"] == data


@pytest.mark.parametrize("validate_only", [True, False])
def test_acknowledged_only_mission_has_no_outstanding_warnings(tmp_path, caplog, validate_only):
    source = REPO_ROOT / "Ships_in_Company/fsif/sic_2_2.fsif"
    path, report = tmp_path / source.name, tmp_path / "notes.json"
    text = source.read_text(encoding="utf-8").replace("fsif_version: '1.0'", "fsif_version: '1.1'")
    path.write_text(text + """
validation:
  acknowledgements:
    - code: STANDALONE_WING_MEMBER_NAME
      field: entities.ships
      subjects: [Gamma 4]
      reason: Independent recovery.
""", encoding="utf-8")
    with caplog.at_level(logging.INFO):
        assert converter.process_mission(path, validate_only=validate_only, diagnostics_json=report)
    assert json.loads(report.read_bytes())["totals"] == {"errors": 0, "warnings": 0, "acknowledged": 1}
    assert "[ACKNOWLEDGED]" in caplog.text
    assert "[WARNING]" not in caplog.text and "(with warnings)" not in caplog.text
