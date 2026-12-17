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


GUARD = '( not ( or ( is-cargo "Cleared" "Home" ) ( is-cargo "Recalled" "Home" ) ) )'


def factored():
    original = version11("sic_1_4")
    assert original.count(GUARD) > 2
    return (original.replace(GUARD, '( fsif-condition "flight_active" )')
            + "\nconditions:\n  flight_active: |-\n    ( fsif-condition \"inner\" )\n  inner: |-\n    " + GUARD + "\n")


def test_condition_equivalence_in_every_reader(tmp_path):
    from FCIF_to_FC2_Converter.campaign_missions import MissionFile
    from neuralfs_playtest.runner import load_yaml, safe_stages

    path = tmp_path / "sic_1_4.fsif"
    source = SOURCES / path.name
    path.write_text(factored(), encoding="utf-8")
    assert process_mission(source, tmp_path / "plain.fs2")
    assert process_mission(path)
    assert mission_content(path.with_suffix(".fs2").read_bytes()) == mission_content((tmp_path/"plain.fs2").read_bytes())
    original, changed = [MissionFile.read(p, ("success_event", "Flight complete", "events")) for p in (source, path)]
    assert not changed.error
    assert changed.data == original.data
    assert changed.guaranteed_unlocks == original.guaranteed_unlocks
    assert safe_stages(load_yaml(path)) == safe_stages(load_yaml(source))


@pytest.mark.parametrize("expr, expected", [
    ('(fsif-condition "undefined")', "undefined"), ('(fsif-condition "flight_active")', "recursive"),
    ("(do-nothing)", "side-effect"), ("(mission-time)", "Boolean"),
    ('(not (fsif-condition "inner"))', "recursive"),
])
def test_bad_definition_reports_source(tmp_path, expr, expected):
    path = tmp_path/"mission.fsif"
    path.write_text(factored().replace(GUARD, expr), encoding="utf-8")
    with pytest.raises(ValueError, match=expected) as exc:
        load_mission_from_fsif(str(path))
    assert "conditions.inner" in str(exc.value) and "departure_cue line" in str(exc.value)


def test_collisions_style_limits_and_literals(tmp_path):
    path = tmp_path/"mission.fsif"
    for text, reason in [
        (factored() + "  INNER: |-\n    (true)\n", "duplicate"),
        (factored() + "  inner: |-\n    (true)\n", "duplicate"),
        (factored().replace("inner: |-", "inner: >-"), "literal block"),
        (factored().replace(GUARD, "(and " + "(true) "*10001 + ")"), "10000"),
    ]:
        path.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError, match=reason):
            load_mission_from_fsif(str(path))
    text = factored().replace(GUARD, '( is-cargo "fsif-condition" "Home" )')
    path.write_text(text, encoding="utf-8")
    mission = load_mission_from_fsif(str(path))
    assert any('is-cargo "fsif-condition"' in e.formula for e in mission.events)


def test_dag_budget_before_render(tmp_path):
    path = tmp_path/"mission.fsif"
    chain = "".join(f'  n{i}: |-\n    (and (fsif-condition "n{i-1}") (fsif-condition "n{i-1}"))\n'
                    for i in range(1, 21))
    path.write_text(factored()+"  n0: |-\n    (true)\n"+chain, encoding="utf-8")
    with pytest.raises(ValueError, match="10000"):
        load_mission_from_fsif(str(path))


def test_definitions_keep_internal_comments_and_do_not_swallow_caller(tmp_path):
    from FSIF_to_FS2_Converter.conditions import read_normalized
    path = tmp_path / "mission.fsif"
    condition = '( not ; internal\n      ( false ) )'
    text = factored().replace(GUARD, '; header\n    ' + condition + ' ; explanation')
    path.write_text(text, encoding="utf-8")
    normalized = read_normalized(path)
    assert "; internal" in normalized["conditions"]["inner"]
    assert "; explanation" not in normalized["conditions"]["flight_active"]
    assert load_mission_from_fsif(str(path)).events


@pytest.mark.parametrize("extra, reason", [
    ('conditions:\n  second: |-\n    (true)\n', "duplicate YAML key 'conditions'"),
    ('  unused: |-\n    (is-destroyed-delay 0 "Missing ship")\n', "conditions.unused"),
])
def test_unreferenced_condition_errors_are_local(tmp_path, extra, reason):
    path = tmp_path / "mission.fsif"
    path.write_text(factored()+extra, encoding="utf-8")
    with pytest.raises(ValueError, match=reason):
        load_mission_from_fsif(str(path))


def test_multibyte_expansion_budget_and_null_validation(tmp_path, monkeypatch):
    from FSIF_to_FS2_Converter import conditions
    path = tmp_path / "mission.fsif"
    path.write_text(factored()+"validation: null\n", encoding="utf-8")
    assert load_mission_from_fsif(str(path)).events
    literal = '( is-cargo "' + "á"*100 + '" "Home" )'
    path.write_text(factored().replace(GUARD, literal), encoding="utf-8")
    monkeypatch.setattr(conditions, "MAX_BYTES", 200)
    with pytest.raises(ValueError, match="mission expansion budget"):
        load_mission_from_fsif(str(path))


def test_expression_stack_exhaustion_is_a_located_error(tmp_path):
    import sys
    path = tmp_path / "mission.fsif"
    nested = "(not "*1200 + "(true)" + ")"*1200
    path.write_text(factored()+f"  deeply_nested: |-\n    {nested}\n", encoding="utf-8")
    previous = sys.getrecursionlimit()
    try:
        # Some integrations raise the process-wide limit during test collection.
        sys.setrecursionlimit(1000)
        with pytest.raises(ValueError, match="deeply_nested.*nesting"):
            load_mission_from_fsif(str(path))
    finally:
        sys.setrecursionlimit(previous)


def test_reference_depth_at_and_beyond_limit(tmp_path):
    path = tmp_path / "mission.fsif"
    for count in (32, 33):
        chain = "".join(f'  n{i}: |-\n    (fsif-condition "n{i+1}")\n' for i in range(count-1))
        text = factored().replace('( fsif-condition "flight_active" )', '(fsif-condition "n0")')
        path.write_text(text + chain + f"  n{count-1}: |-\n    (true)\n", encoding="utf-8")
        if count == 32:
            assert load_mission_from_fsif(str(path)).events
        else:
            with pytest.raises(ValueError, match="32 nested conditions"):
                load_mission_from_fsif(str(path))
