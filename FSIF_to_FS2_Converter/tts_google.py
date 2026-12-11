# tts_google.py
# Google GenAI TTS Provider Implementation

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

try:
    import httpx
    from google import genai
    from google.genai import types
except ImportError:
    genai = None
    types = None

from FSIF_to_FS2_Converter.tts_provider_base import BaseTTSProvider, TTSConfig


class GoogleTTSProvider(BaseTTSProvider):
    """Handles Google GenAI TTS synthesis."""

    api_key_environment = ("GEMINI_API_KEY", "GOOGLE_API_KEY")
    api_key_filename = "Gemini_API_key.txt"

    def __init__(self, config: TTSConfig):
        super().__init__(config)
        self.client = None

    def is_available(self) -> bool:
        """Check if google-genai library is available."""
        return genai is not None

    def _ensure_client(self):
        """Use an API key first, with Vertex AI ADC as a fallback."""
        if self.client is not None:
            return
        if genai is None:
            raise ImportError("Install the google-tts extra to generate Google audio.")

        http_options = types.HttpOptions(
            timeout=self.request_timeout_seconds * 1000,
            retry_options=types.HttpRetryOptions(attempts=1),
        )
        api_key = self.resolve_api_key()
        if api_key:
            self.client = genai.Client(api_key=api_key, http_options=http_options)
            return
        try:
            import google.auth
            _, project = google.auth.default()
            if project:
                self.client = genai.Client(
                    vertexai=True, project=project, location="us-central1", http_options=http_options,
                )
                logger.info("[TTS] Authenticated via Vertex AI (project: %s, location: us-central1)", project)
                return
        except ImportError:
            pass
        except Exception as exc:
            logger.warning("[TTS] Could not use Vertex AI credentials (%s).", type(exc).__name__)

        raise ValueError(
            "Provide a Google API key via --google-api-key, GEMINI_API_KEY or GOOGLE_API_KEY, "
            "or API_keys/Gemini_API_key.txt. Vertex AI Application Default Credentials are also supported."
        )

    def synthesize_to_wav(self, voice_name: str, style: str, text: str, output_path: Path) -> bool:
        """Synthesize text to WAV using Google GenAI."""
        if self.config.dry_run:
            logger.info(f"[DRY RUN] Would synthesize '{output_path}': voice={voice_name!r}, style={style!r}")
            return True

        try:
            self._ensure_client()

            # Construct prompt: If style is provided, use structured format.
            if style:
                prompt_text = (
                    f"# Style:\n{style}\n\n"
                    f"# Transcript:\n{text}"
                )
            else:
                prompt_text = text

            # Configure request
            config = types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(
                            voice_name=voice_name
                        )
                    )
                )
            )

            response = self.request_with_retry(
                lambda: self.client.models.generate_content(
                    model=self.config.model_id or "gemini-3.1-flash-tts-preview",
                    contents=prompt_text,
                    config=config,
                ),
                output_path,
                (httpx.TransportError,),
            )

            content = response.candidates[0].content if response.candidates else None
            parts = content.parts if content and content.parts else ()
            pcm_data = b"".join(part.inline_data.data for part in parts if part.inline_data and part.inline_data.data)
            self.write_pcm_wav(output_path, pcm_data, 24000)
            return True

        except Exception as exc:
            logger.error(f"[ERROR] Failed to synthesize {output_path}: {exc}")
            return False
