import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from FCIF_to_FC2_Converter import fcif_to_fc2
from FSIF_to_FS2_Converter import fs_flags_constants, fsif_to_fs2


DEMO = Path(__file__).resolve().parents[1] / "campaigns/Demo_campaigns/fsif/demo_m01.fsif"
CAMPAIGN = """fcif_version: "1.0"
campaign: {name: Test, description: Test}
starting_loadout: {ships: [], weapons: []}
missions:
  - filename: example.fs2
"""


@pytest.fixture(params=["mission", "campaign"])
def conversion(request, tmp_path):
    if request.param == "campaign":
        source = tmp_path / "source.fcif"
        source.write_text(CAMPAIGN, encoding="utf-8")
        return source, fcif_to_fc2.process_campaign, fcif_to_fc2, "generate_formula", ".fc2"
    source = tmp_path / "source.fsif"
    source.write_bytes(DEMO.read_bytes())
    return source, fsif_to_fs2.process_mission, fsif_to_fs2.FS2Writer, "write_objects", ".fs2"


@pytest.mark.parametrize("alias", ["same", "relative", "hardlink"])
def test_source_alias_is_protected_before_audio(conversion, tmp_path, alias):
    source, convert, _, _, suffix = conversion
    expected = source.read_bytes()
    destination = source
    if alias == "relative":
        directory = tmp_path / "nested"
        directory.mkdir()
        destination = directory / ".." / source.name
    elif alias == "hardlink":
        destination = tmp_path / ("alias" + suffix)
        try:
            os.link(source, destination)
        except PermissionError:
            pytest.skip("This filesystem or sandbox disallows creating hard links")
    options = {"tts_settings": {"enabled": True, "provider": "google"}} if suffix == ".fs2" else {}
    with patch("FSIF_to_FS2_Converter.fsif_to_fs2.VoiceManager") as audio:
        assert convert(source, destination, validate_only=True, **options)
        assert not convert(source, destination, **options)
        audio.assert_not_called()
    assert source.read_bytes() == destination.read_bytes() == expected


def test_interrupted_writer_preserves_previous_output(conversion, tmp_path):
    source, convert, owner, method, suffix = conversion
    destination = tmp_path / ("existing" + suffix)
    destination.write_bytes(b"previous output")
    with patch.object(owner, method, side_effect=OSError("interrupted")) as failing_write:
        assert not convert(source, destination)
        failing_write.assert_called_once()
    assert destination.read_bytes() == b"previous output"
    assert {p.name for p in tmp_path.iterdir()} == {source.name, destination.name}


@pytest.mark.parametrize("filename", ["example.fs2", "Example.FS2"])
def test_campaign_rejects_repeated_mission_filenames(tmp_path, caplog, filename):
    source = tmp_path / "duplicate.fcif"
    source.write_text(CAMPAIGN + f"  - filename: {filename}\n", encoding="utf-8")
    assert not fcif_to_fc2.process_campaign(source, validate_only=True)
    assert not fcif_to_fc2.process_campaign(source)
    assert f"Duplicate campaign mission filename '{filename}'" in caplog.text
    assert not source.with_suffix(".fc2").exists()


@pytest.mark.parametrize("action", [
    '{grant}',
    '( if-then-else ( true ) {grant} ( do-nothing ) )',
    '( cond ( ( true ) {grant} ) )',
    '( cond ( ( false ) ( do-nothing ) ) ( ( fsif-condition "Ready" ) {grant} ) )',
])
def test_playable_grants_agree_across_converters(tmp_path, caplog, action):
    directory = tmp_path / "fsif"
    directory.mkdir()
    text = DEMO.read_text(encoding="utf-8")
    first = directory / "first.fsif"
    second = directory / "second.fsif"
    action = action.format(grant='( allow-ship "GTF Valkyrie" )')
    mission = text.replace("mission_flow:\n", f"""mission_flow:
  events:
    - name: Unlock
      formula: |
        ( when ( true ) {action} )
""")
    if "fsif-condition" in action:
        mission = mission.replace('fsif_version: "1.0"', 'fsif_version: "1.1"\nconditions:\n  Ready: |\n    ( true )')
    first.write_text(mission, encoding="utf-8")
    second.write_text(text.replace("entities:\n", "  additional_ship_choices: [{class: GTF Valkyrie, count: 1}]\nentities:\n"),
                      encoding="utf-8")
    campaign = tmp_path / "unlock.fcif"
    campaign.write_text(CAMPAIGN.replace("ships: [], weapons: []",
                                         "ships: [GTF Apollo], weapons: [ML-16 Laser, Avenger, MX-50]")
                        .replace("example.fs2", "first.fs2\n  - filename: second.fs2"), encoding="utf-8")
    assert fsif_to_fs2.process_mission(first)
    assert fsif_to_fs2.process_mission(second)
    assert fcif_to_fc2.process_campaign(campaign)
    assert "has only conditional grants" not in caplog.text


@pytest.mark.parametrize("value", [".nan", ".inf", "-.inf", '"Infinity"'])
def test_mission_rejects_nonfinite_coordinates(tmp_path, caplog, value):
    source = tmp_path / "coordinates.fsif"
    text = DEMO.read_text(encoding="utf-8").replace(
        "position: [0.0, 0.0, 0.0]", f"position: [{value}, 0.0, 0.0]"
    )
    source.write_text(text, encoding="utf-8")
    assert not fsif_to_fs2.process_mission(source)
    assert "entities.wings.0.position.0" in caplog.text
    assert "finite number" in caplog.text
    assert not source.with_suffix(".fs2").exists()


def test_weapon_banks_and_damage_belong_to_separate_subsystems(tmp_path):
    source = tmp_path / "inspection.fsif"
    text = DEMO.read_text(encoding="utf-8").replace(
        'secondary: ["MX-50", "MX-50"]',
        'secondary: ["MX-50", "Hornet"]\n'
        '        secondary_ammo_counts: [50, 100]\n'
        '      subsystems: {status: custom, list: [{name: engine, health: 80}]}',
    )
    source.write_text(text, encoding="utf-8")
    destination = source.with_suffix(".fs2")
    assert fsif_to_fs2.process_mission(source, destination)
    output = destination.read_text(encoding="utf-8")
    pilot, engine = output.split("+Subsystem: Pilot", 1)[1].split("+Subsystem: engine", 1)
    assert '+Primary Banks: ( "ML-16 Laser" "Avenger" )' in pilot
    assert '+Secondary Banks: ( "MX-50" "Hornet" )' in pilot
    assert "+Sbank Ammo: ( 50 100 )" in pilot
    assert "$Damage:" not in pilot
    assert engine.lstrip().startswith("$Damage: 20\n")


def test_legacy_ship_flags_emit_canonical_engine_tokens(tmp_path):
    source = tmp_path / "flags.fsif"
    aliases = fs_flags_constants.SHIP_FLAG_ALIASES
    text = DEMO.read_text(encoding="utf-8").replace(
        '      team: "Friendly"\n',
        f'      team: "Friendly"\n      flags: {list(aliases)!r}\n',
    )
    source.write_text(text, encoding="utf-8")

    assert fsif_to_fs2.process_mission(source)

    output = source.with_suffix(".fs2").read_text(encoding="utf-8")
    for legacy, canonical in aliases.items():
        assert f'"{canonical}"' in output
        assert f'"{legacy}"' not in output


def test_optional_loadout_works_with_implicit_starting_weapons(tmp_path):
    source = tmp_path / "pool.fsif"
    text = DEMO.read_text(encoding="utf-8")
    old_loadout = text[text.index("      weapons:\n"):text.index("  wings:\n")]
    text = text.replace(old_loadout, "")
    text = text.replace('  start_ship: "Alpha 1"\n', """\
  start_ship: "Alpha 1"
  additional_ship_choices: [{class: GTB Medusa, count: 1}]
  additional_weapons: [Harbinger]
""")
    source.write_text(text, encoding="utf-8")

    assert fsif_to_fs2.process_mission(source)

    assert '"Harbinger"\t9\n' in source.with_suffix(".fs2").read_text(encoding="utf-8")


@pytest.mark.parametrize("version", ["1.0", "1.1"])
@pytest.mark.parametrize(("value", "enabled"), [
    ("false", False), ('"false"', False), ("null", False), ("true", True), ('"true"', True),
])
def test_nebula_flag_matches_emitted_environment(tmp_path, version, value, enabled):
    source = tmp_path / "nebula.fsif"
    text = DEMO.read_text(encoding="utf-8").replace('fsif_version: "1.0"', f'fsif_version: "{version}"')
    source.write_text(text.replace("environment:\n", f"environment:\n  nebula: {{enabled: {value}}}\n"),
                      encoding="utf-8")
    assert fsif_to_fs2.process_mission(source)
    output = source.with_suffix(".fs2").read_text(encoding="utf-8")
    assert f"+Flags: {4 if enabled else 0}\n" in output
    assert ("+Neb2:" in output) == enabled
    assert ("+NebAwacs:" in output) == enabled


@pytest.mark.parametrize("version", ["1.0", "1.1"])
def test_disabled_nebula_rejects_manual_flag(tmp_path, caplog, version):
    source = tmp_path / "contradiction.fsif"
    text = DEMO.read_text(encoding="utf-8").replace('fsif_version: "1.0"', f'fsif_version: "{version}"')
    text = text.replace("mission_info:\n", 'mission_info:\n  flags: [" FullNeb "]\n')
    source.write_text(text.replace("environment:\n", 'environment:\n  nebula: {enabled: "false"}\n'),
                      encoding="utf-8")
    assert not fsif_to_fs2.process_mission(source)
    assert "Remove fullneb" in caplog.text
    assert not source.with_suffix(".fs2").exists()


@pytest.mark.parametrize(("flags", "nebula", "mask"), [
    ('"  FullNeb  "', True, 1 << 2),
    ('" SubSpace ", " RED_ALERT "', False, 1 | (1 << 16)),
    ('" FullNeb_Background_Bitmaps "', True, (1 << 2) | (1 << 28)),
])
def test_mission_flags_use_the_same_spelling_during_validation_and_emission(
    tmp_path, caplog, flags, nebula, mask,
):
    source = tmp_path / "mission_flags.fsif"
    text = DEMO.read_text(encoding="utf-8").replace("mission_info:\n", f"mission_info:\n  flags: [{flags}]\n")
    if nebula:
        text = text.replace("environment:\n", "environment:\n  nebula: {enabled: true}\n")
    if mask & (1 << 28):
        text = text.replace(
            "environment:\n",
            "environment:\n  background_bitmaps: [{texture: neb02, angles: [1, 0, 0]}]\n",
        )
    source.write_text(text, encoding="utf-8")

    assert fsif_to_fs2.process_mission(source)
    assert "Unknown mission flag" not in caplog.text
    output = source.with_suffix(".fs2").read_text(encoding="utf-8")
    assert f"+Flags: {mask}\n" in output
    if mask & (1 << 28):
        assert "$Starbitmap: neb02\n" in output


@pytest.mark.parametrize("bad_character", ["\n", "\r", "\x00", '"', ";"])
def test_invalid_fsif_identifier_cannot_reach_the_writer(tmp_path, caplog, bad_character):
    source = tmp_path / "invalid_author.fsif"
    author = json.dumps(f"Author{bad_character}Name")
    text = DEMO.read_text(encoding="utf-8").replace("mission_info:\n", f"mission_info:\n  author: {author}\n")
    source.write_text(text, encoding="utf-8")

    assert not fsif_to_fs2.process_mission(source)
    assert "mission_info.author must not contain" in caplog.text
    assert not source.with_suffix(".fs2").exists()


@pytest.mark.parametrize("bad_character", ["\n", "\r", "\x00", '"'])
@pytest.mark.parametrize("field", ["name", "filename", "success_goal"])
def test_invalid_fcif_identifier_cannot_reach_the_writer(tmp_path, caplog, bad_character, field):
    source = tmp_path / "invalid.fcif"
    value = json.dumps(f"example{bad_character}name.fs2")
    if field == "name":
        text = CAMPAIGN.replace("name: Test,", f"name: {value},")
    elif field == "filename":
        text = CAMPAIGN.replace("example.fs2", value)
    else:
        text = f"{CAMPAIGN}    success_goal: {value}\n"
    source.write_text(text, encoding="utf-8")

    assert not fcif_to_fc2.process_campaign(source)
    assert f"{field}\n" in caplog.text and "must not contain" in caplog.text
    assert not source.with_suffix(".fc2").exists()


def test_generated_xstr_preserves_fso_punctuation_and_backslashes(tmp_path):
    description = json.dumps('First line\r\n$quoteOrders$quote in A\\B\\')
    source = tmp_path / "text.fsif"
    text = DEMO.read_text(encoding="utf-8").splitlines()
    text = [f"  description: {description}" if row.startswith("  description:") else row for row in text]
    source.write_text("\n".join(text) + "\n", encoding="utf-8")
    campaign = tmp_path / "text.fcif"
    campaign.write_text(CAMPAIGN.replace("description: Test", f"description: {description}"), encoding="utf-8")

    assert fsif_to_fs2.process_mission(source)
    assert fcif_to_fc2.process_campaign(campaign)
    expected = "$quoteOrders$quote in A$backslashB$backslash"
    assert f'XSTR("First line {expected}", -1)' in source.with_suffix(".fs2").read_text(encoding="utf-8")
    assert f'XSTR("First line\n{expected}", -1)' in campaign.with_suffix(".fc2").read_text(encoding="utf-8")


@pytest.mark.parametrize("point", ["[0, 0]", "[0, 0, 0, 0]"])
def test_waypoints_require_three_coordinates_before_orientation_resolution(tmp_path, caplog, point):
    source = tmp_path / "waypoints.fsif"
    text = DEMO.read_text(encoding="utf-8").replace("entities:\n", f"entities:\n  waypoints: {{Route: [{point}]}}\n")
    text = text.replace('    - name: "Alpha"\n', '    - name: "Alpha"\n      orientation: "Route:1"\n')
    source.write_text(text, encoding="utf-8")

    assert not fsif_to_fs2.process_mission(source)
    assert "entities.waypoints.Route.0" in caplog.text
    assert "Expected a 3-element [x, y, z] list" in caplog.text


@pytest.mark.parametrize("validate_only", [False, True])
def test_output_filename_length_uses_override(tmp_path, caplog, validate_only):
    source = tmp_path / ("a" * 27 + ".fsif")
    source.write_bytes(DEMO.read_bytes())
    allowed = tmp_path / "short.fs2"
    too_long = tmp_path / ("b" * 27 + ".fs2")

    assert fsif_to_fs2.process_mission(source, allowed, validate_only=validate_only)
    assert allowed.exists() is not validate_only
    assert not fsif_to_fs2.process_mission(source, too_long, validate_only=validate_only)
    assert f"Output mission filename '{too_long.name}'" in caplog.text
    assert not too_long.exists()


def test_mission_output_directory_is_probed_before_audio(tmp_path, caplog):
    source = tmp_path / "source.fsif"
    source.write_bytes(DEMO.read_bytes())
    output = tmp_path / "output.fs2"
    with patch.object(fsif_to_fs2.tempfile, "TemporaryFile", side_effect=PermissionError("read only")), \
            patch.object(fsif_to_fs2, "VoiceManager") as audio:
        assert not fsif_to_fs2.process_mission(source, output, {"enabled": True, "provider": "google"})
        audio.assert_not_called()
    assert "Cannot write to output directory" in caplog.text
    assert not output.exists()


def test_validate_only_does_not_log_generation_or_probe_output_directory(tmp_path, caplog):
    source = tmp_path / "source.fsif"
    source.write_bytes(DEMO.read_bytes())
    output = tmp_path / "uncreated" / "output.fs2"
    with patch.object(fsif_to_fs2, "VoiceManager") as audio, caplog.at_level("INFO"):
        assert fsif_to_fs2.process_mission(
            source, output, {"enabled": True, "provider": "google", "mode": "bad"}, validate_only=True,
        )
        audio.assert_not_called()
    assert not output.parent.exists()
    assert "TTS Generation enabled" not in caplog.text
    assert "Unknown TTS mode" not in caplog.text


@pytest.mark.parametrize(("flags", "expected"), [
    ([], "unique"),
    (["--tts-skip-existing"], "keep"),
    (["--tts-skip-existing", "--tts-overwrite"], "overwrite"),
    (["--tts-mode", "unique", "--tts-overwrite"], "unique"),
    (["--tts-skip-existing", "--tts-mode", "overwrite"], "overwrite"),
])
def test_explicit_tts_mode_takes_precedence_over_legacy_flags(monkeypatch, flags, expected):
    monkeypatch.setattr(sys, "argv", ["fsif-convert", "example.fsif", *flags])
    with patch.object(fsif_to_fs2, "process_mission", return_value=True) as convert:
        fsif_to_fs2.main()
    assert convert.call_args.args[2]["mode"] == expected
