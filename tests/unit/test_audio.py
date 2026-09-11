"""
Unit tests for AudioCapture and AudioPlayback classes.
Mocks sounddevice streams to verify asynchronous queues, buffer mechanics, and instant stop (<32ms).
"""
import asyncio
import queue as thread_queue
import numpy as np
import pytest
from poiesis.voice.audio import AudioCapture, AudioPlayback, DEFAULT_SAMPLE_RATE, DEFAULT_CHUNK_SIZE


def test_audio_capture_configuration():
    """Verify audio capture initializes with 16 kHz mono 512-sample chunking."""
    capture = AudioCapture()
    assert capture.sample_rate == DEFAULT_SAMPLE_RATE  # 16000
    assert capture.channels == 1                       # Mono
    assert capture.chunk_size == DEFAULT_CHUNK_SIZE    # 512 samples


def test_audio_playback_instant_stop():
    """Verify stop() clears queue and halts playback instantly for barge-in."""
    playback = AudioPlayback()
    playback._is_playing = True
    # AudioPlayback._queue is now a thread_queue.Queue (initialized in __init__)

    # Preload queue with mock audio chunks
    dummy_chunk = b"\x00" * 1024
    playback._queue.put_nowait(dummy_chunk)
    playback._queue.put_nowait(dummy_chunk)
    assert playback._queue.qsize() == 2

    # Simulate user barge-in
    playback.stop()

    assert playback._stop_requested is True
    assert playback._queue.qsize() == 0  # Queue drained immediately

    # Reset for next turn
    playback.reset()
    assert playback._stop_requested is False


@pytest.mark.asyncio
async def test_audio_playback_callback_zeroes_on_stop():
    """Verify PortAudio callback immediately outputs silence when stopped."""
    playback = AudioPlayback()
    playback.stop()  # _stop_requested = True

    outdata = np.ones((512, 1), dtype="int16")
    assert not np.all(outdata == 0)

    # Invoke callback
    playback._playback_callback(outdata, frames=512, time_info=None, status=None)

    # Must be completely silenced
    assert np.all(outdata == 0)


@pytest.mark.asyncio
async def test_audio_playback_continuous_buffering_arbitrary_sizes():
    """Verify AudioPlayback buffers odd-sized chunks and plays smooth continuous blocks."""
    playback = AudioPlayback()
    playback._is_playing = True
    # _queue is already a thread_queue.Queue (initialized in __init__)

    # Enqueue chunks of irregular sizes (e.g. 700 bytes and 500 bytes = 1200 bytes total)
    await playback.write(b"\x05\x00" * 350)  # 700 bytes
    await playback.write(b"\x0a\x00" * 250)  # 500 bytes

    outdata = np.zeros((512, 1), dtype="int16")

    # First callback requests 512 frames = 1024 bytes
    playback._playback_callback(outdata, frames=512, time_info=None, status=None)
    assert not np.all(outdata == 0)
    # Remaining in buffer: 1200 - 1024 = 176 bytes

    # Second callback requests 512 frames = 1024 bytes (has only 176 bytes, rest padded with 0)
    outdata2 = np.zeros((512, 1), dtype="int16")
    playback._playback_callback(outdata2, frames=512, time_info=None, status=None)
    assert not np.all(outdata2 == 0)
    # First 88 samples (176 bytes) are non-zero, rest is zero-padded
    assert np.all(outdata2[88:] == 0)


@pytest.mark.asyncio
async def test_audio_capture_callback_enqueues_bytes():
    """Verify PortAudio input callback enqueues resampled 16 kHz int16 byte chunks.

    The callback receives float32 audio at the native device rate, runs soxr
    resampling to 16 kHz, and enqueues 512-sample int16 chunks.
    We simulate 1 second of float32 audio at 44100 Hz and verify that
    512-sample (1024-byte) chunks land in the queue.
    """
    capture = AudioCapture()
    capture._is_running = True
    capture._loop = asyncio.get_running_loop()
    capture._queue = asyncio.Queue()
    capture._native_rate = 44100
    capture._native_channels = 1
    capture._resample_buf = np.array([], dtype=np.float32)

    # Simulate 1 second of float32 speech-level audio at 44100 Hz (mono)
    # Use a simple tone so soxr produces recognisable non-zero samples
    t = np.linspace(0, 1.0, 44100, endpoint=False, dtype=np.float32)
    audio_1sec = (np.sin(2 * np.pi * 440 * t) * 0.5).reshape(-1, 1)  # 440 Hz tone

    # Feed in chunks matching what PortAudio would deliver (~1024 samples each)
    chunk_size = 1024
    for start in range(0, len(audio_1sec), chunk_size):
        block = audio_1sec[start : start + chunk_size]
        capture._audio_callback(block, frames=len(block), time_info=None, status=None)

    # Allow event loop tick to process call_soon_threadsafe
    await asyncio.sleep(0.05)

    # Should have received multiple 512-sample int16 chunks
    assert not capture._queue.empty(), "No chunks enqueued — soxr resampling may have failed"
    chunk = await capture._queue.get()
    assert isinstance(chunk, bytes)
    assert len(chunk) == 512 * 2, f"Expected 1024 bytes per chunk, got {len(chunk)}"

