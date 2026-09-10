"""
Factory module for resolving and instantiating TTS providers.
"""
from typing import Dict, Optional, Type
from poiesis.config import settings
from poiesis.voice.tts.base import BaseTTSProvider
from poiesis.voice.tts.deepgram import DeepgramTTSProvider
from poiesis.voice.tts.edge import EdgeTTSProvider


class TTSFactory:
    """Factory creating and caching TTS providers."""

    def __init__(self) -> None:
        self._providers: Dict[str, BaseTTSProvider] = {}

    def get_provider(self, provider_name: Optional[str] = None) -> BaseTTSProvider:
        """
        Resolve TTS provider. If deepgram key is present, defaults to deepgram,
        otherwise falls back to zero-cost edge_tts.
        """
        target = provider_name
        if not target:
            # Default logic: prefer deepgram if API key exists, otherwise edge
            target = "deepgram" if settings.DEEPGRAM_API_KEY else "edge"

        target_lower = target.lower()
        if target_lower not in self._providers:
            if target_lower == "deepgram":
                self._providers[target_lower] = DeepgramTTSProvider()
            elif target_lower == "edge":
                self._providers[target_lower] = EdgeTTSProvider()
            else:
                raise ValueError(f"Unknown TTS provider: '{target}'. Supported: ['deepgram', 'edge']")

        return self._providers[target_lower]


_tts_factory = TTSFactory()


def get_tts_provider(provider_name: Optional[str] = None) -> BaseTTSProvider:
    """Convenience getter for configured TTS provider."""
    return _tts_factory.get_provider(provider_name=provider_name)
