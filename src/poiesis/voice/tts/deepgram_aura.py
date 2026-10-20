"""
Deepgram Aura WebSocket streaming TTS implementation of BaseTTSProvider (TASK-6.3).
Delivers sub-120ms Time-To-First-Audio (TTFA) via persistent WebSocket bidirectional streaming.
Produces 16 kHz 16-bit linear PCM mono audio compatible with AudioPlayback.
"""
import asyncio
from collections.abc import AsyncIterator
import json
import time
from typing import Optional
import websockets

from poiesis.config import settings
from poiesis.core.context import ExecutionContext
from poiesis.core.credentials import CredentialStore, get_credential_store
from poiesis.core.exceptions import OperationCancelled, VoiceError
from poiesis.observability.logging import get_logger
from poiesis.voice.tts.base import AudioChunk, BaseTTSProvider

logger = get_logger("voice.tts.deepgram_aura")

DEFAULT_AURA_VOICE = "aura-asteria-en"
DEEPGRAM_AURA_WS_BASE = "wss://api.deepgram.com/v1/speak"


class DeepgramAuraTTSProvider(BaseTTSProvider):
    """
    Cloud streaming TTS provider using Deepgram Aura WebSocket API.
    Emits raw 16 kHz linear16 PCM audio frames in ~80–120ms TTFA.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        default_voice: str = DEFAULT_AURA_VOICE,
        credential_store: Optional[CredentialStore] = None,
    ) -> None:
        self._explicit_key = api_key
        self.default_voice = default_voice
        self.credential_store = credential_store or get_credential_store()
        self._latencies: list[float] = []

    async def _get_api_key(self) -> str:
        """Resolve Deepgram API key from store, environment, or settings."""
        if self._explicit_key:
            return self._explicit_key

        key = await self.credential_store.get("DEEPGRAM_API_KEY")
        if key:
            return key

        if settings.DEEPGRAM_API_KEY:
            return settings.DEEPGRAM_API_KEY.get_secret_value()

        raise VoiceError("Deepgram API key not configured for Aura TTS.")

    async def synthesize(self, text: str, voice_id: Optional[str] = None) -> bytes:
        """Synthesize text and return complete PCM audio bytes."""
        chunks = []
        async for chunk in self.stream_synthesize(text, voice_id=voice_id):
            chunks.append(chunk)
        return b"".join(chunks)

    async def stream_synthesize(
        self,
        text: str,
        voice_id: Optional[str] = None,
        context: Optional[ExecutionContext] = None,
    ) -> AsyncIterator[bytes]:
        """
        Stream raw linear16 16 kHz PCM audio chunks over Deepgram Aura WebSocket.
        Immediately stops on cancellation (barge-in).
        """
        if not text.strip() or not any(c.isalnum() for c in text):
            return

        if context and context.cancellation_token.is_cancelled:
            raise OperationCancelled()

        api_key = await self._get_api_key()
        voice = voice_id or self.default_voice
        ws_url = f"{DEEPGRAM_AURA_WS_BASE}?model={voice}&encoding=linear16&sample_rate=16000"
        headers = {"Authorization": f"Token {api_key}"}

        t0 = time.perf_counter()
        first = True

        try:
            async with websockets.connect(ws_url, extra_headers=headers) as ws:
                # Send text payload and flush command to force synthesis
                await ws.send(json.dumps({"type": "Speak", "text": text}))
                await ws.send(json.dumps({"type": "Flush"}))

                async for message in ws:
                    if context and context.cancellation_token.is_cancelled:
                        logger.info("Deepgram Aura streaming cancelled by barge-in")
                        break

                    if isinstance(message, bytes):
                        if first:
                            ttfa = (time.perf_counter() - t0) * 1000.0
                            self._latencies.append(ttfa)
                            logger.debug("Deepgram Aura first audio chunk received", ttfa_ms=round(ttfa, 1))
                            first = False
                        yield message
                    elif isinstance(message, str):
                        data = json.loads(message)
                        msg_type = data.get("type")
                        if msg_type == "Flushed":
                            break
                        if msg_type == "Error":
                            raise VoiceError(f"Deepgram Aura WebSocket error: {data.get('message', message)}")

        except OperationCancelled:
            raise
        except Exception as exc:
            if context and context.cancellation_token.is_cancelled:
                return
            logger.error("Deepgram Aura WebSocket synthesis error", error=str(exc))
            raise VoiceError(f"Deepgram Aura synthesis failed: {exc}") from exc

    async def synthesize_stream(
        self,
        text: str,
        voice_id: Optional[str] = None,
        context: Optional[ExecutionContext] = None,
    ) -> AsyncIterator[AudioChunk]:
        """Stream structured AudioChunk objects with TTFA metadata."""
        first = True
        t0 = time.perf_counter()
        async for chunk in self.stream_synthesize(text, voice_id=voice_id, context=context):
            ttfa = (time.perf_counter() - t0) * 1000.0 if first else None
            yield AudioChunk(
                data=chunk,
                sample_rate=16000,
                is_first_chunk=first,
                ttfa_ms=ttfa,
            )
            first = False

    async def health_check(self) -> bool:
        """Verify API key availability."""
        try:
            key = await self._get_api_key()
            return bool(key and len(key) > 5)
        except Exception:
            return False

    @property
    def avg_ttfa_ms(self) -> float:
        """Return rolling average TTFA latency in milliseconds."""
        if not self._latencies:
            return 0.0
        window = self._latencies[-10:]
        return sum(window) / len(window)
