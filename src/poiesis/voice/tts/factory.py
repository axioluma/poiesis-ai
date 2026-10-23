"""
Factory module for resolving and instantiating TTS providers.
"""
from typing import Dict, Optional
from poiesis.config import settings
from poiesis.voice.tts.base import BaseTTSProvider
from poiesis.voice.tts.deepgram import DeepgramTTSProvider
from poiesis.voice.tts.deepgram_aura import DeepgramAuraTTSProvider
from poiesis.voice.tts.edge import EdgeTTSProvider
from poiesis.voice.tts.kokoro import KokoroTTSProvider
from poiesis.voice.tts.piper import PiperTTSProvider
from poiesis.voice.tts.chat_tts import ChatTTSProvider


class TTSFactory:
    """Factory creating and caching TTS providers."""

    def __init__(self) -> None:
        self._providers: Dict[str, BaseTTSProvider] = {}

    def get_provider(self, provider_name: Optional[str] = None) -> BaseTTSProvider:
        """
        Resolve and return TTS provider instance based on name or application settings.
        """
        target = provider_name
        if not target:
            target = settings.TTS_PROVIDER.value if hasattr(settings.TTS_PROVIDER, "value") else str(settings.TTS_PROVIDER)

        target_lower = target.lower()
        if target_lower not in self._providers:
            if target_lower == "kokoro":
                default_voice = getattr(settings, "TTS_VOICE", None) or "af_sarah"
                speed = getattr(settings, "TTS_SPEED", 1.0)
                self._providers[target_lower] = KokoroTTSProvider(default_voice=default_voice, speed=speed)
            elif target_lower in ("deepgram_aura", "aura"):
                default_voice = getattr(settings, "TTS_VOICE", None) or "aura-asteria-en"
                self._providers[target_lower] = DeepgramAuraTTSProvider(default_voice=default_voice)
            elif target_lower == "deepgram":
                default_voice = getattr(settings, "TTS_VOICE", None) or "aura-asteria-en"
                self._providers[target_lower] = DeepgramTTSProvider(default_voice=default_voice)
            elif target_lower == "edge":
                self._providers[target_lower] = EdgeTTSProvider()
            elif target_lower == "piper":
                default_voice = getattr(settings, "TTS_VOICE", None) or "en_US-amy-medium"
                self._providers[target_lower] = PiperTTSProvider(default_voice=default_voice)
            elif target_lower in ("chat_tts", "chattts"):
                self._providers[target_lower] = ChatTTSProvider()
            else:
                raise ValueError(
                    f"Unknown TTS provider: '{target}'. Supported: ['kokoro', 'deepgram_aura', 'deepgram', 'edge', 'piper', 'chat_tts']"
                )

        return self._providers[target_lower]


_tts_factory = TTSFactory()


def get_tts_provider(provider_name: Optional[str] = None) -> BaseTTSProvider:
    """Convenience getter for configured TTS provider."""
    return _tts_factory.get_provider(provider_name=provider_name)

