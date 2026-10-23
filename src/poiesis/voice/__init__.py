"""
Voice processing and audio I/O module for Poiesis.
"""
from poiesis.voice.audio import AudioCapture, AudioPlayback
from poiesis.voice.vad.silero import SileroVAD
from poiesis.voice.stt.deepgram import DeepgramStreamingSTT
from poiesis.voice.tts.base import BaseTTSProvider, AudioChunk
from poiesis.voice.tts.deepgram import DeepgramTTSProvider
from poiesis.voice.tts.deepgram_aura import DeepgramAuraTTSProvider
from poiesis.voice.tts.edge import EdgeTTSProvider
from poiesis.voice.tts.kokoro import KokoroTTSProvider
from poiesis.voice.tts.piper import PiperTTSProvider
from poiesis.voice.tts.chat_tts import ChatTTSProvider
from poiesis.voice.tts.factory import get_tts_provider
from poiesis.voice.pipeline import VoicePipeline

__all__ = [
    "AudioCapture",
    "AudioPlayback",
    "SileroVAD",
    "DeepgramStreamingSTT",
    "BaseTTSProvider",
    "AudioChunk",
    "KokoroTTSProvider",
    "DeepgramAuraTTSProvider",
    "DeepgramTTSProvider",
    "EdgeTTSProvider",
    "PiperTTSProvider",
    "ChatTTSProvider",
    "get_tts_provider",
    "VoicePipeline",
]

