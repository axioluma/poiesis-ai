# You can now run live LLM evaluation from your CLI anytime:

## Evaluate a specific category (e.g. system commands, 12 cases in 7s)
    python -m poiesis.harness eval-live-llm --tag system

## Evaluate tasks (20 cases)
    python -m poiesis.harness eval-live-llm --tag task

## Quick sample of 5 cases
    python -m poiesis.harness eval-live-llm --max-cases 5

## Full 98 capability benchmark
    python -m poiesis.harness eval-live-llm --concurrency 6

## Whenever you run new evaluations 
python -m poiesis.harness eval-live-llm or python -m poiesis.harness run
### simply update the dashboard with:
python scripts/generate_dashboard.py

## Live Hardware Voice Loop Test (Mic -> STT -> LLM -> TTS -> Speaker)
python scripts/test_voice_loop.py