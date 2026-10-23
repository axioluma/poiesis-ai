"""
Kokoro-82M TTS implementation of BaseTTSProvider.
Local primary offline TTS engine running on ONNX with sub-50ms TTFA capability.
Produces 16 kHz 16-bit linear PCM mono audio compatible with AudioPlayback.
"""
import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
import time
from typing import Optional

import numpy as np

from poiesis.config import settings
from poiesis.core.context import ExecutionContext
from poiesis.core.exceptions import OperationCancelled, VoiceError
from poiesis.observability.logging import get_logger
from poiesis.voice.tts.base import AudioChunk, BaseTTSProvider

logger = get_logger("voice.tts.kokoro")

DEFAULT_MODEL_REPO = "fastrtc/kokoro-onnx"
DEFAULT_MODEL_FILENAME = "kokoro-v1.0.onnx"
DEFAULT_VOICES_FILENAME = "voices-v1.0.bin"
DEFAULT_VOICE = "af_sarah"
KOKORO_NATIVE_SAMPLE_RATE = 24000
TARGET_SAMPLE_RATE = 16000
CHUNK_BYTES = 1024  # 512 samples of 16-bit PCM = 32 ms per chunk


KOKORO_VOICE_MAPPING = {
    # Deepgram Aura voices -> Kokoro voices
    "aura-asteria-en": "af_sarah",  # Calm, decisive executive (Kairo)
    "aura-luna-en": "af_bella",     # Energetic, warm organizer (Kooki)
    "aura-stella-en": "af_nicole",
    "aura-athena-en": "bf_emma",
    "aura-hera-en": "af_sky",
    "aura-orion-en": "am_adam",
    "aura-arcas-en": "am_michael",
    "kairo": "af_sarah",
    "kooki": "af_bella",
}


class KokoroTTSProvider(BaseTTSProvider):
    """
    Local primary TTS provider powered by Kokoro-82M ONNX runtime.
    Features automatic Hugging Face model download and low-latency chunked PCM streaming.
    """

    def __init__(
        self,
        model_path: Optional[str | Path] = None,
        voices_path: Optional[str | Path] = None,
        default_voice: str = DEFAULT_VOICE,
        speed: float = 1.0,
        target_sample_rate: int = TARGET_SAMPLE_RATE,
    ) -> None:
        self.default_voice = default_voice
        self.speed = speed
        self.target_sample_rate = target_sample_rate
        self._latencies: list[float] = []

        base_dir = Path(getattr(settings, "BASE_DIR", Path.cwd()))
        models_dir = base_dir / "models" / "tts" / "kokoro"

        self.model_path = Path(model_path) if model_path else (models_dir / DEFAULT_MODEL_FILENAME)
        self.voices_path = Path(voices_path) if voices_path else (models_dir / DEFAULT_VOICES_FILENAME)

        self._ensure_model_files(models_dir)

        try:
            from kokoro_onnx import Kokoro

            t0 = time.perf_counter()
            self.kokoro = Kokoro(str(self.model_path), str(self.voices_path))
            init_ms = (time.perf_counter() - t0) * 1000.0
            logger.info(
                "Kokoro-82M ONNX initialized",
                model=str(self.model_path),
                voices=str(self.voices_path),
                init_ms=round(init_ms, 2),
            )
        except Exception as exc:
            logger.error("Failed to load Kokoro ONNX model", error=str(exc))
            raise VoiceError(f"Failed to load Kokoro ONNX model: {exc}") from exc

    def _resolve_voice(self, voice_id: Optional[str]) -> str:
        """Resolve voice identifier or skin to a valid Kokoro voice profile."""
        if not voice_id:
            return self.default_voice

        voice_lower = voice_id.lower()
        if voice_lower in KOKORO_VOICE_MAPPING:
            return KOKORO_VOICE_MAPPING[voice_lower]

        if voice_id in self.kokoro.voices:
            return voice_id

        logger.warning(
            "Unrecognized voice for Kokoro TTS, falling back to default voice",
            provided_voice=voice_id,
            fallback_voice=self.default_voice,
        )
        return self.default_voice

    def _ensure_model_files(self, target_dir: Path) -> None:
        """Verify model and voice files exist; auto-download from Hugging Face if missing."""
        target_dir.mkdir(parents=True, exist_ok=True)

        missing_files = []
        if not self.model_path.exists():
            missing_files.append((DEFAULT_MODEL_FILENAME, self.model_path))
        if not self.voices_path.exists():
            missing_files.append((DEFAULT_VOICES_FILENAME, self.voices_path))

        if not missing_files:
            return

        logger.info(
            "Kokoro model files not found locally, downloading from Hugging Face Hub...",
            repo=DEFAULT_MODEL_REPO,
            missing=[f[0] for f in missing_files],
        )
        try:
            from huggingface_hub import hf_hub_download

            for filename, _dest in missing_files:
                logger.info("Downloading file from Hugging Face", file=filename)
                downloaded_file = hf_hub_download(
                    repo_id=DEFAULT_MODEL_REPO,
                    filename=filename,
                    local_dir=str(target_dir),
                )
                logger.info("Downloaded file successfully", path=downloaded_file)
        except Exception as err:
            logger.error("Failed to download Kokoro-82M model files from Hugging Face", error=str(err))
            raise VoiceError(
                f"Kokoro-82M model files missing at {target_dir} and download failed: {err}"
            ) from err

    def _resample_and_quantize(self, samples_24k: np.ndarray) -> bytes:
        """Resample 24kHz float32 audio to 16kHz 16-bit linear PCM mono bytes."""
        if len(samples_24k) == 0:
            return b""

        # Resample from 24kHz to target sample rate (16kHz)
        if self.target_sample_rate != KOKORO_NATIVE_SAMPLE_RATE:
            try:
                import soxr

                samples_target = soxr.resample(samples_24k, KOKORO_NATIVE_SAMPLE_RATE, self.target_sample_rate)
            except ImportError:
                # Fallback linear interpolation
                num_samples = int(len(samples_24k) * self.target_sample_rate / KOKORO_NATIVE_SAMPLE_RATE)
                x_old = np.linspace(0, 1, len(samples_24k), endpoint=False)
                x_new = np.linspace(0, 1, num_samples, endpoint=False)
                samples_target = np.interp(x_new, x_old, samples_24k)
        else:
            samples_target = samples_24k

        # Quantize float32 [-1.0, 1.0] to int16 linear PCM
        clipped = np.clip(samples_target, -1.0, 1.0)
        pcm_int16 = (clipped * 32767.0).astype(np.int16)
        return pcm_int16.tobytes()

    async def synthesize(self, text: str, voice_id: Optional[str] = None) -> bytes:
        """Synthesize text and return complete 16 kHz 16-bit linear PCM audio bytes."""
        if not text.strip() or not any(c.isalnum() for c in text):
            return b""

        voice = self._resolve_voice(voice_id)
        samples, _sr = await asyncio.to_thread(
            self.kokoro.create,
            text,
            voice=voice,
            speed=self.speed,
            lang="en-us",
        )
        return self._resample_and_quantize(samples)

    async def stream_synthesize(
        self,
        text: str,
        voice_id: Optional[str] = None,
        context: Optional[ExecutionContext] = None,
    ) -> AsyncIterator[bytes]:
        """
        Stream 16 kHz 16-bit linear PCM mono audio chunks incrementally.
        Supports instant barge-in cancellation via context.cancellation_token.
        """
        if not text.strip() or not any(c.isalnum() for c in text):
            return

        if context and context.cancellation_token.is_cancelled:
            raise OperationCancelled()

        voice = self._resolve_voice(voice_id)
        t0 = time.perf_counter()
        first = True

        try:
            async for samples, _sr in self.kokoro.create_stream(
                text,
                voice=voice,
                speed=self.speed,
                lang="en-us",
            ):
                if context and context.cancellation_token.is_cancelled:
                    logger.info("Kokoro TTS streaming cancelled by barge-in")
                    break

                if first:
                    ttfa = (time.perf_counter() - t0) * 1000.0
                    self._latencies.append(ttfa)
                    logger.debug("Kokoro first chunk synthesized", ttfa_ms=round(ttfa, 1))
                    first = False

                pcm_bytes = self._resample_and_quantize(samples)
                if not pcm_bytes:
                    continue

                for i in range(0, len(pcm_bytes), CHUNK_BYTES):
                    if context and context.cancellation_token.is_cancelled:
                        break
                    yield pcm_bytes[i : i + CHUNK_BYTES]

        except OperationCancelled:
            raise
        except Exception as exc:
            logger.error("Error during Kokoro streaming synthesis", error=str(exc))
            raise VoiceError(f"Kokoro synthesis failed: {exc}") from exc

    async def synthesize_stream(
        self,
        text: str,
        voice_id: Optional[str] = None,
        context: Optional[ExecutionContext] = None,
    ) -> AsyncIterator[AudioChunk]:
        """Stream structured AudioChunk objects yielding incremental PCM audio and TTFA metadata."""
        first = True
        t0 = time.perf_counter()
        async for chunk in self.stream_synthesize(text, voice_id=voice_id, context=context):
            ttfa = (time.perf_counter() - t0) * 1000.0 if first else None
            yield AudioChunk(
                data=chunk,
                sample_rate=self.target_sample_rate,
                is_first_chunk=first,
                ttfa_ms=ttfa,
            )
            first = False

    async def health_check(self) -> bool:
        """Verify model readiness."""
        return self.kokoro is not None and self.model_path.exists()

    @property
    def avg_ttfa_ms(self) -> float:
        """Return rolling average TTFA latency in milliseconds."""
        if not self._latencies:
            return 0.0
        window = self._latencies[-10:]
        return sum(window) / len(window)
