from FSIF_to_FS2_Converter.validate_sexp_scalar_styles import validate_sexp_styles


def test_checks_only_authored_sexp_strings(tmp_path):
    source = tmp_path / "styles.fsif"
    source.write_text(
        """\
entities:
  waypoints: {formula: "ordinary mapping key"}
  ships:
    - initial_orders: null
      arrival_cue: "( true )"
    - arrival_cue: |
        ( true )
mission_flow:
  events:
    - formula: >
        ( do-nothing )
  messages:
    - name: formula
      text: "( do-nothing )"
  debriefing:
    stages:
      - display_condition: null
        text: Report
""",
        encoding="utf-8",
    )

    errors = validate_sexp_styles(source)

    assert len(errors) == 2
    assert "'arrival_cue' at line 5" in errors[0]
    assert "'formula' at line 10" in errors[1]


def test_checks_sexp_style_after_yaml_merges(tmp_path):
    source = tmp_path / "merged.fsif"
    source.write_text(
        """\
entities:
  wings:
    - <<: {initial_orders: "( ai-chase-any 89 )"}
""",
        encoding="utf-8",
    )

    errors = validate_sexp_styles(source)

    assert len(errors) == 1
    assert "'initial_orders' at line 3" in errors[0]
