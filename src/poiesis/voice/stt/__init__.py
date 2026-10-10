"""
Speech-to-Text (STT) package for Poiesis.
"""
from poiesis.voice.stt.base import BaseSTTProvider, STTMode, STTResult
from poiesis.voice.stt.cactus import CactusSTTProvider
from poiesis.voice.stt.deepgram import DeepgramStreamingSTT
from poiesis.voice.stt.moonshine import MoonshineSTTProvider
from poiesis.voice.stt.router import STTRouter
from poiesis.voice.stt.sensevoice import SenseVoiceSTTProvider
from poiesis.voice.stt.whisper import WhisperSTTProvider

__all__ = [
    "BaseSTTProvider",
    "STTMode",
    "STTResult",
    "DeepgramStreamingSTT",
    "MoonshineSTTProvider",
    "SenseVoiceSTTProvider",
    "WhisperSTTProvider",
    "CactusSTTProvider",
    "STTRouter",
]
