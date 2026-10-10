"""
Unit Tests for BaseSTTProvider Protocol and Contracts (TASK-3.1).
"""
import pytest
from typing import Any, Dict
from poiesis.voice.stt.base import BaseSTTProvider, STTMode, STTResult


class DummyStreamingProvider(BaseSTTProvider):
    name = "dummy_stream"
    mode = STTMode.STREAMING

    def __init__(self):
        self.connected = False

    async def connect(self) -> None:
        self.connected = True

    async def disconnect(self) -> None:
        self.connected = False

    async def health_check(self) -> bool:
        return True

    @property
    def resource_footprint(self) -> Dict[str, Any]:
        return {"vram_mb": 0, "ram_mb": 50, "runs_on": "cloud"}


class DummyVADChunkedProvider(BaseSTTProvider):
    name = "dummy_chunked"
    mode = STTMode.VAD_CHUNKED

    async def transcribe_chunk(self, audio_chunk: bytes) -> STTResult:
        return STTResult(
            transcript="test chunk transcript",
            is_final=True,
            confidence=0.98,
            emotion="neutral",
            latency_ms=12.5,
        )

    async def health_check(self) -> bool:
        return True

    @property
    def resource_footprint(self) -> Dict[str, Any]:
        return {"vram_mb": 0, "ram_mb": 300, "runs_on": "cpu"}


def test_stt_result_defaults():
    res = STTResult(transcript="hello world")
    assert res.transcript == "hello world"
    assert res.is_final is True
    assert res.confidence == 1.0
    assert res.emotion is None
    assert res.latency_ms is None
    assert isinstance(res.metadata, dict)


def test_stt_modes_enum():
    assert STTMode.STREAMING == "streaming"
    assert STTMode.VAD_CHUNKED == "vad_chunked"


@pytest.mark.asyncio
async def test_streaming_provider_lifecycle():
    provider = DummyStreamingProvider()
    assert provider.mode == STTMode.STREAMING
    assert provider.resource_footprint["runs_on"] == "cloud"
    assert await provider.health_check() is True

    await provider.connect()
    assert provider.connected is True
    await provider.disconnect()
    assert provider.connected is False


@pytest.mark.asyncio
async def test_chunked_provider_transcription():
    provider = DummyVADChunkedProvider()
    assert provider.mode == STTMode.VAD_CHUNKED
    assert provider.resource_footprint["runs_on"] == "cpu"
    assert await provider.health_check() is True

    result = await provider.transcribe_chunk(b"\x00" * 3200)
    assert isinstance(result, STTResult)
    assert result.transcript == "test chunk transcript"
    assert result.emotion == "neutral"
    assert result.latency_ms == 12.5


@pytest.mark.asyncio
async def test_unimplemented_chunk_raises_not_implemented():
    provider = DummyStreamingProvider()
    with pytest.raises(NotImplementedError):
        await provider.transcribe_chunk(b"\x00" * 100)
