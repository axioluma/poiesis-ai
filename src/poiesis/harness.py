"""
Poiesis Harness CLI Entrypoint (TASK-055).

Provides unified command-line execution for:
- Running full harness (Intent eval + TTFA latency profiling)
- Comparing latest run against golden baseline (--compare-baseline)
- Promoting current results to baseline (promote-baseline)
"""
import argparse
import asyncio
import json
from pathlib import Path
import sys
from typing import Optional

# Ensure workspace root is in sys.path
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from tests.harness.runners.intent_runner import IntentRunner
from tests.harness.runners.ttfa_runner import TTFARunner
from tests.harness.runners.regression_tracker import (
    RegressionTracker,
    DEFAULT_BASELINE_FILE,
)


async def run_harness_command(
    compare_baseline: bool = False,
    baseline_path: Optional[Path] = None,
    tag: Optional[str] = None,
    save_reports: bool = True,
    ttfa_runs: int = 5,
    live_llm: bool = False,
    concurrency: int = 5,
    max_cases: Optional[int] = None,
) -> int:
    """Execute both intent evaluation and TTFA latency profiling."""
    print("=" * 80)
    mode_str = "LIVE LLM PROVIDER" if live_llm else "OFFLINE DETERMINISTIC HARNESS"
    print(f"{f'STARTING POIESIS EVALUATION ({mode_str})':^80}")
    print("=" * 80)

    # 1. Run Intent Classification & Tool Calling Harness
    print(f"\n[1/2] Running Intent Classification & Tool Selection Harness (Live: {live_llm})...")
    intent_runner = IntentRunner(use_live_llm=live_llm, concurrency=concurrency)
    intent_report = await intent_runner.run(tag=tag, max_cases=max_cases)
    if save_reports:
        saved_intent_path = intent_report.save()
        print(f"Intent report saved to: {saved_intent_path}")
    intent_report.print_summary_table()

    # 2. Run TTFA Voice Pipeline Profiling Harness
    print("\n[2/2] Running TTFA Voice Pipeline Latency Profiling...")
    ttfa_runner = TTFARunner(runs_per_case=ttfa_runs)
    ttfa_report = await ttfa_runner.run()
    if save_reports:
        saved_ttfa_path = ttfa_report.save()
        print(f"TTFA report saved to: {saved_ttfa_path}")
    ttfa_report.print_summary_table()

    # 3. Baseline Comparison if requested
    if compare_baseline:
        print("\n[3/3] Comparing Run Against Golden Baseline...")
        tracker = RegressionTracker(baseline_path=baseline_path)
        try:
            diff = tracker.compare(intent_report, ttfa_report)
        except FileNotFoundError as e:
            print(f"Error: {e}")
            print("Run 'python -m poiesis.harness promote-baseline' to establish an initial baseline.")
            return 1

        print(diff.format_diff())
        if diff.has_regression:
            return 1
        return 0

    if not ttfa_report.overall_pass:
        print("Warning: TTFA profiling exceeded latency targets.")
        return 1

    return 0


async def promote_baseline_command(
    baseline_path: Optional[Path] = None,
    use_latest: bool = False,
) -> int:
    """Promote results to tests/harness/baseline.json."""
    tracker = RegressionTracker(baseline_path=baseline_path)

    if use_latest:
        intent_f, ttfa_f = tracker.find_latest_reports()
        if not intent_f or not ttfa_f:
            print("Error: No existing reports found in tests/harness/reports/.")
            print("Running full harness first...")
            use_latest = False
        else:
            with open(intent_f, "r", encoding="utf-8") as f:
                intent_data = json.load(f)
            with open(ttfa_f, "r", encoding="utf-8") as f:
                ttfa_data = json.load(f)
            dest = tracker.promote(intent_data, ttfa_data)
            print(f"Baseline successfully promoted to {dest} (using latest reports)")
            return 0

    print("Running full evaluation suite before promoting baseline...")
    intent_runner = IntentRunner()
    intent_report = await intent_runner.run()
    intent_report.save()

    ttfa_runner = TTFARunner()
    ttfa_report = await ttfa_runner.run()
    ttfa_report.save()

    dest = tracker.promote(intent_report, ttfa_report)
    print(f"Baseline successfully promoted to {dest}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="poiesis.harness",
        description="Poiesis Phase 13 Test Harness & Regression Tracking",
    )
    subparsers = parser.add_subparsers(dest="command", help="Harness command")

    # Command: run
    run_parser = subparsers.add_parser("run", help="Run harness")
    run_parser.add_argument(
        "--compare-baseline",
        action="store_true",
        help="Compare run results against saved baseline.json and exit 1 on regression",
    )
    run_parser.add_argument(
        "--baseline",
        type=Path,
        default=DEFAULT_BASELINE_FILE,
        help="Path to baseline.json file",
    )
    run_parser.add_argument(
        "--tag",
        type=str,
        default=None,
        help="Optional tag filter for eval cases (e.g. system, calendar)",
    )
    run_parser.add_argument(
        "--no-save",
        action="store_true",
        help="Do not save reports to disk",
    )
    run_parser.add_argument(
        "--ttfa-runs",
        type=int,
        default=5,
        help="Number of runs per scenario for TTFA latency measurement",
    )

    run_parser.add_argument(
        "--live-llm",
        action="store_true",
        help="Use the live configured LLM provider instead of deterministic mock",
    )
    run_parser.add_argument(
        "--concurrency",
        type=int,
        default=5,
        help="Concurrency limit for live LLM requests (default: 5)",
    )
    run_parser.add_argument(
        "--max-cases",
        type=int,
        default=None,
        help="Max number of test cases to run (useful for quick evaluation)",
    )

    # Command: eval-live-llm
    live_parser = subparsers.add_parser(
        "eval-live-llm", help="Benchmark live LLM routing and tool-calling accuracy"
    )
    live_parser.add_argument(
        "--tag",
        type=str,
        default=None,
        help="Optional tag filter for eval cases (e.g. system, calendar, task)",
    )
    live_parser.add_argument(
        "--max-cases",
        type=int,
        default=None,
        help="Maximum cases to evaluate (e.g. 10)",
    )
    live_parser.add_argument(
        "--concurrency",
        type=int,
        default=5,
        help="Concurrency limit for LLM requests (default: 5)",
    )
    live_parser.add_argument(
        "--no-save",
        action="store_true",
        help="Do not save reports to disk",
    )

    # Command: promote-baseline
    promote_parser = subparsers.add_parser(
        "promote-baseline", help="Promote results to new baseline.json"
    )
    promote_parser.add_argument(
        "--baseline",
        type=Path,
        default=DEFAULT_BASELINE_FILE,
        help="Target baseline.json path",
    )
    promote_parser.add_argument(
        "--use-latest",
        action="store_true",
        help="Promote from latest existing reports without re-running harness",
    )

    return parser


async def eval_live_llm_command(
    tag: Optional[str] = None,
    max_cases: Optional[int] = None,
    concurrency: int = 5,
    save_reports: bool = True,
) -> int:
    """Benchmark the live LLM provider directly."""
    from poiesis.config import settings
    print("=" * 80)
    print(f"{'POIESIS LIVE LLM EVALUATION':^80}")
    print("=" * 80)
    print(f"Provider:    {settings.LLM_PROVIDER.value}")
    model_name = getattr(settings, "LOCAL_LLM_URL", "default") if settings.LLM_PROVIDER.value == "local" else "@cf/meta/llama-3.1-8b-instruct"
    print(f"Model:       {model_name}")
    print(f"Concurrency: {concurrency}")
    if tag:
        print(f"Tag Filter:  {tag}")
    if max_cases:
        print(f"Max Cases:   {max_cases}")
    print("-" * 80)

    runner = IntentRunner(use_live_llm=True, concurrency=concurrency)
    report = await runner.run(tag=tag, max_cases=max_cases)

    if save_reports:
        saved_path = report.save()
        print(f"\nLive LLM evaluation report saved to: {saved_path}")

    report.print_summary_table(report.cases)
    return 0


def main() -> None:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    if args.command == "run":
        exit_code = asyncio.run(
            run_harness_command(
                compare_baseline=args.compare_baseline,
                baseline_path=args.baseline,
                tag=args.tag,
                save_reports=not args.no_save,
                ttfa_runs=args.ttfa_runs,
                live_llm=args.live_llm,
                concurrency=args.concurrency,
                max_cases=args.max_cases,
            )
        )
        sys.exit(exit_code)

    elif args.command == "eval-live-llm":
        exit_code = asyncio.run(
            eval_live_llm_command(
                tag=args.tag,
                max_cases=args.max_cases,
                concurrency=args.concurrency,
                save_reports=not args.no_save,
            )
        )
        sys.exit(exit_code)

    elif args.command == "promote-baseline":
        exit_code = asyncio.run(
            promote_baseline_command(
                baseline_path=args.baseline,
                use_latest=args.use_latest,
            )
        )
        sys.exit(exit_code)

    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
