"""
Unit Tests for Regression Tracking System (TASK-055).

Tests:
1. Successful comparison when current metrics match or improve vs baseline
2. Intent score drop regression detection
3. TTFA latency exceeding 800ms regression detection
4. Detection of newly failing test cases with detailed failure reasons
5. Formatted diff output verification
6. Baseline promotion explicitly updates baseline file
7. CLI runner integration
"""
import json
from pathlib import Path
import pytest
from unittest.mock import patch

from tests.harness.runners.regression_tracker import (
    RegressionTracker,
    FailureDetail,
    IntentRegressionDiff,
    TTFARegressionDiff,
    RegressionComparisonResult,
)


@pytest.fixture
def sample_baseline_data():
    return {
        "updated_at": "2026-10-04T00:00:00Z",
        "intent": {
            "total_cases": 10,
            "passed": 10,
            "failed": 0,
            "score_pct": 98.0,
            "pass_rate_pct": 100.0,
            "failures": [],
        },
        "ttfa": {
            "target_ms": 800.0,
            "overall_pass": True,
            "results": [
                {
                    "category": "short_direct",
                    "transcript": "Lower volume",
                    "p95_ms": 60.0,
                    "mean_ms": 55.0,
                    "pass": True,
                },
                {
                    "category": "long_planning",
                    "transcript": "Plan my week",
                    "p95_ms": 100.0,
                    "mean_ms": 90.0,
                    "pass": True,
                },
            ],
        },
    }


@pytest.fixture
def tracker(tmp_path, sample_baseline_data):
    baseline_file = tmp_path / "baseline.json"
    with open(baseline_file, "w", encoding="utf-8") as f:
        json.dump(sample_baseline_data, f)
    return RegressionTracker(baseline_path=baseline_file)


def test_compare_clean_run_no_regression(tracker, sample_baseline_data):
    """Clean run with matching or improved metrics should have has_regression=False."""
    current_intent = {
        "total_cases": 10,
        "passed": 10,
        "failed": 0,
        "score_pct": 98.0,
        "failures": [],
    }
    current_ttfa = {
        "target_ms": 800.0,
        "overall_pass": True,
        "results": [
            {"category": "short_direct", "p95_ms": 58.0, "pass": True},
            {"category": "long_planning", "p95_ms": 95.0, "pass": True},
        ],
    }

    result = tracker.compare(current_intent, current_ttfa)

    assert result.has_regression is False
    assert result.intent_diff.has_regression is False
    assert result.ttfa_diff.has_regression is False
    assert result.intent_diff.score_delta == 0.0
    assert len(result.intent_diff.new_failures) == 0

    diff_text = result.format_diff()
    assert "ALL CHECKS PASSED" in diff_text
    assert "NO REGRESSION" in diff_text


def test_detect_intent_score_drop_regression(tracker):
    """Tracker correctly flags regression when intent score drops."""
    current_intent = {
        "total_cases": 10,
        "passed": 8,
        "failed": 2,
        "score_pct": 92.0,  # Dropped from 98.0% to 92.0%
        "failures": [
            {"case_id": "c-1", "input": "Turn on lights", "failure_reason": "Tool mismatch"},
            {"case_id": "c-2", "input": "Check mail", "failure_reason": "Route mismatch"},
        ],
    }
    current_ttfa = {
        "target_ms": 800.0,
        "overall_pass": True,
        "results": [
            {"category": "short_direct", "p95_ms": 60.0, "pass": True},
        ],
    }

    result = tracker.compare(current_intent, current_ttfa)

    assert result.has_regression is True
    assert result.intent_diff.has_regression is True
    assert result.intent_diff.score_delta == -6.0
    assert len(result.intent_diff.new_failures) == 2

    diff_text = result.format_diff()
    assert "⚠️  REGRESSION (-6.0%)" in diff_text
    assert 'c-1: "Turn on lights" → Tool mismatch' in diff_text
    assert 'c-2: "Check mail" → Route mismatch' in diff_text
    assert "REGRESSION DETECTED" in diff_text


def test_detect_ttfa_exceeding_target_regression(tracker):
    """Tracker correctly flags regression when TTFA p95 exceeds 800ms."""
    current_intent = {
        "total_cases": 10,
        "passed": 10,
        "failed": 0,
        "score_pct": 98.0,
        "failures": [],
    }
    current_ttfa = {
        "target_ms": 800.0,
        "overall_pass": False,
        "results": [
            {
                "category": "short_direct",
                "p95_ms": 850.0,  # Exceeds 800ms!
                "pass": False,
            }
        ],
    }

    result = tracker.compare(current_intent, current_ttfa)

    assert result.has_regression is True
    assert result.ttfa_diff.has_regression is True
    assert result.ttfa_diff.current_max_p95 == 850.0

    diff_text = result.format_diff()
    assert "❌  REGRESSION (above 800ms target)" in diff_text
    assert "REGRESSION DETECTED" in diff_text


def test_newly_failing_cases_isolation(tracker, tmp_path):
    """Tracker accurately distinguishes existing baseline failures from newly added failures."""
    # Baseline already had case-001 failing
    baseline_with_failure = {
        "updated_at": "2026-10-04T00:00:00Z",
        "intent": {
            "total_cases": 5,
            "passed": 4,
            "failed": 1,
            "score_pct": 90.0,
            "failures": [
                {"case_id": "case-001", "input": "Old known fail", "failure_reason": "Unresolved"}
            ],
        },
        "ttfa": {"target_ms": 800.0, "overall_pass": True, "results": []},
    }
    custom_baseline = tmp_path / "custom_baseline.json"
    with open(custom_baseline, "w", encoding="utf-8") as f:
        json.dump(baseline_with_failure, f)

    custom_tracker = RegressionTracker(baseline_path=custom_baseline)

    # Current run has old case-001 AND new case-002 failing
    current_intent = {
        "total_cases": 5,
        "passed": 3,
        "failed": 2,
        "score_pct": 80.0,
        "failures": [
            {"case_id": "case-001", "input": "Old known fail", "failure_reason": "Unresolved"},
            {"case_id": "case-002", "input": "Brand new regression", "failure_reason": "Crash on parse"},
        ],
    }
    current_ttfa = {"target_ms": 800.0, "overall_pass": True, "results": []}

    result = custom_tracker.compare(current_intent, current_ttfa)

    # Only case-002 is in new_failures
    assert len(result.intent_diff.new_failures) == 1
    assert result.intent_diff.new_failures[0].case_id == "case-002"
    assert result.intent_diff.new_failures[0].input == "Brand new regression"


def test_baseline_promotion_explicit(tmp_path):
    """Promoting baseline explicitly writes updated data to baseline file."""
    promo_file = tmp_path / "promoted_baseline.json"
    tracker = RegressionTracker(baseline_path=promo_file)

    intent_data = {
        "total_cases": 50,
        "passed": 49,
        "failed": 1,
        "score_pct": 98.5,
        "pass_rate_pct": 98.0,
        "failures": [{"case_id": "c-10", "input": "test", "failure_reason": "wrong"}],
    }
    ttfa_data = {
        "target_ms": 800.0,
        "overall_pass": True,
        "results": [
            {"category": "short_direct", "transcript": "hi", "p95_ms": 55.2, "mean_ms": 50.1, "pass": True}
        ],
    }

    assert not promo_file.exists()
    promoted_path = tracker.promote(intent_data, ttfa_data)
    assert promoted_path.exists()

    with open(promo_file, "r", encoding="utf-8") as f:
        saved = json.load(f)

    assert saved["intent"]["score_pct"] == 98.5
    assert saved["intent"]["passed"] == 49
    assert len(saved["intent"]["failures"]) == 1
    assert saved["ttfa"]["results"][0]["p95_ms"] == 55.2


def test_missing_baseline_raises_error(tmp_path):
    """Loading a non-existent baseline file raises FileNotFoundError."""
    tracker = RegressionTracker(baseline_path=tmp_path / "non_existent.json")
    with pytest.raises(FileNotFoundError):
        tracker.load_baseline()
