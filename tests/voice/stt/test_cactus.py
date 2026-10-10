"""
Unit Tests for CactusSTTProvider Implementation (TASK-3.6).
"""
import asyncio
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

from poiesis.core.event_bus import EventBus
from poiesis.core.events import TranscriptFinal
from poiesis.voice.stt.base import BaseSTTProvider, STTMode, STTResult
from poiesis.voice.stt.cactus import CactusSTTProvider


def test_cactus_provider_defaults():
    """Verify CactusSTTProvider conforms to BaseSTTProvider with VAD_CHUNKED mode."""
    provider = CactusSTTProvider()
    assert isinstance(provider, BaseSTTProvider)
    assert provider.name == "cactus_whistle"
    assert provider.mode == STTMode.VAD_CHUNKED
    assert provider.supports_emotion is False
    assert provider.requested_device == "cpu"
    assert provider.resource_footprint["runs_on"] == "cpu"
    assert provider.resource_footprint["ram_mb"] == 299
    assert provider.resource_footprint["vram_mb"] == 0


def test_cactus_device_resolution():
    """Verify device options ('cpu', 'cuda', 'auto') resolve correctly."""
    # 1. CPU explicit
    p_cpu = CactusSTTProvider(device="cpu")
    providers = p_cpu._resolve_providers()
    assert providers == ["CPUExecutionProvider"]
    assert p_cpu.effective_device == "cpu"

    # 2. CUDA requested when CUDA unavailable -> fallback to CPU
    with patch("onnxruntime.get_available_providers", return_value=["CPUExecutionProvider"]):
        p_cuda = CactusSTTProvider(device="cuda")
        providers = p_cuda._resolve_providers()
        assert providers == ["CPUExecutionProvider"]
        assert p_cuda.effective_device == "cpu"

    # 3. CUDA requested when CUDA available -> picks CUDA
    with patch("onnxruntime.get_available_providers", return_value=["CUDAExecutionProvider", "CPUExecutionProvider"]):
        p_cuda_avail = CactusSTTProvider(device="cuda")
        providers = p_cuda_avail._resolve_providers()
        assert providers == ["CUDAExecutionProvider", "CPUExecutionProvider"]
        assert p_cuda_avail.effective_device == "cuda"


@pytest.mark.asyncio
async def test_cactus_transcribe_chunk():
    """Verify transcribe_chunk extracts text and emits TranscriptFinal."""
    bus = EventBus()
    finals = []
    bus.subscribe(TranscriptFinal, lambda e: finals.append(e.transcript))

    provider = CactusSTTProvider(device="cpu", event_bus=bus)

    # Mock Whistle engine
    mock_engine = MagicMock()
    mock_res = MagicMock()
    mock_res.text = "turn off the lights"
    mock_engine.transcribe.return_value = mock_res
    provider._engine = mock_engine

    dummy_pcm = b"\x00\x01" * 8000
    res = await provider.transcribe_chunk(dummy_pcm)

    assert isinstance(res, STTResult)
    assert res.transcript == "turn off the lights"
    assert res.is_final is True
    assert res.latency_ms is not None
    assert finals == ["turn off the lights"]
    assert provider.last_transcript == "turn off the lights"

    await provider.teardown()
    assert provider._engine is None
