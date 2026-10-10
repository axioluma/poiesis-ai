"""
Unit Tests for WhisperSTTProvider Implementation (TASK-3.5).
"""
import asyncio
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

from poiesis.core.event_bus import EventBus
from poiesis.core.events import TranscriptFinal
from poiesis.voice.stt.base import BaseSTTProvider, STTMode, STTResult
from poiesis.voice.stt.whisper import WhisperSTTProvider


def test_whisper_provider_defaults():
    """Verify WhisperSTTProvider conforms to BaseSTTProvider with VAD_CHUNKED mode."""
    provider = WhisperSTTProvider()
    assert isinstance(provider, BaseSTTProvider)
    assert provider.name == "faster_whisper_turbo"
    assert provider.mode == STTMode.VAD_CHUNKED
    assert provider.supports_emotion is False
    assert provider.requested_device == "cpu"
    assert provider.resource_footprint["runs_on"] == "cpu"
    assert provider.resource_footprint["ram_mb"] == 1914
    assert provider.resource_footprint["vram_mb"] == 0


def test_whisper_device_and_compute_type_resolution():
    """Verify device options ('cpu', 'cuda', 'auto') and compute_type resolution."""
    # 1. Explicit CPU
    p_cpu = WhisperSTTProvider(device="cpu")
    with patch("ctranslate2.get_cuda_device_count", return_value=1):
        dev, comp = p_cpu._resolve_device_and_compute_type()
        assert dev == "cpu"
        assert comp == "int8"
        assert p_cpu.effective_device == "cpu"

    # 2. CUDA requested when CUDA device is present -> picks cuda and float16
    p_cuda = WhisperSTTProvider(device="cuda")
    with patch("ctranslate2.get_cuda_device_count", return_value=1):
        dev, comp = p_cuda._resolve_device_and_compute_type()
        assert dev == "cuda"
        assert comp == "float16"
        assert p_cuda.effective_device == "cuda"
        assert p_cuda.resource_footprint["runs_on"] == "cuda"
        assert p_cuda.resource_footprint["vram_mb"] == 1200

    # 3. CUDA requested when no CUDA device -> falls back to CPU
    p_cuda_fallback = WhisperSTTProvider(device="cuda")
    with patch("ctranslate2.get_cuda_device_count", return_value=0):
        dev, comp = p_cuda_fallback._resolve_device_and_compute_type()
        assert dev == "cpu"
        assert comp == "int8"
        assert p_cuda_fallback.effective_device == "cpu"

    # 4. Auto mode
    p_auto = WhisperSTTProvider(device="auto")
    with patch("ctranslate2.get_cuda_device_count", return_value=1):
        dev, comp = p_auto._resolve_device_and_compute_type()
        assert dev == "cuda"
        assert comp == "float16"

    with patch("ctranslate2.get_cuda_device_count", return_value=0):
        dev, comp = p_auto._resolve_device_and_compute_type()
        assert dev == "cpu"
        assert comp == "int8"


@pytest.mark.asyncio
async def test_whisper_transcribe_chunk():
    """Verify transcribe_chunk extracts text and emits TranscriptFinal."""
    bus = EventBus()
    finals = []
    bus.subscribe(TranscriptFinal, lambda e: finals.append(e.transcript))

    provider = WhisperSTTProvider(device="cpu", event_bus=bus)

    # Mock WhisperModel
    mock_model = MagicMock()
    mock_seg1 = MagicMock()
    mock_seg1.text = " Schedule a meeting"
    mock_seg2 = MagicMock()
    mock_seg2.text = " for tomorrow at two pm."
    mock_info = MagicMock()
    mock_info.language = "en"
    mock_info.language_probability = 0.99

    mock_model.transcribe.return_value = ([mock_seg1, mock_seg2], mock_info)
    provider._model = mock_model

    dummy_pcm = b"\x00\x01" * 8000
    res = await provider.transcribe_chunk(dummy_pcm)

    assert isinstance(res, STTResult)
    assert res.transcript == "Schedule a meeting for tomorrow at two pm."
    assert res.is_final is True
    assert res.latency_ms is not None
    assert res.metadata["language"] == "en"
    assert finals == ["Schedule a meeting for tomorrow at two pm."]
    assert provider.last_transcript == "Schedule a meeting for tomorrow at two pm."

    await provider.teardown()
    assert provider._model is None
