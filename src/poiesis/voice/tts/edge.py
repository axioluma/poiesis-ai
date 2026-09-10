"""
Free Edge TTS implementation of BaseTTSProvider.
Zero-cost, high-quality development/fallback speech synthesis.
"""
from typing import AsyncIterator, Optional
import edge_tts
from poiesis.core.context import ExecutionContext
from poiesis.core.exceptions import OperationCancelled, VoiceError
from poiesis.observability.logging import get_logger
from poiesis.voice.tts.base import BaseTTSProvider

logger = get_logger("voice.tts.edge")

DEFAULT_EDGE_VOICE = "en-US-JennyNeural"


class EdgeTTSProvider(BaseTTSProvider):
    """Microsoft Edge Text-To-Speech provider."""

    def __init__(self, default_voice: str = DEFAULT_EDGE_VOICE) -> None:
        self.default_voice = default_voice

    async def synthesize(self, text: str, voice_id: Optional[str] = None) -> bytes:
        """Synthesize text into complete audio bytes."""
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
        """Stream synthesized audio chunks from Edge TTS."""
        if not text.strip():
            return

        if context and context.cancellation_token.is_cancelled:
            raise OperationCancelled()

        voice = voice_id or self.default_voice
        try:
            communicate = edge_tts.Communicate(text, voice)
            async for chunk in communicate.stream():
                if context and context.cancellation_token.is_cancelled:
                    logger.info("Edge TTS streaming cancelled mid-playback")
                    break

                if chunk["type"] == "audio":
                    yield chunk["data"]

        except Exception as exc:
            logger.error("Edge TTS synthesis failed", error=str(exc))
            raise VoiceError(f"Edge TTS error: {exc}") from exc
