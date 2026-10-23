"""
ChatTTS implementation of BaseTTSProvider (TASK-6.4).
Conversational nuance mode providing human-like inflections, laughter, and sighs.
Designed for high-VRAM environments (8GB+ GPU).
Produces 16 kHz 16-bit linear PCM mono audio compatible with AudioPlayback.
"""
import asyncio
from collections.abc import AsyncIterator
import time
from typing import Optional

import numpy as np

from poiesis.core.context import ExecutionContext
from poiesis.core.exceptions import OperationCancelled, VoiceError
from poiesis.observability.logging import get_logger
from poiesis.voice.tts.base import AudioChunk, BaseTTSProvider

logger = get_logger("voice.tts.chat_tts")

CHUNK_BYTES = 1024
TARGET_SAMPLE_RATE = 16000


class ChatTTSProvider(BaseTTSProvider):
    """
    Conversational Nuance TTS Provider using ChatTTS.
    Specializes in realistic conversational speech with natural breathing and pauses.
    """

    def __init__(self, device: str = "cuda", compile_model: bool = False) -> None:
        self.device = device
        self.compile_model = compile_model
        self._chat = None
        self._latencies: list[float] = []

    def _get_chat(self):
        """Lazily initialize ChatTTS instance on demand."""
        if self._chat is not None:
            return self._chat

        try:
            import ChatTTS

            logger.info("Initializing ChatTTS engine...", device=self.device)
            chat = ChatTTS.Chat()
            chat.load(compile=self.compile_model, device=self.device)
            self._chat = chat
            return self._chat
        except ImportError as err:
            raise VoiceError(
                "ChatTTS library is not installed. Install with 'pip install ChatTTS' to enable nuance mode."
            ) from err
        except Exception as exc:
            logger.error("Failed to load ChatTTS model", error=str(exc))
            raise VoiceError(f"Failed to load ChatTTS: {exc}") from exc

    def _resample_and_quantize(self, wav: np.ndarray, native_sr: int = 24000) -> bytes:
        """Resample to 16 kHz and quantize to int16 PCM."""
        if len(wav) == 0:
            return b""

        if native_sr != TARGET_SAMPLE_RATE:
            try:
                import soxr

                samples_16k = soxr.resample(wav.astype(np.float32), native_sr, TARGET_SAMPLE_RATE)
            except ImportError:
                num_samples = int(len(wav) * TARGET_SAMPLE_RATE / native_sr)
                x_old = np.linspace(0, 1, len(wav), endpoint=False)
                x_new = np.linspace(0, 1, num_samples, endpoint=False)
                samples_16k = np.interp(x_new, x_old, wav.astype(np.float32))
        else:
            samples_16k = wav.astype(np.float32)

        clipped = np.clip(samples_16k, -1.0, 1.0)
        pcm_int16 = (clipped * 32767.0).astype(np.int16)
        return pcm_int16.tobytes()

    async def synthesize(self, text: str, voice_id: Optional[str] = None) -> bytes:
        """Synthesize text and return complete PCM bytes."""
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
        """Stream raw linear16 16 kHz PCM audio chunks from ChatTTS."""
        if not text.strip() or not any(c.isalnum() for c in text):
            return

        if context and context.cancellation_token.is_cancelled:
            raise OperationCancelled()

        chat = self._get_chat()
        t0 = time.perf_counter()
        first = True

        def _infer_blocking():
            return chat.infer([text], use_decoder=True)

        try:
            wavs = await asyncio.to_thread(_infer_blocking)
            if not wavs or len(wavs[0]) == 0:
                return

            pcm_bytes = self._resample_and_quantize(wavs[0], native_sr=24000)

            for i in range(0, len(pcm_bytes), CHUNK_BYTES):
                if context and context.cancellation_token.is_cancelled:
                    logger.info("ChatTTS synthesis cancelled by barge-in")
                    break

                if first:
                    ttfa = (time.perf_counter() - t0) * 1000.0
                    self._latencies.append(ttfa)
                    first = False

                yield pcm_bytes[i : i + CHUNK_BYTES]

        except OperationCancelled:
            raise
        except Exception as exc:
            logger.error("Error during ChatTTS synthesis", error=str(exc))
            raise VoiceError(f"ChatTTS synthesis failed: {exc}") from exc

    async def health_check(self) -> bool:
        """Check if ChatTTS package is importable."""
        try:
            import ChatTTS  # noqa: F401

            return True
        except ImportError:
            return False

    @property
    def avg_ttfa_ms(self) -> float:
        """Return rolling average TTFA latency in milliseconds."""
        if not self._latencies:
            return 0.0
        window = self._latencies[-10:]
        return sum(window) / len(window)
