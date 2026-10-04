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
) -> int:
    """Execute both intent evaluation and TTFA latency profiling."""
    print("=" * 80)
    print(f"{'STARTING POIESIS EVALUATION & LATENCY HARNESS':^80}")
    print("=" * 80)

    # 1. Run Intent Classification & Tool Calling Harness
    print("\n[1/2] Running Intent Classification & Tool Selection Harness...")
    intent_runner = IntentRunner()
    intent_report = await intent_runner.run(tag=tag)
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
