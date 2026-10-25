"""
Piper TTS implementation of BaseTTSProvider (TASK-6.5).
Ultra-lightweight edge / battery-saver CPU voice synthesis engine (<50MB RAM footprint).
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

logger = get_logger("voice.tts.piper")

DEFAULT_PIPER_VOICE = "en_US-amy-medium"
CHUNK_BYTES = 1024


class PiperTTSProvider(BaseTTSProvider):
    """
    Ultra-lightweight local CPU fallback TTS provider using Piper ONNX.
    Designed for minimum hardware constraints (<50MB RAM, battery-saving mode).
    """

    def __init__(
        self,
        model_path: Optional[str | Path] = None,
        config_path: Optional[str | Path] = None,
        default_voice: str = DEFAULT_PIPER_VOICE,
        sample_rate: int = 16000,
    ) -> None:
        self.default_voice = default_voice
        self.sample_rate = sample_rate
        self._latencies: list[float] = []

        base_dir = Path(getattr(settings, "BASE_DIR", Path.cwd()))
        piper_dir = base_dir / "models" / "tts" / "piper"

        self.model_path = Path(model_path) if model_path else (piper_dir / f"{default_voice}.onnx")
        self.config_path = Path(config_path) if config_path else (piper_dir / f"{default_voice}.onnx.json")
        self._voice = None

    def _get_voice(self):
        """Lazily load Piper voice instance."""
        if self._voice is not None:
            return self._voice

        if not self.model_path.exists():
            raise VoiceError(
                f"Piper voice model not found at {self.model_path}. "
                "Download a voice from https://huggingface.co/rhasspy/piper-voices into models/tts/piper/"
            )

        try:
            from piper import PiperVoice

            self._voice = PiperVoice.load(str(self.model_path), config_path=str(self.config_path) if self.config_path.exists() else None)
            return self._voice
        except ImportError as err:
            raise VoiceError("Piper library not installed. Install with 'pip install piper-tts'") from err

    async def synthesize(self, text: str, voice_id: Optional[str] = None) -> bytes:
        """Synthesize text into complete 16 kHz PCM bytes."""
        chunks = []
        async for chunk in self.stream_synthesize(text, voice_id=voice_id):
            chunks.append(chunk)
        return b"".join(chunks)

    async def stream_synthesize(
        self,
        text: str,
        voice_id: Optional[str] = None,
        context: Optional[ExecutionContext] = None,
    ) -> AsyncIterator[bytes]:
        """Stream linear16 PCM audio chunks incrementally."""
        if not text.strip() or not any(c.isalnum() for c in text):
            return

        if context and context.cancellation_token.is_cancelled:
            raise OperationCancelled()

        voice = self._get_voice()
        t0 = time.perf_counter()
        first = True

        def _synthesize_blocking() -> bytes:
            import io
            import wave

            wav_buf = io.BytesIO()
            with wave.open(wav_buf, "wb") as wav_file:
                voice.synthesize(text, wav_file)
            wav_bytes = wav_buf.getvalue()
            # Strip 44-byte WAV header to get raw linear16 PCM
            return wav_bytes[44:] if len(wav_bytes) > 44 else wav_bytes

        try:
            raw_pcm = await asyncio.to_thread(_synthesize_blocking)

            for i in range(0, len(raw_pcm), CHUNK_BYTES):
                if context and context.cancellation_token.is_cancelled:
                    logger.info("Piper TTS streaming cancelled by barge-in")
                    break

                if first:
                    ttfa = (time.perf_counter() - t0) * 1000.0
                    self._latencies.append(ttfa)
                    first = False

                yield raw_pcm[i : i + CHUNK_BYTES]

        except OperationCancelled:
            raise
        except Exception as exc:
            logger.error("Error during Piper synthesis", error=str(exc))
            raise VoiceError(f"Piper synthesis failed: {exc}") from exc

    async def health_check(self) -> bool:
        """Verify model file presence."""
        return self.model_path.exists()

    @property
    def avg_ttfa_ms(self) -> float:
        """Return rolling average TTFA latency in milliseconds."""
        if not self._latencies:
            return 0.0
        window = self._latencies[-10:]
        return sum(window) / len(window)
