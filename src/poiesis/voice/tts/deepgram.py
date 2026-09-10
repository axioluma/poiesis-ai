"""
Deepgram Aura TTS implementation of BaseTTSProvider.
Streams ultra-low latency linear16 16 kHz PCM audio over HTTP REST.
"""
from typing import AsyncIterator, Optional
import httpx
from poiesis.config import settings
from poiesis.core.context import ExecutionContext
from poiesis.core.credentials import CredentialStore, get_credential_store
from poiesis.core.exceptions import OperationCancelled, VoiceError
from poiesis.observability.logging import get_logger
from poiesis.voice.tts.base import BaseTTSProvider

logger = get_logger("voice.tts.deepgram")

DEFAULT_AURA_VOICE = "aura-asteria-en"
DEEPGRAM_TTS_URL = "https://api.deepgram.com/v1/speak"


class DeepgramTTSProvider(BaseTTSProvider):
    """Deepgram Aura Text-To-Speech provider."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        default_voice: str = DEFAULT_AURA_VOICE,
        credential_store: Optional[CredentialStore] = None,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        self._explicit_key = api_key
        self.default_voice = default_voice
        self.credential_store = credential_store or get_credential_store()
        self.transport = transport

    async def _get_api_key(self) -> str:
        """Resolve Deepgram API key."""
        if self._explicit_key:
            return self._explicit_key

        key = await self.credential_store.get("DEEPGRAM_API_KEY")
        if key:
            return key

        if settings.DEEPGRAM_API_KEY:
            return settings.DEEPGRAM_API_KEY.get_secret_value()

        raise VoiceError("Deepgram API key not configured for TTS.")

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
        """Stream raw linear16 PCM audio chunks from Deepgram Aura."""
        if not text.strip() or not any(c.isalnum() for c in text):
            return

        if context and context.cancellation_token.is_cancelled:
            raise OperationCancelled()

        api_key = await self._get_api_key()
        voice = voice_id or self.default_voice

        url = f"{DEEPGRAM_TTS_URL}?model={voice}&encoding=linear16&sample_rate=16000"
        headers = {
            "Authorization": f"Token {api_key}",
            "Content-Type": "application/json",
        }
        payload = {"text": text}

        async with httpx.AsyncClient(timeout=15.0, transport=self.transport) as client:
            try:
                async with client.stream("POST", url, headers=headers, json=payload) as response:
                    response.raise_for_status()

                    # Stream chunks of 1024 bytes (512 samples = 32 ms)
                    header_stripped = False
                    accumulated = bytearray()

                    async for chunk in response.aiter_bytes(chunk_size=1024):
                        if context and context.cancellation_token.is_cancelled:
                            logger.info("Deepgram TTS streaming cancelled mid-playback")
                            break
                        if not chunk:
                            continue

                        if not header_stripped:
                            accumulated.extend(chunk)
                            if len(accumulated) >= 44:
                                if accumulated[:4] == b"RIFF":
                                    data_pos = accumulated.find(b"data")
                                    if data_pos != -1 and len(accumulated) >= data_pos + 8:
                                        pcm_offset = data_pos + 8
                                        pcm_data = bytes(accumulated[pcm_offset:])
                                        accumulated.clear()
                                        header_stripped = True
                                        if pcm_data:
                                            yield pcm_data
                                    elif len(accumulated) > 200:
                                        pcm_data = bytes(accumulated[44:])
                                        accumulated.clear()
                                        header_stripped = True
                                        if pcm_data:
                                            yield pcm_data
                                else:
                                    pcm_data = bytes(accumulated)
                                    accumulated.clear()
                                    header_stripped = True
                                    if pcm_data:
                                        yield pcm_data
                        else:
                            yield chunk

            except httpx.HTTPStatusError as exc:
                logger.error("Deepgram TTS HTTP error", status_code=exc.response.status_code)
                raise VoiceError(f"Deepgram TTS failed with status {exc.response.status_code}") from exc
            except Exception as exc:
                logger.error("Deepgram TTS connection failure", error=str(exc))
                raise VoiceError(f"Deepgram TTS request failed: {exc}") from exc
