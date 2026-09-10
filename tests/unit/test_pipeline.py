"""
Unit tests for VoicePipeline end-to-end coordination.
Tests streaming token chunking, sentence synthesis, event bus wiring, and barge-in cancellation.
"""
import asyncio
from typing import AsyncIterator
import pytest
from poiesis.core.context import ExecutionContext
from poiesis.core.event_bus import EventBus
from poiesis.core.events import BargeIn, SpeechStarted, TranscriptFinal
from poiesis.voice.audio import AudioCapture, AudioPlayback
from poiesis.voice.pipeline import VoicePipeline
from poiesis.voice.stt.deepgram import DeepgramStreamingSTT
from poiesis.voice.tts.base import BaseTTSProvider
from poiesis.voice.vad.silero import SileroVAD


class MockTTSProvider(BaseTTSProvider):
    """Mock TTS yielding mock audio frames."""

    def __init__(self) -> None:
        self.synthesized_sentences: list[str] = []

    async def synthesize(self, text: str, voice_id=None) -> bytes:
        return b"\x01\x02" * 256

    async def stream_synthesize(self, text: str, voice_id=None, context=None) -> AsyncIterator[bytes]:
        self.synthesized_sentences.append(text)
        yield b"\x01\x02" * 256


@pytest.mark.asyncio
async def test_pipeline_sentence_chunking_and_synthesis():
    """Verify LLM stream is chunked by sentence boundaries for immediate TTS."""
    bus = EventBus()
    tts = MockTTSProvider()
    playback = AudioPlayback()
    capture = AudioCapture()
    vad = SileroVAD()
    stt = DeepgramStreamingSTT(api_key="mock")

    async def mock_message_handler(text: str, ctx: ExecutionContext) -> AsyncIterator[str]:
        # Simulate LLM streaming multiple sentences with punctuation
        tokens = ["Sure, ", "I can ", "do that. ", "Creating ", "your task ", "now!"]
        for t in tokens:
            yield t

    pipeline = VoicePipeline(
        capture=capture,
        vad=vad,
        stt=stt,
        playback=playback,
        tts=tts,
        event_bus=bus,
        message_handler=mock_message_handler,
    )

    # Trigger turn by publishing final transcript
    await bus.publish(TranscriptFinal(transcript="Create task"))

    # Allow async turn task to complete
    await asyncio.sleep(0.05)

    # Verify TTS synthesized in 2 distinct sentence chunks
    assert len(tts.synthesized_sentences) == 2
    assert "do that." in tts.synthesized_sentences[0]
    assert "now!" in tts.synthesized_sentences[1]


@pytest.mark.asyncio
async def test_pipeline_barge_in_stops_playback_and_cancels_context():
    """Verify user speaking onset triggers barge-in event, stops speaker, and cancels turn."""
    bus = EventBus()
    tts = MockTTSProvider()
    playback = AudioPlayback()
    capture = AudioCapture()
    vad = SileroVAD()
    stt = DeepgramStreamingSTT(api_key="mock")

    barge_in_events = []
    bus.subscribe(BargeIn, lambda e: barge_in_events.append(e))

    pipeline = VoicePipeline(
        capture=capture,
        vad=vad,
        stt=stt,
        playback=playback,
        tts=tts,
        event_bus=bus,
    )

    # Set active playback state
    pipeline._is_speaking_tts = True
    ctx = ExecutionContext()
    pipeline._active_context = ctx

    # User speaks while assistant is speaking -> SpeechStarted
    await bus.publish(SpeechStarted())

    assert len(barge_in_events) == 1
    assert pipeline._is_speaking_tts is False
    assert ctx.cancellation_token.is_cancelled is True
