"""
Free Edge TTS implementation of BaseTTSProvider.
Zero-cost, high-quality development/fallback speech synthesis.
"""
from typing import AsyncIterator, Optional
import edge_tts
from edge_tts.exceptions import NoAudioReceived
from poiesis.core.context import ExecutionContext
from poiesis.core.exceptions import OperationCancelled, VoiceError
from poiesis.observability.logging import get_logger
from poiesis.voice.tts.base import BaseTTSProvider

logger = get_logger("voice.tts.edge")

DEFAULT_EDGE_VOICE = "en-US-JennyNeural"

VOICE_MAPPING = {
    # Deepgram Aura voices -> Edge TTS Neural voices
    "aura-asteria-en": "en-US-JennyNeural",   # Calm, clear female (Kairo)
    "aura-luna-en": "en-US-AnaNeural",        # Energetic, warm female (Kooki)
    "aura-stella-en": "en-US-AriaNeural",
    "aura-athena-en": "en-GB-SoniaNeural",
    "aura-hera-en": "en-US-SaraNeural",
    "aura-orion-en": "en-US-GuyNeural",
    "aura-arcas-en": "en-US-ChristopherNeural",
    "aura-perseus-en": "en-US-EricNeural",
    "aura-angus-en": "en-IE-ConnorNeural",
    "aura-orpheus-en": "en-US-BrianNeural",
    "aura-helios-en": "en-GB-RyanNeural",
    "aura-zeus-en": "en-US-GuyNeural",
}


class EdgeTTSProvider(BaseTTSProvider):
    """Microsoft Edge Text-To-Speech provider."""

    def __init__(self, default_voice: str = DEFAULT_EDGE_VOICE) -> None:
        self.default_voice = default_voice

    def _resolve_voice(self, voice_id: Optional[str]) -> str:
        """Resolve voice identifier to a valid Edge Neural voice name."""
        if not voice_id:
            return self.default_voice

        # Check explicit mapping (e.g. Deepgram Aura models)
        if voice_id in VOICE_MAPPING:
            return VOICE_MAPPING[voice_id]

        # Check if already a valid Edge voice pattern (e.g. *-*Neural or Microsoft Server Speech)
        if "Neural" in voice_id or voice_id.startswith("Microsoft Server Speech"):
            return voice_id

        logger.warning(
            "Unrecognized voice for Edge TTS, falling back to default voice",
            provided_voice=voice_id,
            fallback_voice=self.default_voice,
        )
        return self.default_voice

    async def synthesize(self, text: str, voice_id: Optional[str] = None) -> bytes:
        """Synthesize text into complete audio bytes."""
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
        """Stream synthesized audio chunks from Edge TTS."""
        if not text.strip() or not any(c.isalnum() for c in text):
            return

        if context and context.cancellation_token.is_cancelled:
            raise OperationCancelled()

        voice = self._resolve_voice(voice_id)
        try:
            communicate = edge_tts.Communicate(text, voice)
            raw_mp3_chunks = []
            async for chunk in communicate.stream():
                if context and context.cancellation_token.is_cancelled:
                    logger.info("Edge TTS streaming cancelled mid-playback")
                    break

                if chunk["type"] == "audio":
                    raw_mp3_chunks.append(chunk["data"])

            if raw_mp3_chunks and not (context and context.cancellation_token.is_cancelled):
                full_mp3 = b"".join(raw_mp3_chunks)
                try:
                    import miniaudio

                    decoded = miniaudio.decode(
                        full_mp3,
                        nchannels=1,
                        sample_rate=16000,
                        output_format=miniaudio.SampleFormat.SIGNED16,
                    )
                    pcm_bytes = (
                        decoded.samples.tobytes()
                        if hasattr(decoded.samples, "tobytes")
                        else bytes(decoded.samples)
                    )

                    # Stream out in standard 1024-byte chunks
                    for i in range(0, len(pcm_bytes), 1024):
                        if context and context.cancellation_token.is_cancelled:
                            break
                        yield pcm_bytes[i : i + 1024]

                except ImportError:
                    # Fallback to yielding raw chunks if miniaudio is not present
                    for mp3_chunk in raw_mp3_chunks:
                        yield mp3_chunk

        except NoAudioReceived:
            logger.debug("Edge TTS skipped non-speakable token", text=text)
            return
        except Exception as exc:
            logger.error("Edge TTS synthesis failed", error=str(exc))
            raise VoiceError(f"Edge TTS error: {exc}") from exc
