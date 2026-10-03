"""
Real-time metrics and latency profiling for Poiesis voice and agent turns (TASK-047).
Measures Time-To-First-Audio (TTFA < 800ms target), STT latency, LLM TTFT,
TTS latency, tool execution timings, and total turn duration.
"""
from dataclasses import asdict, dataclass, field
import json
import statistics
import time
from typing import Any, Dict, List, Optional
from poiesis.observability.logging import get_logger

logger = get_logger("observability.metrics")

# PRD Target for voice interactivity (< 800 ms from speech end to first audible frame)
TTFA_TARGET_MS = 800.0


@dataclass
class TurnMetrics:
    """Metrics recorded for a single voice/interaction turn."""

    turn_id: str
    session_id: str
    agent: str = "manager"
    skin: str = "kairo"

    # Wall-clock monotonic timestamps (perf_counter)
    vad_end_time: Optional[float] = None
    stt_final_time: Optional[float] = None
    llm_start_time: Optional[float] = None
    llm_first_token_time: Optional[float] = None
    tts_start_time: Optional[float] = None
    tts_first_audio_time: Optional[float] = None
    turn_complete_time: Optional[float] = None

    # Calculated Latencies (in milliseconds)
    stt_latency_ms: Optional[float] = None
    llm_ttft_ms: Optional[float] = None
    tts_latency_ms: Optional[float] = None
    ttfa_ms: Optional[float] = None
    full_response_ms: Optional[float] = None

    # Tool Execution Timings {tool_name: duration_ms}
    tool_execution_ms: Dict[str, float] = field(default_factory=dict)

    # Token Consumption & Counters
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    sentence_count: int = 0
    audio_bytes_played: int = 0

    def mark_vad_ended(self, ts: Optional[float] = None) -> None:
        """Mark VAD speech offset timestamp (start of TTFA window)."""
        self.vad_end_time = ts if ts is not None else time.perf_counter()

    def mark_stt_final(self, ts: Optional[float] = None) -> None:
        """Mark STT final transcript arrival and compute STT latency."""
        self.stt_final_time = ts if ts is not None else time.perf_counter()
        if self.vad_end_time is not None:
            self.stt_latency_ms = round((self.stt_final_time - self.vad_end_time) * 1000, 2)

    def mark_llm_start(self, ts: Optional[float] = None) -> None:
        """Mark start of LLM reasoning stream."""
        self.llm_start_time = ts if ts is not None else time.perf_counter()

    def mark_llm_first_token(self, ts: Optional[float] = None) -> None:
        """Mark arrival of first LLM token and compute LLM TTFT."""
        if self.llm_first_token_time is not None:
            return  # Already recorded
        self.llm_first_token_time = ts if ts is not None else time.perf_counter()
        if self.llm_start_time is not None:
            self.llm_ttft_ms = round((self.llm_first_token_time - self.llm_start_time) * 1000, 2)

    def mark_tts_start(self, ts: Optional[float] = None) -> None:
        """Mark initiation of TTS synthesis for the first sentence chunk."""
        if self.tts_start_time is None:
            self.tts_start_time = ts if ts is not None else time.perf_counter()

    def mark_tts_first_audio(self, ts: Optional[float] = None) -> None:
        """Mark first audio frame produced by TTS and compute TTFA."""
        if self.tts_first_audio_time is not None:
            return  # Already recorded for this turn
        self.tts_first_audio_time = ts if ts is not None else time.perf_counter()

        if self.tts_start_time is not None:
            self.tts_latency_ms = round((self.tts_first_audio_time - self.tts_start_time) * 1000, 2)

        if self.vad_end_time is not None:
            self.ttfa_ms = round((self.tts_first_audio_time - self.vad_end_time) * 1000, 2)
        elif self.stt_final_time is not None:
            self.ttfa_ms = round((self.tts_first_audio_time - self.stt_final_time) * 1000, 2)

    def record_tool_timing(self, tool_name: str, duration_ms: float) -> None:
        """Record execution duration for a deterministic tool in this turn."""
        self.tool_execution_ms[tool_name] = round(duration_ms, 2)

    def mark_turn_complete(self, ts: Optional[float] = None) -> None:
        """Mark audio playback completion and compute total turn duration."""
        self.turn_complete_time = ts if ts is not None else time.perf_counter()
        start = self.vad_end_time or self.stt_final_time or self.llm_start_time
        if start is not None:
            self.full_response_ms = round((self.turn_complete_time - start) * 1000, 2)

    def to_dict(self) -> Dict[str, Any]:
        """Convert metrics to a clean, serializable dictionary."""
        return {
            "turn_id": self.turn_id,
            "session_id": self.session_id,
            "agent": self.agent,
            "skin": self.skin,
            "ttfa_ms": self.ttfa_ms,
            "ttfa_target_met": (self.ttfa_ms <= TTFA_TARGET_MS) if self.ttfa_ms is not None else None,
            "stt_latency_ms": self.stt_latency_ms,
            "llm_ttft_ms": self.llm_ttft_ms,
            "tts_latency_ms": self.tts_latency_ms,
            "full_response_ms": self.full_response_ms,
            "tool_execution_ms": self.tool_execution_ms,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "sentence_count": self.sentence_count,
            "audio_bytes_played": self.audio_bytes_played,
        }

    def to_json(self) -> str:
        """Serialize turn metrics to a JSON string."""
        return json.dumps(self.to_dict(), indent=2)

    def log_metrics(self) -> None:
        """Output structured JSON log entry for this turn."""
        metrics_dict = self.to_dict()
        is_target_met = metrics_dict["ttfa_target_met"]
        target_str = "MET (<800ms)" if is_target_met else ("MISSED (>800ms)" if is_target_met is False else "N/A")

        logger.info(
            "voice_turn_metrics",
            turn_id=self.turn_id,
            ttfa_ms=self.ttfa_ms,
            ttfa_target=target_str,
            stt_latency_ms=self.stt_latency_ms,
            llm_ttft_ms=self.llm_ttft_ms,
            tts_latency_ms=self.tts_latency_ms,
            full_response_ms=self.full_response_ms,
            total_tokens=self.total_tokens,
            tool_execution_ms=self.tool_execution_ms,
        )


class MetricsCollector:
    """In-memory sliding window collector for system-wide performance benchmarking."""

    def __init__(self, max_history: int = 100) -> None:
        self.max_history = max_history
        self._history: List[TurnMetrics] = []

    def record(self, metrics: TurnMetrics) -> None:
        """Add turn metrics to history and evict oldest if capacity exceeded."""
        self._history.append(metrics)
        if len(self._history) > self.max_history:
            self._history.pop(0)

    def get_summary(self) -> Dict[str, Any]:
        """Aggregate statistical summary over recorded turns."""
        if not self._history:
            return {
                "total_turns": 0,
                "avg_ttfa_ms": None,
                "p95_ttfa_ms": None,
                "avg_stt_latency_ms": None,
                "avg_llm_ttft_ms": None,
                "avg_tts_latency_ms": None,
                "avg_full_response_ms": None,
                "ttfa_under_800ms_percent": None,
                "total_tokens_consumed": 0,
            }

        ttfas = [m.ttfa_ms for m in self._history if m.ttfa_ms is not None]
        stts = [m.stt_latency_ms for m in self._history if m.stt_latency_ms is not None]
        ttfts = [m.llm_ttft_ms for m in self._history if m.llm_ttft_ms is not None]
        tts_lats = [m.tts_latency_ms for m in self._history if m.tts_latency_ms is not None]
        durations = [m.full_response_ms for m in self._history if m.full_response_ms is not None]

        p95_ttfa = None
        if len(ttfas) >= 1:
            sorted_ttfa = sorted(ttfas)
            idx = int(0.95 * len(sorted_ttfa))
            p95_ttfa = round(sorted_ttfa[min(idx, len(sorted_ttfa) - 1)], 2)

        under_800 = sum(1 for t in ttfas if t <= TTFA_TARGET_MS)
        pct_under_800 = round((under_800 / len(ttfas)) * 100, 1) if ttfas else None

        return {
            "total_turns": len(self._history),
            "avg_ttfa_ms": round(statistics.mean(ttfas), 2) if ttfas else None,
            "p95_ttfa_ms": p95_ttfa,
            "avg_stt_latency_ms": round(statistics.mean(stts), 2) if stts else None,
            "avg_llm_ttft_ms": round(statistics.mean(ttfts), 2) if ttfts else None,
            "avg_tts_latency_ms": round(statistics.mean(tts_lats), 2) if tts_lats else None,
            "avg_full_response_ms": round(statistics.mean(durations), 2) if durations else None,
            "ttfa_under_800ms_percent": pct_under_800,
            "total_tokens_consumed": sum(m.total_tokens for m in self._history),
        }

    def clear(self) -> None:
        """Clear recorded history."""
        self._history.clear()


# Global singleton instance
_GLOBAL_COLLECTOR: Optional[MetricsCollector] = None


def get_metrics_collector() -> MetricsCollector:
    """Retrieve global MetricsCollector instance."""
    global _GLOBAL_COLLECTOR
    if _GLOBAL_COLLECTOR is None:
        _GLOBAL_COLLECTOR = MetricsCollector()
    return _GLOBAL_COLLECTOR
