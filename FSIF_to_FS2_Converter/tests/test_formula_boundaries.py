from pathlib import Path

import pytest

from FSIF_to_FS2_Converter.Advanced_SEXP_Validator.advanced_sexp_validator import SexpParser
from FSIF_to_FS2_Converter.data_models import Event
from FSIF_to_FS2_Converter.fsif_to_fs2 import process_mission
from common.sexp import SexpParser as SharedSexpParser
from _fsif_test_helpers import make_valid_mission, make_validator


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


@pytest.mark.parametrize("op", ["has-arrived", "ship-subsys-guardian-threshold", "turret-set-direction-preference"])
def test_basic_sexp_check_accepts_generated_operators_up_to_31_characters(op):
    mission = make_valid_mission()
    mission.events = [Event(name="Example", formula=f"( {op} )")]
    validator = make_validator(mission)
    validator.validate_sexps()
    assert not validator.errors


def test_basic_sexp_check_rejects_non_operators_and_32_character_tokens():
    mission = make_valid_mission()
    mission.events = [
        Event(name="Order", formula="( Depart )"),
        Event(name="Long", formula=f"( {'a' * 32} )"),
    ]
    validator = make_validator(mission)
    validator.validate_sexps()
    assert any("Unknown operator 'Depart'" in error for error in validator.errors)
    assert any("length 32 exceeds limit (31)" in error for error in validator.errors)


@pytest.mark.parametrize("condition", ["has-departed-delay", "is-destroyed-delay"])
def test_player_outcome_is_valid_in_debriefing(tmp_path, caplog, condition):
    source = tmp_path / "outcome.fsif"
    source.write_text(DEMO.read_text(encoding="utf-8") + f"""
  debriefing:
    stages:
      - text: Outcome.
        display_condition: |
          ( or ( false ) ( {condition} 0 "Alpha 1" ) )
        recommendation: Try again.
""", encoding="utf-8")
    assert process_mission(source, validate_only=True)
    assert "checks the player start ship" not in caplog.text
    assert "to check player ship" not in caplog.text


def test_multiple_ai_orders_survive_conversion(tmp_path):
    source = tmp_path / "orders.fsif"
    data = DEMO.read_text(encoding="utf-8").replace(
        "      count: 1", "      initial_orders: |\n        ( ai-chase-any 80 )\n        ( ai-play-dead 40 )\n      count: 1"
    )
    source.write_text(data, encoding="utf-8")
    assert process_mission(source)
    output = source.with_suffix(".fs2").read_text(encoding="utf-8")
    assert "( ai-chase-any 80 )\n( ai-play-dead 40 )" in output


def test_conversion_parses_an_event_once_across_validation_passes(tmp_path, monkeypatch):
    source = tmp_path / "cache.fsif"
    formula = '( when ( true ) ( ship-vanish "Alpha 2" ) )'
    source.write_text(DEMO.read_text(encoding="utf-8").replace("      count: 1", "      count: 2") + f"""
  events:
    - name: Example
      hud_directive_text: Wait.
      formula: |
        {formula}
""", encoding="utf-8")

    calls = []
    parse = SharedSexpParser.parse

    def record_parse(self, text):
        calls.append(text.strip())
        return parse(self, text)

    monkeypatch.setattr(SharedSexpParser, "parse", record_parse)
    assert process_mission(source, validate_only=True)
    assert calls.count(formula) == 1


def test_waypoint_extraction_ignores_order_text_in_strings_and_comments():
    validator = make_validator(make_valid_mission())
    assert validator._extract_waypoint_paths(
        '( goals ( ai-chase "( ai-waypoints QuotedPath 80 )" 20 ) '
        '; (ai-waypoints CommentedPath 80)\n( ai-waypoints "Real Path" 80 ) )'
    ) == ["Real Path"]
