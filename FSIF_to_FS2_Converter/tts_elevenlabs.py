# tts_elevenlabs.py
# ElevenLabs TTS Provider Implementation

import logging
from pathlib import Path
from typing import Dict

logger = logging.getLogger(__name__)

try:
    import httpx
    from elevenlabs.client import ElevenLabs
except ImportError:
    ElevenLabs = None

from FSIF_to_FS2_Converter.tts_provider_base import BaseTTSProvider, TTSConfig


class ElevenLabsTTSProvider(BaseTTSProvider):
    """Handles ElevenLabs TTS synthesis."""

    api_key_environment = ("ELEVENLABS_API_KEY",)
    api_key_filename = "Elevenlabs_API_key.txt"

    # Hardcoded Name -> ID mapping
    # This keeps the FSIF authoring experience clean (using names) while using IDs internally.
    _NAME_TO_ID: Dict[str, str] = {
        # Male voices
        "Adam": "pNInz6obpgDQGcFmaJgB",
        "Arnold": "VR6AewLTigWG4xSOukaG",
        "Brian": "nPczCjzI2devNBz1zQrb",
        "Callum": "N2lVS1w4EtoT3dr4eOWO",
        "Charlie": "IKne3meq5aSn9XLyUdCD",
        "Daniel": "onwK4e9ZLuTAKqWW03F9",
        "George": "JBFqnCBsd6RMkjVDRZzb",
        "Harry": "SOYHLrjzK2X1ezoPC6cr",
        "James": "ZQe5CZNOzWyzPSCn5a3c",
        "Josh": "TxGEqnHWrfWFTfGW9XjX",
        "Ryan": "wViXBPUzp2ZZixB1xQuM",
        "Sam": "yoZ06aMxZJJ28mfd3POQ",
        "Thomas": "GBv7mTt5XYQqbY4UYG9b",
        
        # Female voices
        "Bella": "hpp4J3VqNfWAUOO0d1Us",
        "Charlotte": "XB0fDUnXU5powFXDhCwa",
        "Dorothy": "ThT5KcBeYPX3keUQqHPh",
        "Elli": "MF3mGyEYCl7XYWbV9V6O",
        "Emily": "LcfcDJNUP1GQjkzn1xUU",
        "Freya": "jsCqWAovK2LkecY7zXl4",
        "Lily": "pFZP5JQG7iQjIQuC4Bku",
        "Matilda": "XrExE9yKIg1WjnnlVkGX",
        "Nicole": "piTKgcLEGmPE4e6mEKli",
        "Rachel": "21m00Tcm4TlvDq8ikWAM",
        "Sarah": "EXAVITQu4vr4xnSDxMaL",
        "Serena": "pMsXgVXv3BLzUgSXRplE",
    }

    def __init__(self, config: TTSConfig):
        super().__init__(config)
        self.client = None

    def is_available(self) -> bool:
        """Check if elevenlabs library is available."""
        return ElevenLabs is not None

    def _ensure_client(self):
        """Lazy-initialize the ElevenLabs client."""
        if self.client is not None:
            return
        if ElevenLabs is None:
            raise ImportError("Install the elevenlabs-tts extra to generate ElevenLabs audio.")
        api_key = self.resolve_api_key()
        if not api_key:
            raise ValueError(
                "Provide an ElevenLabs API key via --elevenlabs-api-key, ELEVENLABS_API_KEY, "
                "or API_keys/Elevenlabs_API_key.txt."
            )
        self.client = ElevenLabs(api_key=api_key, timeout=self.request_timeout_seconds)

    def synthesize_to_wav(self, voice_name: str, style: str, text: str, output_path: Path) -> bool:
        """Synthesize text to WAV using ElevenLabs."""
        
        # Resolve Voice Name to ID
        # If name is in our well-known list, use the ID.
        # Otherwise, assume the user provided a raw Voice ID (custom voice).
        voice_id = self._NAME_TO_ID.get(voice_name, voice_name)

        if self.config.dry_run:
            logger.info(f"[DRY RUN] Would synthesize '{output_path}': voice_name={voice_name!r} (ID={voice_id!r}), style={style!r}")
            return True

        try:
            self._ensure_client()

            # Determine model
            model_id = self.config.model_id or "eleven_v3"
            
            # Eleven v3 supports emotional control and delivery instructions via audio tags
            # enclosed in square brackets. We wrap the style instructions and prepend them.
            prompt_text = text
            if style:
                prompt_text = f"[{style}] {text}"

            def request_audio():
                return b"".join(self.client.text_to_speech.convert(
                    text=prompt_text,
                    voice_id=voice_id,
                    model_id=model_id,
                    output_format="pcm_24000",
                    request_options={"max_retries": 0},
                ))

            pcm_data = self.request_with_retry(request_audio, output_path, (httpx.TransportError,))
            self.write_pcm_wav(output_path, pcm_data, 24000)
            return True

        except Exception as exc:
            logger.error(f"[ERROR] Failed to synthesize {output_path}: {exc}")
            return False
