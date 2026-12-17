# tts_provider_base.py
# Abstract base class and common orchestration logic for TTS providers.

import os
import logging
import time
import wave
from abc import ABC, abstractmethod
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Dict, Any, List, Optional
from common.utils import atomic_binary_output, ensure_wav_extension
from common.text_styling_utils import strip_text_styling_tags

logger = logging.getLogger(__name__)

_PROVIDERS = {
    "google": ("tts_google", "GoogleTTSProvider"),
    "elevenlabs": ("tts_elevenlabs", "ElevenLabsTTSProvider"),
    "inworld": ("tts_inworld", "InworldTTSProvider"),
}
TTS_PROVIDERS = frozenset(_PROVIDERS)
DEFAULT_MODELS = {
    "google": "gemini-3.1-flash-tts-preview",
    "elevenlabs": "eleven_v3",
    "inworld": "inworld-tts-1.5-max",
}
_RETRYABLE_STATUSES = {429, 500, 502, 503, 504}
_RETRY_DELAYS = (2, 4)

VOICE_SUBFOLDERS = {
    'messages': 'special',
    'command_briefing': 'command_briefings',
    'briefing': 'briefing',
    'debriefing': 'debriefing',
}

@dataclass
class TTSConfig:
    """Configuration for TTS generation."""
    # Supported resolved provider names: 'google', 'elevenlabs', or 'inworld'.
    # 'none' disables generation and is handled before get_provider() is called;
    # it is not a valid backend to pass to get_provider().
    provider: str = 'none'
    skip_existing: bool = True  # Don't overwrite existing files
    dry_run: bool = False  # Print what would be done without calling API
    api_key: Optional[str] = None  # Provider-specific API Key
    model_id: Optional[str] = None  # Provider-specific model ID, if supported by the provider
    rate_limit_delay: float = 0.0  # Delay in seconds between consecutive API calls

    def __post_init__(self):
        # Use the same model for filename identity and the provider request.
        self.model_id = self.model_id or DEFAULT_MODELS.get(self.provider)


class BaseTTSProvider(ABC):
    """Abstract base class for TTS providers."""

    api_key_environment = ()
    api_key_filename = ""
    request_timeout_seconds = 60

    def __init__(self, config: TTSConfig):
        self.config = config

    @abstractmethod
    def is_available(self) -> bool:
        """Check if the provider's dependencies are installed."""
        pass

    @abstractmethod
    def synthesize_to_wav(self, voice_name: str, style: str, text: str, output_path: Path) -> bool:
        """Synthesize text to a WAV file using the provider's API. Returns True on success, False on failure."""
        pass
    
    def read_api_key_from_file(self) -> Optional[str]:
        """Read the provider's repository key file if present."""
        if not self.api_key_filename:
            return None
        path = Path(__file__).resolve().parents[1] / "API_keys" / self.api_key_filename
        try:
            return path.read_text(encoding="utf-8").strip() or None
        except FileNotFoundError:
            return None
        except (OSError, UnicodeError) as exc:
            logger.warning("[TTS] Could not read %s (%s).", path, type(exc).__name__)
            return None

    def resolve_api_key(self) -> Optional[str]:
        for value in (self.config.api_key, *(os.getenv(name) for name in self.api_key_environment)):
            if value and value.strip():
                return value.strip()
        return self.read_api_key_from_file()

    def request_with_retry(self, request, output_path: Path, network_errors=()):
        """Retry transient HTTP and transport failures within a fixed budget."""
        for delay in (*_RETRY_DELAYS, None):
            try:
                return request()
            except Exception as exc:
                status = (
                    getattr(exc, "status_code", None)
                    or getattr(exc, "code", None)
                    or getattr(getattr(exc, "response", None), "status_code", None)
                )
                if delay is None or (status not in _RETRYABLE_STATUSES and not isinstance(exc, network_errors)):
                    raise
                logger.warning("[TTS] Request for %s failed (%s). Retrying in %s seconds.",
                               output_path, status or type(exc).__name__, delay)
                time.sleep(delay)

    def write_pcm_wav(self, output_path: Path, pcm: bytes, sample_rate: int) -> None:
        """Write mono 16-bit samples to a WAV and publish it after it closes."""
        if not pcm:
            raise ValueError("No audio samples returned.")
        if len(pcm) % 2:
            raise ValueError("TTS returned an incomplete PCM sample.")
        if pcm[:4] == b"RIFF" and pcm[8:12] == b"WAVE":
            raise ValueError("Expected headerless PCM audio.")
        with atomic_binary_output(output_path) as stream, wave.open(stream, "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(sample_rate)
            wav.writeframes(pcm)
        logger.info("[TTS] Wrote %s", output_path)

    def collect_items_from_mission(self, mission, fsif_dir: Path) -> List[Dict[str, Any]]:
        """Extract all TTS work items from a Mission object (Provider-agnostic logic)."""
        items: List[Dict[str, Any]] = []
        
        # Determine voice root directory
        voice_root = fsif_dir / 'voice'

        # Collect from messages
        items.extend(self._collect_from_messages(mission, voice_root))

        # Collect from briefing stages
        items.extend(self._collect_from_stages(
            mission.briefing, voice_root, "briefing", "text"
        ))

        # Collect from debriefing stages
        items.extend(self._collect_from_stages(
            mission.debriefing, voice_root, "debriefing", "text"
        ))

        # Collect from command briefing stages
        items.extend(self._collect_from_stages(
            mission.command_briefing, voice_root, "command_briefing", "text"
        ))

        return items

    def _collect_from_messages(self, mission, base_out_dir: Path) -> List[Dict[str, Any]]:
        """Collect TTS items from mission.messages."""
        items: List[Dict[str, Any]] = []
        msgs = mission.messages or []

        for idx, msg in enumerate(msgs):
            # Check if this message should be voiced (has voice_name and text)
            text_str = strip_text_styling_tags(msg.text)
            if not text_str:
                continue

            # Get voice_filename
            vf_str = getattr(msg, "voice_filename", None) or ""

            # Skip if explicitly unvoiced
            if not vf_str or vf_str.lower() in ("none", "none.wav"):
                continue

            vf_str = ensure_wav_extension(vf_str)
            out_path = base_out_dir / VOICE_SUBFOLDERS["messages"] / vf_str

            items.append({
                "section": "messages",
                "index": idx,
                "node": msg,
                "text": text_str,
                "style": str(msg.voice_style_instructions or ""),
                "voice_filename": vf_str,
                "out_path": out_path,
            })

        return items

    def _collect_from_stages(
        self,
        section_data: Any,
        base_out_dir: Path,
        section_key: str,
        text_key: str = "text"
    ) -> List[Dict[str, Any]]:
        """Collect TTS items from briefing/debriefing/command_briefing stages."""
        items: List[Dict[str, Any]] = []
        
        # Determine subfolder
        subfolder = VOICE_SUBFOLDERS[section_key]

        # section_data is now an object (Briefing, Debriefing, etc.) with a .stages list
        if not section_data:
            return items
        
        stages = getattr(section_data, 'stages', []) or []

        for idx, stage in enumerate(stages):
            # Get text
            text_val = getattr(stage, text_key, None)
            text_str = strip_text_styling_tags(text_val)
            
            if not text_str:
                continue

            # Get voice_filename
            vf_str = getattr(stage, "voice_filename", None) or ""

            # Check if voiced (skip if none/empty)
            if not vf_str or vf_str.lower() in ("none", "none.wav"):
                continue

            vf_str = ensure_wav_extension(vf_str)
            out_path = base_out_dir / subfolder / vf_str

            items.append({
                "section": section_key,
                "index": idx,
                "node": stage,
                "text": text_str,
                "style": str(getattr(stage, 'voice_style_instructions', "") or ""),
                "voice_filename": vf_str,
                "out_path": out_path,
            })

        return items

    def generate_all(self, items: List[Dict[str, Any]]) -> int:
        """Generate all voice files from collected items."""
        by_path = {}
        for item in items:
            by_path.setdefault(item["out_path"].absolute(), item)
        unique_items = list(by_path.values())

        generated_count = 0
        for i, item in enumerate(unique_items):
            if self._generate_one(item):
                generated_count += 1
                
                # Apply rate limit delay if configured and it's not the last item
                if not self.config.dry_run and self.config.rate_limit_delay > 0 and i < len(unique_items) - 1:
                    time.sleep(self.config.rate_limit_delay)

        return generated_count

    def _generate_one(self, item: Dict[str, Any]) -> bool:
        """Generate a single voice file."""
        node = item["node"]
        text_str = item["text"]
        style = item["style"]
        out_path: Path = item["out_path"]

        # Resolve voice_name
        voice_name = self._resolve_voice_name(node)
        if not voice_name:
            logger.warning(
                f"[WARNING] Skipping line (section={item['section']}, index={item['index']}): "
                f"no voice_name set."
            )
            return False

        # Check if file exists and should skip
        if out_path.exists() and self.config.skip_existing:
            if not self.config.dry_run:
                logger.info(f"[INFO] Skipping existing file {out_path}")
            return False

        # Generate the file
        success = self.synthesize_to_wav(voice_name, style, text_str, out_path)
        if not success:
            raise RuntimeError(f"TTS synthesis failed for {out_path}")
        return True

    def _resolve_voice_name(self, node: Any) -> Optional[str]:
        """Resolve voice_name from node."""
        voice_name = getattr(node, 'voice_name', None)
        if voice_name:
            try:
                vs = str(voice_name).strip()
            except Exception:
                vs = ""
            if vs:
                return vs

        return None


def get_provider(config: TTSConfig) -> BaseTTSProvider:
    """Factory function to return the correct TTS provider."""
    provider_name = config.provider.lower()
    if provider_name not in _PROVIDERS:
        raise ValueError(f"Unknown TTS provider: {provider_name}")
    module, class_name = _PROVIDERS[provider_name]
    return getattr(import_module(f".{module}", __package__), class_name)(config)
