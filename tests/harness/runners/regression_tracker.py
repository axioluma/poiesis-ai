"""
Regression Tracking System (TASK-055).

Compares evaluation harness runs (Intent accuracy and TTFA voice latency)
against a designated golden baseline (tests/harness/baseline.json).
Detects score drops, newly failing cases, and TTFA latency regressions.
Supports baseline promotion.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple, Union

DEFAULT_BASELINE_FILE = Path(__file__).resolve().parent.parent / "baseline.json"
DEFAULT_REPORTS_DIR = Path(__file__).resolve().parent.parent / "reports"


@dataclass
class FailureDetail:
    """Details of a failed evaluation test case."""
    case_id: str
    input: str
    reason: str
    actual_route: Optional[str] = None
    actual_tool: Optional[str] = None


@dataclass
class IntentRegressionDiff:
    """Comparison results for intent classification and tool execution."""
    baseline_score: float
    current_score: float
    score_delta: float
    baseline_passed: int
    current_passed: int
    baseline_total: int
    current_total: int
    baseline_failures_count: int
    current_failures_count: int
    new_failures: List[FailureDetail] = field(default_factory=list)
    has_regression: bool = False
    regression_reasons: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "baseline_score": self.baseline_score,
            "current_score": self.current_score,
            "score_delta": self.score_delta,
            "baseline_passed": self.baseline_passed,
            "current_passed": self.current_passed,
            "baseline_total": self.baseline_total,
            "current_total": self.current_total,
            "baseline_failures_count": self.baseline_failures_count,
            "current_failures_count": self.current_failures_count,
            "new_failures": [
                {"case_id": f.case_id, "input": f.input, "reason": f.reason}
                for f in self.new_failures
            ],
            "has_regression": self.has_regression,
            "regression_reasons": self.regression_reasons,
        }


@dataclass
class TTFARegressionDiff:
    """Comparison results for TTFA voice latency profiling."""
    target_ms: float
    baseline_max_p95: float
    current_max_p95: float
    p95_delta: float
    baseline_overall_pass: bool
    current_overall_pass: bool
    has_regression: bool = False
    regression_reasons: List[str] = field(default_factory=list)
    category_diffs: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "target_ms": self.target_ms,
            "baseline_max_p95": self.baseline_max_p95,
            "current_max_p95": self.current_max_p95,
            "p95_delta": self.p95_delta,
            "baseline_overall_pass": self.baseline_overall_pass,
            "current_overall_pass": self.current_overall_pass,
            "has_regression": self.has_regression,
            "regression_reasons": self.regression_reasons,
            "category_diffs": self.category_diffs,
        }


@dataclass
class RegressionComparisonResult:
    """Full diff result comparing intent and TTFA runs against baseline."""
    has_regression: bool
    intent_diff: IntentRegressionDiff
    ttfa_diff: TTFARegressionDiff
    compared_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def format_diff(self) -> str:
        """
        Format the diff according to Phase 13 Task 55 specification:
        Intent Score:  96.0% → 94.0%  ⚠️  REGRESSION (-2.0%)
        TTFA p95:      510ms → 820ms  ❌  REGRESSION (above 800ms target)
        Failures added:
          - calendar-007: "Schedule a meeting for next Monday" → wrong date parsed
        """
        lines = []
        lines.append("=" * 80)
        lines.append(f"{'POIESIS HARNESS REGRESSION REPORT':^80}")
        lines.append("=" * 80)

        # 1. Intent Score Line
        i = self.intent_diff
        i_delta_str = f"({i.score_delta:+.1f}%)"
        if i.score_delta < 0 or i.has_regression:
            i_tag = f"⚠️  REGRESSION {i_delta_str}"
        elif i.score_delta > 0:
            i_tag = f"✅  IMPROVED {i_delta_str}"
        else:
            i_tag = f"✅  NO REGRESSION {i_delta_str}"
        lines.append(f"Intent Score:  {i.baseline_score:.1f}% → {i.current_score:.1f}%  {i_tag}")

        # 2. TTFA p95 Line
        t = self.ttfa_diff
        t_delta_str = f"({t.p95_delta:+.1f}ms)"
        if t.current_max_p95 > t.target_ms:
            t_tag = f"❌  REGRESSION (above {t.target_ms:.0f}ms target)"
        elif t.has_regression:
            t_tag = f"⚠️  REGRESSION {t_delta_str}"
        else:
            t_tag = f"✅  PASS (within {t.target_ms:.0f}ms target)"
        lines.append(f"TTFA p95:      {t.baseline_max_p95:.1f}ms → {t.current_max_p95:.1f}ms  {t_tag}")

        # 3. Failures Added
        lines.append("Failures added:")
        if i.new_failures:
            for f in i.new_failures:
                lines.append(f'  - {f.case_id}: "{f.input}" → {f.reason}')
        else:
            lines.append("  None")

        lines.append("=" * 80)
        status_text = (
            "❌ REGRESSION DETECTED"
            if self.has_regression
            else "✅ ALL CHECKS PASSED (No regressions vs baseline)"
        )
        lines.append(f"Status: {status_text}")
        lines.append("=" * 80)

        return "\n".join(lines)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "has_regression": self.has_regression,
            "compared_at": self.compared_at,
            "intent": self.intent_diff.to_dict(),
            "ttfa": self.ttfa_diff.to_dict(),
        }


class RegressionTracker:
    """
    Compares test harness runs with golden baseline and promotes new baselines.
    """

    def __init__(
        self,
        baseline_path: Optional[Path] = None,
        target_ttfa_ms: float = 800.0,
        intent_drop_threshold_pct: float = 0.0,
        latency_degrade_threshold_pct: float = 50.0,
    ) -> None:
        self.baseline_path = Path(baseline_path or DEFAULT_BASELINE_FILE)
        self.target_ttfa_ms = target_ttfa_ms
        self.intent_drop_threshold_pct = intent_drop_threshold_pct
        self.latency_degrade_threshold_pct = latency_degrade_threshold_pct

    def load_baseline(self, path: Optional[Path] = None) -> Dict[str, Any]:
        """Load baseline dictionary from JSON file."""
        target_path = Path(path or self.baseline_path)
        if not target_path.exists():
            raise FileNotFoundError(f"Baseline file not found at {target_path}")
        with open(target_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _extract_intent_dict(self, data: Any) -> Dict[str, Any]:
        """Normalize intent input to dict format."""
        if hasattr(data, "to_dict"):
            return data.to_dict()
        if isinstance(data, dict):
            # Check if nested under "intent"
            if "intent" in data and isinstance(data["intent"], dict):
                return data["intent"]
            return data
        raise ValueError(f"Unsupported intent data type: {type(data)}")

    def _extract_ttfa_dict(self, data: Any) -> Dict[str, Any]:
        """Normalize ttfa input to dict format."""
        if hasattr(data, "to_dict"):
            return data.to_dict()
        if isinstance(data, dict):
            # Check if nested under "ttfa"
            if "ttfa" in data and isinstance(data["ttfa"], dict):
                return data["ttfa"]
            return data
        raise ValueError(f"Unsupported TTFA data type: {type(data)}")

    def compare(
        self,
        current_intent: Any,
        current_ttfa: Any,
        baseline: Optional[Dict[str, Any]] = None,
    ) -> RegressionComparisonResult:
        """
        Compare current intent and TTFA metrics against baseline.
        """
        if baseline is None:
            baseline = self.load_baseline()

        b_intent = self._extract_intent_dict(baseline.get("intent", baseline))
        c_intent = self._extract_intent_dict(current_intent)

        b_ttfa = self._extract_ttfa_dict(baseline.get("ttfa", baseline))
        c_ttfa = self._extract_ttfa_dict(current_ttfa)

        # 1. Compare Intent
        intent_diff = self._compare_intent(b_intent, c_intent)

        # 2. Compare TTFA Latency
        ttfa_diff = self._compare_ttfa(b_ttfa, c_ttfa)

        has_regression = intent_diff.has_regression or ttfa_diff.has_regression

        return RegressionComparisonResult(
            has_regression=has_regression,
            intent_diff=intent_diff,
            ttfa_diff=ttfa_diff,
        )

    def _compare_intent(
        self, b_intent: Dict[str, Any], c_intent: Dict[str, Any]
    ) -> IntentRegressionDiff:
        baseline_score = float(b_intent.get("score_pct", 0.0))
        current_score = float(c_intent.get("score_pct", 0.0))
        score_delta = round(current_score - baseline_score, 2)

        baseline_passed = int(b_intent.get("passed", 0))
        current_passed = int(c_intent.get("passed", 0))
        baseline_total = int(b_intent.get("total_cases", 0))
        current_total = int(c_intent.get("total_cases", 0))

        b_failures = b_intent.get("failures", [])
        c_failures = c_intent.get("failures", [])

        baseline_failure_ids: Set[str] = {
            f.get("case_id") for f in b_failures if isinstance(f, dict) and f.get("case_id")
        }

        new_failures: List[FailureDetail] = []
        for f in c_failures:
            cid = f.get("case_id", "unknown")
            if cid not in baseline_failure_ids:
                reason = f.get("failure_reason") or "Failed scoring check"
                new_failures.append(
                    FailureDetail(
                        case_id=cid,
                        input=f.get("input", ""),
                        reason=reason,
                        actual_route=f.get("actual_route"),
                        actual_tool=f.get("actual_tool"),
                    )
                )

        regression_reasons: List[str] = []
        # Flag if score dropped beyond threshold
        if score_delta < -self.intent_drop_threshold_pct:
            regression_reasons.append(
                f"Intent score dropped by {-score_delta:.2f}% (from {baseline_score:.2f}% to {current_score:.2f}%)"
            )

        # Flag if new test cases failed
        if new_failures:
            regression_reasons.append(f"{len(new_failures)} new failing test cases detected")

        # Flag if total failures count increased
        if len(c_failures) > len(b_failures) and not new_failures:
            regression_reasons.append(
                f"Failures increased from {len(b_failures)} to {len(c_failures)}"
            )

        has_regression = len(regression_reasons) > 0

        return IntentRegressionDiff(
            baseline_score=baseline_score,
            current_score=current_score,
            score_delta=score_delta,
            baseline_passed=baseline_passed,
            current_passed=current_passed,
            baseline_total=baseline_total,
            current_total=current_total,
            baseline_failures_count=len(b_failures),
            current_failures_count=len(c_failures),
            new_failures=new_failures,
            has_regression=has_regression,
            regression_reasons=regression_reasons,
        )

    def _compare_ttfa(
        self, b_ttfa: Dict[str, Any], c_ttfa: Dict[str, Any]
    ) -> TTFARegressionDiff:
        target_ms = float(c_ttfa.get("target_ms", self.target_ttfa_ms))
        b_results = b_ttfa.get("results", [])
        c_results = c_ttfa.get("results", [])

        # Map by category
        b_cat_map = {r.get("category"): r for r in b_results if isinstance(r, dict)}
        c_cat_map = {r.get("category"): r for r in c_results if isinstance(r, dict)}

        # Find max p95
        b_p95_list = [r.get("p95_ms", 0.0) for r in b_results if isinstance(r, dict)]
        c_p95_list = [r.get("p95_ms", 0.0) for r in c_results if isinstance(r, dict)]

        baseline_max_p95 = round(max(b_p95_list), 2) if b_p95_list else 0.0
        current_max_p95 = round(max(c_p95_list), 2) if c_p95_list else 0.0
        p95_delta = round(current_max_p95 - baseline_max_p95, 2)

        baseline_overall_pass = bool(b_ttfa.get("overall_pass", True))
        current_overall_pass = bool(c_ttfa.get("overall_pass", True))

        regression_reasons: List[str] = []
        category_diffs: Dict[str, Dict[str, Any]] = {}

        # Category level checks
        for cat, c_res in c_cat_map.items():
            c_p95 = float(c_res.get("p95_ms", 0.0))
            b_res = b_cat_map.get(cat, {})
            b_p95 = float(b_res.get("p95_ms", 0.0)) if b_res else c_p95
            cat_delta = round(c_p95 - b_p95, 2)

            cat_passed = c_p95 <= target_ms
            category_diffs[cat] = {
                "baseline_p95": b_p95,
                "current_p95": c_p95,
                "delta_ms": cat_delta,
                "passed": cat_passed,
            }

            # Hard check: exceeding 800ms
            if c_p95 > target_ms:
                regression_reasons.append(
                    f"Category '{cat}' TTFA p95 ({c_p95:.1f}ms) exceeds {target_ms:.0f}ms target"
                )
            elif b_p95 > 0 and (cat_delta / b_p95 * 100.0) > self.latency_degrade_threshold_pct and cat_delta > 50.0:
                regression_reasons.append(
                    f"Category '{cat}' TTFA p95 degraded significantly by +{cat_delta:.1f}ms"
                )

        # Global checks
        if current_max_p95 > target_ms and not regression_reasons:
            regression_reasons.append(
                f"TTFA max p95 ({current_max_p95:.1f}ms) exceeds {target_ms:.0f}ms target"
            )

        if not current_overall_pass and not regression_reasons:
            regression_reasons.append("TTFA overall pass status failed")

        has_regression = len(regression_reasons) > 0

        return TTFARegressionDiff(
            target_ms=target_ms,
            baseline_max_p95=baseline_max_p95,
            current_max_p95=current_max_p95,
            p95_delta=p95_delta,
            baseline_overall_pass=baseline_overall_pass,
            current_overall_pass=current_overall_pass,
            has_regression=has_regression,
            regression_reasons=regression_reasons,
            category_diffs=category_diffs,
        )

    def promote(
        self,
        current_intent: Any,
        current_ttfa: Any,
        baseline_path: Optional[Path] = None,
    ) -> Path:
        """
        Explicitly promote current run results to new golden baseline.
        """
        target_path = Path(baseline_path or self.baseline_path)
        target_path.parent.mkdir(parents=True, exist_ok=True)

        intent_data = self._extract_intent_dict(current_intent)
        ttfa_data = self._extract_ttfa_dict(current_ttfa)

        baseline_payload = {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "intent": {
                "total_cases": intent_data.get("total_cases", 0),
                "passed": intent_data.get("passed", 0),
                "failed": intent_data.get("failed", 0),
                "score_pct": intent_data.get("score_pct", 0.0),
                "pass_rate_pct": intent_data.get("pass_rate_pct", 0.0),
                "failures": intent_data.get("failures", []),
            },
            "ttfa": {
                "target_ms": ttfa_data.get("target_ms", self.target_ttfa_ms),
                "overall_pass": ttfa_data.get("overall_pass", True),
                "results": [
                    {
                        "category": r.get("category"),
                        "transcript": r.get("transcript"),
                        "p95_ms": r.get("p95_ms"),
                        "mean_ms": r.get("mean_ms"),
                        "pass": r.get("pass"),
                    }
                    for r in ttfa_data.get("results", [])
                    if isinstance(r, dict)
                ],
            },
        }

        with open(target_path, "w", encoding="utf-8") as f:
            json.dump(baseline_payload, f, indent=2)

        return target_path

    @staticmethod
    def find_latest_reports(
        reports_dir: Optional[Path] = None,
    ) -> Tuple[Optional[Path], Optional[Path]]:
        """Find the most recent intent and TTFA report JSON files."""
        dir_path = Path(reports_dir or DEFAULT_REPORTS_DIR)
        if not dir_path.exists():
            return None, None

        intent_files = sorted(dir_path.glob("intent_*.json"))
        ttfa_files = sorted(dir_path.glob("ttfa_*.json"))

        latest_intent = intent_files[-1] if intent_files else None
        latest_ttfa = ttfa_files[-1] if ttfa_files else None

        return latest_intent, latest_ttfa
