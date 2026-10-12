"""
Integration tests for Voice Pipeline with Laya Decision Engine and Speculation Tracking.
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from poiesis.classifier.config import LayaConfig
from poiesis.classifier.schemas import (
    ClassificationDecision,
    FillerChoice,
    IntentAction,
    RouteChoice,
    TranscriptStage,
)
from poiesis.config import settings
from poiesis.core.context import ExecutionContext
from poiesis.core.event_bus import EventBus
from poiesis.core.events import BargeIn, TranscriptFinal, TranscriptPartial
from poiesis.voice.pipeline import VoicePipeline


@pytest.fixture
def mock_audio_capture():
    capture = MagicMock()
    capture.start = AsyncMock()
    capture.stop = AsyncMock()
    return capture


@pytest.fixture
def mock_vad():
    vad = MagicMock()
    vad.is_speaking = False
    return vad


@pytest.fixture
def mock_stt():
    stt = MagicMock()
    stt.connect = AsyncMock()
    stt.disconnect = AsyncMock()
    return stt


@pytest.fixture
def mock_playback():
    playback = MagicMock()
    playback.start = AsyncMock()
    playback.close = AsyncMock()
    playback.stop = MagicMock()
    playback.reset = MagicMock()
    playback.is_playing_audio = False
    playback.write = AsyncMock()
    return playback


@pytest.fixture
def mock_tts():
    tts = MagicMock()

    async def _stream_synth(text, **kwargs):
        yield b"chunk_1"

    tts.stream_synthesize = _stream_synth
    return tts


@pytest.mark.asyncio
async def test_fast_interrupt_triggers_barge_in(
    mock_audio_capture, mock_vad, mock_stt, mock_playback, mock_tts
):
    event_bus = EventBus()
    barge_in_fired = asyncio.Event()

    async def on_barge_in(event):
        barge_in_fired.set()

    event_bus.subscribe(BargeIn, on_barge_in)

    pipeline = VoicePipeline(
        capture=mock_audio_capture,
        vad=mock_vad,
        stt=mock_stt,
        playback=mock_playback,
        tts=mock_tts,
        event_bus=event_bus,
    )

    # Simulate active TTS playback
    pipeline._is_speaking_tts = True
    mock_playback.is_playing_audio = True

    # Emit partial transcript with exact interrupt
    await event_bus.publish(TranscriptPartial(transcript="stop"))

    await asyncio.sleep(0.05)
    assert barge_in_fired.is_set()
    assert mock_playback.stop.called
    assert pipeline._is_speaking_tts is False


@pytest.mark.asyncio
async def test_direct_execution_bypasses_llm(
    mock_audio_capture, mock_vad, mock_stt, mock_playback, mock_tts
):
    event_bus = EventBus()
    llm_called = False

    async def mock_handler(text, ctx):
        nonlocal llm_called
        llm_called = True
        yield "Response"

    pipeline = VoicePipeline(
        capture=mock_audio_capture,
        vad=mock_vad,
        stt=mock_stt,
        playback=mock_playback,
        tts=mock_tts,
        event_bus=event_bus,
        message_handler=mock_handler,
    )

    # Enable Laya Router
    with patch.object(settings, "ENABLE_LAYA_ROUTER", True):
        with patch.object(
            pipeline._laya_adapter,
            "decide",
            AsyncMock(
                return_value=ClassificationDecision(
                    turn_id="turn_direct_1",
                    transcript_revision=0,
                    stage=TranscriptStage.FINAL,
                    route=RouteChoice.LOCAL_SYSTEM,
                    route_confidence=0.98,
                    action=IntentAction.MUTE_AUDIO,
                    action_confidence=0.98,
                    is_safe_direct_execution=True,
                    entropy=0.05,
                    filler_action=FillerChoice.NONE,
                    speculative=False,
                    latency_ms=10.0,
                )
            ),
        ):
            await event_bus.publish(TranscriptFinal(transcript="mute the sound"))
            # Allow turn processing
            await asyncio.sleep(0.1)

            assert llm_called is False, "Direct execution should bypass LLM handler completely"


@pytest.mark.asyncio
async def test_low_confidence_falls_back_to_llm(
    mock_audio_capture, mock_vad, mock_stt, mock_playback, mock_tts
):
    event_bus = EventBus()
    llm_called = False

    async def mock_handler(text, ctx):
        nonlocal llm_called
        llm_called = True
        yield "Here is the answer."

    pipeline = VoicePipeline(
        capture=mock_audio_capture,
        vad=mock_vad,
        stt=mock_stt,
        playback=mock_playback,
        tts=mock_tts,
        event_bus=event_bus,
        message_handler=mock_handler,
    )

    with patch.object(settings, "ENABLE_LAYA_ROUTER", True):
        with patch.object(
            pipeline._laya_adapter,
            "decide",
            AsyncMock(
                return_value=ClassificationDecision(
                    turn_id="turn_llm_1",
                    transcript_revision=0,
                    stage=TranscriptStage.FINAL,
                    route=RouteChoice.KAIRO_FALLBACK,
                    route_confidence=0.60,
                    action=IntentAction.GENERAL,
                    action_confidence=0.60,
                    is_safe_direct_execution=False,
                    entropy=0.85,
                    filler_action=FillerChoice.NONE,
                    speculative=False,
                    latency_ms=15.0,
                )
            ),
        ):
            await event_bus.publish(TranscriptFinal(transcript="what is quantum computing?"))
            await asyncio.sleep(0.1)

            assert llm_called is True, "Low confidence decisions must cascade to LLM"
