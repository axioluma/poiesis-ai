"""
Abstract base class for Text-To-Speech (TTS) providers.
All providers produce 16 kHz 16-bit linear PCM audio compatible with AudioPlayback.
"""
from abc import ABC, abstractmethod
from typing import AsyncIterator, Optional
from pydantic import BaseModel, Field
from poiesis.core.context import ExecutionContext


class AudioChunk(BaseModel):
    """Structured audio chunk yielded during streaming synthesis."""

    data: bytes = Field(..., description="Raw 16-bit linear PCM audio bytes")
    sample_rate: int = Field(default=16000, description="Audio sample rate in Hz")
    is_first_chunk: bool = Field(default=False, description="Flag indicating first audio chunk (TTFA)")
    ttfa_ms: Optional[float] = Field(default=None, description="Time to first audio in milliseconds")

    def __len__(self) -> int:
        return len(self.data)

    def __bytes__(self) -> bytes:
        return self.data


class BaseTTSProvider(ABC):
    """Abstract interface for speech synthesis providers."""

    @abstractmethod
    async def synthesize(self, text: str, voice_id: Optional[str] = None) -> bytes:
        """
        Synthesize text into complete raw 16 kHz mono 16-bit PCM audio bytes.
        """
        pass

    @abstractmethod
    async def stream_synthesize(
        self,
        text: str,
        voice_id: Optional[str] = None,
        context: Optional[ExecutionContext] = None,
    ) -> AsyncIterator[bytes]:
        """
        Stream raw PCM audio chunks incrementally as bytes.
        Must respect context.cancellation_token on barge-in.
        """
        pass

    async def synthesize_stream(
        self,
        text: str,
        voice_id: Optional[str] = None,
        context: Optional[ExecutionContext] = None,
    ) -> AsyncIterator[AudioChunk]:
        """
        Stream structured AudioChunk objects yielding incremental PCM audio and latency metadata.
        """
        first = True
        async for chunk in self.stream_synthesize(text, voice_id=voice_id, context=context):
            yield AudioChunk(
                data=chunk,
                sample_rate=16000,
                is_first_chunk=first,
                ttfa_ms=None,
            )
            first = False

    async def health_check(self) -> bool:
        """Verify model readiness or connection liveness."""
        return True

    @property
    def avg_ttfa_ms(self) -> float:
        """Return rolling average TTFA latency in milliseconds."""
        return 0.0

