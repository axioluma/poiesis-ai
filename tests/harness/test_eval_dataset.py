"""
Unit and Schema validation tests for Eval Dataset (TASK-052).
"""
from pathlib import Path
import pytest
from tests.harness.dataset import (
    DATASETS_DIR,
    load_all_eval_cases,
    load_dataset_file,
    get_benchmark_cases,
    get_cases_by_tag,
)


EXPECTED_DATASET_FILES = [
    "task_commands.jsonl",
    "routine_commands.jsonl",
    "calendar_commands.jsonl",
    "reminder_commands.jsonl",
    "email_commands.jsonl",
    "system_commands.jsonl",
    "memory_commands.jsonl",
    "specialist_mode.jsonl",
    "edge_cases.jsonl",
]

CANONICAL_BENCHMARK_PROMPTS = [
    "Remind me to buy milk at 10 AM.",
    "Add cycling at 6 PM every day starting tomorrow.",
    "Move my report task to Friday.",
    "Mark the database task as done.",
    "What meetings do I have tomorrow?",
    "Find me an hour to work on Poiesis tomorrow.",
    "Find the email from Rahul about the project.",
    "Draft an email to my professor asking for an extension.",
    "Lower the volume.",
    "I want to talk to my Organizer.",
    "Back to Manager.",
]


def test_dataset_directory_and_files_exist():
    """Verify all 9 capability area dataset files exist."""
    assert DATASETS_DIR.exists(), f"Datasets directory does not exist: {DATASETS_DIR}"
    assert DATASETS_DIR.is_dir()

    for filename in EXPECTED_DATASET_FILES:
        filepath = DATASETS_DIR / filename
        assert filepath.exists(), f"Missing dataset file: {filename}"
        assert filepath.stat().st_size > 0, f"Dataset file is empty: {filename}"


def test_dataset_minimum_case_count():
    """Verify total test case count exceeds minimum requirement of 50 cases."""
    all_cases = load_all_eval_cases()
    assert len(all_cases) >= 50, f"Expected at least 50 test cases, found {len(all_cases)}"
    assert len(all_cases) >= 90, f"Expected full coverage >= 90 cases, found {len(all_cases)}"


def test_dataset_unique_ids():
    """Verify every test case across all files has a globally unique ID."""
    all_cases = load_all_eval_cases()
    ids = [c.id for c in all_cases]
    unique_ids = set(ids)
    duplicates = [cid for cid in ids if ids.count(cid) > 1]
    assert len(ids) == len(unique_ids), f"Duplicate IDs found: {set(duplicates)}"


def test_dataset_schema_and_fields():
    """Verify every case adheres to required EvalTestCase schema."""
    all_cases = load_all_eval_cases()
    for case in all_cases:
        assert case.id and isinstance(case.id, str), f"Invalid ID in case: {case}"
        assert case.input and isinstance(case.input, str), f"Invalid input in case {case.id}"
        assert case.expected_route in {"manager", "organizer", "system", "policy_block"}, (
            f"Invalid expected_route '{case.expected_route}' in case {case.id}"
        )
        assert isinstance(case.expected_args, dict), (
            f"expected_args must be a dict in case {case.id}"
        )
        assert isinstance(case.tags, list), f"tags must be a list in case {case.id}"
        assert len(case.tags) > 0, f"tags cannot be empty in case {case.id}"


def test_canonical_benchmark_commands_covered():
    """Verify all 11 PRD benchmark commands (section 54) are present in the dataset."""
    benchmark_cases = get_benchmark_cases()
    benchmark_inputs = {c.input for c in benchmark_cases}

    for canonical in CANONICAL_BENCHMARK_PROMPTS:
        assert canonical in benchmark_inputs, f"Missing canonical benchmark prompt: '{canonical}'"

    assert len(benchmark_cases) == 11, f"Expected 11 benchmark cases, got {len(benchmark_cases)}"


def test_benchmark_variants_covered():
    """Verify each benchmark command has at least 3 distinct phrasing variants."""
    variant_cases = get_cases_by_tag("benchmark_variant")
    assert len(variant_cases) >= 11 * 3, (
        f"Expected at least 33 benchmark variant cases, got {len(variant_cases)}"
    )


def test_edge_and_safety_cases_covered():
    """Verify edge cases and policy/safety cases are covered."""
    edge_cases = get_cases_by_tag("edge")
    assert len(edge_cases) >= 5, f"Expected >= 5 edge cases, got {len(edge_cases)}"

    policy_cases = [c for c in load_all_eval_cases() if any("policy" in t or "security" in t for t in c.tags)]
    assert len(policy_cases) >= 5, f"Expected >= 5 policy/safety cases, got {len(policy_cases)}"
