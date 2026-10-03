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


@pytest.mark.asyncio
async def test_stt_keepalive_sends_ping():
    """Verify the keepalive loop sends a KeepAlive JSON message on schedule."""
    import json
    from poiesis.voice.stt.deepgram import KEEPALIVE_INTERVAL_S

    sent_messages: list[str] = []

    class PingTrackingWebSocket(MockWebSocket):
        async def send(self, data: bytes | str) -> None:
            sent_messages.append(data if isinstance(data, str) else data.decode())

    mock_ws = PingTrackingWebSocket([])
    client = DeepgramStreamingSTT(api_key="test_key_123")
    client._ws = mock_ws
    client._is_connected = True

    # Run keepalive loop for just over one interval then cancel
    task = asyncio.create_task(client._keepalive_loop())
    await asyncio.sleep(KEEPALIVE_INTERVAL_S + 0.1)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass

    # At least one KeepAlive ping must have been sent
    assert any(
        json.loads(m).get("type") == "KeepAlive"
        for m in sent_messages
    ), f"No KeepAlive sent. Messages: {sent_messages}"


@pytest.mark.asyncio
async def test_stt_reconnect_not_stampeded():
    """Verify send_audio does not spawn a second reconnect when one is already running."""
    reconnect_calls = 0

    client = DeepgramStreamingSTT(api_key="test_key_123")
    client._is_connected = False
    client._should_run = True
    client._is_reconnecting = True  # Simulate: reconnect already in progress

    original_reconnect = client._reconnect

    async def counting_reconnect():
        nonlocal reconnect_calls
        reconnect_calls += 1
        await original_reconnect()

    client._reconnect = counting_reconnect

    # Even with 10 rapid audio calls while reconnecting, no new reconnect should spawn
    dummy_pcm = b"\x00" * 1024
    for _ in range(10):
        await client.send_audio(dummy_pcm)

    await asyncio.sleep(0.05)
    assert reconnect_calls == 0, f"Expected 0 reconnect calls, got {reconnect_calls}"


@pytest.mark.asyncio
async def test_stt_finalize_sends_finalize_type():
    """Verify finalize() sends a Finalize message to flush Deepgram buffers."""
    import json

    sent_messages: list[str] = []

    class FinalizeTrackingWebSocket(MockWebSocket):
        async def send(self, data: bytes | str) -> None:
            sent_messages.append(data if isinstance(data, str) else data.decode())

    mock_ws = FinalizeTrackingWebSocket([])
    client = DeepgramStreamingSTT(api_key="test_key_123")
    client._ws = mock_ws
    client._is_connected = True

    await client.finalize()

    assert any(
        json.loads(m).get("type") == "Finalize"
        for m in sent_messages
    ), f"No Finalize sent. Messages: {sent_messages}"


def test_stt_keyword_boosting_url():
    """Verify DeepgramStreamingSTT incorporates keyword boosting into WS URL."""
    from poiesis.voice.stt.deepgram import build_deepgram_ws_url

    url = build_deepgram_ws_url(keywords=["Kooki:2", "Kairo:2", "Poiesis:2"])
    assert "keywords=Kooki%3A2" in url or "keywords=Kooki:2" in url
    assert "keywords=Kairo%3A2" in url or "keywords=Kairo:2" in url

    client = DeepgramStreamingSTT(api_key="test_key", keywords=["Kooki:3"])
    assert "keywords=Kooki%3A3" in client.ws_url or "keywords=Kooki:3" in client.ws_url


