"""
SenseVoice-Small STT Provider (TASK-3.4).

Implements BaseSTTProvider with STTMode.VAD_CHUNKED using SenseVoice-Small via sherpa-onnx.
Features:
- Non-autoregressive single-pass forward inference (~200ms CPU latency).
- Native acoustic emotion detection (happy, sad, angry, surprised, neutral).
- Supports device selection: 'cpu' (default), 'cuda', or 'auto' (with fallback).
- Supports model precision: 'int8' or 'float32'.
- Zero RAM/disk usage until explicit initialization.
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

logger = get_logger("voice.stt.sensevoice")

DEFAULT_SENSEVOICE_REPO = "csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"


def get_default_model_dir() -> Path:
    """Resolve model directory, preferring configured MODELS_DIR if present."""
    configured_dir = Path(getattr(settings, "MODELS_DIR", "./models")).resolve() / "sensevoice_small"
    if configured_dir.exists():
        return configured_dir
    return (
        Path.home()
        / ".cache"
        / "poiesis"
        / "models"
        / "sensevoice_small"
        / "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"
    )


DEFAULT_MODEL_DIR = get_default_model_dir()


def normalize_emotion(raw_emotion: str) -> Optional[str]:
    """
    Map SenseVoice raw emotion tags to standardized Poiesis emotion strings:
    'happy' | 'sad' | 'angry' | 'surprised' | 'neutral'
    """
    if not raw_emotion:
        return None
    raw = raw_emotion.upper().strip()
    if "HAPPY" in raw:
        return "happy"
    elif "SAD" in raw:
        return "sad"
    elif "ANGRY" in raw:
        return "angry"
    elif "SURPRISED" in raw:
        return "surprised"
    elif "NEUTRAL" in raw:
        return "neutral"
    return None


class SenseVoiceSTTProvider(BaseSTTProvider):
    """
    SenseVoice-Small VAD-Chunked STT & Emotion Provider.

    - Mode: STTMode.VAD_CHUNKED
    - Transcribes audio buffers following VAD silence detection.
    - Extracts native emotion tokens for empathetic agent adaptation.
    - Configurable device ('cpu', 'cuda', 'auto') defaulting to 'cpu'.
    """

    name: str = "sensevoice_small"
    mode: STTMode = STTMode.VAD_CHUNKED
    supports_emotion: bool = True

    def __init__(
        self,
        device: Optional[Literal["cpu", "cuda", "auto"]] = None,
        model_type: Literal["int8", "float32"] = "float32",
        model_dir: Optional[Path] = None,
        event_bus: Optional[EventBus] = None,
        language: str = "auto",
        num_threads: int = 4,
        use_itn: bool = True,
    ) -> None:
        self.requested_device: Literal["cpu", "cuda", "auto"] = (
            device or getattr(settings, "STT_DEVICE", "cpu")  # type: ignore[assignment]
        )
        self.effective_device: str = "cpu"
        self.model_type = model_type
        self.model_dir = model_dir or DEFAULT_MODEL_DIR
        self.event_bus = event_bus
        self.language = language
        self.num_threads = num_threads
        self.use_itn = use_itn

        self._recognizer: Optional[Any] = None
        self._last_result: Optional[STTResult] = None
        self._lock = asyncio.Lock()
        self._is_ready = False

    def _resolve_provider_str(self) -> str:
        """Resolve sherpa-onnx execution provider string based on device choice."""
        try:
            import onnxruntime as ort
            available = ort.get_available_providers()
        except Exception:
            available = ["CPUExecutionProvider"]

        has_cuda = "CUDAExecutionProvider" in available

        if self.requested_device == "cuda":
            if has_cuda:
                self.effective_device = "cuda"
                return "cuda"
            logger.warning(
                "CUDA requested for SenseVoice STT, but CUDAExecutionProvider not available. Falling back to CPU."
            )
            self.effective_device = "cpu"
            return "cpu"

        elif self.requested_device == "auto":
            if has_cuda:
                self.effective_device = "cuda"
                return "cuda"
            self.effective_device = "cpu"
            return "cpu"

        else:
            self.effective_device = "cpu"
            return "cpu"

    async def initialize(self) -> None:
        """Load SenseVoice recognizer using sherpa-onnx."""
        if self._recognizer is not None:
            return

        async with self._lock:
            if self._recognizer is not None:
                return

            try:
                import sherpa_onnx
            except ImportError as err:
                raise RuntimeError(
                    f"Required library 'sherpa_onnx' missing: {err}. "
                    "Ensure sherpa-onnx is installed."
                ) from err

            tokens_path = self.model_dir / "tokens.txt"
            model_file = "model.int8.onnx" if self.model_type == "int8" else "model.onnx"
            model_path = self.model_dir / model_file

            if not (tokens_path.exists() and model_path.exists()):
                logger.info(
                    "SenseVoice model files not found locally, attempting download...",
                    model_dir=str(self.model_dir),
                )
                try:
                    from huggingface_hub import hf_hub_download

                    self.model_dir.mkdir(parents=True, exist_ok=True)
                    for filename in ["tokens.txt", model_file]:
                        target = self.model_dir / filename
                        if not target.exists():
                            hf_hub_download(
                                repo_id=DEFAULT_SENSEVOICE_REPO,
                                filename=filename,
                                local_dir=str(self.model_dir),
                            )
                except Exception as dl_err:
                    raise FileNotFoundError(
                        f"SenseVoice model files missing at {self.model_dir} and download failed: {dl_err}"
                    ) from dl_err

            provider_str = self._resolve_provider_str()

            self._recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
                model=str(model_path),
                tokens=str(tokens_path),
                num_threads=self.num_threads,
                use_itn=self.use_itn,
                language=self.language,
                provider=provider_str,
            )
            self._is_ready = True
            logger.info(
                "SenseVoice STT initialized successfully",
                device=self.effective_device,
                model_type=self.model_type,
            )

    async def transcribe_chunk(self, audio_chunk: bytes) -> STTResult:
        """
        Transcribe a complete 16kHz mono 16-bit signed PCM audio chunk.
        Extracts transcript and acoustic emotion tags.
        """
        if not audio_chunk:
            return STTResult(transcript="", is_final=True, confidence=1.0)

        if self._recognizer is None:
            await self.initialize()

        t0 = time.perf_counter()

        # Convert raw int16 PCM buffer to float32 normalized [-1.0, 1.0]
        audio_np = np.frombuffer(audio_chunk, dtype=np.int16).astype(np.float32) / 32768.0

        stream = self._recognizer.create_stream()
        stream.accept_waveform(16000, audio_np)
        self._recognizer.decode_stream(stream)
        res = stream.result

        transcript = (res.text or "").strip()
        raw_emotion = getattr(res, "emotion", "") or ""
        detected_emotion = normalize_emotion(raw_emotion)

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        stt_result = STTResult(
            transcript=transcript,
            is_final=True,
            confidence=1.0,
            emotion=detected_emotion,
            emotion_confidence=0.9 if detected_emotion else None,
            latency_ms=latency_ms,
            metadata={
                "provider": self.name,
                "raw_emotion": raw_emotion,
                "device": self.effective_device,
                "model_type": self.model_type,
            },
        )
        self._last_result = stt_result

        if transcript and self.event_bus:
            await self.event_bus.publish(TranscriptFinal(transcript=transcript))

        return stt_result

    async def health_check(self) -> bool:
        """Verify model files or loaded recognizer readiness."""
        try:
            tokens_path = self.model_dir / "tokens.txt"
            model_file = "model.int8.onnx" if self.model_type == "int8" else "model.onnx"
            model_path = self.model_dir / model_file
            return bool(
                self._recognizer is not None
                or (tokens_path.exists() and model_path.exists())
            )
        except Exception:
            return False

    @property
    def resource_footprint(self) -> Dict[str, Any]:
        """Returns empirical resource profile."""
        is_gpu = self.effective_device == "cuda"
        return {
            "vram_mb": 600 if is_gpu else 0,
            "ram_mb": 400 if is_gpu else 1431,
            "runs_on": self.effective_device,
            "device": self.effective_device,
            "model": f"sensevoice_small_{self.model_type}",
            "supports_emotion": True,
        }

    @property
    def last_transcript(self) -> str:
        """Return the last finalized transcript string."""
        return self._last_result.transcript if self._last_result else ""

    async def teardown(self) -> None:
        """Release recognizer resources and invoke garbage collection."""
        self._recognizer = None
        self._is_ready = False
        gc.collect()
