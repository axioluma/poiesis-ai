#!/usr/bin/env bash
set -e

# Poiesis Harness Runner (TASK-055)
# Executes Intent Classification & TTFA Latency evaluation and compares with baseline.json
# Suitable for automated CI pipelines (runs headless, offline, without mic or GUI).

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

export PYTHONPATH="$PROJECT_ROOT:$PROJECT_ROOT/src:${PYTHONPATH:-}"

echo "Running Poiesis Phase 13 Evaluation Harness with baseline comparison..."
python -m poiesis.harness run --compare-baseline "$@"
