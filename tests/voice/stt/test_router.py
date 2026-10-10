"""
Unit Tests for STTRouter Multi-Tier Selection and Fallback (TASK-3.7).
"""
import asyncio
from unittest.mock import AsyncMock, MagicMock
import pytest

from poiesis.core.event_bus import EventBus
from poiesis.core.events import TranscriptFinal
from poiesis.voice.stt.base import BaseSTTProvider, STTMode, STTResult
from poiesis.voice.stt.router import STTRouter


class MockProvider(BaseSTTProvider):
    def __init__(self, name: str, mode: STTMode, is_healthy: bool = True, supports_emotion: bool = False):
        self.name = name
        self.mode = mode
        self._is_healthy = is_healthy
        self.supports_emotion = supports_emotion
        self.connected = False
        self.sent_chunks = []
        self._last_transcript = ""

    async def health_check(self) -> bool:
        return self._is_healthy

    async def connect(self) -> None:
        self.connected = True

    async def disconnect(self) -> None:
        self.connected = False

    async def send_audio(self, chunk: bytes) -> None:
        self.sent_chunks.append(chunk)

    async def finalize(self) -> STTResult:
        self._last_transcript = f"{self.name} finalized"
        return STTResult(transcript=self._last_transcript)

    async def transcribe_chunk(self, audio_chunk: bytes) -> STTResult:
        self._last_transcript = f"{self.name} chunk"
        return STTResult(transcript=self._last_transcript, emotion="happy" if self.supports_emotion else None)

    @property
    def resource_footprint(self):
        return {"vram_mb": 0, "ram_mb": 100, "runs_on": "cpu"}

    @property
    def last_transcript(self) -> str:
        return self._last_transcript


@pytest.mark.asyncio
async def test_stt_router_cloud_tier():
    """Verify router with mode='cloud' selects Deepgram."""
    mock_dg = MockProvider("deepgram", STTMode.STREAMING, is_healthy=True)
    router = STTRouter(mode="cloud", providers={"deepgram": mock_dg})

    resolved = await router.resolve_active_provider()
    assert resolved.name == "deepgram"
    assert router.active_tier == "tier1_cloud"
    assert router.mode == STTMode.STREAMING


@pytest.mark.asyncio
async def test_stt_router_local_tier():
    """Verify router with mode='local' selects local primary (moonshine by default)."""
    mock_moonshine = MockProvider("moonshine_small_v2", STTMode.STREAMING, is_healthy=True)
    router = STTRouter(mode="local", local_primary="moonshine", providers={"moonshine": mock_moonshine})

    resolved = await router.resolve_active_provider()
    assert resolved.name == "moonshine_small_v2"
    assert router.active_tier == "tier2_local_primary"
    assert router.mode == STTMode.STREAMING


@pytest.mark.asyncio
async def test_stt_router_fallback_on_unhealthy_cloud():
    """Verify router with mode='auto' falls back to local when cloud health check fails."""
    mock_dg_down = MockProvider("deepgram", STTMode.STREAMING, is_healthy=False)
    mock_moonshine = MockProvider("moonshine_small_v2", STTMode.STREAMING, is_healthy=True)

    router = STTRouter(
        mode="auto",
        local_primary="moonshine",
        providers={"deepgram": mock_dg_down, "moonshine": mock_moonshine},
    )

    resolved = await router.resolve_active_provider()
    assert resolved.name == "moonshine_small_v2"
    assert router.active_tier == "tier2_local_primary"


@pytest.mark.asyncio
async def test_stt_router_edge_tier():
    """Verify router with mode='edge' selects Cactus Whistle."""
    mock_cactus = MockProvider("cactus_whistle", STTMode.VAD_CHUNKED, is_healthy=True)
    router = STTRouter(mode="edge", providers={"cactus": mock_cactus})

    resolved = await router.resolve_active_provider()
    assert resolved.name == "cactus_whistle"
    assert router.active_tier == "tier4_edge"
    assert router.mode == STTMode.VAD_CHUNKED


@pytest.mark.asyncio
async def test_stt_router_forwarding_methods():
    """Verify router correctly forwards streaming and chunked operations to active provider."""
    mock_moonshine = MockProvider("moonshine_small_v2", STTMode.STREAMING, is_healthy=True)
    router = STTRouter(mode="local", providers={"moonshine": mock_moonshine})

    await router.connect()
    assert mock_moonshine.connected is True

    await router.send_audio(b"\x01\x02\x03\x04")
    assert len(mock_moonshine.sent_chunks) == 1

    fin = await router.finalize()
    assert fin.transcript == "moonshine_small_v2 finalized"
    assert router.last_transcript == "moonshine_small_v2 finalized"

    await router.disconnect()
    assert mock_moonshine.connected is False
