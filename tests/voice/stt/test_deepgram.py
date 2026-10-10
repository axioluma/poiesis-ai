"""
Unit Tests for Deepgram BaseSTTProvider Implementation (TASK-3.2).
"""
import asyncio
import json
import pytest
from poiesis.core.event_bus import EventBus
from poiesis.core.events import TranscriptFinal, TranscriptPartial
from poiesis.voice.stt.base import BaseSTTProvider, STTMode, STTResult
from poiesis.voice.stt.deepgram import DeepgramStreamingSTT, build_deepgram_ws_url


class MockWebSocket:
    """Mock WebSocket connection simulating Deepgram streaming frames."""

    def __init__(self, incoming_messages: list[dict]) -> None:
        self._incoming = [json.dumps(msg) for msg in incoming_messages]
        self.sent_chunks: list[bytes | str] = []
        self._closed = False

    async def send(self, data: bytes | str) -> None:
        self.sent_chunks.append(data)

    async def recv(self) -> str:
        if self._incoming:
            return self._incoming.pop(0)
        while not self._closed:
            await asyncio.sleep(0.01)
        raise asyncio.CancelledError()

    async def close(self) -> None:
        self._closed = True


def test_deepgram_implements_base_provider():
    """Verify DeepgramStreamingSTT conforms to BaseSTTProvider protocol."""
    client = DeepgramStreamingSTT(api_key="mock_key")
    assert isinstance(client, BaseSTTProvider)
    assert client.mode == STTMode.STREAMING
    assert client.name == "deepgram"
    assert client.supports_emotion is False
    assert client.resource_footprint["runs_on"] == "cloud"
    assert client.resource_footprint["ram_mb"] == 52


def test_deepgram_endpointing_from_settings():
    """Verify endpointing defaults to settings.STT_ENDPOINTING_MS (300ms)."""
    url = build_deepgram_ws_url()
    assert "endpointing=300" in url


@pytest.mark.asyncio
async def test_deepgram_transcripts_async_iterator():
    """Verify client.transcripts() yields STTResult objects for interim and final."""
    bus = EventBus()
    mock_messages = [
        {
            "channel": {
                "alternatives": [{"transcript": "hello", "confidence": 0.85}]
            },
            "is_final": False,
        },
        {
            "channel": {
                "alternatives": [{"transcript": "hello world", "confidence": 0.98}]
            },
            "is_final": True,
            "speech_final": True,
        },
    ]

    mock_ws = MockWebSocket(mock_messages)
    client = DeepgramStreamingSTT(api_key="test_key_123", event_bus=bus)
    client._ws = mock_ws
    client._is_connected = True
    client._should_run = True
    client._receive_task = asyncio.create_task(client._receive_loop())

    collected_results: list[STTResult] = []

    async def collect():
        async for res in client.transcripts():
            collected_results.append(res)
            if res.is_final:
                break

    collector_task = asyncio.create_task(collect())
    await asyncio.wait_for(collector_task, timeout=1.0)

    assert len(collected_results) == 2
    assert collected_results[0].transcript == "hello"
    assert collected_results[0].is_final is False
    assert collected_results[0].confidence == 0.85

    assert collected_results[1].transcript == "hello world"
    assert collected_results[1].is_final is True
    assert collected_results[1].confidence == 0.98

    await client.disconnect()


@pytest.mark.asyncio
async def test_deepgram_health_check():
    """Verify health_check() checks API key resolution."""
    client_valid = DeepgramStreamingSTT(api_key="mock_valid_key")
    assert await client_valid.health_check() is True

    client_empty = DeepgramStreamingSTT(api_key="")
    assert await client_empty.health_check() is False
