"""
Unit Tests for MoonshineSTTProvider Implementation (TASK-3.3).
"""
import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
import numpy as np
import pytest

from poiesis.config import settings
from poiesis.core.event_bus import EventBus
from poiesis.core.events import TranscriptFinal, TranscriptPartial
from poiesis.voice.stt.base import BaseSTTProvider, STTMode, STTResult
from poiesis.voice.stt.moonshine import MoonshineSTTProvider


def test_moonshine_provider_defaults():
    """Verify MoonshineSTTProvider conforms to BaseSTTProvider protocol with default CPU."""
    provider = MoonshineSTTProvider()
    assert isinstance(provider, BaseSTTProvider)
    assert provider.name == "moonshine_small_v2"
    assert provider.mode == STTMode.STREAMING
    assert provider.supports_emotion is False
    assert provider.requested_device == "cpu"
    assert provider.resource_footprint["runs_on"] == "cpu"
    assert provider.resource_footprint["vram_mb"] == 0
    assert provider.resource_footprint["ram_mb"] == 581


def test_moonshine_device_options_cpu_cuda_auto():
    """Verify provider accepts cpu, cuda, auto options and resolves appropriately."""
    # 1. Explicit CPU
    p_cpu = MoonshineSTTProvider(device="cpu")
    providers = p_cpu._resolve_providers()
    assert providers == ["CPUExecutionProvider"]
    assert p_cpu.effective_device == "cpu"
    assert p_cpu.resource_footprint["runs_on"] == "cpu"

    # 2. CUDA requested when CUDAExecutionProvider not installed -> graceful fallback to CPU
    with patch("onnxruntime.get_available_providers", return_value=["CPUExecutionProvider"]):
        p_cuda = MoonshineSTTProvider(device="cuda")
        providers = p_cuda._resolve_providers()
        assert providers == ["CPUExecutionProvider"]
        assert p_cuda.effective_device == "cpu"

    # 3. CUDA requested when CUDAExecutionProvider is present -> picks CUDA
    with patch("onnxruntime.get_available_providers", return_value=["CUDAExecutionProvider", "CPUExecutionProvider"]):
        p_cuda_avail = MoonshineSTTProvider(device="cuda")
        providers = p_cuda_avail._resolve_providers()
        assert providers == ["CUDAExecutionProvider", "CPUExecutionProvider"]
        assert p_cuda_avail.effective_device == "cuda"
        assert p_cuda_avail.resource_footprint["runs_on"] == "cuda"
        assert p_cuda_avail.resource_footprint["vram_mb"] == 420

    # 4. Auto mode selects CUDA if present, CPU otherwise
    with patch("onnxruntime.get_available_providers", return_value=["CUDAExecutionProvider", "CPUExecutionProvider"]):
        p_auto = MoonshineSTTProvider(device="auto")
        providers = p_auto._resolve_providers()
        assert providers == ["CUDAExecutionProvider", "CPUExecutionProvider"]
        assert p_auto.effective_device == "cuda"

    with patch("onnxruntime.get_available_providers", return_value=["CPUExecutionProvider"]):
        p_auto_cpu = MoonshineSTTProvider(device="auto")
        providers = p_auto_cpu._resolve_providers()
        assert providers == ["CPUExecutionProvider"]
        assert p_auto_cpu.effective_device == "cpu"


@pytest.mark.asyncio
async def test_moonshine_streaming_lifecycle():
    """Verify connect, send_audio, finalize, and transcripts iterator."""
    bus = EventBus()
    finals = []
    bus.subscribe(TranscriptFinal, lambda e: finals.append(e.transcript))

    provider = MoonshineSTTProvider(device="cpu", event_bus=bus)

    # Mock the internal ONNX sessions and tokenizer
    mock_enc = MagicMock()
    mock_dec = MagicMock()
    mock_past = MagicMock()
    mock_tok = MagicMock()

    # Encoder mock output: hidden state of shape (1, 10, 64)
    mock_enc.run.return_value = [np.zeros((1, 10, 64), dtype=np.float32)]

    # Decoder step 1 output: [logits, kv-caches...]
    # Return logits predicting token 42
    logits = np.zeros((1, 1, 100), dtype=np.float32)
    logits[0, 0, 42] = 10.0
    # Provide 40 dummy KV outputs (20 self KV + 20 cross KV)
    dec_out = [logits] + [np.zeros((1, 2, 4, 8), dtype=np.float32) for _ in range(40)]
    mock_dec.run.return_value = dec_out

    # Past session step output: emit EOS token (2) immediately
    eos_logits = np.zeros((1, 1, 100), dtype=np.float32)
    eos_logits[0, 0, 2] = 10.0
    past_out = [eos_logits] + [np.zeros((1, 2, 4, 8), dtype=np.float32) for _ in range(20)]
    mock_past.run.return_value = past_out

    mock_tok.decode.return_value = "hello moonshine"

    provider._enc_session = mock_enc
    provider._dec_session = mock_dec
    provider._past_session = mock_past
    provider._tokenizer = mock_tok

    await provider.connect()
    assert provider.is_connected is True

    # Send dummy 16kHz PCM audio
    dummy_chunk = b"\x00\x01" * 8000  # 0.5s audio
    await provider.send_audio(dummy_chunk)

    # Finalize utterance
    result = await provider.finalize()
    assert result is not None
    assert isinstance(result, STTResult)
    assert result.transcript == "hello moonshine"
    assert result.is_final is True
    assert finals == ["hello moonshine"]
    assert provider.last_transcript == "hello moonshine"

    # Verify transcripts iterator yields the finalized result
    async for item in provider.transcripts():
        assert item.transcript == "hello moonshine"
        break

    await provider.disconnect()
    assert provider.is_connected is False


@pytest.mark.asyncio
async def test_moonshine_transcribe_chunk():
    """Verify direct transcribe_chunk method."""
    provider = MoonshineSTTProvider()
    provider._decode_pcm = AsyncMock(return_value="direct chunk transcript")
    provider._enc_session = MagicMock()

    res = await provider.transcribe_chunk(b"\x00" * 3200)
    assert isinstance(res, STTResult)
    assert res.transcript == "direct chunk transcript"
    assert res.is_final is True
    assert res.latency_ms is not None
