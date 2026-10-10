"""
Base STT Provider Interface and Unified Result Contract (TASK-3.1).

Defines:
- STTMode: STREAMING (real-time frame-by-frame) vs VAD_CHUNKED (full utterance after silence)
- STTResult: Standardized output dataclass emitted across all providers
- BaseSTTProvider: Abstract protocol defining dual-mode lifecycle, health checks, and resource profiling
"""
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Optional


class STTMode(str, Enum):
    """Execution mode of the Speech-to-Text provider."""
    STREAMING = "streaming"       # Real-time frame streaming (Deepgram, Moonshine)
    VAD_CHUNKED = "vad_chunked"   # Audio chunk sent after VAD silence detection (SenseVoice, Whisper, Cactus)


@dataclass
class STTResult:
    """Standardized output structure returned by all STT providers."""
    transcript: str
    is_final: bool = True
    confidence: float = 1.0
    emotion: Optional[str] = None          # "neutral" | "happy" | "sad" | "angry" | "surprised"
    emotion_confidence: Optional[float] = None
    latency_ms: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class BaseSTTProvider(ABC):
    """
    Abstract base protocol for all STT providers in Poiesis.
    Supports dual-mode execution:
    - STREAMING providers implement connect(), send_audio(), transcripts(), and disconnect().
    - VAD_CHUNKED providers implement transcribe_chunk().
    """

    name: str = "base"
    mode: STTMode = STTMode.VAD_CHUNKED
    supports_emotion: bool = False

    # --- Streaming Mode Protocol (Deepgram, Moonshine) ---

    async def connect(self) -> None:
        """Establish persistent connection or warm session."""
        pass

    async def send_audio(self, chunk: bytes) -> None:
        """Stream raw 16kHz 16-bit mono PCM frame into the provider."""
        pass

    async def transcripts(self) -> AsyncIterator[STTResult]:
        """Asynchronously yield partial and finalized STTResults from the stream."""
        if False:
            yield STTResult(transcript="")

    async def disconnect(self) -> None:
        """Close connection and release stream resources."""
        pass

    # --- VAD-Chunked Mode Protocol (SenseVoice, Whisper, Cactus) ---

    async def transcribe_chunk(self, audio_chunk: bytes) -> STTResult:
        """
        Transcribe a complete utterance buffer following VAD silence detection.
        - audio_chunk: 16kHz 16-bit mono signed PCM bytes.
        """
        raise NotImplementedError(f"{self.name} does not implement transcribe_chunk")

    # --- Universal Management Protocol ---

    @abstractmethod
    async def health_check(self) -> bool:
        """Verify model weights or cloud connection is ready and responsive."""
        pass

    @property
    @abstractmethod
    def resource_footprint(self) -> Dict[str, Any]:
        """
        Returns estimated resource footprint dict:
        e.g. {"vram_mb": 0, "ram_mb": 580, "runs_on": "cpu"}
        """
        pass
