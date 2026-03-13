"""
FILE: backend/voice/tts.py

Deepgram TTS (Aura) with voice-mode optimizations:
- Uses DEEPGRAM_API_KEY for both STT and TTS (one key for all voice).
- Strips markdown/emoji before synthesizing.
- Chunked yield from full response for streaming-style playback and interrupt support.
- Singleton per process.
"""
import asyncio
import logging
import re
from typing import AsyncGenerator, Optional

from config import settings

logger = logging.getLogger(__name__)


def clean_for_voice(text: str) -> str:
    """
    Strip markdown, emoji, and visual formatting that sounds bad when spoken.
    """
    text = re.sub(
        r'[\U0001F300-\U0001F9FF'
        r'\U00002600-\U000027BF'
        r'\U0000FE00-\U0000FE0F'
        r'\u2000-\u206F]+',
        '', text
    )
    text = re.sub(r'\*{1,3}(.*?)\*{1,3}', r'\1', text)
    text = re.sub(r'^#{1,6}\s+', '', text, flags=re.MULTILINE)
    text = re.sub(r'^\s*[-•🔹🔸▸▹►]\s*', '', text, flags=re.MULTILINE)
    text = re.sub(r'\n{2,}', '\n', text)
    text = re.sub(r'[ \t]{2,}', ' ', text)
    # Keep letters, punctuation, and Indic scripts (Telugu, Hindi, Tamil, etc.) for TTS
    text = re.sub(r'[^\w\s.,!?;:\'\"\-–—()\n\u0900-\u0d7f]', '', text)
    return text.strip()


# Chunk size for streaming-style yield (same as before for smooth playback)
_STREAM_CHUNK_SIZE = 4096

# ISO 639-1 language code -> Deepgram Aura-2 model (teacher-friendly voice per language)
# Unsupported languages fall back to English.
_AURA_MODEL_BY_LANGUAGE = {
    "en": "aura-2-asteria-en",
    "es": "aura-2-diana-es",
    "fr": "aura-2-agathe-fr",
    "de": "aura-2-elara-de",
    "it": "aura-2-livia-it",
    "nl": "aura-2-rhea-nl",
    "ja": "aura-2-izanami-ja",
}
_DEFAULT_MODEL = _AURA_MODEL_BY_LANGUAGE["en"]


class DeepgramTTS:
    """
    Deepgram Aura TTS with the same interface as the previous OpenAI TTS.
    Uses DEEPGRAM_API_KEY. Model: Aura 2 Stella (clear, natural, teacher-friendly).
    """

    def __init__(self):
        if not settings.DEEPGRAM_API_KEY:
            raise RuntimeError("DEEPGRAM_API_KEY not set in .env — required for TTS")
        from deepgram import DeepgramClient, SpeakOptions
        self._client = DeepgramClient(api_key=settings.DEEPGRAM_API_KEY)
        self._speak_client = self._client.asyncspeak.v("1")
        self._base_options = SpeakOptions(model=_DEFAULT_MODEL, encoding="mp3")
        self._interrupted = False

    def _model_for_language(self, language: Optional[str]) -> str:
        """Resolve Aura model from ISO 639-1 code; default to English if unsupported."""
        if not language or not isinstance(language, str):
            return _DEFAULT_MODEL
        code = (language.strip().lower())[:2]
        return _AURA_MODEL_BY_LANGUAGE.get(code, _DEFAULT_MODEL)

    async def synthesize_stream(
        self, text: str, voice: Optional[str] = None, language: Optional[str] = None
    ) -> AsyncGenerator[bytes, None]:
        """
        Yield MP3 audio chunks for a single sentence.
        language: ISO 639-1 code (e.g. en, es, fr); selects the Aura model for that language.
        Checks _interrupted between chunks — stops immediately on interrupt.
        """
        clean = clean_for_voice(text)
        if not clean:
            return

        from deepgram import SpeakOptions
        model = self._model_for_language(language)
        options = SpeakOptions(model=model, encoding="mp3")
        try:
            response = await self._speak_client.stream(
                {"text": clean},
                options=options,
            )
            stream = response.stream
            if stream is None:
                return
            stream.seek(0)
            while True:
                if self._interrupted:
                    logger.info("TTS stream interrupted mid-sentence")
                    return
                chunk = stream.read(_STREAM_CHUNK_SIZE)
                if not chunk:
                    break
                yield chunk
        except asyncio.CancelledError:
            logger.info("TTS task cancelled")
        except Exception as e:
            logger.error(f"TTS synthesize_stream error: {e}")

    async def synthesize_bytes(
        self, text: str, voice: Optional[str] = None, language: Optional[str] = None
    ) -> bytes:
        """Return full audio as bytes — used by the /tts REST endpoint."""
        clean = clean_for_voice(text)
        if not clean:
            return b""
        from deepgram import SpeakOptions
        model = self._model_for_language(language)
        options = SpeakOptions(model=model, encoding="mp3")
        try:
            response = await self._speak_client.stream(
                {"text": clean},
                options=options,
            )
            if response.stream is None:
                return b""
            return response.stream.getvalue()
        except Exception as e:
            logger.error(f"TTS synthesize_bytes error: {e}")
            return b""

    def interrupt(self) -> None:
        """Signal active TTS stream to stop immediately."""
        self._interrupted = True

    def reset(self) -> None:
        """Clear the interrupted flag so the next response can stream cleanly."""
        self._interrupted = False


# Indian language codes (ISO 639-1) → use Sarvam TTS when SARVAM_API_KEY is set
_INDIAN_LANGUAGE_CODES = frozenset({"te", "hi", "ta", "kn", "ml", "mr", "gu", "pa", "bn", "od"})


class TTSRouter:
    """
    Routes TTS by language: Indian languages (te, hi, ta, ...) → Sarvam;
    all others → Deepgram. Keeps Deepgram as-is for global languages.
    """

    def __init__(self):
        self._deepgram: Optional[DeepgramTTS] = None
        self._sarvam: Optional[object] = None  # SarvamTTS, lazy
        self._interrupted = False

    def _get_deepgram(self) -> DeepgramTTS:
        if self._deepgram is None:
            self._deepgram = DeepgramTTS()
        return self._deepgram

    def _get_sarvam(self):
        if self._sarvam is not None:
            return self._sarvam
        if not (getattr(settings, "SARVAM_API_KEY", None) and settings.SARVAM_API_KEY.strip()):
            return None
        from voice.sarvam_tts import SarvamTTS
        self._sarvam = SarvamTTS()
        return self._sarvam

    def _use_sarvam(self, language: Optional[str]) -> bool:
        if not language or not isinstance(language, str):
            return False
        code = (language.strip().lower())[:2]
        if code not in _INDIAN_LANGUAGE_CODES:
            return False
        return self._get_sarvam() is not None

    async def synthesize_stream(
        self, text: str, voice: Optional[str] = None, language: Optional[str] = None
    ) -> AsyncGenerator[bytes, None]:
        if self._use_sarvam(language):
            backend = self._get_sarvam()
            async for chunk in backend.synthesize_stream(text, voice=voice, language=language):
                if self._interrupted:
                    return
                yield chunk
        else:
            backend = self._get_deepgram()
            async for chunk in backend.synthesize_stream(text, voice=voice, language=language):
                if self._interrupted:
                    return
                yield chunk

    async def synthesize_bytes(
        self, text: str, voice: Optional[str] = None, language: Optional[str] = None
    ) -> bytes:
        if self._use_sarvam(language):
            backend = self._get_sarvam()
            return await backend.synthesize_bytes(text, voice=voice, language=language)
        backend = self._get_deepgram()
        return await backend.synthesize_bytes(text, voice=voice, language=language)

    def interrupt(self) -> None:
        self._interrupted = True
        if self._deepgram is not None:
            self._deepgram.interrupt()
        if self._sarvam is not None:
            self._sarvam.interrupt()

    def reset(self) -> None:
        self._interrupted = False
        if self._deepgram is not None:
            self._deepgram.reset()
        if self._sarvam is not None:
            self._sarvam.reset()


# Process-level singleton — either TTSRouter (Deepgram + Sarvam by language) or SarvamTTS only
_tts_instance: Optional[object] = None


def get_tts():
    """Return TTS: Sarvam-only if USE_SARVAM_VOICE_ONLY and SARVAM_API_KEY set; else router (Deepgram + Sarvam by language)."""
    global _tts_instance
    if _tts_instance is not None:
        return _tts_instance
    if getattr(settings, "USE_SARVAM_VOICE_ONLY", False) and getattr(settings, "SARVAM_API_KEY", None) and settings.SARVAM_API_KEY.strip():
        from voice.sarvam_tts import SarvamTTS
        _tts_instance = SarvamTTS()
    else:
        _tts_instance = TTSRouter()
    return _tts_instance
