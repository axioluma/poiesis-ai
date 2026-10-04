"""
Time to First Audio (TTFA) Latency Profiling Harness (TASK-054).

Measures end-to-end voice responsiveness under controlled test conditions:
- t0: Moment test transcript is injected into the voice pipeline (simulating STT output)
- t1: Moment the first synthesized audio chunk/byte is produced by TTS
- TTFA = t1 - t0

Runs without a real microphone, measures each transcript N times (default 5),
calculates p50, p95, min, max, mean, records pipeline breakdown latencies (LLM TTFT,
TTS startup, tool execution), and validates against the PRD target (< 800 ms).
"""
import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import time
from typing import Any, AsyncIterator, Callable, Dict, List, Optional

from poiesis.core.context import ExecutionContext
from poiesis.core.event_bus import EventBus
from poiesis.core.events import MetricsRecorded, TranscriptFinal, TTSFinished, TTSStarted
from poiesis.core.message import Message, Role
from poiesis.observability.metrics import TurnMetrics
from poiesis.voice.audio import AudioCapture, AudioPlayback
from poiesis.voice.pipeline import VoicePipeline
from poiesis.voice.stt.deepgram import DeepgramStreamingSTT
from poiesis.voice.tts.base import BaseTTSProvider
from poiesis.voice.vad.silero import SileroVAD


REPORTS_DIR = Path(__file__).resolve().parent.parent / "reports"
DEFAULT_TARGET_TTFA_MS = 800.0


# Standard test transcripts specified in PRD Section 53.1 & TASK-054
DEFAULT_PROFILING_TRANSCRIPTS = [
    {
        "category": "short_direct",
        "transcript": "Lower the volume",
        "description": "Short / direct system command",
    },
    {
        "category": "medium_tool",
        "transcript": "Create a task to review the contract by Friday",
        "description": "Medium / tool execution with argument extraction",
    },
    {
        "category": "long_planning",
        "transcript": "Find me two hours to work on Poiesis tomorrow afternoon",
        "description": "Long / planning calendar availability search",
    },
]


class ProfilingTTSProvider(BaseTTSProvider):
    """
    Mock TTS Provider designed for latency profiling.
    Records precise high-resolution timestamp (t1) when first audio frame is produced.
    """

    def __init__(self, simulated_synthesis_ms: float = 15.0) -> None:
        self.simulated_synthesis_ms = simulated_synthesis_ms
        self.synthesized_chunks: List[str] = []
        self.first_audio_byte_ts: Optional[float] = None
        self.first_sentence_ts: Optional[float] = None
        self._synthesis_count = 0

    def reset(self) -> None:
        self.synthesized_chunks.clear()
        self.first_audio_byte_ts = None
        self.first_sentence_ts = None
        self._synthesis_count = 0

    async def synthesize(self, text: str, voice_id: Optional[str] = None) -> bytes:
        now = time.perf_counter()
        if self.first_sentence_ts is None:
            self.first_sentence_ts = now

        if self.simulated_synthesis_ms > 0:
            await asyncio.sleep(self.simulated_synthesis_ms / 1000.0)

        frame_now = time.perf_counter()
        if self.first_audio_byte_ts is None:
            self.first_audio_byte_ts = frame_now

        self.synthesized_chunks.append(text)
        return b"\x01\x02" * 128

    async def stream_synthesize(
        self,
        text: str,
        voice_id: Optional[str] = None,
        context: Optional[ExecutionContext] = None,
    ) -> AsyncIterator[bytes]:
        now = time.perf_counter()
        if self.first_sentence_ts is None:
            self.first_sentence_ts = now

        if self.simulated_synthesis_ms > 0:
            await asyncio.sleep(self.simulated_synthesis_ms / 1000.0)

        frame_now = time.perf_counter()
        if self.first_audio_byte_ts is None:
            self.first_audio_byte_ts = frame_now

        self.synthesized_chunks.append(text)
        yield b"\x01\x02" * 128


class SilentAudioCapture(AudioCapture):
    """Simulated AudioCapture producing no hardware microphone stream."""
    def __init__(self) -> None:
        super().__init__()
        self._is_capturing = False

    def start(self) -> None:
        self._is_capturing = True

    def stop(self) -> None:
        self._is_capturing = False


class SilentAudioPlayback(AudioPlayback):
    """Mock AudioPlayback consuming frames without physical speaker output."""
    def __init__(self) -> None:
        super().__init__()
        self.played_frames: List[bytes] = []

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def play(self, audio_data: bytes) -> None:
        self.played_frames.append(audio_data)

    def write_frames(self, frames: bytes) -> None:
        self.played_frames.append(frames)

    def clear(self) -> None:
        self.played_frames.clear()


@dataclass
class SingleTurnTiming:
    """Detailed timing measurements for a single profiling turn."""
    t0_injected: float
    t1_first_audio: float
    ttfa_ms: float
    llm_ttft_ms: Optional[float] = None
    tts_latency_ms: Optional[float] = None
    tool_execution_ms: Optional[float] = None
    full_response_ms: Optional[float] = None


@dataclass
class TranscriptProfileResult:
    """Aggregated latency statistics across multiple runs for a single transcript."""
    transcript: str
    category: str
    runs: int
    mean_ms: float
    p50_ms: float
    p95_ms: float
    min_ms: float
    max_ms: float
    target_ms: float
    passed: bool
    breakdown: Dict[str, float]
    raw_runs: List[float] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "transcript": self.transcript,
            "category": self.category,
            "runs": self.runs,
            "mean_ms": round(self.mean_ms, 2),
            "p50_ms": round(self.p50_ms, 2),
            "p95_ms": round(self.p95_ms, 2),
            "min_ms": round(self.min_ms, 2),
            "max_ms": round(self.max_ms, 2),
            "pass": self.passed,
            "breakdown": {k: round(v, 2) for k, v in self.breakdown.items()},
        }


@dataclass
class TTFAProfileReport:
    """Full profiling report covering all tested transcript categories."""
    run_at: str
    target_ms: float
    overall_pass: bool
    results: List[TranscriptProfileResult]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_at": self.run_at,
            "target_ms": self.target_ms,
            "overall_pass": self.overall_pass,
            "results": [r.to_dict() for r in self.results],
        }

    def save(self, filepath: Optional[Path] = None) -> Path:
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        if not filepath:
            ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            filepath = REPORTS_DIR / f"ttfa_{ts}.json"
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2)
        return filepath

    def print_summary_table(self) -> None:
        print("\n" + "=" * 80)
        print(f"{'POIESIS TTFA LATENCY PROFILING REPORT':^80}")
        print("=" * 80)
        status_str = "PASS (All < 800ms)" if self.overall_pass else "FAIL (One or more >= 800ms)"
        print(f"Run At: {self.run_at}")
        print(f"Target: < {self.target_ms} ms | Overall Status: {status_str}")
        print("-" * 80)
        header = f"{'Category':<15} | {'Transcript':<30} | {'p50':<8} | {'p95':<8} | {'Mean':<8} | {'Status':<6}"
        print(header)
        print("-" * 80)
        for r in self.results:
            tr_display = (r.transcript[:27] + "...") if len(r.transcript) > 30 else r.transcript
            status = "PASS" if r.passed else "FAIL"
            print(
                f"{r.category:<15} | {tr_display:<30} | {r.p50_ms:>6.1f}ms | {r.p95_ms:>6.1f}ms | {r.mean_ms:>6.1f}ms | {status:<6}"
            )
        print("-" * 80)
        print("Breakdown Latencies (Mean):")
        for r in self.results:
            bd = r.breakdown
            llm_str = f"LLM TTFT: {bd.get('mean_llm_ttft_ms', 0):.1f}ms"
            tts_str = f"TTS Startup: {bd.get('mean_tts_latency_ms', 0):.1f}ms"
            tool_str = f"Tool Exec: {bd.get('mean_tool_execution_ms', 0):.1f}ms"
            print(f"  [{r.category}] -> {llm_str} | {tts_str} | {tool_str}")
        print("=" * 80 + "\n")


class TTFARunner:
    """
    Voice Pipeline Latency Profiler.
    Injects transcripts and tracks TTFA (t1 - t0) and pipeline stage breakdowns.
    """

    def __init__(
        self,
        target_ms: float = DEFAULT_TARGET_TTFA_MS,
        runs_per_case: int = 5,
        tts_simulated_ms: float = 15.0,
    ) -> None:
        self.target_ms = target_ms
        self.runs_per_case = runs_per_case
        self.tts_simulated_ms = tts_simulated_ms

    def _calculate_percentile(self, values: List[float], percentile: float) -> float:
        if not values:
            return 0.0
        sorted_vals = sorted(values)
        k = (len(sorted_vals) - 1) * (percentile / 100.0)
        f = math.floor(k)
        c = math.ceil(k)
        if f == c:
            return sorted_vals[int(k)]
        d0 = sorted_vals[int(f)] * (c - k)
        d1 = sorted_vals[int(c)] * (k - f)
        return d0 + d1

    def _create_mock_message_handler(
        self, transcript: str
    ) -> Callable[[str, ExecutionContext], AsyncIterator[str]]:
        """Creates a streaming response generator simulating agent LLM output."""
        text = transcript.lower()

        if "volume" in text:
            # Short direct response (simulating fast tool + sentence)
            async def handler(query: str, ctx: ExecutionContext) -> AsyncIterator[str]:
                await asyncio.sleep(0.015)  # 15ms tool execution simulation
                ctx.metadata.setdefault("tool_timings", {})["set_volume"] = 15.0
                tokens = ["Lowered ", "the ", "volume ", "for ", "you."]
                for tok in tokens:
                    await asyncio.sleep(0.005)  # 5ms streaming token interval
                    yield tok
            return handler

        if "task" in text:
            # Medium tool response (task creation with argument parsing)
            async def handler(query: str, ctx: ExecutionContext) -> AsyncIterator[str]:
                await asyncio.sleep(0.025)  # 25ms task creation simulation
                ctx.metadata.setdefault("tool_timings", {})["create_task"] = 25.0
                tokens = ["I've created ", "the task ", "to review the contract ", "due this Friday."]
                for tok in tokens:
                    await asyncio.sleep(0.008)
                    yield tok
            return handler

        # Long planning response (calendar availability search)
        async def handler(query: str, ctx: ExecutionContext) -> AsyncIterator[str]:
            await asyncio.sleep(0.035)  # 35ms calendar conflict/availability check
            ctx.metadata.setdefault("tool_timings", {})["find_availability"] = 35.0
            tokens = ["I found ", "a two-hour window ", "tomorrow from 2 PM to 4 PM ", "for your Poiesis work."]
            for tok in tokens:
                await asyncio.sleep(0.010)
                yield tok
        return handler

    async def profile_single_turn(
        self,
        transcript: str,
        message_handler: Optional[Callable[[str, ExecutionContext], AsyncIterator[str]]] = None,
    ) -> SingleTurnTiming:
        """Injects a single transcript and measures t0 -> t1 TTFA and stage timings."""
        event_bus = EventBus()
        tts = ProfilingTTSProvider(simulated_synthesis_ms=self.tts_simulated_ms)
        playback = SilentAudioPlayback()
        capture = SilentAudioCapture()
        vad = SileroVAD(event_bus=event_bus)
        stt = DeepgramStreamingSTT(event_bus=event_bus, api_key="profiling-key")

        handler = message_handler or self._create_mock_message_handler(transcript)

        recorded_metrics: Optional[MetricsRecorded] = None
        event_bus.subscribe(MetricsRecorded, lambda e: setattr(this_obj, "m", e))
        class Holder:
            m = None
        this_obj = Holder()

        pipeline = VoicePipeline(
            capture=capture,
            vad=vad,
            stt=stt,
            playback=playback,
            tts=tts,
            event_bus=event_bus,
            message_handler=handler,
        )

        tts.reset()

        # Ingestion point (t0)
        t0 = time.perf_counter()
        await event_bus.publish(TranscriptFinal(transcript=transcript))

        # Wait until first audio byte timestamp is recorded by ProfilingTTSProvider
        wait_deadline = t0 + 2.5  # up to 2.5 seconds timeout
        while tts.first_audio_byte_ts is None and time.perf_counter() < wait_deadline:
            await asyncio.sleep(0.005)

        t1 = tts.first_audio_byte_ts or time.perf_counter()
        ttfa_ms = (t1 - t0) * 1000.0

        # Allow turn task to finish publishing metrics
        await asyncio.sleep(0.06)

        m = this_obj.m
        llm_ttft = m.llm_ttft_ms if m else None
        tts_lat = m.tts_latency_ms if m else None
        tool_lat = sum(m.metrics.get("tool_execution_ms", {}).values()) if m and m.metrics else None
        full_resp = m.full_response_ms if m else None

        return SingleTurnTiming(
            t0_injected=t0,
            t1_first_audio=t1,
            ttfa_ms=ttfa_ms,
            llm_ttft_ms=llm_ttft,
            tts_latency_ms=tts_lat,
            tool_execution_ms=tool_lat,
            full_response_ms=full_resp,
        )

    async def profile_transcript(
        self,
        category: str,
        transcript: str,
        runs: Optional[int] = None,
    ) -> TranscriptProfileResult:
        """Runs the given transcript N times and returns calculated latency metrics."""
        n_runs = runs or self.runs_per_case
        turn_timings: List[SingleTurnTiming] = []

        for _ in range(n_runs):
            timing = await self.profile_single_turn(transcript)
            turn_timings.append(timing)
            await asyncio.sleep(0.02)  # small pause between turns

        ttfa_values = [t.ttfa_ms for t in turn_timings]
        min_ms = min(ttfa_values)
        max_ms = max(ttfa_values)
        mean_ms = sum(ttfa_values) / len(ttfa_values)
        p50_ms = self._calculate_percentile(ttfa_values, 50.0)
        p95_ms = self._calculate_percentile(ttfa_values, 95.0)

        # Calculate mean breakdowns
        llm_ttft_vals = [t.llm_ttft_ms for t in turn_timings if t.llm_ttft_ms is not None]
        tts_lat_vals = [t.tts_latency_ms for t in turn_timings if t.tts_latency_ms is not None]
        tool_vals = [t.tool_execution_ms for t in turn_timings if t.tool_execution_ms is not None]

        breakdown = {
            "mean_llm_ttft_ms": (sum(llm_ttft_vals) / len(llm_ttft_vals)) if llm_ttft_vals else 0.0,
            "mean_tts_latency_ms": (sum(tts_lat_vals) / len(tts_lat_vals)) if tts_lat_vals else 0.0,
            "mean_tool_execution_ms": (sum(tool_vals) / len(tool_vals)) if tool_vals else 0.0,
        }

        passed = p95_ms < self.target_ms

        return TranscriptProfileResult(
            transcript=transcript,
            category=category,
            runs=n_runs,
            mean_ms=mean_ms,
            p50_ms=p50_ms,
            p95_ms=p95_ms,
            min_ms=min_ms,
            max_ms=max_ms,
            target_ms=self.target_ms,
            passed=passed,
            breakdown=breakdown,
            raw_runs=ttfa_values,
        )

    async def run_profiling(
        self,
        transcripts: Optional[List[Dict[str, str]]] = None,
        runs_per_case: Optional[int] = None,
    ) -> TTFAProfileReport:
        """Runs the complete TTFA profiling benchmark across all categories."""
        cases = transcripts or DEFAULT_PROFILING_TRANSCRIPTS
        results: List[TranscriptProfileResult] = []

        for item in cases:
            res = await self.profile_transcript(
                category=item["category"],
                transcript=item["transcript"],
                runs=runs_per_case or self.runs_per_case,
            )
            results.append(res)

        overall_pass = all(r.passed for r in results)
        run_at = datetime.now(timezone.utc).isoformat()

        report = TTFAProfileReport(
            run_at=run_at,
            target_ms=self.target_ms,
            overall_pass=overall_pass,
            results=results,
        )
        return report

    # Convenient alias matching IntentRunner.run()
    run = run_profiling
