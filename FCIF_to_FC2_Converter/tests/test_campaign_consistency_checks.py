"""Tests for cross-mission consistency checks and unlock-event audit logging in fcif_to_fc2.py.

Covers:
1. TTS provider consistency warnings across campaign missions.
2. red_alert / red-alert-carry parity advisories between adjacent missions.
3. Unlock-event INFO audit logs identifying which event grants allow-ship / allow-weapon.
4. Integration through process_campaign(..., validate_only=True).
"""

import contextlib
import logging
import sys
import tempfile
import unittest
from pathlib import Path

_tests_dir = Path(__file__).resolve().parent
_converter_dir = _tests_dir.parent
if str(_converter_dir) not in sys.path:
    sys.path.insert(0, str(_converter_dir))

import yaml
from FCIF_to_FC2_Converter.fcif_to_fc2 import (
    FCIF,
    check_campaign_consistency,
    logger as fcif_logger,
    process_campaign,
)


class _LogCaptureHandler(logging.Handler):
    def __init__(self):
        super().__init__()
        self.messages: list[str] = []

    def emit(self, record):
        level = "SUCCESS" if record.levelno == 25 else record.levelname
        self.messages.append(f"[{level}] {record.getMessage()}")


@contextlib.contextmanager
def capture_fcif_logs():
    handler = _LogCaptureHandler()
    handler.setLevel(logging.DEBUG)
    old_level = fcif_logger.level
    old_propagate = fcif_logger.propagate
    fcif_logger.setLevel(logging.DEBUG)
    fcif_logger.addHandler(handler)
    fcif_logger.propagate = False
    try:
        yield handler.messages
    finally:
        fcif_logger.removeHandler(handler)
        fcif_logger.setLevel(old_level)
        fcif_logger.propagate = old_propagate


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _make_fcif(missions: list[str]) -> FCIF:
    raw = {
        "fcif_version": "1.0",
        "campaign": {"name": "Consistency Test", "description": "Test campaign"},
        "starting_loadout": {"ships": ["GTF Ulysses"], "weapons": ["ML-16 Laser", "MX-50"]},
        "missions": [{"filename": m} for m in missions],
    }
    return FCIF(**raw)


class TestCampaignConsistencyChecks(unittest.TestCase):
    def test_warns_when_tts_providers_mixed(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            fcif_path = root / "camp.fcif"
            _write(root / "fsif" / "m01.fsif", "audio:\n  tts_provider: google\n")
            _write(root / "fsif" / "m02.fsif", "audio:\n  tts_provider: elevenlabs\n")

            fcif = _make_fcif(["m01.fs2", "m02.fs2"])
            with capture_fcif_logs() as logs:
                check_campaign_consistency(fcif, fcif_path)

            warnings = [m for m in logs if m.startswith("[WARNING]") and "TTS providers" in m]
            self.assertEqual(len(warnings), 1, logs)
            self.assertIn("google: m01.fsif", warnings[0])
            self.assertIn("elevenlabs: m02.fsif", warnings[0])

    def test_no_warning_when_tts_provider_uniform_or_none(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            fcif_path = root / "camp.fcif"
            _write(root / "fsif" / "m01.fsif", "audio:\n  tts_provider: google\n")
            _write(root / "fsif" / "m02.fsif", "audio:\n  tts_provider: none\n")
            _write(root / "fsif" / "m03.fsif", "audio:\n  tts_provider: google\n")

            fcif = _make_fcif(["m01.fs2", "m02.fs2", "m03.fs2"])
            with capture_fcif_logs() as logs:
                check_campaign_consistency(fcif, fcif_path)

            warnings = [m for m in logs if "TTS providers" in m]
            self.assertEqual(warnings, [], logs)

    def test_warns_when_red_alert_carry_missing_in_previous_mission(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            fcif_path = root / "camp.fcif"
            _write(
                root / "fsif" / "m01.fsif",
                """
mission_info:
  name: M1
  flags: []
entities:
  ships:
    - name: GTC Fenris 1
      class: GTC Fenris
      flags: []
""",
            )
            _write(
                root / "fsif" / "m02.fsif",
                """
mission_info:
  name: M2
  flags: [" Red_Alert "]
entities:
  ships:
    - name: GTC Fenris 1
      class: GTC Fenris
      flags: ["red-alert-carry"]
""",
            )
            fcif = _make_fcif(["m01.fs2", "m02.fs2"])
            with capture_fcif_logs() as logs:
                check_campaign_consistency(fcif, fcif_path)

            warnings = [m for m in logs if m.startswith("[WARNING]") and "red-alert-carry" in m]
            self.assertEqual(len(warnings), 1, logs)
            self.assertIn("GTC Fenris 1", warnings[0])
            self.assertIn("m01.fsif", warnings[0])

    def test_no_warning_when_red_alert_carry_matches_via_template_or_direct(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            fcif_path = root / "camp.fcif"
            _write(
                root / "fsif" / "m01.fsif",
                """
mission_info:
  name: M1
  flags: []
entities:
  ship_templates:
    alpha_t:
      class: GTF Ulysses
      flags: ["red-alert-carry"]
  wings:
    - name: Alpha
      template: alpha_t
""",
            )
            _write(
                root / "fsif" / "m02.fsif",
                """
mission_info:
  name: M2
  flags: ["red_alert"]
entities:
  ship_templates:
    alpha_t:
      class: GTF Ulysses
      flags: ["red-alert-carry"]
  wings:
    - name: Alpha
      template: alpha_t
""",
            )
            fcif = _make_fcif(["m01.fs2", "m02.fs2"])
            with capture_fcif_logs() as logs:
                check_campaign_consistency(fcif, fcif_path)

            warnings = [m for m in logs if "red-alert-carry" in m]
            self.assertEqual(warnings, [], logs)

    def test_logs_unlock_audit_events(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            fcif_path = _write(
                root / "camp.fcif",
                """
fcif_version: "1.0"
campaign:
  name: "Audit Camp"
  description: "Unlock audit test"
starting_loadout:
  ships: ["GTF Ulysses"]
  weapons: ["ML-16 Laser", "MX-50"]
missions:
  - filename: "m01.fs2"
    success_goal: "Primary"
  - filename: "m02.fs2"
    success_goal: "Primary"
""",
            )
            _write(
                root / "fsif" / "m01.fsif",
                """
player_setup:
  start_ship: "Alpha 1"
entities:
  ship_templates:
    alpha_t:
      class: "GTF Ulysses"
      team: "Friendly"
      weapons:
        primary: ["ML-16 Laser"]
        secondary: ["MX-50"]
  wings:
    - name: "Alpha"
      template: "alpha_t"
mission_flow:
  goals:
    - name: "Primary"
      formula: "( true )"
  events:
    - name: "UnlockValkyrie"
      formula: |
        ( when ( has-time-elapsed 5 ) ( allow-ship "GTF Valkyrie" ) ( allow-weapon "Avenger" ) )
audio:
  tts_provider: "google"
""",
            )
            _write(
                root / "fsif" / "m02.fsif",
                """
player_setup:
  start_ship: "Alpha 1"
entities:
  ship_templates:
    alpha_t:
      class: "GTF Valkyrie"
      team: "Friendly"
      weapons:
        primary: ["Avenger"]
        secondary: ["MX-50"]
  wings:
    - name: "Alpha"
      template: "alpha_t"
mission_flow:
  goals:
    - name: "Primary"
      formula: "( true )"
audio:
  tts_provider: "google"
""",
            )
            with capture_fcif_logs() as logs:
                ok = process_campaign(str(fcif_path), validate_only=True)

            self.assertTrue(ok, logs)
            audits = [m for m in logs if "Campaign unlock audit" in m]
            self.assertEqual(len(audits), 1, logs)
            self.assertIn("UnlockValkyrie", audits[0])
            self.assertIn("GTF Valkyrie", audits[0])
            self.assertIn("Avenger", audits[0])


if __name__ == "__main__":
    unittest.main()
