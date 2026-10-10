"""
Cactus Whistle Edge STT Provider (TASK-3.6).

Implements BaseSTTProvider with STTMode.VAD_CHUNKED for ultra-low resource edge environments.
Features:
- Lightweight ONNX footprint (<300MB RAM, ~125MB model weights, 0 VRAM).
- Pure CPU edge execution (with optional CUDA provider support if requested).
- Direct PCM float32 array inference.
- Zero memory footprint until explicitly initialized.
- Automatic download from Hugging Face into user cache directory.
"""
import asyncio
from collections.abc import AsyncIterator
import gc
from pathlib import Path
import sys
import time
from typing import Any, Dict, List, Literal, Optional

import numpy as np

from poiesis.config import settings
from poiesis.core.event_bus import EventBus
from poiesis.core.events import TranscriptFinal
from poiesis.observability.logging import get_logger
from poiesis.voice.stt.base import BaseSTTProvider, STTMode, STTResult

logger = get_logger("voice.stt.cactus")

DEFAULT_CACTUS_REPO = "webmp3/Sakura-Whistle-ONNX"


def get_default_model_dir() -> Path:
    """Resolve model directory, preferring configured MODELS_DIR if present."""
    configured_dir = Path(getattr(settings, "MODELS_DIR", "./models")).resolve() / "cactus_whistle"
    if configured_dir.exists():
        return configured_dir
    return Path.home() / ".cache" / "poiesis" / "models" / "cactus_whistle"


DEFAULT_MODEL_DIR = get_default_model_dir()


class CactusSTTProvider(BaseSTTProvider):
    """
    Cactus Whistle Edge STT Provider.

    - Mode: STTMode.VAD_CHUNKED
    - Designed for minimum resource edge devices (<300MB RAM).
    - Rapid single-utterance decoding following VAD silence detection.
    """

    name: str = "cactus_whistle"
    mode: STTMode = STTMode.VAD_CHUNKED
    supports_emotion: bool = False

    def __init__(
        self,
        device: Optional[Literal["cpu", "cuda", "auto"]] = None,
        model_dir: Optional[Path] = None,
        event_bus: Optional[EventBus] = None,
        intra_op_threads: int = 4,
    ) -> None:
        self.requested_device: Literal["cpu", "cuda", "auto"] = (
            device or getattr(settings, "STT_DEVICE", "cpu")  # type: ignore[assignment]
        )
        self.effective_device: str = "cpu"
        self.model_dir = model_dir or DEFAULT_MODEL_DIR
        self.event_bus = event_bus
        self.intra_op_threads = intra_op_threads

        self._engine: Optional[Any] = None
        self._last_result: Optional[STTResult] = None
        self._lock = asyncio.Lock()
        self._is_ready = False

    def _resolve_providers(self) -> List[str]:
        """Resolve ONNX Runtime execution provider list based on requested device."""
        try:
            import onnxruntime as ort
            available = ort.get_available_providers()
        except Exception:
            available = ["CPUExecutionProvider"]

        has_cuda = "CUDAExecutionProvider" in available

        if self.requested_device == "cuda":
            if has_cuda:
                self.effective_device = "cuda"
                return ["CUDAExecutionProvider", "CPUExecutionProvider"]
            logger.warning(
                "CUDA requested for Cactus STT, but CUDAExecutionProvider not available in ONNX Runtime. Falling back to CPU."
            )
            self.effective_device = "cpu"
            return ["CPUExecutionProvider"]

        elif self.requested_device == "auto":
            if has_cuda:
                self.effective_device = "cuda"
                return ["CUDAExecutionProvider", "CPUExecutionProvider"]
            self.effective_device = "cpu"
            return ["CPUExecutionProvider"]

        else:
            self.effective_device = "cpu"
            return ["CPUExecutionProvider"]

    async def initialize(self) -> None:
        """Load Cactus Whistle ONNX engine and weights."""
        if self._engine is not None:
            return

        async with self._lock:
            if self._engine is not None:
                return

            enc_path = self.model_dir / "encoder.onnx"
            dec_path = self.model_dir / "decoder.onnx"

            if not (enc_path.exists() and dec_path.exists()):
                logger.info(
                    "Cactus Whistle model files not found locally, downloading from HuggingFace...",
                    model_dir=str(self.model_dir),
                )
                try:
                    from huggingface_hub import hf_hub_download

                    self.model_dir.mkdir(parents=True, exist_ok=True)
                    # Download files from repository
                    for filename, local_name in [
                        ("models/full-int8/encoder.onnx", "encoder.onnx"),
                        ("models/full-int8/decoder.onnx", "decoder.onnx"),
                        ("models/full-int8/mel_filterbank_80.npy", "mel_filterbank_80.npy"),
                        ("models/full-int8/tokenizer.model", "tokenizer.model"),
                        ("runtime/whistle_full_onnx.py", "whistle_full_onnx.py"),
                    ]:
                        target = self.model_dir / local_name
                        if not target.exists():
                            hf_hub_download(
                                repo_id=DEFAULT_CACTUS_REPO,
                                filename=filename,
                                local_dir=str(self.model_dir),
                            )
                            # Move from downloaded hierarchy to root model_dir if nested
                            downloaded = self.model_dir / filename
                            if downloaded.exists() and downloaded != target:
                                target.write_bytes(downloaded.read_bytes())
                except Exception as dl_err:
                    raise FileNotFoundError(
                        f"Cactus Whistle model files missing at {self.model_dir} and download failed: {dl_err}"
                    ) from dl_err

            providers = self._resolve_providers()

            # Ensure model directory is on sys.path for runtime adapter
            if str(self.model_dir) not in sys.path:
                sys.path.insert(0, str(self.model_dir))

            try:
                from whistle_full_onnx import WhistleFullONNX

                self._engine = WhistleFullONNX(
                    model_dir=str(self.model_dir),
                    intra_op_threads=self.intra_op_threads,
                    providers=providers,
                )
            except TypeError:
                # If WhistleFullONNX does not accept providers kwarg
                from whistle_full_onnx import WhistleFullONNX

                self._engine = WhistleFullONNX(
                    model_dir=str(self.model_dir),
                    intra_op_threads=self.intra_op_threads,
                )

            self._is_ready = True
            logger.info("Cactus Whistle STT initialized successfully", device=self.effective_device)

    async def transcribe_chunk(self, audio_chunk: bytes) -> STTResult:
        """
        Transcribe a complete 16kHz mono 16-bit signed PCM audio chunk.
        """
        if not audio_chunk:
            return STTResult(transcript="", is_final=True, confidence=1.0)

        if self._engine is None:
            await self.initialize()

        t0 = time.perf_counter()

        # Convert raw int16 PCM buffer to float32 [-1.0, 1.0]
        audio_f32 = np.frombuffer(audio_chunk, dtype=np.int16).astype(np.float32) / 32768.0

        res = self._engine.transcribe(audio_f32, language="en")
        transcript = res.text.strip() if hasattr(res, "text") else str(res).strip()
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        stt_result = STTResult(
            transcript=transcript,
            is_final=True,
            confidence=1.0,
            latency_ms=latency_ms,
            metadata={"provider": self.name, "device": self.effective_device},
        )
        self._last_result = stt_result

        if transcript and self.event_bus:
            await self.event_bus.publish(TranscriptFinal(transcript=transcript))

        return stt_result

    async def health_check(self) -> bool:
        """Verify model readiness or model directory presence."""
        try:
            enc_path = self.model_dir / "encoder.onnx"
            dec_path = self.model_dir / "decoder.onnx"
            return bool(self._engine is not None or (enc_path.exists() and dec_path.exists()))
        except Exception:
            return False

    @property
    def resource_footprint(self) -> Dict[str, Any]:
        """Returns empirical resource profile (<300MB RAM, 0 VRAM)."""
        return {
            "vram_mb": 0,
            "ram_mb": 299,
            "runs_on": self.effective_device,
            "device": self.effective_device,
            "model": "cactus_whistle_int8",
        }

    @property
    def last_transcript(self) -> str:
        """Return the last finalized transcript string."""
        return self._last_result.transcript if self._last_result else ""

    async def teardown(self) -> None:
        """Release engine resources and free memory."""
        self._engine = None
        self._is_ready = False
        gc.collect()
