"""
Unit tests for real-time metrics tracking and TTFA measurement (TASK-047).
Tests TurnMetrics, MetricsCollector aggregation, sliding window, and VoicePipeline telemetry.
"""
import asyncio
import time
from typing import AsyncIterator
import pytest

from poiesis.core.context import ExecutionContext
from poiesis.core.event_bus import EventBus
from poiesis.core.events import MetricsRecorded, SpeechEnded, TranscriptFinal
from poiesis.observability.metrics import (
    TTFA_TARGET_MS,
    MetricsCollector,
    TurnMetrics,
    get_metrics_collector,
)
from poiesis.voice.audio import AudioCapture, AudioPlayback
from poiesis.voice.pipeline import VoicePipeline
from poiesis.voice.stt.deepgram import DeepgramStreamingSTT
from poiesis.voice.tts.base import BaseTTSProvider
from poiesis.voice.vad.silero import SileroVAD


class MockMetricsTTS(BaseTTSProvider):
    """Mock TTS provider that yields chunks with slight synthetic delays for testing."""

    async def synthesize(self, text: str, voice_id=None) -> bytes:
        return b"\x00\x01" * 128

    async def stream_synthesize(self, text: str, voice_id=None, context=None) -> AsyncIterator[bytes]:
        yield b"\x00\x01" * 128


def test_turn_metrics_latencies_calculation():
    """Verify TurnMetrics correctly calculates STT, TTFT, TTS latency, TTFA, and full response time."""
    tm = TurnMetrics(turn_id="turn-1", session_id="sess-1", agent="manager", skin="kairo")

    t0 = 100.0
    tm.mark_vad_ended(t0)
    assert tm.vad_end_time == 100.0

    # STT finished 120ms later
    tm.mark_stt_final(t0 + 0.120)
    assert tm.stt_latency_ms == 120.0

    # LLM starts at 100.130, first token at 100.280 (150ms TTFT)
    tm.mark_llm_start(t0 + 0.130)
    tm.mark_llm_first_token(t0 + 0.280)
    assert tm.llm_ttft_ms == 150.0

    # Second token call shouldn't overwrite first token timestamp
    tm.mark_llm_first_token(t0 + 0.350)
    assert tm.llm_ttft_ms == 150.0

    # TTS starts at 100.290, first audio frame at 100.410 (120ms TTS latency, TTFA = 410ms)
    tm.mark_tts_start(t0 + 0.290)
    tm.mark_tts_first_audio(t0 + 0.410)
    assert tm.tts_latency_ms == 120.0
    assert tm.ttfa_ms == 410.0

    # Subsequent audio chunks shouldn't overwrite TTFA
    tm.mark_tts_first_audio(t0 + 0.550)
    assert tm.ttfa_ms == 410.0

    # Tool timing
    tm.record_tool_timing("list_tasks", 45.5)
    assert tm.tool_execution_ms["list_tasks"] == 45.5

    # Turn completes at 100.750 (full response 750ms from speech end)
    tm.mark_turn_complete(t0 + 0.750)
    assert tm.full_response_ms == 750.0

    data = tm.to_dict()
    assert data["turn_id"] == "turn-1"
    assert data["session_id"] == "sess-1"
    assert data["ttfa_ms"] == 410.0
    assert data["ttfa_target_met"] is True
    assert data["tool_execution_ms"]["list_tasks"] == 45.5

    json_str = tm.to_json()
    assert '"ttfa_ms": 410.0' in json_str
    assert '"ttfa_target_met": true' in json_str

    # Logging test
    tm.log_metrics()


def test_turn_metrics_fallback_ttfa_without_vad():
    """Verify TTFA falls back to STT final timestamp if VAD end timestamp is missing."""
    tm = TurnMetrics(turn_id="turn-2", session_id="sess-2")
    tm.mark_stt_final(200.0)
    tm.mark_tts_start(200.10)
    tm.mark_tts_first_audio(200.35)

    assert tm.stt_latency_ms is None
    assert tm.ttfa_ms == 350.0
    assert tm.tts_latency_ms == 250.0


def test_turn_metrics_ttfa_target_missed():
    """Verify ttfa_target_met is False when TTFA exceeds 800ms."""
    tm = TurnMetrics(turn_id="turn-3", session_id="sess-3")
    tm.mark_vad_ended(10.0)
    tm.mark_tts_first_audio(10.95)  # 950ms
    assert tm.ttfa_ms == 950.0
    assert tm.to_dict()["ttfa_target_met"] is False


def test_metrics_collector_empty():
    """Verify MetricsCollector behaves safely when empty."""
    collector = MetricsCollector(max_history=10)
    summary = collector.get_summary()
    assert summary["total_turns"] == 0
    assert summary["avg_ttfa_ms"] is None
    assert summary["p95_ttfa_ms"] is None
    assert summary["ttfa_under_800ms_percent"] is None
    assert summary["total_tokens_consumed"] == 0


def test_metrics_collector_sliding_window_and_aggregations():
    """Verify MetricsCollector maintains sliding window and computes percentiles accurately."""
    collector = MetricsCollector(max_history=5)

    # Add 6 turns: TTFAs = 400, 500, 600, 700, 850, 900
    # With max_history=5, the first turn (400) will be evicted.
    ttfas = [400.0, 500.0, 600.0, 700.0, 850.0, 900.0]
    for i, ttfa in enumerate(ttfas):
        tm = TurnMetrics(turn_id=f"turn-{i}", session_id="sess")
        tm.vad_end_time = 0.0
        tm.tts_first_audio_time = ttfa / 1000.0
        tm.ttfa_ms = ttfa
        tm.stt_latency_ms = 100.0
        tm.llm_ttft_ms = 150.0
        tm.tts_latency_ms = 120.0
        tm.full_response_ms = ttfa + 200.0
        tm.total_tokens = 50
        collector.record(tm)

    summary = collector.get_summary()
    # 5 turns in window: [500, 600, 700, 850, 900]
    assert summary["total_turns"] == 5
    assert summary["avg_ttfa_ms"] == round((500 + 600 + 700 + 850 + 900) / 5, 2)
    assert summary["avg_stt_latency_ms"] == 100.0
    assert summary["avg_llm_ttft_ms"] == 150.0
    assert summary["avg_tts_latency_ms"] == 120.0
    assert summary["total_tokens_consumed"] == 250

    # 3 out of 5 are <= 800ms -> 60.0%
    assert summary["ttfa_under_800ms_percent"] == 60.0

    # p95 on 5 items
    assert summary["p95_ttfa_ms"] is not None

    collector.clear()
    assert collector.get_summary()["total_turns"] == 0


def test_global_metrics_collector():
    """Verify get_metrics_collector returns a shared singleton instance."""
    c1 = get_metrics_collector()
    c2 = get_metrics_collector()
    assert c1 is c2


@pytest.mark.asyncio
async def test_voice_pipeline_records_and_publishes_metrics():
    """Verify VoicePipeline records metrics and emits MetricsRecorded event on event bus."""
    bus = EventBus()
    tts = MockMetricsTTS()
    playback = AudioPlayback()
    capture = AudioCapture()
    vad = SileroVAD()
    stt = DeepgramStreamingSTT(api_key="mock")

    recorded_events: list[MetricsRecorded] = []
    bus.subscribe(MetricsRecorded, lambda e: recorded_events.append(e))

    async def mock_handler(text: str, ctx: ExecutionContext) -> AsyncIterator[str]:
        ctx.prompt_tokens = 25
        ctx.completion_tokens = 15
        ctx.total_tokens = 40
        ctx.metadata["tool_timings"] = {"get_task": 18.5}
        for chunk in ["Hello ", "world!"]:
            yield chunk

    pipeline = VoicePipeline(
        capture=capture,
        vad=vad,
        stt=stt,
        playback=playback,
        tts=tts,
        event_bus=bus,
        message_handler=mock_handler,
    )

    # 1. Simulate SpeechEnded (sets pipeline._speech_end_time for TTFA)
    speech_end_ts = time.perf_counter()
    await bus.publish(SpeechEnded(timestamp=speech_end_ts))

    # 2. Simulate TranscriptFinal
    await bus.publish(TranscriptFinal(transcript="Hello test"))

    # Wait for turn processing to complete
    await asyncio.sleep(0.08)

    assert len(recorded_events) == 1
    event = recorded_events[0]
    assert event.ttfa_ms is not None
    assert event.ttfa_ms > 0
    assert event.llm_ttft_ms is not None
    assert event.tts_latency_ms is not None
    assert event.metrics["total_tokens"] == 40
    assert event.metrics["tool_execution_ms"]["get_task"] == 18.5
