"""
Unit tests for DeepgramStreamingSTT client.
Mocks WebSocket transport to verify message parsing, interim results, final transcripts, and event bus emissions.
"""
import asyncio
import json
import pytest
from poiesis.core.event_bus import EventBus
from poiesis.core.events import TranscriptFinal, TranscriptPartial
from poiesis.voice.stt.deepgram import DeepgramStreamingSTT


class MockWebSocket:
    """Mock WebSocket connection simulating Deepgram streaming responses."""

    def __init__(self, incoming_messages: list[dict]) -> None:
        self._incoming = [json.dumps(msg) for msg in incoming_messages]
        self.sent_chunks: list[bytes | str] = []
        self._closed = False

    async def send(self, data: bytes | str) -> None:
        self.sent_chunks.append(data)

    async def recv(self) -> str:
        if self._incoming:
            return self._incoming.pop(0)
        # Block until cancelled once mock messages are exhausted
        while not self._closed:
            await asyncio.sleep(0.01)
        raise asyncio.CancelledError()

    async def close(self) -> None:
        self._closed = True


@pytest.mark.asyncio
async def test_stt_transcription_event_publishing():
    """Verify Deepgram responses correctly trigger TranscriptPartial and TranscriptFinal events."""
    bus = EventBus()
    partials = []
    finals = []

    bus.subscribe(TranscriptPartial, lambda e: partials.append(e.transcript))
    bus.subscribe(TranscriptFinal, lambda e: finals.append(e.transcript))

    # Mock Deepgram JSON response frames
    mock_messages = [
        # 1. Interim partial transcript
        {
            "channel": {
                "alternatives": [{"transcript": "create a"}]
            },
            "is_final": False,
        },
        # 2. Interim partial transcript
        {
            "channel": {
                "alternatives": [{"transcript": "create a task to"}]
            },
            "is_final": False,
        },
        # 3. Finalized segment transcript
        {
            "channel": {
                "alternatives": [{"transcript": "Create a task to buy milk."}]
            },
            "is_final": True,
        },
    ]

    mock_ws = MockWebSocket(mock_messages)
    client = DeepgramStreamingSTT(api_key="test_key_123", event_bus=bus)
    client._ws = mock_ws
    client._is_connected = True
    client._receive_task = asyncio.create_task(client._receive_loop())

    # Wait for the receive loop to process the mock messages
    await asyncio.sleep(0.05)

    assert partials == ["create a", "create a task to"]
    assert finals == ["Create a task to buy milk."]
    assert client.last_transcript == "Create a task to buy milk."

    await client.disconnect()


@pytest.mark.asyncio
async def test_stt_send_audio():
    """Verify send_audio forwards PCM bytes to the active WebSocket."""
    mock_ws = MockWebSocket([])
    client = DeepgramStreamingSTT(api_key="test_key_123")
    client._ws = mock_ws
    client._is_connected = True

    dummy_pcm = b"\x01\x02" * 512
    await client.send_audio(dummy_pcm)

    assert len(mock_ws.sent_chunks) == 1
    assert mock_ws.sent_chunks[0] == dummy_pcm

    await client.disconnect()
