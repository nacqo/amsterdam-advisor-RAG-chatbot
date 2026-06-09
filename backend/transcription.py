"""Voice support: Whisper speech-to-text and OpenAI text-to-speech.

Isolated from the agent so the core text path has zero audio dependencies. Voice
requires a real OpenAI key (OpenRouter does not expose audio endpoints); when none
is configured, `VoiceService.enabled` is False and the API surfaces 503 rather than
crashing.
"""

from __future__ import annotations

import io
import logging

from openai import OpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from config import Settings

logger = logging.getLogger("amsterdam_advisor.voice")


class VoiceService:
    """Wraps Whisper STT and OpenAI TTS with bounded retries."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = (
            OpenAI(api_key=settings.openai_api_key, timeout=settings.request_timeout)
            if settings.voice_enabled
            else None
        )

    @property
    def enabled(self) -> bool:
        """True only when an OpenAI key is configured."""
        return self._client is not None

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8), reraise=True)
    def transcribe(self, audio_bytes: bytes, filename: str = "audio.webm") -> str:
        """Transcribe speech to text via Whisper.

        Args:
            audio_bytes: Raw audio file bytes (webm/mp3/wav/m4a).
            filename: Name hint so the API can infer the container format.

        Returns:
            The transcribed text.
        """
        if not self._client:
            raise RuntimeError("Voice disabled: no OpenAI API key configured.")
        buffer = io.BytesIO(audio_bytes)
        buffer.name = filename
        result = self._client.audio.transcriptions.create(
            model=self._settings.whisper_model,
            file=buffer,
        )
        return result.text

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8), reraise=True)
    def synthesize(self, text: str) -> bytes:
        """Convert text to spoken audio (MP3 bytes) via OpenAI TTS.

        Args:
            text: The text to speak.

        Returns:
            MP3-encoded audio bytes.
        """
        if not self._client:
            raise RuntimeError("Voice disabled: no OpenAI API key configured.")
        response = self._client.audio.speech.create(
            model=self._settings.tts_model,
            voice=self._settings.tts_voice,
            input=text,
        )
        return response.read()
