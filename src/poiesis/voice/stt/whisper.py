"""
Faster-Whisper STT Provider (TASK-3.5).

Implements BaseSTTProvider with STTMode.VAD_CHUNKED using faster-whisper (CTranslate2).
Serves as the local accuracy ceiling (11.59% empirical WER) for maximum vocabulary precision.
Features:
- Configurable compute device: 'cpu' (default), 'cuda', or 'auto' (with fallback).
- Configurable compute_type: 'int8' (default), 'float16', 'int8_float16'.
- Zero memory/disk usage until explicit initialization.
- Automatic download from Hugging Face into user cache directory.
- Direct PCM float32 array streaming into CTranslate2 engine (avoiding PyAV metadata issues).
"""
import asyncio
from collections.abc import AsyncIterator
import gc
from pathlib import Path
import time
from typing import Any, Dict, Literal, Optional

import numpy as np

from poiesis.config import settings
from poiesis.core.event_bus import EventBus
from poiesis.core.events import TranscriptFinal
from poiesis.observability.logging import get_logger
from poiesis.voice.stt.base import BaseSTTProvider, STTMode, STTResult

logger = get_logger("voice.stt.whisper")

DEFAULT_WHISPER_MODEL = "deepdml/faster-whisper-large-v3-turbo-ct2"


def get_default_download_dir() -> Path:
    """Resolve model directory, preferring configured MODELS_DIR if present."""
    configured_dir = Path(getattr(settings, "MODELS_DIR", "./models")).resolve() / "whisper_turbo"
    if configured_dir.exists():
        return configured_dir
    return Path.home() / ".cache" / "poiesis" / "models" / "whisper_turbo"


DEFAULT_DOWNLOAD_DIR = get_default_download_dir()


class WhisperSTTProvider(BaseSTTProvider):
    """
    Faster-Whisper VAD-Chunked STT Provider.

    - Mode: STTMode.VAD_CHUNKED
    - Transcribes audio buffers following VAD silence detection.
    - Highest accuracy ceiling (11.59% WER across 115 test utterances).
    - Supports device selection ('cpu', 'cuda', 'auto') defaulting to 'cpu'.
    """

    name: str = "faster_whisper_turbo"
    mode: STTMode = STTMode.VAD_CHUNKED
    supports_emotion: bool = False

    def __init__(
        self,
        model_size_or_path: str = DEFAULT_WHISPER_MODEL,
        device: Optional[Literal["cpu", "cuda", "auto"]] = None,
        compute_type: Optional[str] = None,
        download_dir: Optional[Path] = None,
        event_bus: Optional[EventBus] = None,
        language: str = "en",
        beam_size: int = 1,
        cpu_threads: int = 4,
    ) -> None:
        self.model_size_or_path = model_size_or_path
        self.requested_device: Literal["cpu", "cuda", "auto"] = (
            device or getattr(settings, "STT_DEVICE", "cpu")  # type: ignore[assignment]
        )
        self.effective_device: str = "cpu"
        self.download_dir = download_dir or DEFAULT_DOWNLOAD_DIR
        self.event_bus = event_bus
        self.language = language
        self.beam_size = beam_size
        self.cpu_threads = cpu_threads

        self.compute_type = compute_type  # If None, dynamically resolved based on device
        self._model: Optional[Any] = None
        self._last_result: Optional[STTResult] = None
        self._lock = asyncio.Lock()
        self._is_ready = False

    def _resolve_device_and_compute_type(self) -> tuple[str, str]:
        """Resolve device ('cpu' vs 'cuda') and compatible compute_type."""
        import ctranslate2

        cuda_available = ctranslate2.get_cuda_device_count() > 0

        target_device = "cpu"
        if self.requested_device == "cuda":
            if cuda_available:
                target_device = "cuda"
            else:
                logger.warning(
                    "CUDA requested for Faster-Whisper, but no CUDA devices detected by CTranslate2. Falling back to CPU."
                )
                target_device = "cpu"
        elif self.requested_device == "auto":
            target_device = "cuda" if cuda_available else "cpu"
        else:
            target_device = "cpu"

        self.effective_device = target_device

        # Resolve compute_type if not explicitly passed
        if self.compute_type:
            resolved_compute_type = self.compute_type
        else:
            resolved_compute_type = "float16" if target_device == "cuda" else "int8"

        return target_device, resolved_compute_type

    async def initialize(self) -> None:
        """Load Faster-Whisper model into memory."""
        if self._model is not None:
            return

        async with self._lock:
            if self._model is not None:
                return

            try:
                from faster_whisper import WhisperModel
            except ImportError as err:
                raise RuntimeError(
                    f"Required library 'faster_whisper' missing: {err}. "
                    "Ensure faster-whisper is installed."
                ) from err

            device_str, compute_str = self._resolve_device_and_compute_type()
            self.download_dir.mkdir(parents=True, exist_ok=True)

            logger.info(
                "Initializing Faster-Whisper model...",
                model=self.model_size_or_path,
                device=device_str,
                compute_type=compute_str,
            )

            # Initialize WhisperModel (downloads from HF if not present in download_root)
            self._model = WhisperModel(
                self.model_size_or_path,
                device=device_str,
                compute_type=compute_str,
                cpu_threads=self.cpu_threads,
                download_root=str(self.download_dir),
            )
            self._is_ready = True
            logger.info("Faster-Whisper STT initialized successfully", device=device_str)

    async def transcribe_chunk(self, audio_chunk: bytes) -> STTResult:
        """
        Transcribe a complete 16kHz mono 16-bit signed PCM audio chunk.
        Feeds normalized float32 array directly to CTranslate2.
        """
        if not audio_chunk:
            return STTResult(transcript="", is_final=True, confidence=1.0)

        if self._model is None:
            await self.initialize()

        t0 = time.perf_counter()

        # Convert raw int16 PCM buffer to float32 normalized [-1.0, 1.0]
        audio_f32 = np.frombuffer(audio_chunk, dtype=np.int16).astype(np.float32) / 32768.0

        segments, info = self._model.transcribe(
            audio_f32,
            language=self.language,
            beam_size=self.beam_size,
            condition_on_previous_text=False,
        )

        transcript = " ".join(seg.text.strip() for seg in segments).strip()
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        stt_result = STTResult(
            transcript=transcript,
            is_final=True,
            confidence=1.0,
            latency_ms=latency_ms,
            metadata={
                "provider": self.name,
                "device": self.effective_device,
                "language": getattr(info, "language", self.language),
                "language_probability": getattr(info, "language_probability", 1.0),
            },
        )
        self._last_result = stt_result

        if transcript and self.event_bus:
            await self.event_bus.publish(TranscriptFinal(transcript=transcript))

        return stt_result

    async def health_check(self) -> bool:
        """Verify model readiness or download directory accessibility."""
        try:
            return bool(self._model is not None or self.download_dir.exists())
        except Exception:
            return False

    @property
    def resource_footprint(self) -> Dict[str, Any]:
        """Returns empirical resource profile."""
        is_gpu = self.effective_device == "cuda"
        return {
            "vram_mb": 1200 if is_gpu else 0,
            "ram_mb": 800 if is_gpu else 1914,
            "runs_on": self.effective_device,
            "device": self.effective_device,
            "model": "faster_whisper_turbo_int8",
        }

    @property
    def last_transcript(self) -> str:
        """Return the last finalized transcript string."""
        return self._last_result.transcript if self._last_result else ""

    async def teardown(self) -> None:
        """Release CTranslate2 model and free system memory."""
        self._model = None
        self._is_ready = False
        gc.collect()
