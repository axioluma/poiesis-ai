"""
Acoustic Echo Cancellation (AEC) for Hands-Free Laptop Speaker Use (TASK-7.6).
Subtracts speaker playback audio (reference) from microphone input (capture)
to prevent the assistant from hearing its own voice and triggering false barge-in.
"""
from collections import deque
import threading
import time
from typing import Optional
import numpy as np

from poiesis.observability.logging import get_logger

logger = get_logger("voice.aec")


class AcousticEchoCanceller:
    """
    Acoustic Echo Canceller (AEC).
    Subtracts speaker playback reference from microphone capture.
    Supports webrtc-audio-processing if available, with a resilient
    NumPy-based Normalized Least Mean Squares (NLMS) / spectral gating fallback.
    """

    def __init__(
        self,
        sample_rate: int = 16000,
        enabled: bool = True,
        filter_length: int = 512,
        step_size: float = 0.25,
    ) -> None:
        self.sample_rate = sample_rate
        self.enabled = enabled
        self.filter_length = filter_length
        self.step_size = step_size

        self._has_webrtc = False
        self._webrtc_processor = None

        self._lock = threading.Lock()
        self._last_playback_time: float = 0.0

        # Try initializing webrtc_audio_processing if available
        try:
            import webrtc_audio_processing  # type: ignore

            self._webrtc_processor = webrtc_audio_processing.AudioProcessor(
                enable_aec=True,
                enable_ns=True,
                enable_agc=True,
                sample_rate=sample_rate,
            )
            self._has_webrtc = True
            logger.info("WebRTC AEC processor initialized successfully", sample_rate=sample_rate)
        except Exception:
            self._has_webrtc = False
            logger.info("webrtc-audio-processing not available; using native NLMS adaptive filter fallback", sample_rate=sample_rate)

        # Fallback NLMS filter state
        # 1-second circular reference buffer (16000 samples @ 16kHz)
        self._ref_buffer_size = sample_rate
        self._ref_buffer = np.zeros(self._ref_buffer_size, dtype=np.float32)
        self._ref_write_pos = 0

        # Adaptive filter weights
        self._weights = np.zeros(self.filter_length, dtype=np.float32)
        # History of reference samples matching filter length
        self._x_history = np.zeros(self.filter_length, dtype=np.float32)

    def feed_playback_reference(self, playback_chunk: bytes) -> None:
        """
        Feed speaker playback chunk (reference stream).
        Invoked as audio chunks are handed to physical output speakers.
        """
        if not self.enabled or not playback_chunk:
            return

        with self._lock:
            self._last_playback_time = time.perf_counter()

            if self._has_webrtc and self._webrtc_processor is not None:
                try:
                    self._webrtc_processor.process_reverse_stream(playback_chunk)
                    return
                except Exception as exc:
                    logger.debug("WebRTC reverse stream failed, falling back to NLMS", error=str(exc))

            # Ingest into fallback reference buffer
            samples = np.frombuffer(playback_chunk, dtype=np.int16).astype(np.float32) / 32768.0
            n = len(samples)
            if n == 0:
                return

            if self._ref_write_pos + n <= self._ref_buffer_size:
                self._ref_buffer[self._ref_write_pos : self._ref_write_pos + n] = samples
                self._ref_write_pos = (self._ref_write_pos + n) % self._ref_buffer_size
            else:
                part1 = self._ref_buffer_size - self._ref_write_pos
                part2 = n - part1
                self._ref_buffer[self._ref_write_pos :] = samples[:part1]
                self._ref_buffer[:part2] = samples[part1:]
                self._ref_write_pos = part2

    def process_mic_capture(self, mic_chunk: bytes) -> bytes:
        """
        Filter acoustic echo from microphone capture chunk.
        Returns cleaned 16-bit PCM bytes.
        """
        if not self.enabled or not mic_chunk:
            return mic_chunk

        with self._lock:
            # If playback has been idle for > 250ms, bypass filtering to save CPU and preserve raw input
            if time.perf_counter() - self._last_playback_time > 0.25:
                return mic_chunk

            if self._has_webrtc and self._webrtc_processor is not None:
                try:
                    return bytes(self._webrtc_processor.process_stream(mic_chunk))
                except Exception as exc:
                    logger.debug("WebRTC forward stream failed", error=str(exc))

            # NLMS adaptive filter processing
            mic_samples = np.frombuffer(mic_chunk, dtype=np.int16).astype(np.float32) / 32768.0
            chunk_len = len(mic_samples)
            if chunk_len == 0:
                return mic_chunk

            # Pull latest matching reference block from circular buffer
            read_pos = (self._ref_write_pos - chunk_len) % self._ref_buffer_size
            if read_pos + chunk_len <= self._ref_buffer_size:
                ref_chunk = self._ref_buffer[read_pos : read_pos + chunk_len]
            else:
                p1 = self._ref_buffer_size - read_pos
                p2 = chunk_len - p1
                ref_chunk = np.concatenate([self._ref_buffer[read_pos:], self._ref_buffer[:p2]])

            cleaned = np.zeros(chunk_len, dtype=np.float32)
            eps = 1e-6

            # Block-level energy analysis for robust echo suppression and double-talk detection
            ref_rms = float(np.sqrt(np.mean(ref_chunk**2)))
            mic_rms = float(np.sqrt(np.mean(mic_samples**2)))
            is_speaker_active = ref_rms > 0.015

            # Sample-by-sample NLMS filtering
            for i in range(chunk_len):
                # Shift reference history
                self._x_history[1:] = self._x_history[:-1]
                self._x_history[0] = ref_chunk[i]

                # Estimated echo
                d_hat = float(np.dot(self._weights, self._x_history))
                # Error (desired mic signal minus echo estimate)
                e = mic_samples[i] - d_hat

                # Update weights
                norm = float(np.dot(self._x_history, self._x_history)) + eps
                self._weights += (self.step_size / norm) * e * self._x_history

                cleaned[i] = e

            # Block-level gating: If speaker is actively playing and mic is dominated by echo (not double-talk),
            # aggressively suppress residual bleed so Silero VAD does not falsely trigger.
            if is_speaker_active:
                if mic_rms < (ref_rms * 1.8):
                    # Speaker bleed without double-talk: heavily suppress to avoid VAD false alarm
                    cleaned *= 0.05
                else:
                    # User is actively speaking over the assistant (double-talk detected)
                    cleaned *= 0.90

            # Clip and convert back to int16 PCM
            cleaned_int16 = np.clip(cleaned * 32768.0, -32768.0, 32767.0).astype(np.int16)
            return cleaned_int16.tobytes()

    @property
    def is_playback_active(self) -> bool:
        """True if speaker reference chunks have been ingested recently (< 250ms)."""
        with self._lock:
            return (time.perf_counter() - self._last_playback_time) <= 0.25

    def reset(self) -> None:
        """Reset internal filter states and circular reference buffer."""
        with self._lock:
            self._ref_buffer.fill(0)
            self._ref_write_pos = 0
            self._weights.fill(0)
            self._x_history.fill(0)
            self._last_playback_time = 0.0
