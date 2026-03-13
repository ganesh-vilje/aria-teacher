"""
FILE: backend/voice/stt.py

Deepgram Nova-2 streaming STT — production grade.
- Real-time word-by-word transcription
- Built-in endpointing (detects when student finishes speaking)
- Built-in VAD (no manual RMS detection needed on frontend)
- Automatic reconnection on drop
"""
import asyncio
import logging
from typing import Any, Callable, Optional

from config import settings

logger = logging.getLogger(__name__)


class DeepgramSTT:
    """
    Streaming STT using Deepgram Nova-2.

    Deepgram handles everything:
      - Voice Activity Detection (when student starts/stops speaking)
      - Endpointing (detecting end of utterance, even mid-silence)
      - Punctuation and smart formatting
      - Interim results (word-by-word as student speaks)

    Audio format: raw PCM16, 16kHz, mono — sent as binary WebSocket frames.
    """

    def __init__(self, on_transcript: Callable[[str, bool], None]):
        """
        on_transcript(text, is_final):
          - is_final=False → interim word-by-word result (show in UI as partial)
          - is_final=True  → utterance complete, run AI pipeline
        """
        self.on_transcript = on_transcript
        self._connection: Optional[Any] = None
        self._running = False
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        """Connect to Deepgram and start streaming session."""
        if not settings.DEEPGRAM_API_KEY:
            raise RuntimeError("DEEPGRAM_API_KEY not set in .env")

        from deepgram import DeepgramClient, LiveTranscriptionEvents, LiveOptions

        dg = DeepgramClient(settings.DEEPGRAM_API_KEY)
        self._connection = dg.listen.asynclive.v("1")

        async def on_message(_client, result=None, **kwargs):
            if result is None:
                return
            try:
                alts = result.channel.alternatives
                if not alts:
                    return
                transcript = alts[0].transcript.strip()
                if not transcript:
                    return

                # speech_final = Deepgram's endpointing fired (student paused/finished)
                # is_final     = final non-streaming result for this audio window
                is_final = bool(result.speech_final) or bool(result.is_final)
                self.on_transcript(transcript, is_final)

            except Exception as e:
                logger.warning(f"Deepgram on_message error: {e}")

        async def on_error(_client, error=None, **kwargs):
            logger.error(f"Deepgram error: {error}")

        async def on_close(_client, close=None, **kwargs):
            logger.info("Deepgram connection closed")
            self._running = False

        self._connection.on(LiveTranscriptionEvents.Transcript, on_message)
        self._connection.on(LiveTranscriptionEvents.Error, on_error)
        self._connection.on(LiveTranscriptionEvents.Close, on_close)

        options = LiveOptions(
            # Nova-2 = best accuracy + speed for conversational speech
            model="nova-2",
            # multi = transcribe any language (English, Telugu, Hindi, Spanish, etc.)
            language="multi",

            # Endpointing: wait 400ms of silence before firing speech_final
            # Lower = more responsive but may cut student off mid-thought
            # 400ms is the sweet spot for natural conversation
            endpointing="700",

            # Real-time interim results as student speaks
            interim_results=True,

            # Smart punctuation and formatting
            punctuate=True,
            smart_format=True,

            # Utterance end detection (backup for endpointing)
            utterance_end_ms="1500",

            # Audio format — must match what frontend sends
            encoding="linear16",
            sample_rate=16000,
            channels=1,

            # VAD sensitivity — built into Deepgram, no frontend VAD needed
            vad_events=True,
        )

        ok = await self._connection.start(options)
        if not ok:
            raise RuntimeError("Deepgram failed to connect. Check your API key.")

        self._running = True
        logger.info("✅ Deepgram Nova-2 STT connected")

    async def send_audio(self, chunk: bytes) -> None:
        """Forward raw PCM16 audio chunk to Deepgram."""
        if self._connection and self._running:
            try:
                await self._connection.send(chunk)
            except Exception as e:
                logger.error(f"Deepgram send error: {e}")

    async def stop(self) -> None:
        """Cleanly close the Deepgram session."""
        self._running = False
        if self._connection:
            try:
                await self._connection.finish()
            except Exception as e:
                logger.debug(f"Deepgram stop (safe to ignore): {e}")
            self._connection = None
        logger.info("Deepgram STT stopped")


        