"""
Unit Tests for SenseVoiceSTTProvider Implementation (TASK-3.4).
"""
import asyncio
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

from poiesis.core.event_bus import EventBus
from poiesis.core.events import TranscriptFinal
from poiesis.voice.stt.base import BaseSTTProvider, STTMode, STTResult
from poiesis.voice.stt.sensevoice import SenseVoiceSTTProvider, normalize_emotion


def test_normalize_emotion():
    """Verify emotion string parsing and normalization."""
    assert normalize_emotion("<|HAPPY|>") == "happy"
    assert normalize_emotion("happy") == "happy"
    assert normalize_emotion("<|SAD|>") == "sad"
    assert normalize_emotion("<|ANGRY|>") == "angry"
    assert normalize_emotion("<|SURPRISED|>") == "surprised"
    assert normalize_emotion("<|NEUTRAL|>") == "neutral"
    assert normalize_emotion("<|EMO_UNKNOWN|>") is None
    assert normalize_emotion("") is None


def test_sensevoice_provider_defaults():
    """Verify SenseVoiceSTTProvider conforms to BaseSTTProvider with VAD_CHUNKED mode."""
    provider = SenseVoiceSTTProvider()
    assert isinstance(provider, BaseSTTProvider)
    assert provider.name == "sensevoice_small"
    assert provider.mode == STTMode.VAD_CHUNKED
    assert provider.supports_emotion is True
    assert provider.requested_device == "cpu"
    assert provider.resource_footprint["runs_on"] == "cpu"
    assert provider.resource_footprint["ram_mb"] == 1431
    assert provider.resource_footprint["vram_mb"] == 0


def test_sensevoice_device_options():
    """Verify provider accepts cpu, cuda, auto and resolves appropriately."""
    # 1. CPU explicit
    p_cpu = SenseVoiceSTTProvider(device="cpu")
    assert p_cpu._resolve_provider_str() == "cpu"
    assert p_cpu.effective_device == "cpu"

    # 2. CUDA requested when CUDA unavailable -> fallback to cpu
    with patch("onnxruntime.get_available_providers", return_value=["CPUExecutionProvider"]):
        p_cuda = SenseVoiceSTTProvider(device="cuda")
        assert p_cuda._resolve_provider_str() == "cpu"
        assert p_cuda.effective_device == "cpu"

    # 3. CUDA requested when CUDA available -> picks cuda
    with patch("onnxruntime.get_available_providers", return_value=["CUDAExecutionProvider", "CPUExecutionProvider"]):
        p_cuda_avail = SenseVoiceSTTProvider(device="cuda")
        assert p_cuda_avail._resolve_provider_str() == "cuda"
        assert p_cuda_avail.effective_device == "cuda"
        assert p_cuda_avail.resource_footprint["runs_on"] == "cuda"
        assert p_cuda_avail.resource_footprint["vram_mb"] == 600

    # 4. Auto mode selects cuda if present, else cpu
    with patch("onnxruntime.get_available_providers", return_value=["CUDAExecutionProvider", "CPUExecutionProvider"]):
        p_auto = SenseVoiceSTTProvider(device="auto")
        assert p_auto._resolve_provider_str() == "cuda"
        assert p_auto.effective_device == "cuda"

    with patch("onnxruntime.get_available_providers", return_value=["CPUExecutionProvider"]):
        p_auto_cpu = SenseVoiceSTTProvider(device="auto")
        assert p_auto_cpu._resolve_provider_str() == "cpu"
        assert p_auto_cpu.effective_device == "cpu"


@pytest.mark.asyncio
async def test_sensevoice_transcribe_chunk_with_emotion():
    """Verify transcribe_chunk extracts text, emotion tags, and emits TranscriptFinal."""
    bus = EventBus()
    finals = []
    bus.subscribe(TranscriptFinal, lambda e: finals.append(e.transcript))

    provider = SenseVoiceSTTProvider(device="cpu", event_bus=bus)

    # Mock sherpa-onnx recognizer and stream
    mock_rec = MagicMock()
    mock_stream = MagicMock()
    mock_res = MagicMock()
    mock_res.text = "I am so happy today!"
    mock_res.emotion = "<|HAPPY|>"

    mock_rec.create_stream.return_value = mock_stream
    mock_stream.result = mock_res
    provider._recognizer = mock_rec

    dummy_pcm = b"\x00\x01" * 8000
    res = await provider.transcribe_chunk(dummy_pcm)

    assert isinstance(res, STTResult)
    assert res.transcript == "I am so happy today!"
    assert res.emotion == "happy"
    assert res.emotion_confidence == 0.9
    assert res.is_final is True
    assert res.latency_ms is not None
    assert finals == ["I am so happy today!"]
    assert provider.last_transcript == "I am so happy today!"

    await provider.teardown()
    assert provider._recognizer is None
