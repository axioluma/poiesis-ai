"""
Integration tests for Voice Pipeline (TASK-050).
Verifies:
1. Mock STT transcript ingestion triggers agent processing and streams synthesized audio through TTS.
2. Barge-in onset silences active playback and cancels generation context.
3. Multi-sentence streaming chunking produces sequential speech output.
"""
import asyncio
from typing import AsyncIterator
import pytest

from poiesis.core.context import ExecutionContext
from poiesis.core.event_bus import EventBus
from poiesis.core.events import BargeIn, SpeechStarted, TranscriptFinal, TTSFinished, TTSStarted
from poiesis.core.message import Message, Role
from poiesis.voice.pipeline import VoicePipeline
from poiesis.voice.stt.deepgram import DeepgramStreamingSTT
from poiesis.voice.vad.silero import SileroVAD
from tests.integration.conftest import MockAudioCapture, MockAudioPlayback, MockIntegrationTTS


@pytest.mark.asyncio
async def test_voice_pipeline_transcript_to_tts_flow():
    """
    Criterion: Mock STT, send a transcript, verify TTS is called with a response.
    """
    event_bus = EventBus()
    tts = MockIntegrationTTS()
    playback = MockAudioPlayback()
    capture = MockAudioCapture()
    vad = SileroVAD(event_bus=event_bus)
    stt = DeepgramStreamingSTT(event_bus=event_bus, api_key="test-key")

    tts_started_events = []
    tts_finished_events = []
    event_bus.subscribe(TTSStarted, lambda e: tts_started_events.append(e))
    event_bus.subscribe(TTSFinished, lambda e: tts_finished_events.append(e))

    async def mock_message_handler(user_text: str, ctx: ExecutionContext) -> AsyncIterator[str]:
        assert "hello assistant" in user_text.lower()
        yield "Hello! I am ready to help you today."

    pipeline = VoicePipeline(
        capture=capture,
        vad=vad,
        stt=stt,
        playback=playback,
        tts=tts,
        event_bus=event_bus,
        message_handler=mock_message_handler,
    )

    # Ingest finalized transcript as if STT recognized user utterance
    await event_bus.publish(TranscriptFinal(transcript="Hello assistant"))

    # Wait for turn processing and audio playback to complete
    await asyncio.sleep(0.1)

    # Verify TTS was called with the agent response
    assert len(tts.synthesized_chunks) > 0
    full_speech = " ".join(tts.synthesized_chunks)
    assert "Hello! I am ready to help you today." in full_speech
    assert len(tts_started_events) >= 1
    assert len(playback.played_frames) > 0


@pytest.mark.asyncio
async def test_voice_pipeline_sentence_streaming_synthesis():
    """
    Verify streaming responses are chunked by sentence boundaries for immediate TTS synthesis.
    """
    event_bus = EventBus()
    tts = MockIntegrationTTS()
    playback = MockAudioPlayback()
    capture = MockAudioCapture()
    vad = SileroVAD(event_bus=event_bus)
    stt = DeepgramStreamingSTT(event_bus=event_bus, api_key="test-key")

    async def mock_streaming_handler(user_text: str, ctx: ExecutionContext) -> AsyncIterator[str]:
        tokens = [
            "I checked your schedule. ",
            "You have a meeting with Sarah at 2 PM. ",
            "After that, you are completely free.",
        ]
        for token in tokens:
            yield token

    pipeline = VoicePipeline(
        capture=capture,
        vad=vad,
        stt=stt,
        playback=playback,
        tts=tts,
        event_bus=event_bus,
        message_handler=mock_streaming_handler,
    )

    await event_bus.publish(TranscriptFinal(transcript="What's my schedule?"))
    await asyncio.sleep(0.15)

    # Verify that synthesis was invoked across distinct sentence boundaries
    assert len(tts.synthesized_chunks) >= 3
    assert any("meeting with Sarah" in c for c in tts.synthesized_chunks)
    assert any("completely free" in c for c in tts.synthesized_chunks)


@pytest.mark.asyncio
async def test_voice_pipeline_barge_in_stops_playback_and_cancels_turn():
    """
    Verify user speech onset during assistant speaking triggers barge-in:
    stops audio playback and flags cancellation on the active context.
    """
    event_bus = EventBus()
    tts = MockIntegrationTTS()
    playback = MockAudioPlayback()
    capture = MockAudioCapture()
    vad = SileroVAD(event_bus=event_bus)
    stt = DeepgramStreamingSTT(event_bus=event_bus, api_key="test-key")

    barge_in_events = []
    event_bus.subscribe(BargeIn, lambda e: barge_in_events.append(e))

    pipeline = VoicePipeline(
        capture=capture,
        vad=vad,
        stt=stt,
        playback=playback,
        tts=tts,
        event_bus=event_bus,
        enable_barge_in=True,
    )

    # Simulate active speaking
    playback.is_playing_audio = True
    pipeline._is_speaking_tts = True
    ctx = ExecutionContext()
    pipeline._active_context = ctx

    # User speaks while assistant is speaking
    await event_bus.publish(SpeechStarted())
    await asyncio.sleep(0.02)

    assert len(barge_in_events) == 1
    assert playback.is_playing_audio is False
    assert pipeline._is_speaking_tts is False
    assert ctx.cancellation_token.is_cancelled is True
