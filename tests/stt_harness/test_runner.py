"""
Unit Tests for STT Benchmark Runner and Metrics (TASK-2.2).
"""
import pytest
from pathlib import Path
from tests.stt_harness.metrics import (
    compute_cer,
    compute_emotion_metrics,
    compute_wer,
    levenshtein_distance,
    normalize_text,
)
from tests.stt_harness.providers import (
    BaseBenchmarkSTTProvider,
    STTOutput,
    get_provider_instance,
)
from tests.stt_harness.run_stt_benchmark import calculate_percentiles


def test_normalize_text():
    assert normalize_text("Hello, World!") == "hello world"
    assert normalize_text("  Cancel   the meeting... ") == "cancel the meeting"
    assert normalize_text("") == ""


def test_levenshtein_distance():
    assert levenshtein_distance(["a", "b"], ["a", "b"]) == 0
    assert levenshtein_distance(["a", "b"], ["a", "c"]) == 1
    assert levenshtein_distance(["a"], ["a", "b"]) == 1
    assert levenshtein_distance(["a", "b"], []) == 2


def test_compute_wer():
    ref = "Turn on the living room light"
    hyp = "Turn on the living room light"
    assert compute_wer(ref, hyp) == 0.0

    hyp_one_diff = "Turn on living room light"  # 1 deletion out of 6 words
    assert round(compute_wer(ref, hyp_one_diff), 4) == round(1 / 6, 4)

    assert compute_wer("", "") == 0.0


def test_compute_cer():
    ref = "hello"
    hyp = "helo"
    assert round(compute_cer(ref, hyp), 4) == 0.2
    assert compute_cer("same text", "same text") == 0.0


def test_compute_emotion_metrics():
    gts = ["frustrated", "neutral", "excited", "calm"]
    preds = ["frustrated", "neutral", "neutral", "calm"]
    metrics = compute_emotion_metrics(gts, preds)
    assert metrics["supported"] is True
    assert metrics["sample_count"] == 4
    assert metrics["precision"] > 0.0
    assert metrics["recall"] > 0.0
    assert metrics["f1_score"] > 0.0

    # Test unsupported / all None
    none_metrics = compute_emotion_metrics(gts, [None, None, None, None])
    assert none_metrics["supported"] is False
    assert none_metrics["f1_score"] == 0.0


def test_calculate_percentiles():
    vals = [10.0, 20.0, 30.0, 40.0, 50.0]
    p = calculate_percentiles(vals)
    assert p["p50"] == 30.0
    assert p["mean"] == 30.0
    assert p["p95"] == 50.0


@pytest.mark.asyncio
async def test_provider_factory_and_interface():
    for name in ["sensevoice_small", "moonshine_base", "faster_whisper_turbo", "cactus_whistle"]:
        provider = get_provider_instance(name)
        assert isinstance(provider, BaseBenchmarkSTTProvider)
        assert provider.name == name
        await provider.initialize()
        out = await provider.transcribe(pcm_bytes=b"\x00" * 3200, wav_bytes=None)
        assert isinstance(out, STTOutput)
        assert out.latency_ms > 0
        await provider.teardown()


def test_invalid_provider_raises():
    with pytest.raises(ValueError):
        get_provider_instance("unknown_nonexistent_provider")
