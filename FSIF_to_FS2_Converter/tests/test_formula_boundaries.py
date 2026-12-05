from pathlib import Path

import pytest

from FSIF_to_FS2_Converter.Advanced_SEXP_Validator.advanced_sexp_validator import SexpParser
from FSIF_to_FS2_Converter.fsif_to_fs2 import process_mission


DEMO = Path(__file__).resolve().parents[2] / "campaigns/Demo_campaigns/fsif/demo_m01.fsif"


@pytest.mark.parametrize(("formula", "valid"), [
    ("", False),
    ("; comment only", False),
    ("( true ) ( false )", False),
    ("( true", False),
    ("( true ; opening ( in a comment\n        )", True),
])
def test_goal_requires_one_complete_expression(tmp_path, formula, valid):
    source = tmp_path / "goal.fsif"
    source.write_text(DEMO.read_text(encoding="utf-8").replace("( true )", formula), encoding="utf-8")
    assert process_mission(source, validate_only=True) is valid


def test_quoted_parentheses_and_semicolons_are_literal():
    root, = SexpParser().parse_field('( string-equals "(" "a;b" ) ; ignored (')
    assert [child.text for child in root.children] == ["(", "a;b"]
    with pytest.raises(SyntaxError):
        SexpParser().parse_field('( string-equals "unfinished )')


def test_events_cues_and_debrief_conditions_reject_extra_formulas(tmp_path, caplog):
    source = tmp_path / "fields.fsif"
    text = DEMO.read_text(encoding="utf-8").replace(
        "      count: 1", "      arrival_cue: |\n        ( true ) ( false )\n      count: 1"
    )
    text += """
  events:
    - name: Example
      formula: |
        ( do-nothing ) ( do-nothing )
  debriefing:
    stages:
      - text: Finished
        display_condition: |
          ( true ) ( false )
"""
    source.write_text(text, encoding="utf-8")
    assert not process_mission(source, validate_only=True)
    for field in ("Wing 'Alpha' arrival_cue", "Event 'Example' formula", "Debriefing stage 1 display_condition"):
        assert f"{field}: Expected exactly one expression" in caplog.text


def test_multiple_ai_orders_survive_conversion(tmp_path):
    source = tmp_path / "orders.fsif"
    data = DEMO.read_text(encoding="utf-8").replace(
        "      count: 1", "      initial_orders: |\n        ( ai-chase-any 80 )\n        ( ai-play-dead 40 )\n      count: 1"
    )
    source.write_text(data, encoding="utf-8")
    assert process_mission(source)
    output = source.with_suffix(".fs2").read_text(encoding="utf-8")
    assert "( ai-chase-any 80 )\n( ai-play-dead 40 )" in output
