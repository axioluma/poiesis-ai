"""
Voice Activity Detection (VAD) using the Silero VAD ONNX model.
Detects human speech onset and offset, gates audio frames for STT streaming,
and emits SpeechStarted and SpeechEnded events to the event bus.
"""
from collections import deque
import os
from pathlib import Path
from typing import Any, AsyncIterator, List, Optional
import numpy as np
from poiesis.core.event_bus import EventBus
from poiesis.core.events import SpeechEnded, SpeechStarted
from poiesis.core.exceptions import VoiceError
from poiesis.observability.logging import get_logger

logger = get_logger("voice.vad")

DEFAULT_THRESHOLD = 0.50           # Speech probability threshold (0.0 to 1.0)
DEFAULT_SAMPLE_RATE = 16000        # 16 kHz
DEFAULT_FRAME_SIZE = 512           # 512 samples (~32 ms at 16 kHz)
DEFAULT_SILENCE_MS = 600           # 600 ms of silence to declare speech ended
PRE_SPEECH_BUFFER_CHUNKS = 10      # Buffer ~320 ms before detection to avoid cutting consonants
PROJECT_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_MODEL_PATH = PROJECT_ROOT / "models" / "silero_vad.onnx"


class SileroVAD:
    """
    Stateful Voice Activity Detector powered by Silero VAD ONNX.
    Manages speech transitions, pre-roll buffer, and event bus emissions.
    """

    def __init__(
        self,
        model_path: Optional[Path] = None,
        threshold: float = DEFAULT_THRESHOLD,
        silence_duration_ms: int = DEFAULT_SILENCE_MS,
        min_speech_ms: int = 0,
        event_bus: Optional[EventBus] = None,
        session: Optional[Any] = None,
    ) -> None:
        self.threshold = threshold
        self.silence_duration_ms = silence_duration_ms
        self.min_speech_ms = min_speech_ms
        self.event_bus = event_bus
        self.model_path = model_path
        self._session = session

        # Frame duration at 16 kHz: 512 samples / 16 samples per ms = 32 ms
        self._ms_per_chunk = int(DEFAULT_FRAME_SIZE / (DEFAULT_SAMPLE_RATE / 1000))
        self._silence_chunks_threshold = int(self.silence_duration_ms / self._ms_per_chunk)
        self._min_speech_chunks = max(1, int(self.min_speech_ms / self._ms_per_chunk)) if self.min_speech_ms > 0 else 1

        # State machine tracking
        self._is_speaking = False
        self._speech_chunk_count = 0
        self._silence_chunk_count = 0
        self._pre_buffer: deque[bytes] = deque(maxlen=PRE_SPEECH_BUFFER_CHUNKS)

        # Internal RNN state for Silero VAD (2, 1, 128) float32
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        # Silero VAD v5 requires a 64-sample context from the previous frame (total 576 samples)
        self._context = np.zeros(64, dtype=np.float32)

        if self._session is None:
            resolved_path = None
            candidates = [
                self.model_path,
                DEFAULT_MODEL_PATH,
                Path.cwd() / "models" / "silero_vad.onnx",
                Path.cwd().parent / "models" / "silero_vad.onnx",
                Path("models/silero_vad.onnx"),
            ]
            for c in candidates:
                if c is not None and c.is_file():
                    resolved_path = c
                    break

            if resolved_path:
                self._init_session(resolved_path)
            else:
                logger.warning(
                    "Silero VAD ONNX model not found, falling back to energy heuristic",
                    candidate=str(self.model_path),
                )

    def _init_session(self, path: Path) -> None:
        """Initialize onnxruntime inference session."""
        try:
            import onnxruntime as ort
            opts = ort.SessionOptions()
            opts.inter_op_num_threads = 1
            opts.intra_op_num_threads = 1
            self._session = ort.InferenceSession(str(path), sess_options=opts, providers=["CPUExecutionProvider"])
            logger.info("Silero VAD ONNX model initialized", model_path=str(path))
        except Exception as exc:
            logger.error("Failed to load Silero VAD ONNX model", error=str(exc))
            raise VoiceError(f"Failed to load Silero VAD ONNX model: {exc}") from exc

    def reset_state(self) -> None:
        """Reset internal recurrent neural network state and counters."""
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._context = np.zeros(64, dtype=np.float32)
        self._is_speaking = False
        self._speech_chunk_count = 0
        self._silence_chunk_count = 0
        self._pre_buffer.clear()

    # Convenient alias
    reset = reset_state

    def calculate_probability(self, pcm_data: bytes) -> float:
        """
        Run inference on a 512-sample int16 PCM chunk and return speech probability (0.0 - 1.0).

        Silero VAD v5 ONNX model requires 576 samples (64 context samples from previous
        chunk + 512 current samples) with shape (1, 576). Providing only 512 samples without
        the context causes the model to output near-zero probability (0.001 - 0.004) even on
        active human speech.
        """
        if self._session is None:
            # If model session not provided (e.g. lightweight fallback/mock), fallback to energy heuristic
            samples = np.frombuffer(pcm_data, dtype=np.int16)
            rms = np.sqrt(np.mean(samples.astype(np.float32) ** 2))
            return 0.8 if rms > 500 else 0.1

        # Normalize 16-bit PCM to float32 between -1.0 and 1.0
        audio_int16 = np.frombuffer(pcm_data, dtype=np.int16)
        audio_float = audio_int16.astype(np.float32) / 32768.0

        # Ensure exactly 512 samples — pad with zeros if short, truncate if long
        if len(audio_float) < DEFAULT_FRAME_SIZE:
            audio_float = np.pad(audio_float, (0, DEFAULT_FRAME_SIZE - len(audio_float)))
        elif len(audio_float) > DEFAULT_FRAME_SIZE:
            audio_float = audio_float[:DEFAULT_FRAME_SIZE]

        # Prepend 64 context samples from previous chunk -> shape (1, 576)
        input_data = np.concatenate([self._context, audio_float]).astype(np.float32)
        input_tensor = np.expand_dims(input_data, axis=0)
        sr_tensor = np.array(DEFAULT_SAMPLE_RATE, dtype=np.int64)

        inputs = {
            "input": input_tensor,
            "state": self._state,
            "sr": sr_tensor,
        }

        out, new_state = self._session.run(None, inputs)
        self._state = new_state
        self._context = audio_float[-64:].copy()
        return float(out[0][0])

    async def process_chunk(self, chunk: bytes) -> Optional[str]:
        """
        Process a single audio frame and update the VAD state machine.
        
        Returns:
            "speech_started" on transition to speaking,
            "speech_ended" on transition to silence after threshold,
            None if state did not transition.
        """
        prob = self.calculate_probability(chunk)
        transition: Optional[str] = None

        if prob >= self.threshold:
            # Active speech detected
            self._silence_chunk_count = 0
            if not self._is_speaking:
                self._speech_chunk_count += 1
                self._pre_buffer.append(chunk)
                if self._speech_chunk_count >= self._min_speech_chunks:
                    self._is_speaking = True
                    transition = "speech_started"
                    logger.info(
                        "Speech onset detected by VAD",
                        probability=round(prob, 2),
                        chunks=self._speech_chunk_count,
                    )
                    if self.event_bus:
                        await self.event_bus.publish(SpeechStarted())
            else:
                pass
        else:
            # Silence detected
            self._speech_chunk_count = 0
            if self._is_speaking:
                self._silence_chunk_count += 1
                if self._silence_chunk_count >= self._silence_chunks_threshold:
                    self._is_speaking = False
                    self._silence_chunk_count = 0
                    transition = "speech_ended"
                    logger.info("Speech offset detected by VAD", silence_ms=self.silence_duration_ms)
                    if self.event_bus:
                        await self.event_bus.publish(SpeechEnded())
            else:
                # Keep rolling pre-buffer while idle
                self._pre_buffer.append(chunk)

        return transition

    @property
    def is_speaking(self) -> bool:
        """True if speech is currently active."""
        return self._is_speaking

    def get_pre_speech_buffer(self) -> List[bytes]:
        """Retrieve pre-speech audio frames to prepend to initial STT stream."""
        return list(self._pre_buffer)
