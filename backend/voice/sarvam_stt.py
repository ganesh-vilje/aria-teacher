"""
Sarvam AI streaming STT — Indian languages + English.
Uses SARVAM_API_KEY. Same interface as DeepgramSTT: on_transcript(text, is_final), start(), send_audio(), stop().
Audio: PCM16 16kHz mono (same as frontend). We buffer and send as WAV chunks for Sarvam API.
"""
import asyncio
import base64
import json
import logging
import struct
from typing import Callable, Optional

import websockets
from config import settings

logger = logging.getLogger(__name__)

SARVAM_STT_WS = "wss://api.sarvam.ai/speech-to-text/ws"
# Buffer ~200ms of PCM16 @ 16kHz before sending (3200 bytes)
_PCM_BUF_SIZE = 3200


def _make_wav_header(pcm_size: int, sample_rate: int = 16000, channels: int = 1) -> bytes:
    """Minimal 44-byte WAV header for raw PCM."""
    byte_rate = sample_rate * channels * 2
    block_align = channels * 2
    data_size = pcm_size
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + data_size,
        b"WAVE",
        b"fmt ",
        16,
        1,
        channels,
        sample_rate,
        byte_rate,
        block_align,
        16,
        b"data",
        data_size,
    )
    return header


class SarvamSTT:
    """
    Streaming STT using Sarvam Saaras v3. Indian languages + English.
    on_transcript(text, is_final) — is_final=True when we get a transcript (Sarvam sends per-utterance).
    """

    def __init__(self, on_transcript: Callable[[str, bool], None]):
        self.on_transcript = on_transcript
        self._ws: Optional[websockets.WebSocketClientProtocol] = None
        self._running = False
        self._recv_task: Optional[asyncio.Task] = None
        self._buffer = bytearray()
        self._lock = asyncio.Lock()

    def _ws_open(self) -> bool:
        """True if WebSocket is open (works for websockets 12 .open and 14+ ClientConnection)."""
        if not self._ws:
            return False
        return getattr(self._ws, "open", True)

    async def start(self) -> None:
        """Connect to Sarvam STT WebSocket."""
        if not getattr(settings, "SARVAM_API_KEY", None) or not settings.SARVAM_API_KEY.strip():
            raise RuntimeError("SARVAM_API_KEY not set in .env")

        key = settings.SARVAM_API_KEY.strip()
        # unknown = auto-detect language (Indian + English)
        uri = (
            f"{SARVAM_STT_WS}?"
            "language-code=unknown&"
            "model=saaras:v3&"
            "mode=transcribe&"
            "sample_rate=16000&"
            "input_audio_codec=pcm_s16le&"
            "vad_signals=true"
        )
        # websockets 14+ uses additional_headers; 12.x uses extra_headers (14+ passes extra_headers to create_connection and breaks)
        connect_kw = dict(
            ping_interval=20,
            ping_timeout=10,
            close_timeout=5,
        )
        try:
            self._ws = await websockets.connect(
                uri,
                additional_headers={"Api-Subscription-Key": key},
                **connect_kw,
            )
        except TypeError:
            self._ws = await websockets.connect(
                uri,
                extra_headers={"Api-Subscription-Key": key},
                **connect_kw,
            )
        self._running = True
        self._recv_task = asyncio.create_task(self._receive_loop())
        logger.info("✅ Sarvam STT connected")

    async def _receive_loop(self) -> None:
        while self._running and self._ws_open():
            try:
                msg = await self._ws.recv()
                if isinstance(msg, bytes):
                    continue
                data = json.loads(msg)
                t = data.get("type")
                d = data.get("data") or {}
                if t == "data" and isinstance(d, dict):
                    transcript = (d.get("transcript") or "").strip()
                    if transcript:
                        self.on_transcript(transcript, True)
                elif t == "error":
                    logger.warning("Sarvam STT error: %s", d.get("error", d))
            except asyncio.CancelledError:
                break
            except Exception as e:
                if self._running:
                    logger.warning("Sarvam STT recv error: %s", e)
                self._running = False  # prevent send_audio() from spamming errors after disconnect
                break

    async def send_audio(self, chunk: bytes) -> None:
        """Send raw PCM16 chunk. We buffer and send as WAV when enough data."""
        if not self._running or not self._ws_open():
            return
        async with self._lock:
            self._buffer.extend(chunk)
            while len(self._buffer) >= _PCM_BUF_SIZE:
                to_send = bytes(self._buffer[: _PCM_BUF_SIZE])
                del self._buffer[: _PCM_BUF_SIZE]
                wav = _make_wav_header(len(to_send)) + to_send
                b64 = base64.b64encode(wav).decode("ascii")
                try:
                    await self._ws.send(
                        json.dumps(
                            {
                                "audio": {
                                    "data": b64,
                                    "sample_rate": "16000",
                                    "encoding": "audio/wav",
                                }
                            }
                        )
                    )
                except Exception as e:
                    logger.warning("Sarvam STT send error: %s", e)
                    return

    async def _flush(self) -> None:
        """Send remaining buffer with flush signal so Sarvam finalizes transcript."""
        async with self._lock:
            if not self._buffer or not self._ws_open():
                return
            to_send = bytes(self._buffer)
            self._buffer.clear()
            if to_send:
                wav = _make_wav_header(len(to_send)) + to_send
                b64 = base64.b64encode(wav).decode("ascii")
                try:
                    await self._ws.send(
                        json.dumps(
                            {
                                "audio": {
                                    "data": b64,
                                    "sample_rate": "16000",
                                    "encoding": "audio/wav",
                                }
                            }
                        )
                    )
                except Exception as e:
                    logger.warning("Sarvam STT flush send error: %s", e)
            try:
                await self._ws.send(json.dumps({"type": "flush"}))
            except Exception as e:
                logger.warning("Sarvam STT flush signal error: %s", e)

    async def stop(self) -> None:
        """Close Sarvam STT session."""
        self._running = False
        if self._recv_task:
            self._recv_task.cancel()
            try:
                await self._recv_task
            except asyncio.CancelledError:
                pass
            self._recv_task = None
        if self._ws and self._ws_open():
            try:
                await self._flush()
                await self._ws.close()
            except Exception as e:
                logger.debug("Sarvam STT close: %s", e)
            self._ws = None
        self._buffer.clear()
        logger.info("Sarvam STT stopped")
