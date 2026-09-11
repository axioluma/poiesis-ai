"""
Low-level asynchronous audio capture and playback using sounddevice.
Configured for 16 kHz 16-bit mono PCM audio (Deepgram and Silero VAD standard).
Supports instant playback cancellation (< 32 ms) for barge-in interruptions.
"""
import asyncio
import queue as thread_queue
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
    """Captures microphone audio asynchronously and yields 16 kHz mono PCM frames.

    Capture strategy:
    - Opens the device at its NATIVE sample rate (typically 44100 or 48000 Hz)
      using float32 precision to avoid any bit-depth loss during resampling.
    - Uses soxr (high-quality Sinc resampler) to downsample to 16 kHz.
    - Yields exactly 512-sample (32 ms) int16 chunks to the pipeline.

    Why not open sounddevice directly at 16 kHz?
    PortAudio's built-in resampler from 44100→16000 Hz produces audio with
    incorrect spectral characteristics that Silero VAD scores as silence
    (probability ~0.002) even on a loud voice. soxr resampling produces
    perceptually correct 16 kHz audio that Silero correctly identifies as speech.
    """

    def __init__(
        self,
        sample_rate: int = DEFAULT_SAMPLE_RATE,
        channels: int = DEFAULT_CHANNELS,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
        device: Optional[int] = None,
    ) -> None:
        self.sample_rate = sample_rate      # target output rate (16000 Hz)
        self.channels = channels
        self.chunk_size = chunk_size
        self.device = device
        self._stream: Optional[sd.InputStream] = None
        self._queue: Optional[asyncio.Queue[bytes]] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._is_running = False

        # Detect the device's native sample rate for capture
        try:
            dev_info = sd.query_devices(device if device is not None else sd.default.device[0])
            self._native_rate: int = int(dev_info["default_samplerate"])
            self._native_channels: int = max(1, min(int(dev_info["max_input_channels"]), 2))
        except Exception:
            self._native_rate = 44100
            self._native_channels = 2

        # soxr resampler state — kept alive across callbacks for continuous resampling
        self._resample_buf = np.array([], dtype=np.float32)

    def _audio_callback(
        self,
        indata: np.ndarray,
        frames: int,
        time_info: Any,
        status: sd.CallbackFlags,
    ) -> None:
        """Callback invoked by PortAudio OS thread on each input frame.

        Runs in a C thread — must not touch asyncio primitives directly.
        Resamples native-rate float32 audio to 16 kHz int16 and enqueues
        512-sample chunks via call_soon_threadsafe.
        """
        if status:
            logger.warning("Audio input status flag", status=str(status))

        if not self._is_running or self._queue is None or self._loop is None:
            return

        try:
            import soxr

            # Mix to mono (float32 already, from InputStream dtype=float32)
            mono = indata[:, 0] if indata.ndim > 1 else indata.ravel()

            # Append to rolling resample buffer
            self._resample_buf = np.concatenate([self._resample_buf, mono])

            # Process in blocks of native_rate samples (1 second chunks max to keep latency low)
            # Actually, resample whatever we have whenever we have at least ~32ms of input
            min_native_samples = max(1, int(self._native_rate * 0.032))
            if len(self._resample_buf) < min_native_samples:
                return

            # Resample from native_rate → 16000 Hz
            resampled_float = soxr.resample(
                self._resample_buf.astype(np.float64),
                self._native_rate,
                self.sample_rate,
                quality="HQ",
            ).astype(np.float32)
            self._resample_buf = np.array([], dtype=np.float32)

            # Scale float [-1.0, 1.0] → int16 [-32768, 32767]
            resampled_int16 = np.clip(resampled_float * 32767, -32768, 32767).astype(np.int16)

            # Slice into 512-sample chunks and enqueue each
            offset = 0
            while offset + self.chunk_size <= len(resampled_int16):
                chunk_bytes = resampled_int16[offset : offset + self.chunk_size].tobytes()
                self._loop.call_soon_threadsafe(self._queue.put_nowait, chunk_bytes)
                offset += self.chunk_size

        except Exception as exc:
            # Never raise from a PortAudio callback — it crashes the stream
            logger.warning("Error in audio capture callback", error=str(exc))

    async def start(self) -> None:
        """Open the microphone stream at native rate and start capturing."""
        if self._is_running:
            return

        self._loop = asyncio.get_running_loop()
        self._queue = asyncio.Queue()
        self._is_running = True
        self._resample_buf = np.array([], dtype=np.float32)

        try:
            self._stream = sd.InputStream(
                samplerate=self._native_rate,   # capture at native device rate
                channels=self._native_channels,
                dtype="float32",                # float32 for accurate resampling
                blocksize=0,                    # let PortAudio choose optimal blocksize
                device=self.device,
                callback=self._audio_callback,
            )
            self._stream.start()
            logger.info(
                "Audio capture started",
                native_rate=self._native_rate,
                target_rate=self.sample_rate,
                chunk_size=self.chunk_size,
                device=self.device,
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
        """Async generator yielding 16 kHz mono int16 512-sample PCM chunks."""
        if not self._is_running:
            await self.start()

        while self._is_running and self._queue is not None:
            try:
                chunk = await self._queue.get()
                yield chunk
            except asyncio.CancelledError:
                break


class AudioPlayback:
    """Plays audio chunks to the speaker with instant cancellation for barge-in.

    Thread-safety note: _playback_callback() is invoked by PortAudio's native C OS
    thread (not the asyncio event loop). We therefore use a thread_queue.Queue
    (backed by Python's threading.Lock) for cross-thread audio delivery, rather than
    asyncio.Queue which is NOT thread-safe when called from a non-loop OS thread.
    """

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
        # Thread-safe queue: written by asyncio thread, drained by PortAudio C thread
        self._queue: thread_queue.Queue[Optional[bytes]] = thread_queue.Queue()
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
        """Callback invoked by PortAudio OS thread to fill speaker buffer.

        This runs in a native C thread — all operations must be thread-safe.
        thread_queue.Queue.get_nowait() is safe here; asyncio primitives are NOT.
        """
        if status:
            logger.warning("Audio playback status flag", status=str(status))

        # Check for immediate barge-in cancellation (< 32 ms)
        if self._stop_requested:
            self._buffer.clear()
            outdata.fill(0)
            return

        # Drain newly arrived chunks from thread-safe queue into contiguous byte buffer
        while True:
            try:
                chunk = self._queue.get_nowait()
                if chunk:
                    self._buffer.extend(chunk)
            except thread_queue.Empty:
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
        # Fresh thread-safe queue for new session
        self._queue = thread_queue.Queue()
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
        """Enqueue audio chunk for speaker playback (asyncio-thread side)."""
        if not self._is_playing or self._stop_requested:
            return
        # put_nowait is safe from the asyncio thread; queue is unbounded
        self._queue.put_nowait(audio_data)

    def stop(self) -> None:
        """
        Instant cancellation: immediately silence speaker and discard buffered audio.
        Essential for barge-in interruptions. Executes within < 32 ms.
        Safe to call from any thread.
        """
        self._stop_requested = True
        self._buffer.clear()
        # Drain thread-safe queue
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except thread_queue.Empty:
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
        has_queue = not self._queue.empty()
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

