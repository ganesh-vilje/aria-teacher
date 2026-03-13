"""
Sarvam AI TTS (Bulbul) for Indian languages.
Uses SARVAM_API_KEY. Supports: te, hi, ta, kn, ml, mr, gu, pa, bn, od (and en-IN).
Returns MP3; used by the TTS router when language is an Indian language.
"""
import base64
import logging
from typing import AsyncGenerator, Optional

import httpx
from config import settings

from voice.tts import clean_for_voice

logger = logging.getLogger(__name__)

# Sarvam BCP-47 language codes (required by API)
_SARVAM_LANGUAGE_MAP = {
    "te": "te-IN",
    "hi": "hi-IN",
    "ta": "ta-IN",
    "kn": "kn-IN",
    "ml": "ml-IN",
    "mr": "mr-IN",
    "gu": "gu-IN",
    "pa": "pa-IN",
    "bn": "bn-IN",
    "od": "od-IN",
    "en": "en-IN",
}
_DEFAULT_SARVAM_LANG = "en-IN"

SARVAM_TTS_URL = "https://api.sarvam.ai/text-to-speech"


class SarvamTTS:
    """
    Sarvam Bulbul TTS for Indian languages. Same interface as DeepgramTTS
    (synthesize_stream, synthesize_bytes, interrupt, reset).
    """

    def __init__(self):
        if not getattr(settings, "SARVAM_API_KEY", None) or not settings.SARVAM_API_KEY.strip():
            raise RuntimeError("SARVAM_API_KEY not set in .env — required for Sarvam TTS")
        self._interrupted = False

    def _target_language(self, language: Optional[str]) -> str:
        if not language or not isinstance(language, str):
            return _DEFAULT_SARVAM_LANG
        code = (language.strip().lower())[:2]
        return _SARVAM_LANGUAGE_MAP.get(code, _DEFAULT_SARVAM_LANG)

    async def _request_audio(self, text: str, language: Optional[str]) -> bytes:
        """POST to Sarvam TTS; return raw MP3 bytes."""
        payload = {
            "text": text,
            "target_language_code": self._target_language(language),
            "model": "bulbul:v3",
            "output_audio_codec": "mp3",
            "pace": 1.0,
        }
        headers = {
            "api-subscription-key": settings.SARVAM_API_KEY.strip(),
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(SARVAM_TTS_URL, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        audios = data.get("audios") or []
        if not audios:
            return b""
        return base64.b64decode(audios[0])

    async def synthesize_stream(
        self, text: str, voice: Optional[str] = None, language: Optional[str] = None
    ) -> AsyncGenerator[bytes, None]:
        """Yield full MP3 in one chunk so playback is clean (no mid-frame cuts)."""
        clean = clean_for_voice(text)
        if not clean:
            return
        try:
            audio_bytes = await self._request_audio(clean, language)
            if not audio_bytes or self._interrupted:
                return
            yield audio_bytes
        except Exception as e:
            logger.error(f"Sarvam TTS synthesize_stream error: {e}")

    async def synthesize_bytes(
        self, text: str, voice: Optional[str] = None, language: Optional[str] = None
    ) -> bytes:
        """Return full MP3 bytes (e.g. for /tts endpoint)."""
        clean = clean_for_voice(text)
        if not clean:
            return b""
        try:
            return await self._request_audio(clean, language)
        except Exception as e:
            logger.error(f"Sarvam TTS synthesize_bytes error: {e}")
            return b""

    def interrupt(self) -> None:
        self._interrupted = True

    def reset(self) -> None:
        self._interrupted = False
