import hashlib
import json
from pathlib import Path
from typing import Optional, Union

from FSIF_to_FS2_Converter.data_models import BriefingStage, CommandBriefingStage, DebriefingStage, Message, Mission
from FSIF_to_FS2_Converter.tts_provider_base import DEFAULT_MODELS, VOICE_SUBFOLDERS
from common.text_styling_utils import strip_text_styling_tags
from common.utils import slugify_filename


_MAX_STEM_LENGTH = 25
_SILENT_FILENAMES = {
    "messages": None,
    "briefing": "none.wav",
    "debriefing": "none.wav",
    "command_briefing": "none",
}
VoiceIdentity = tuple[str, str, str, str]


class VoiceManager:
    """Assign WAV names scoped to one FSIF and its resolved synthesis settings."""

    def __init__(self, mission: Mission, fsif_path: Path, tts_settings: dict):
        self.mission = mission
        self.mode = str(tts_settings.get("mode", "unique")).lower().strip()
        self.mission_stem = fsif_path.stem.casefold()
        self.provider = tts_settings.get("provider") or mission.audio.tts_provider
        self.model = tts_settings.get("model_id") or DEFAULT_MODELS.get(self.provider)
        self.voice_dir = fsif_path.parent.resolve() / "voice"
        self.reserved_filenames: dict[str, VoiceIdentity] = {}
        self.existing_voice_files: dict[str, dict[Path, str]] = {}
        self._initialize_existing_files()

    def _initialize_existing_files(self):
        for path in sorted(self.voice_dir.rglob("*")):
            if path.suffix.casefold() != ".wav" or not path.is_file():
                continue
            folded = path.name.casefold()
            matches = self.existing_voice_files.setdefault(folded, {})
            if path.name == folded or path.parent not in matches:
                matches[path.parent] = path.name

    def process(self) -> None:
        """Assign portable, deterministic filenames to voiced mission text."""
        self.reserved_filenames.clear()
        for message in self.mission.messages:
            self._process_node(message, "messages", message.name)
        for stage in self.mission.briefing.stages:
            self._process_node(stage, "briefing")
        for stage in self.mission.debriefing.stages:
            self._process_node(stage, "debriefing")
        for stage in self.mission.command_briefing.stages:
            self._process_node(stage, "command_briefing")

    def _process_node(
        self,
        item: Union[Message, BriefingStage, DebriefingStage, CommandBriefingStage],
        section: str,
        name: Optional[str] = None,
    ) -> None:
        text = strip_text_styling_tags(item.text)
        voice = (item.voice_name or "").strip()
        if not text or not voice:
            item.voice_filename = _SILENT_FILENAMES[section]
            return

        identity = (section, voice, item.voice_style_instructions or "", text)
        slug = slugify_filename(strip_text_styling_tags(name) or text)
        filename = self._voice_filename(slug, identity)
        self.reserved_filenames[filename] = identity
        if self.mode != "unique":
            folder = self.voice_dir / VOICE_SUBFOLDERS[section]
            filename = self.existing_voice_files.get(filename, {}).get(folder, filename)
        item.voice_filename = filename
        item.voice_name = voice

    def _voice_filename(self, slug: str, identity: VoiceIdentity) -> str:
        """Return a portable WAV name for a message or stage and its spoken identity.

        Keep the full mission stem in the hash so truncated prefixes can safely
        share a voice folder. Shorten only the readable label for numeric retries.
        """
        inputs = (self.mission_stem, self.provider, self.model, *identity)
        fingerprint = hashlib.sha256(json.dumps(inputs, separators=(",", ":")).encode()).hexdigest()[:12]
        label = f"{slugify_filename(self.mission_stem)[:7]}_{slug}"
        counter = 0
        while True:
            suffix = f"_{fingerprint}" + (f"_{counter}" if counter else "")
            if len(suffix) >= _MAX_STEM_LENGTH:
                raise RuntimeError(f"Unable to generate a unique voice filename for '{slug}'.")
            stem = label[:_MAX_STEM_LENGTH - len(suffix)] + suffix
            if self._is_available(stem, identity):
                return stem + ".wav"
            counter += 1

    def _is_available(self, stem: str, identity: VoiceIdentity) -> bool:
        filename = stem + ".wav"
        reserved = self.reserved_filenames.get(filename)
        if reserved is not None:
            return reserved == identity
        return self.mode != "unique" or filename not in self.existing_voice_files
