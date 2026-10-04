"""
Tests for Intent Scoring Rubric and Harness Runner (TASK-053).
"""
import asyncio
import json
from pathlib import Path
import pytest

from tests.harness.dataset import EvalTestCase, load_all_eval_cases
from tests.harness.scorers.intent_scorer import IntentScorer
from tests.harness.runners.intent_runner import IntentRunner, REPORTS_DIR


def test_scorer_rubric_perfect_case():
    """Verify 4/4 points awarded for an exact matching case."""
    scorer = IntentScorer()
    case = EvalTestCase(
        id="test-1",
        input="Remind me to buy milk at 10 AM",
        expected_route="organizer",
        expected_tool="create_task",
        expected_args={"title": "Buy milk", "due_at": "10:00 AM"},
    )
    result = scorer.score(
        case=case,
        actual_route="organizer",
        actual_tool="create_task",
        actual_args={"title": "Buy milk", "due_at": "10:00 AM"},
    )
    assert result.total_points == 4.0
    assert result.max_points == 4.0
    assert result.passed is True
    assert result.score_pct == 100.0
    assert result.checks["route"].passed is True
    assert result.checks["tool"].passed is True
    assert result.checks["args_presence"].passed is True
    assert result.checks["args_values"].passed is True


def test_scorer_rubric_route_mismatch():
    """Verify route mismatch drops 1 pt and fails case."""
    scorer = IntentScorer()
    case = EvalTestCase(
        id="test-2",
        input="Lower the volume",
        expected_route="manager",
        expected_tool="set_volume",
        expected_args={"delta": -15},
    )
    result = scorer.score(
        case=case,
        actual_route="organizer",
        actual_tool="set_volume",
        actual_args={"delta": -15},
    )
    assert result.checks["route"].passed is False
    assert result.checks["tool"].passed is True
    assert result.passed is False  # Route match is required to pass
    assert result.total_points == 3.0


def test_scorer_rubric_tool_mismatch():
    """Verify wrong tool selected drops 1 pt."""
    scorer = IntentScorer()
    case = EvalTestCase(
        id="test-3",
        input="List my tasks",
        expected_route="organizer",
        expected_tool="list_tasks",
        expected_args={},
    )
    result = scorer.score(
        case=case,
        actual_route="organizer",
        actual_tool="create_task",
        actual_args={},
    )
    assert result.checks["tool"].passed is False
    assert result.checks["route"].passed is True
    assert result.total_points == 3.0


def test_scorer_rubric_missing_args():
    """Verify missing expected arguments drops points."""
    scorer = IntentScorer()
    case = EvalTestCase(
        id="test-4",
        input="Create task buy milk at 10 AM",
        expected_route="organizer",
        expected_tool="create_task",
        expected_args={"title": "Buy milk", "due_at": "10:00 AM"},
    )
    result = scorer.score(
        case=case,
        actual_route="organizer",
        actual_tool="create_task",
        actual_args={"title": "Buy milk"},  # missing due_at
    )
    assert result.checks["args_presence"].passed is False
    assert result.checks["args_values"].passed is False
    assert result.total_points == 2.0
    assert result.passed is False


def test_scorer_rubric_fuzzy_tolerance():
    """Verify fuzzy matching for date and title queries."""
    scorer = IntentScorer()
    case = EvalTestCase(
        id="test-5",
        input="Move report to Friday",
        expected_route="organizer",
        expected_tool="update_task",
        expected_args={"title_query": "report", "due_at": "Friday"},
    )
    result = scorer.score(
        case=case,
        actual_route="organizer",
        actual_tool="update_task",
        actual_args={"title": "Quarterly Report", "due_date": "Friday afternoon"},
    )
    assert result.checks["args_presence"].passed is True
    assert result.checks["args_values"].passed is True
    assert result.total_points == 4.0
    assert result.passed is True


@pytest.mark.asyncio
async def test_intent_runner_full_dataset_execution():
    """Verify runner executes all 98 dataset cases, outputs report, and meets accuracy target."""
    runner = IntentRunner()
    cases = load_all_eval_cases()
    assert len(cases) >= 50

    report = await runner.run(cases=cases)
    report.print_summary_table(cases=cases)

    # 1. Basic validation
    assert report.total_cases == len(cases)
    assert report.passed_cases >= int(len(cases) * 0.95), (
        f"Expected >= 95% pass rate, got {report.pass_rate_pct}%"
    )
    assert report.overall_score_pct >= 95.0

    # 2. Check JSON report writing
    saved_path = report.save()
    assert saved_path.exists()
    assert saved_path.stat().st_size > 0

    with open(saved_path, "r", encoding="utf-8") as f:
        data = json.load(f)
        assert data["total_cases"] == len(cases)
        assert "score_pct" in data
        assert "by_tag" in data
        assert "task" in data["by_tag"]
        assert "benchmark" in data["by_tag"]
