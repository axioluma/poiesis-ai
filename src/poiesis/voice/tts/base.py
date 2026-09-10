"""
Abstract base class for Text-To-Speech (TTS) providers.
All providers produce 16 kHz 16-bit linear PCM audio compatible with AudioPlayback.
"""
from abc import ABC, abstractmethod
from typing import AsyncIterator, Optional
from poiesis.core.context import ExecutionContext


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
        Stream raw PCM audio chunks incrementally.
        Must respect context.cancellation_token on barge-in.
        """
        pass
