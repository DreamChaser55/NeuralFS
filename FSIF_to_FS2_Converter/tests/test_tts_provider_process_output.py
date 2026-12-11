"""Process-level tests for FSIF converter TTS provider behavior and log output."""

import base64
import logging
import sys
import tempfile
import unittest
import wave
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from common import fs_data
from FSIF_to_FS2_Converter import fsif_to_fs2, tts_elevenlabs, tts_inworld
from FSIF_to_FS2_Converter.tts_provider_base import TTSConfig

_tests_dir = Path(__file__).resolve().parent
_converter_dir = _tests_dir.parent
_repo_root = _converter_dir.parent

for _p in (str(_repo_root), str(_converter_dir)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from FSIF_to_FS2_Converter.fsif_to_fs2 import process_mission  # noqa: E402


_BASE_FSIF = """\
fsif_version: "1.0"
mission_info:
  name: "TTS Provider Process Test"
environment:
  ambient_light_level: [0, 0, 0]
player_setup:
  start_ship: "Alpha 1"
entities:
  ship_templates:
    alpha_t:
      class: "GTF Ulysses"
      team: "Friendly"
      weapons:
        primary: ["ML-16 Laser", "ML-16 Laser"]
        secondary: ["MX-50"]
  wings:
    - name: "Alpha"
      template: "alpha_t"
      count: 1
      position: [0, 0, 0]
mission_flow:
  messages:
    - name: "TTSMsg"
      text: "Test voice line."
      voice_name: "VOICE_NAME_PLACEHOLDER"
"""


def _fsif_with_voice_and_audio(voice_name: str, audio_block: str = "") -> str:
    content = _BASE_FSIF.replace("VOICE_NAME_PLACEHOLDER", voice_name)
    if audio_block:
        content += f"\n{audio_block.rstrip()}\n"
    return content


def _write_temp_fsif(content: str) -> str:
    tmp = tempfile.NamedTemporaryFile(mode="w", suffix=".fsif", delete=False, encoding="utf-8")
    tmp.write(content)
    tmp.close()
    return tmp.name


class _FakeTTSProvider:
    def __init__(self):
        self.generated = False

    def is_available(self):
        return True

    def collect_items_from_mission(self, mission, fsif_dir):
        return []

    def generate_all(self, items):
        self.generated = True
        return 0


class TestTtsProviderProcessOutput(unittest.TestCase):
    def _run_process(self, fsif_content, tts_settings=None):
        path = _write_temp_fsif(fsif_content)
        self.addCleanup(lambda: Path(path).unlink(missing_ok=True))

        with tempfile.TemporaryDirectory() as out_dir:
            output = str(Path(out_dir) / "out.fs2")
            with self.assertLogs(level='INFO') as logs:
                result = process_mission(path, output_file=output, tts_settings=tts_settings or {})
        return result, "\n".join(logs.output)

    def test_tts_disabled_no_provider_no_warning_and_voice_validation_skipped(self):
        result, logs = self._run_process(_fsif_with_voice_and_audio("NotARealVoice"))

        self.assertTrue(result)
        self.assertIn("TTS generation disabled (no TTS provider specified; voice-name validation skipped)", logs)
        self.assertNotIn("TTS generation requested", logs)
        self.assertNotIn("unknown voice_name", logs)

    def test_tts_disabled_cli_real_provider_validates_voice_names(self):
        result, logs = self._run_process(
            _fsif_with_voice_and_audio("NotARealVoice"),
            tts_settings={"enabled": False, "provider": "elevenlabs"},
        )

        self.assertFalse(result)
        self.assertIn("provider specified for voice-name validation: elevenlabs", logs)
        self.assertIn("unknown voice_name 'NotARealVoice'", logs)
        self.assertNotIn("TTS generation requested", logs)

    def test_tts_disabled_fsif_real_provider_validates_voice_names(self):
        result, logs = self._run_process(
            _fsif_with_voice_and_audio("NotARealVoice", "audio:\n  tts_provider: inworld"),
            tts_settings={"enabled": False},
        )

        self.assertFalse(result)
        self.assertIn("provider specified for voice-name validation: inworld", logs)
        self.assertIn("unknown voice_name 'NotARealVoice'", logs)

    def test_tts_enabled_cli_real_provider_logs_generation_enabled(self):
        fake_provider = _FakeTTSProvider()
        with patch('FSIF_to_FS2_Converter.tts_provider_base.get_provider', return_value=fake_provider):
            result, logs = self._run_process(
                _fsif_with_voice_and_audio("Adam"),
                tts_settings={"enabled": True, "provider": "elevenlabs", "dry_run": True},
            )

        self.assertTrue(result)
        self.assertIn("TTS Generation enabled. TTS provider: elevenlabs", logs)
        self.assertIn("Generating voice files (Provider: elevenlabs", logs)
        self.assertNotIn("TTS generation requested", logs)

    def test_tts_enabled_fsif_real_provider_logs_generation_enabled(self):
        fake_provider = _FakeTTSProvider()
        with patch('FSIF_to_FS2_Converter.tts_provider_base.get_provider', return_value=fake_provider):
            result, logs = self._run_process(
                _fsif_with_voice_and_audio("Adam", "audio:\n  tts_provider: elevenlabs"),
                tts_settings={"enabled": True, "provider": None, "dry_run": True},
            )

        self.assertTrue(result)
        self.assertIn("TTS Generation enabled. TTS provider: elevenlabs", logs)
        self.assertIn("Generating voice files (Provider: elevenlabs", logs)
        self.assertNotIn("TTS generation requested", logs)

    def test_tts_enabled_no_provider_warns_skips_generation_and_voice_validation(self):
        with patch('FSIF_to_FS2_Converter.tts_provider_base.get_provider') as mock_get_provider:
            result, logs = self._run_process(
                _fsif_with_voice_and_audio("NotARealVoice"),
                tts_settings={"enabled": True, "provider": None, "dry_run": True},
            )

        self.assertTrue(result)
        self.assertIn("TTS generation requested, but no active TTS provider was specified", logs)
        self.assertIn("skipping TTS generation", logs)
        self.assertNotIn("unknown voice_name", logs)
        mock_get_provider.assert_not_called()

    def test_tts_enabled_cli_none_warns_and_skips_generation(self):
        with patch('FSIF_to_FS2_Converter.tts_provider_base.get_provider') as mock_get_provider:
            result, logs = self._run_process(
                _fsif_with_voice_and_audio("NotARealVoice", "audio:\n  tts_provider: google"),
                tts_settings={"enabled": True, "provider": "none", "dry_run": True},
            )

        self.assertTrue(result)
        self.assertIn("TTS generation requested, but no active TTS provider was specified", logs)
        self.assertNotIn("unknown voice_name", logs)
        mock_get_provider.assert_not_called()

    def test_tts_enabled_fsif_none_warns_and_skips_generation(self):
        with patch('FSIF_to_FS2_Converter.tts_provider_base.get_provider') as mock_get_provider:
            result, logs = self._run_process(
                _fsif_with_voice_and_audio("NotARealVoice", "audio:\n  tts_provider: none"),
                tts_settings={"enabled": True, "provider": None, "dry_run": True},
            )

        self.assertTrue(result)
        self.assertIn("TTS generation requested, but no active TTS provider was specified", logs)
        self.assertNotIn("unknown voice_name", logs)
        mock_get_provider.assert_not_called()


@pytest.mark.parametrize("provider", ["elevenlabs", "inworld"])
def test_cli_applies_overrides_for_provider_selected_by_fsif(tmp_path, monkeypatch, provider):
    source = tmp_path / "voice.fsif"
    voice = "Adam" if provider == "elevenlabs" else sorted(fs_data.ALLOWED_VOICES_INWORLD)[0]
    source.write_text(_fsif_with_voice_and_audio(voice, f"audio:\n  tts_provider: {provider}"), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [
        "fsif-convert", str(source), "--enable-tts",
        "--inworld-api-key", "inworld-test-key", "--inworld-model", "inworld-test-model",
        "--elevenlabs-api-key", "elevenlabs-test-key", "--elevenlabs-model", "elevenlabs-test-model",
    ])
    with patch("FSIF_to_FS2_Converter.tts_provider_base.get_provider", return_value=_FakeTTSProvider()) as factory:
        fsif_to_fs2.main()
    config, = factory.call_args.args
    assert (config.provider, config.api_key, config.model_id) == (provider, f"{provider}-test-key", f"{provider}-test-model")
    assert source.with_suffix(".fs2").is_file()


@pytest.mark.parametrize("failure", ["initialization", "unavailable", "synthesis"])
def test_live_provider_failure_preserves_fs2(tmp_path, monkeypatch, failure):
    source = tmp_path / "voice.fsif"
    source.write_text(_fsif_with_voice_and_audio("Adam", "audio:\n  tts_provider: elevenlabs"), encoding="utf-8")
    destination = source.with_suffix(".fs2")
    destination.write_bytes(b"last good mission")
    cls = tts_elevenlabs.ElevenLabsTTSProvider
    with patch.object(cls, "synthesize_to_wav", return_value=False) as synthesize:
        if failure == "initialization":
            def unavailable(config):
                raise ValueError("provider initialization failed")
            monkeypatch.setattr("FSIF_to_FS2_Converter.tts_provider_base.get_provider", unavailable)
        else:
            monkeypatch.setattr(cls, "is_available", lambda self: failure != "unavailable")
        assert not process_mission(source, destination, {"enabled": True})
        assert synthesize.call_count == (1 if failure == "synthesis" else 0)
    assert destination.read_bytes() == b"last good mission"


def test_offline_preview_requires_no_sdk_or_key(tmp_path, monkeypatch):
    source = tmp_path / "preview.fsif"
    voice = sorted(fs_data.ALLOWED_VOICES_INWORLD)[0]
    source.write_text(_fsif_with_voice_and_audio(voice, "audio:\n  tts_provider: inworld"), encoding="utf-8")
    monkeypatch.setattr(tts_inworld, "requests", None)
    with patch.object(tts_inworld.InworldTTSProvider, "_ensure_api_key") as credentials:
        assert process_mission(source, tts_settings={"enabled": True, "dry_run": True})
        credentials.assert_not_called()
    assert source.with_suffix(".fs2").is_file()
    assert not list(tmp_path.rglob("*.wav"))


def test_inworld_wraps_headerless_pcm_once(tmp_path, monkeypatch):
    samples = b"\x00\x00\x10\x00\xff\xff"
    response = Mock(status_code=200)
    response.json.return_value = {"audioContent": base64.b64encode(samples).decode("ascii")}
    post = Mock(return_value=response)
    monkeypatch.setattr(tts_inworld, "requests", Mock(post=post))
    output = tmp_path / "voice" / "line.wav"
    provider = tts_inworld.InworldTTSProvider(TTSConfig(provider="inworld", api_key="test-key"))
    assert provider.synthesize_to_wav("Voice", "", "Orders received.", output)
    assert post.call_args.kwargs["json"]["audioConfig"]["audioEncoding"] == "PCM"
    with wave.open(str(output), "rb") as wav:
        assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) == (1, 2, 48000)
        assert wav.readframes(wav.getnframes()) == samples


def test_gui_batch_keeps_each_providers_key(tmp_path):
    pytest.importorskip("tkinter")
    from FSIF_to_FS2_Converter.fsif_converter_gui import ConverterGUI

    gui = Mock()
    gui.tts_provider_var.get.return_value = "fsif"
    gui.tts_enabled_var.get.return_value = True
    gui.tts_mode_var.get.return_value = "unique"
    gui.tts_dry_run_var.get.return_value = True
    gui.tts_rate_limit_var.get.return_value = 0
    gui.conversion_runner.return_value = nullcontext()
    gui.api_keys = {}
    for provider, voice in [("elevenlabs", "Adam"), ("inworld", sorted(fs_data.ALLOWED_VOICES_INWORLD)[0])]:
        gui.api_keys[provider] = Mock()
        gui.api_keys[provider].get.return_value = f"{provider}-test-key"
        (tmp_path / f"{provider}.fsif").write_text(
            _fsif_with_voice_and_audio(voice, f"audio:\n  tts_provider: {provider}"), encoding="utf-8"
        )
    settings = ConverterGUI._build_tts_settings(gui)
    with patch("FSIF_to_FS2_Converter.tts_provider_base.get_provider", return_value=_FakeTTSProvider()) as factory:
        ConverterGUI.run_conversion_task(gui, str(tmp_path), "folder", None, settings, False)
    configs = [call.args[0] for call in factory.call_args_list]
    assert {config.provider: config.api_key for config in configs} == {
        "elevenlabs": "elevenlabs-test-key", "inworld": "inworld-test-key",
    }


if __name__ == "__main__":
    unittest.main()
