"""Process-level tests for FSIF converter TTS provider behavior and log output."""

import base64
import logging
import sys
import tempfile
import unittest
import wave
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from common import fs_data
from FSIF_to_FS2_Converter import fsif_to_fs2, tts_elevenlabs, tts_google, tts_inworld
from FSIF_to_FS2_Converter.tts_provider_base import BaseTTSProvider, TTSConfig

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


@pytest.mark.parametrize("mode", ["keep", "overwrite", "unique"])
def test_shared_folder_preserves_both_missions_across_rebuilds(tmp_path, monkeypatch, mode):
    calls = []

    class RecordingProvider(BaseTTSProvider):
        def is_available(self):
            return True

        def synthesize_to_wav(self, voice_name, style, text, output_path):
            calls.append(text)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(text, encoding="utf-8")
            return True

    monkeypatch.setattr("FSIF_to_FS2_Converter.tts_provider_base.get_provider", RecordingProvider)
    options = {"enabled": True, "provider": "google", "mode": mode}
    template = _fsif_with_voice_and_audio(min(fs_data.ALLOWED_VOICES_GOOGLE))
    folder = tmp_path / "voice/special"
    folder.mkdir(parents=True)
    legacy = folder / "ttsmsg.wav"
    legacy.write_bytes(b"original pack")
    references = {}
    for build in range(2):
        for name, line in [("mission_one", "Advance."), ("mission_two", "Withdraw.")]:
            source = tmp_path / (name + ".fsif")
            source.write_text(template.replace("Test voice line.", line), encoding="utf-8")
            assert process_mission(source, tts_settings=options)
            output = source.with_suffix(".fs2").read_text(encoding="utf-8")
            wav = output.split("+Wave Name: ")[1].splitlines()[0]
            assert len(wav) <= 29
            references[name, build] = (folder / wav, line)
        for path, text in references.values():
            assert path.read_text(encoding="utf-8") == text
    assert len(calls) == (2 if mode == "keep" else 4)
    assert legacy.read_bytes() == b"original pack"


@pytest.mark.parametrize("provider", ["google", "elevenlabs", "inworld"])
def test_cli_applies_overrides_for_provider_selected_by_fsif(tmp_path, monkeypatch, provider):
    source = tmp_path / "voice.fsif"
    voices = {
        "elevenlabs": "Adam",
        "inworld": min(fs_data.ALLOWED_VOICES_INWORLD),
        "google": min(fs_data.ALLOWED_VOICES_GOOGLE),
    }
    voice = voices[provider]
    source.write_text(_fsif_with_voice_and_audio(voice, f"audio:\n  tts_provider: {provider}"), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [
        "fsif-convert", str(source), "--enable-tts",
        "--google-api-key", "google-test-key", "--google-model", "google-test-model",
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


@pytest.mark.parametrize("samples", [b"", b"\x00\x01"])
def test_google_uses_model_timeout_and_retries_with_atomic_wav(tmp_path, monkeypatch, samples):
    transient = RuntimeError("provider temporarily unavailable")
    transient.code = 503
    response = Mock()
    part = SimpleNamespace(inline_data=SimpleNamespace(data=samples))
    response.candidates = [SimpleNamespace(content=SimpleNamespace(parts=[part]))]
    client = Mock()
    client.models.generate_content.side_effect = [transient, response]
    factory = Mock(return_value=client)
    type_factory = Mock()
    monkeypatch.setattr(tts_google, "genai", SimpleNamespace(Client=factory))
    monkeypatch.setattr(tts_google, "types", type_factory)
    monkeypatch.setattr(tts_google, "httpx", SimpleNamespace(TransportError=OSError), raising=False)
    output = tmp_path / "existing.wav"
    output.write_bytes(b"last good audio")
    provider = tts_google.GoogleTTSProvider(TTSConfig(provider="google", api_key=" test-key ", model_id="test-model"))
    with patch("FSIF_to_FS2_Converter.tts_provider_base.time.sleep") as sleep:
        assert provider.synthesize_to_wav("Voice", "", "Orders received.", output) is bool(samples)
    sleep.assert_called_once_with(2)
    type_factory.HttpRetryOptions.assert_called_once_with(attempts=1)
    assert type_factory.HttpOptions.call_args.kwargs["timeout"] == 60000
    assert factory.call_args.kwargs["api_key"] == "test-key"
    assert client.models.generate_content.call_count == 2
    assert client.models.generate_content.call_args.kwargs["model"] == "test-model"
    if samples:
        with wave.open(str(output), "rb") as wav:
            assert wav.readframes(wav.getnframes()) == samples
    else:
        assert output.read_bytes() == b"last good audio"


def test_key_resolution_skips_blank_environment_values(monkeypatch):
    provider = tts_google.GoogleTTSProvider(TTSConfig(provider="google", api_key="   "))
    monkeypatch.setenv("GEMINI_API_KEY", " \t ")
    monkeypatch.setenv("GOOGLE_API_KEY", "  fallback-key\n")
    assert provider.resolve_api_key() == "fallback-key"
    monkeypatch.delenv("GOOGLE_API_KEY")
    with patch.object(provider, "read_api_key_from_file", return_value="file-key"):
        assert provider.resolve_api_key() == "file-key"


def test_elevenlabs_retries_the_whole_failed_audio_stream(tmp_path, monkeypatch):
    def broken_stream():
        yield b"\x00\x00"
        raise OSError("transient read failure")

    client = Mock()
    client.text_to_speech.convert.side_effect = [broken_stream(), iter([b"\x02\x00"])]
    factory = Mock(return_value=client)
    monkeypatch.setattr(tts_elevenlabs, "ElevenLabs", factory)
    monkeypatch.setattr(tts_elevenlabs, "httpx", SimpleNamespace(TransportError=OSError), raising=False)
    provider = tts_elevenlabs.ElevenLabsTTSProvider(TTSConfig(provider="elevenlabs", api_key="test-key"))
    output = tmp_path / "voice.wav"
    with patch("FSIF_to_FS2_Converter.tts_provider_base.time.sleep") as sleep:
        assert provider.synthesize_to_wav("Adam", "", "Orders received.", output)
    sleep.assert_called_once_with(2)
    assert factory.call_args.kwargs["timeout"] == 60
    assert client.text_to_speech.convert.call_args.kwargs["request_options"] == {"max_retries": 0}
    with wave.open(str(output), "rb") as wav:
        assert wav.readframes(wav.getnframes()) == b"\x02\x00"


def test_interrupted_wav_write_preserves_the_previous_file(tmp_path):
    provider = tts_google.GoogleTTSProvider(TTSConfig(provider="google", dry_run=True))
    output = tmp_path / "voice.wav"
    output.write_bytes(b"last good audio")
    with patch.object(wave.Wave_write, "writeframes", side_effect=OSError("interrupted")), pytest.raises(OSError):
        provider.write_pcm_wav(output, b"\x00\x01", 24000)
    assert output.read_bytes() == b"last good audio"
    assert list(tmp_path.iterdir()) == [output]


def test_tts_collection_skips_text_that_contains_only_color_tags(tmp_path):
    provider = tts_google.GoogleTTSProvider(TTSConfig(provider="google", dry_run=True))
    line = SimpleNamespace(text="$y{ $}", voice_filename="line.wav", voice_name="Voice", voice_style_instructions="")
    mission = SimpleNamespace(
        messages=[line], briefing=SimpleNamespace(stages=[line]), debriefing=None, command_briefing=None,
    )
    assert provider.collect_items_from_mission(mission, tmp_path) == []


def test_overwrite_synthesizes_each_output_path_once(tmp_path):
    provider = tts_google.GoogleTTSProvider(TTSConfig(provider="google", skip_existing=False))
    line = SimpleNamespace(voice_name="Voice")
    output = tmp_path / "voice.wav"
    output.write_bytes(b"existing audio")
    item = {"section": "messages", "index": 0, "node": line, "text": "Orders received.", "style": "", "out_path": output}
    repeat = {**item, "index": 1}
    with patch.object(provider, "synthesize_to_wav", return_value=True) as synthesize:
        assert provider.generate_all([item, repeat]) == 1
    synthesize.assert_called_once_with("Voice", "", "Orders received.", output)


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
    source_dir = tmp_path / "path [missions]"
    source_dir.mkdir()
    for provider, voice in [("elevenlabs", "Adam"), ("inworld", sorted(fs_data.ALLOWED_VOICES_INWORLD)[0])]:
        gui.api_keys[provider] = Mock()
        gui.api_keys[provider].get.return_value = f"{provider}-test-key"
        (source_dir / f"{provider}.FSIF").write_text(
            _fsif_with_voice_and_audio(voice, f"audio:\n  tts_provider: {provider}"), encoding="utf-8"
        )
    settings = ConverterGUI._build_tts_settings(gui)
    with patch("FSIF_to_FS2_Converter.tts_provider_base.get_provider", return_value=_FakeTTSProvider()) as factory:
        ConverterGUI.run_conversion_task(gui, str(source_dir), "folder", None, settings, False)
    configs = [call.args[0] for call in factory.call_args_list]
    assert {config.provider: config.api_key for config in configs} == {
        "elevenlabs": "elevenlabs-test-key", "inworld": "inworld-test-key",
    }


if __name__ == "__main__":
    unittest.main()
