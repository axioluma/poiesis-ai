"""
Tests for TTFA Profiling Harness (TASK-054).
"""
import json
from pathlib import Path
import pytest

from tests.harness.runners.ttfa_runner import (
    TTFARunner,
    ProfilingTTSProvider,
    DEFAULT_PROFILING_TRANSCRIPTS,
    DEFAULT_TARGET_TTFA_MS,
)


@pytest.mark.asyncio
async def test_profiling_tts_provider_records_first_audio_byte():
    """Verify ProfilingTTSProvider captures high-resolution timestamps for speech audio onset."""
    tts = ProfilingTTSProvider(simulated_synthesis_ms=10.0)
    assert tts.first_audio_byte_ts is None

    chunks = []
    async for frame in tts.stream_synthesize("Hello world"):
        chunks.append(frame)

    assert len(chunks) == 1
    assert tts.first_audio_byte_ts is not None
    assert tts.first_sentence_ts is not None
    assert tts.first_audio_byte_ts >= tts.first_sentence_ts


def test_ttfa_runner_percentile_calculation():
    """Verify percentile calculation math (p50, p95)."""
    runner = TTFARunner()
    # 5 samples: [100, 200, 300, 400, 500]
    vals = [100.0, 200.0, 300.0, 400.0, 500.0]
    p50 = runner._calculate_percentile(vals, 50.0)
    p95 = runner._calculate_percentile(vals, 95.0)

    assert p50 == pytest.approx(300.0)
    assert p95 == pytest.approx(480.0)


@pytest.mark.asyncio
async def test_ttfa_profiling_single_turn_execution():
    """Verify a single transcript turn is profiled end-to-end and captures pipeline stages."""
    runner = TTFARunner(runs_per_case=1)
    timing = await runner.profile_single_turn("Lower the volume")

    assert timing.t0_injected > 0
    assert timing.t1_first_audio >= timing.t0_injected
    assert timing.ttfa_ms > 0
    assert timing.ttfa_ms < 800.0  # Well below 800ms target in test conditions


@pytest.mark.asyncio
async def test_ttfa_full_profiling_harness_execution():
    """
    Verify complete TTFA profiling benchmark runs without a real microphone,
    profiles all 3 categories with 5 runs each, records p95 < 800ms, and exports report.
    """
    runner = TTFARunner(runs_per_case=5, target_ms=DEFAULT_TARGET_TTFA_MS)
    report = await runner.run_profiling()
    report.print_summary_table()

    # 1. Structure assertions
    assert len(report.results) == 3
    assert report.target_ms == 800.0
    assert report.overall_pass is True

    categories = {r.category for r in report.results}
    assert categories == {"short_direct", "medium_tool", "long_planning"}

    # 2. Detailed metrics for each category
    for res in report.results:
        assert res.runs == 5
        assert len(res.raw_runs) == 5
        assert res.min_ms <= res.p50_ms <= res.max_ms
        assert res.p95_ms < 800.0, f"Transcript '{res.transcript}' exceeded 800ms (p95: {res.p95_ms}ms)"
        assert res.passed is True

        # Pipeline stage breakdowns
        bd = res.breakdown
        assert "mean_llm_ttft_ms" in bd
        assert "mean_tts_latency_ms" in bd
        assert "mean_tool_execution_ms" in bd

    # 3. Report file export
    saved_path = report.save()
    assert saved_path.exists()
    assert saved_path.stat().st_size > 0

    with open(saved_path, "r", encoding="utf-8") as f:
        data = json.load(f)
        assert data["overall_pass"] is True
        assert data["target_ms"] == 800.0
        assert len(data["results"]) == 3
        assert data["results"][0]["p95_ms"] < 800.0
