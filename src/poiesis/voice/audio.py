"""
Low-level asynchronous audio capture and playback using sounddevice.
Configured for 16 kHz 16-bit mono PCM audio (Deepgram and Silero VAD standard).
Supports instant playback cancellation (< 32 ms) for barge-in interruptions.
"""
import asyncio
from typing import Any, AsyncIterator, Optional
import numpy as np
import sounddevice as sd
from poiesis.core.exceptions import VoiceError
from poiesis.observability.logging import get_logger

logger = get_logger("voice.audio")

# Standard audio parameters for speech AI pipelines
DEFAULT_SAMPLE_RATE = 16000  # 16 kHz
DEFAULT_CHANNELS = 1         # Mono
DEFAULT_CHUNK_SIZE = 512     # 512 samples = 32 ms per chunk (matches Silero VAD frame window)
DTYPE = "int16"              # 16-bit linear PCM


class AudioCapture:
    """Captures microphone audio asynchronously and yields PCM frames."""

    def __init__(
        self,
        sample_rate: int = DEFAULT_SAMPLE_RATE,
        channels: int = DEFAULT_CHANNELS,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
        device: Optional[int] = None,
    ) -> None:
        self.sample_rate = sample_rate
        self.channels = channels
        self.chunk_size = chunk_size
        self.device = device
        self._stream: Optional[sd.InputStream] = None
        self._queue: Optional[asyncio.Queue[bytes]] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._is_running = False

    def _audio_callback(
        self,
        indata: np.ndarray,
        frames: int,
        time_info: Any,
        status: sd.CallbackFlags,
    ) -> None:
        """Callback invoked by PortAudio thread on new input frame."""
        if status:
            logger.warning("Audio input status flag", status=str(status))

        if self._is_running and self._queue is not None and self._loop is not None:
            # indata is numpy int16 array; convert to raw bytes
            raw_bytes = indata.tobytes()
            self._loop.call_soon_threadsafe(self._queue.put_nowait, raw_bytes)

    async def start(self) -> None:
        """Open the microphone stream and start capturing."""
        if self._is_running:
            return

        self._loop = asyncio.get_running_loop()
        self._queue = asyncio.Queue()
        self._is_running = True

        try:
            self._stream = sd.InputStream(
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype=DTYPE,
                blocksize=self.chunk_size,
                device=self.device,
                callback=self._audio_callback,
            )
            self._stream.start()
            logger.info(
                "Audio capture started",
                sample_rate=self.sample_rate,
                chunk_size=self.chunk_size,
            )
        except Exception as exc:
            self._is_running = False
            logger.error("Failed to open audio input device", error=str(exc))
            raise VoiceError(f"Failed to open microphone input device: {exc}") from exc

    async def stop(self) -> None:
        """Stop microphone capture and close input stream."""
        self._is_running = False
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception as exc:
                logger.warning("Error closing audio input stream", error=str(exc))
            finally:
                self._stream = None

        logger.info("Audio capture stopped")

    async def stream(self) -> AsyncIterator[bytes]:
        """Async generator yielding captured raw audio chunks."""
        if not self._is_running:
            await self.start()

        while self._is_running and self._queue is not None:
            try:
                chunk = await self._queue.get()
                yield chunk
            except asyncio.CancelledError:
                break


class AudioPlayback:
    """Plays audio chunks to the speaker with instant cancellation for barge-in."""

    def __init__(
        self,
        sample_rate: int = DEFAULT_SAMPLE_RATE,
        channels: int = DEFAULT_CHANNELS,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
        device: Optional[int] = None,
    ) -> None:
        self.sample_rate = sample_rate
        self.channels = channels
        self.chunk_size = chunk_size
        self.device = device
        self._stream: Optional[sd.OutputStream] = None
        self._queue: Optional[asyncio.Queue[Optional[bytes]]] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._is_playing = False
        self._stop_requested = False
        self._buffer = bytearray()

    def _playback_callback(
        self,
        outdata: np.ndarray,
        frames: int,
        time_info: Any,
        status: sd.CallbackFlags,
    ) -> None:
        """Callback invoked by PortAudio thread to fill speaker buffer."""
        if status:
            logger.warning("Audio playback status flag", status=str(status))

        # Check for immediate barge-in cancellation (< 32 ms)
        if self._stop_requested:
            self._buffer.clear()
            outdata.fill(0)
            return

        # Drain newly arrived chunks from queue into contiguous byte buffer
        if self._queue is not None:
            while not self._queue.empty():
                try:
                    chunk = self._queue.get_nowait()
                    if chunk:
                        self._buffer.extend(chunk)
                except asyncio.QueueEmpty:
                    break

        expected_bytes = frames * self.channels * 2  # 2 bytes per int16 sample

        if len(self._buffer) >= expected_bytes:
            chunk_to_play = bytes(self._buffer[:expected_bytes])
            del self._buffer[:expected_bytes]
            outdata[:] = np.frombuffer(chunk_to_play, dtype=DTYPE).reshape(-1, self.channels)
        elif len(self._buffer) > 0:
            avail = len(self._buffer) - (len(self._buffer) % (self.channels * 2))
            if avail > 0:
                chunk_to_play = bytes(self._buffer[:avail])
                del self._buffer[:avail]
                samples = np.frombuffer(chunk_to_play, dtype=DTYPE).reshape(-1, self.channels)
                outdata[:len(samples)] = samples
                outdata[len(samples):].fill(0)
            else:
                outdata.fill(0)
        else:
            outdata.fill(0)

    async def start(self) -> None:
        """Initialize and open the speaker output stream."""
        if self._is_playing:
            return

        self._loop = asyncio.get_running_loop()
        self._queue = asyncio.Queue()
        self._buffer.clear()
        self._is_playing = True
        self._stop_requested = False

        try:
            self._stream = sd.OutputStream(
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype=DTYPE,
                blocksize=self.chunk_size,
                device=self.device,
                callback=self._playback_callback,
            )
            self._stream.start()
            logger.info("Audio playback stream opened", sample_rate=self.sample_rate)
        except Exception as exc:
            self._is_playing = False
            logger.error("Failed to open audio output device", error=str(exc))
            raise VoiceError(f"Failed to open speaker output device: {exc}") from exc

    async def write(self, audio_data: bytes) -> None:
        """Enqueue audio chunk for speaker playback."""
        if not self._is_playing or self._stop_requested:
            return
        if self._queue is not None:
            await self._queue.put(audio_data)

    def stop(self) -> None:
        """
        Instant cancellation: immediately silence speaker and discard buffered audio.
        Essential for barge-in interruptions. Executes within < 32 ms.
        """
        self._stop_requested = True
        self._buffer.clear()
        if self._queue is not None:
            # Drain queue immediately
            while not self._queue.empty():
                try:
                    self._queue.get_nowait()
                except asyncio.QueueEmpty:
                    break
        logger.info("Audio playback stopped immediately (barge-in)")

    def reset(self) -> None:
        """
        Reset cancellation state to re-enable audio playback for a new turn.
        """
        self._stop_requested = False

    @property
    def is_playing_audio(self) -> bool:
        """True if the speaker is currently outputting audio or has audio buffered."""
        if not self._is_playing or self._stop_requested:
            return False
        has_buffer = len(self._buffer) > 0
        has_queue = self._queue is not None and not self._queue.empty()
        return has_buffer or has_queue

    async def close(self) -> None:
        """Close speaker stream and release audio device."""
        self.stop()
        self._is_playing = False
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception as exc:
                logger.warning("Error closing audio output stream", error=str(exc))
            finally:
                self._stream = None
