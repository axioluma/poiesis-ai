"""
Unit tests for SileroVAD state machine, event emissions, and silence detection.
"""
import numpy as np
import pytest
from poiesis.core.event_bus import EventBus
from poiesis.core.events import SpeechEnded, SpeechStarted
from poiesis.voice.vad.silero import SileroVAD


def create_pcm_chunk(amplitude: int) -> bytes:
    """Helper to generate a 512-sample 16-bit PCM chunk with a given amplitude."""
    samples = np.full(512, amplitude, dtype=np.int16)
    return samples.tobytes()


@pytest.mark.asyncio
async def test_vad_speech_onset_and_offset_transitions():
    """Verify that VAD transitions from silence -> speaking -> silence."""
    bus = EventBus()
    started_events = []
    ended_events = []

    bus.subscribe(SpeechStarted, lambda e: started_events.append(e))
    bus.subscribe(SpeechEnded, lambda e: ended_events.append(e))

    # Configure short silence threshold for testing (e.g. 64 ms = 2 chunks)
    vad = SileroVAD(threshold=0.5, silence_duration_ms=64, event_bus=bus)

    # 1. Idle silence chunk (low amplitude)
    res = await vad.process_chunk(create_pcm_chunk(amplitude=50))
    assert res is None
    assert vad.is_speaking is False
    assert len(started_events) == 0

    # 2. Loud chunk (speech onset)
    res = await vad.process_chunk(create_pcm_chunk(amplitude=2000))
    assert res == "speech_started"
    assert vad.is_speaking is True
    assert len(started_events) == 1

    # 3. Continued speech chunk
    res = await vad.process_chunk(create_pcm_chunk(amplitude=2000))
    assert res is None
    assert vad.is_speaking is True

    # 4. First silence chunk (within threshold)
    res = await vad.process_chunk(create_pcm_chunk(amplitude=50))
    assert res is None
    assert vad.is_speaking is True  # Still considered speaking because 64ms not exceeded

    # 5. Second silence chunk (hits 64 ms silence threshold -> speech_ended)
    res = await vad.process_chunk(create_pcm_chunk(amplitude=50))
    assert res == "speech_ended"
    assert vad.is_speaking is False
    assert len(ended_events) == 1


@pytest.mark.asyncio
async def test_vad_pre_speech_buffer():
    """Verify that VAD maintains pre-speech buffer chunks to avoid clipping."""
    vad = SileroVAD(threshold=0.5)

    chunk_1 = create_pcm_chunk(10)
    chunk_2 = create_pcm_chunk(20)

    await vad.process_chunk(chunk_1)
    await vad.process_chunk(chunk_2)

    buf = vad.get_pre_speech_buffer()
    assert len(buf) == 2
    assert buf[0] == chunk_1
    assert buf[1] == chunk_2
