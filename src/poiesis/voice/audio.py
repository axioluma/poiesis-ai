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


MAX_CAPTURE_QUEUE_SIZE = 50  # 50 chunks * 32 ms = 1.6s max buffer to prevent audio lag drift


class AudioCapture:
    """Captures microphone audio asynchronously and yields 16 kHz mono int16 PCM frames."""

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
        self._echo_canceller: Optional[Any] = None
        self._ptt_mode = False
        self._ptt_recording = False

    def set_ptt_mode(self, enabled: bool) -> None:
        """Enable or disable Push-to-Talk gating."""
        self._ptt_mode = enabled

    def set_ptt_recording(self, recording: bool) -> None:
        """Notify capture whether PTT talk key is currently held."""
        self._ptt_recording = recording

    def set_echo_canceller(self, canceller: Optional[Any]) -> None:
        """Register an AcousticEchoCanceller instance for acoustic bleed suppression."""
        self._echo_canceller = canceller

    def _enqueue_chunk(self, raw_bytes: bytes) -> None:
        """Enqueue frame, dropping oldest frame if buffer is full to prevent audio latency drift."""
        if not self._is_running or self._queue is None:
            return
        if self._queue.full():
            try:
                self._queue.get_nowait()
            except Exception:
                pass
        try:
            self._queue.put_nowait(raw_bytes)
        except Exception:
            pass

    def _audio_callback(
        self,
        indata: np.ndarray,
        frames: int,
        time_info: Any,
        status: sd.CallbackFlags,
    ) -> None:
        """Callback invoked by PortAudio OS thread on each input frame."""
        if not self._is_running or self._queue is None or self._loop is None or self._loop.is_closed():
            return

        # PTT Idle Gate: if PTT mode is enabled and user is not pressing talk, discard immediately
        if self._ptt_mode and not self._ptt_recording:
            return

        if status:
            logger.warning("Audio input status flag", status=str(status))

        try:
            raw_bytes = indata.tobytes()
            if self._echo_canceller is not None:
                raw_bytes = self._echo_canceller.process_mic_capture(raw_bytes)
            self._loop.call_soon_threadsafe(self._enqueue_chunk, raw_bytes)
        except (RuntimeError, Exception):
            pass

    async def start(self) -> None:
        """Open the microphone stream at 16 kHz and start capturing."""
        if self._is_running:
            return

        self._loop = asyncio.get_running_loop()
        self._queue = asyncio.Queue(maxsize=MAX_CAPTURE_QUEUE_SIZE)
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
                self._stream.abort()
                self._stream.close()
            except Exception as exc:
                logger.warning("Error closing audio input stream", error=str(exc))
            finally:
                self._stream = None

        logger.info("Audio capture stopped")

    async def stream(self) -> AsyncIterator[bytes]:
        """Async generator yielding 16 kHz mono int16 512-sample (1024-byte) PCM chunks."""
        if not self._is_running:
            await self.start()

        while self._is_running and self._queue is not None:
            try:
                chunk = await self._queue.get()
                yield chunk
            except asyncio.CancelledError:
                break

    async def read_chunk(self) -> Optional[bytes]:
        """Read a single 16 kHz audio chunk from capture queue."""
        if not self._is_running or self._queue is None:
            return None
        try:
            return await self._queue.get()
        except asyncio.CancelledError:
            return None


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
        self._reference_callback: Optional[Any] = None

    def set_reference_callback(self, callback: Optional[Any]) -> None:
        """Register a callback (e.g. AEC reference tap) invoked as chunks are sent to speakers."""
        self._reference_callback = callback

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
            # Underflow while idle is normal and expected when waiting for speech synthesis chunks
            if not (status.output_underflow and len(self._buffer) == 0):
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
            if self._reference_callback is not None:
                try:
                    self._reference_callback(chunk_to_play)
                except Exception:
                    pass
        elif len(self._buffer) > 0:
            avail = len(self._buffer) - (len(self._buffer) % (self.channels * 2))
            if avail > 0:
                chunk_to_play = bytes(self._buffer[:avail])
                del self._buffer[:avail]
                samples = np.frombuffer(chunk_to_play, dtype=DTYPE).reshape(-1, self.channels)
                outdata[:len(samples)] = samples
                outdata[len(samples):].fill(0)
                if self._reference_callback is not None:
                    try:
                        self._reference_callback(chunk_to_play)
                    except Exception:
                        pass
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

    async def play_raw_pcm(self, pcm_data: bytes) -> None:
        """
        Immediately enqueue raw PCM audio bytes to the speaker stream.
        Used for sub-50ms vocal backchannels and instant conversational cues.
        """
        if not self._is_playing:
            await self.start()
        self.reset()
        await self.write(pcm_data)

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
                self._stream.abort()
                self._stream.close()
            except Exception as exc:
                logger.warning("Error closing audio output stream", error=str(exc))
            finally:
                self._stream = None

