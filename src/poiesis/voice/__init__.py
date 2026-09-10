"""
Voice processing and audio I/O module for Poiesis.
"""
from poiesis.voice.audio import AudioCapture, AudioPlayback
from poiesis.voice.vad.silero import SileroVAD
from poiesis.voice.stt.deepgram import DeepgramStreamingSTT
from poiesis.voice.tts.base import BaseTTSProvider
from poiesis.voice.tts.deepgram import DeepgramTTSProvider
from poiesis.voice.tts.edge import EdgeTTSProvider
from poiesis.voice.tts.factory import get_tts_provider
from poiesis.voice.pipeline import VoicePipeline

__all__ = [
    "AudioCapture",
    "AudioPlayback",
    "SileroVAD",
    "DeepgramStreamingSTT",
    "BaseTTSProvider",
    "DeepgramTTSProvider",
    "EdgeTTSProvider",
    "get_tts_provider",
    "VoicePipeline",
]
