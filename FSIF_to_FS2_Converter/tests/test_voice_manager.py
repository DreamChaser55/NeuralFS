"""Voice names remain portable and unambiguous in a shared campaign folder."""
import re

import pytest

from FSIF_to_FS2_Converter.data_models import BriefingStage, Message
from FSIF_to_FS2_Converter.tts_provider_base import DEFAULT_MODELS
from FSIF_to_FS2_Converter.voice_manager import VoiceManager
from _fsif_test_helpers import make_valid_mission


def assign(source, messages, *, mode="keep", provider="google", model=None):
    """Return assigned filenames with the given mission path and synthesis settings."""
    mission = make_valid_mission()
    mission.messages = messages
    VoiceManager(mission, source, {"mode": mode, "provider": provider, "model_id": model}).process()
    return [message.voice_filename for message in messages]


@pytest.mark.parametrize("mode", ["keep", "overwrite", "unique"])
def test_mission_and_spoken_identity_survive_truncation(tmp_path, mode):
    source = tmp_path / "mission_one.fsif"
    message = Message(name="a" * 50, text="Copy that.", voice_name="Voice1")
    first, = assign(source, [message], mode=mode)
    assert re.fullmatch(r"mission_aaaa_[0-9a-f]{12}\.wav", first)
    assert assign(source, [message], mode=mode, model=DEFAULT_MODELS["google"]) == [first]
    assert assign(tmp_path / "MISSION_ONE.fsif", [message], mode=mode) == [first]
    alternatives = [
        assign(tmp_path / "mission_two.fsif", [message], mode=mode)[0],
        assign(source, [message], mode=mode, provider="inworld")[0],
        assign(source, [message], mode=mode, model="new-model")[0],
        assign(source, [message.model_copy(update={"text": "Disengage!"})], mode=mode)[0],
    ]
    assert len(set([first, *alternatives])) == 5


def test_voice_style_section_and_identical_lines(tmp_path):
    mission = make_valid_mission()
    mission.messages = [
        Message(name="Alpha", text="Alpha", voice_name="Voice1"),
        Message(name="Alpha!", text="Alpha", voice_name="Voice2"),
        Message(name="Alpha?", text="Alpha", voice_name="Voice1", voice_style_instructions="Urgent"),
        Message(name="Alpha.", text="Alpha", voice_name="Voice1"),
    ]
    briefing = BriefingStage(text="$f{ Alpha$}", voice_name="Voice1")
    mission.briefing.stages.append(briefing)
    VoiceManager(mission, tmp_path / "one.fsif", {"mode": "unique"}).process()
    first, second, third, same = [m.voice_filename for m in mission.messages]
    assert first == same
    assert len({first, second, third, briefing.voice_filename}) == 4


def test_reserved_names_and_style_only_text(tmp_path):
    mission = make_valid_mission()
    reserved = ("con", "aux", "com1", "lpt9", "none")
    mission.messages = [Message(name=name, text="Copy that.", voice_name="Voice1") for name in reserved]
    mission.briefing.stages.append(BriefingStage(text="$g{ $}", voice_name="Voice1"))
    VoiceManager(mission, tmp_path / "con.fsif", {"mode": "unique"}).process()
    names = {m.voice_filename for m in mission.messages}
    assert len(names) == len(reserved)
    assert names.isdisjoint(name + ".wav" for name in reserved)
    assert mission.briefing.stages[0].voice_filename == "none.wav"


def test_existing_uppercase_wav_and_double_digit_retries(tmp_path):
    source = tmp_path / "mission_one.fsif"
    message = Message(name="long_message_name", text="Copy that.", voice_name="Voice1")
    folder = tmp_path / "voice/special"
    folder.mkdir(parents=True)
    name, = assign(source, [message])
    (folder / name.upper()).write_bytes(b"existing")
    for mode in ("keep", "overwrite"):
        assert assign(source, [message], mode=mode) == [name.upper()]

    stem, fingerprint = name[:-4].rsplit("_", 1)
    for index in range(1, 13):
        suffix = f"_{index}"
        unique, = assign(source, [message], mode="unique")
        assert unique == f"{stem[:-len(suffix)]}_{fingerprint}{suffix}.wav"
        assert len(unique) == 29
        (folder / unique).touch()
