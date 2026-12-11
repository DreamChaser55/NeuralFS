# tts_inworld.py
# Inworld TTS Provider Implementation

import base64
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

try:
    import requests
except ImportError:
    requests = None

from FSIF_to_FS2_Converter.tts_provider_base import BaseTTSProvider, TTSConfig

class InworldTTSProvider(BaseTTSProvider):
    """Handles Inworld TTS synthesis via the non-streaming REST API."""

    api_key_environment = ("INWORLD_API_KEY",)
    api_key_filename = "Inworld_API_key.txt"

    def __init__(self, config: TTSConfig):
        super().__init__(config)
        if requests is None and not config.dry_run:
            raise ImportError(
                "requests is not installed. Install it with: pip install requests"
            )
        self.api_key = None
        self.url = "https://api.inworld.ai/tts/v1/voice"

    def is_available(self) -> bool:
        """Check if requests library is available."""
        return requests is not None

    def _ensure_api_key(self):
        if self.api_key is None:
            self.api_key = self.resolve_api_key()
            if not self.api_key:
                raise ValueError(
                    "Provide an Inworld API key via --inworld-api-key, INWORLD_API_KEY, "
                    "or API_keys/Inworld_API_key.txt."
                )

    def synthesize_to_wav(self, voice_name: str, style: str, text: str, output_path: Path) -> bool:
        """Synthesize text to WAV using Inworld REST API."""
        if self.config.dry_run:
            logger.info(f"[DRY RUN] Would synthesize '{output_path}': voice_name={voice_name!r}")
            return True

        try:
            self._ensure_api_key()

            headers = {
                "Authorization": f"Basic {self.api_key}",
                "Content-Type": "application/json"
            }

            model_id = self.config.model_id or "inworld-tts-1.5-max"

            payload = {
                "text": text,
                "voiceId": voice_name,
                "modelId": model_id,
                "audioConfig": {
                    "speakingRate": 1,
                    "audioEncoding": "PCM",
                    "sampleRateHertz": 48000
                }
            }

            def request_audio():
                response = requests.post(
                    self.url, json=payload, headers=headers, timeout=self.request_timeout_seconds,
                )
                response.raise_for_status()
                return response

            response = self.request_with_retry(
                request_audio, output_path, (requests.exceptions.ConnectionError, requests.exceptions.Timeout),
            )
            data = response.json().get("audioContent") or ""
            self.write_pcm_wav(output_path, base64.b64decode(data, validate=True), 48000)
            return True

        except Exception as exc:
            logger.error(f"[ERROR] Failed to synthesize {output_path}: {exc}")
            return False
