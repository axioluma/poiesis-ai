# Testing Strategy & Harness Guide

**Version:** V1.1  
**Current test file:** `tests/test_evaluation.py` (5 tests, ~15–20 seconds runtime)

---

## 1. Test Taxonomy

| Category | Description | Requires Hardware | File Pattern |
|---|---|---|---|
| **Unit** | Single function/class in isolation. Mocks all I/O and DB. | No | `tests/unit/test_*.py` |
| **Integration** | Multiple components working together. Real SQLite, mock audio/network. | No | `tests/integration/test_*.py` |
| **E2E / Evaluation** | Full `PoiesisApp` stack. Real Ollama, real Laya on CUDA, real SQLite. | Yes (GPU + Ollama) | `tests/test_evaluation.py` |
| **Hardware** | Tests that touch mic, speaker, GPU VRAM directly. | Yes | `tests/hardware/test_*.py` |

---

## 2. Current Test Inventory

### `tests/test_evaluation.py`

The only test file as of V1.1. Uses the full `PoiesisApp` stack.

| Test | Scenario | Expected Route | Expected Tool |
|---|---|---|---|
| (Fill after Phase 9 benchmarks) | — | — | — |

**File-to-scenario mapping:** This file tests queries from `docs/INTENT_EVALUATION_QUESTIONS.md`. Queries are parsed from the markdown table and run through `PoiesisApp.run()`.

**Evaluation pillars per query:**
1. **Route:** Did Laya route to the correct subsystem? (`ORGANIZER_DELEGATE`, `LOCAL_SYSTEM`, `DIRECT_RESPONSE`)
2. **Action:** Did Laya identify the correct action? (`set_volume`, `create_task`, etc.)
3. **Tool:** Was the correct tool selected and executed with correct arguments?
4. **Reply:** Is the agent's reply voice-first (no markdown, no bullets, no jargon)?

---

## 3. Hardware Teardown Checklist (MANDATORY)

> [!CAUTION]
> Per `AGENTS.md`: every test that touches hardware, GPU VRAM, subprocesses, DB connections, or background workers **MUST** release them in teardown. Failure causes RAM leaks, GPU VRAM exhaustion, and OS/IDE crashes.

Any test that uses `PoiesisApp`, Laya, Ollama, audio devices, or SQLite must include:

```python
@pytest.fixture(scope="module")
async def app():
    """Full PoiesisApp fixture with mandatory teardown."""
    poiesis_app = PoiesisApp()
    await poiesis_app.initialize()
    yield poiesis_app
    # === MANDATORY TEARDOWN ===
    await poiesis_app.shutdown()          # Calls Laya adapter close() + empty_cache()
    import torch
    if torch.cuda.is_available():
        torch.cuda.empty_cache()          # Release Laya VRAM
    # Ollama connection is HTTP — no explicit close needed
    # SQLite connection is closed in shutdown()
```

**Teardown checklist per resource type:**

| Resource | How to Release |
|---|---|
| Laya GPU VRAM | `laya_adapter.close()` + `torch.cuda.empty_cache()` |
| Ollama (HTTP) | No explicit close needed — stateless HTTP |
| SQLite | `db.close()` — called inside `PoiesisApp.shutdown()` |
| ChromaDB | `chroma_client.close()` if opened explicitly |
| Audio sink/mic | `audio_device.close()` — never open audio in automated tests |
| Subprocess / Popen | `proc.terminate(); proc.wait()` |
| WebSocket | `ws.close()` |
| Background tasks (asyncio) | `task.cancel(); await asyncio.gather(*tasks, return_exceptions=True)` |

---

## 4. Running Tests

```bash
# Full test suite
uv run pytest

# Evaluation tests only
uv run pytest tests/test_evaluation.py -v

# With structured log output visible
uv run pytest tests/test_evaluation.py -v -s

# Skip hardware-dependent tests (when GPU/Ollama not available)
uv run pytest -m "not hardware"

# Run a specific test by name
uv run pytest tests/test_evaluation.py::test_create_task -v

# With timing info (useful for latency benchmarks)
uv run pytest --durations=10
```

---

## 5. V1.1 Benchmark Baseline Tables

Run after Phase 9 and fill in measured values. These become the regression floor — any future change that degrades these numbers requires an explanation.

### Laya Classification Accuracy

| Domain | Total Queries | Correct | Accuracy | Target |
|---|---|---|---|---|
| System Hardware & App Controls | 10 | — | — | ≥ 90% |
| Tasks & Todo Management | 7 | — | — | ≥ 90% |
| Reminders | 5 | — | — | ≥ 90% |
| Calendar & Events | 6 | — | — | ≥ 90% |
| Daily Routines | 6 | — | — | ≥ 90% |
| Email Workflows | 7 | — | — | ≥ 90% |
| **Total** | **41** | — | — | **≥ 90%** |

### Latency Benchmarks

| Metric | Measured | Target |
|---|---|---|
| Laya inference (p95) | — ms | ≤ 30 ms |
| LLM TTFT — local Ollama (p95) | — ms | ≤ 500 ms |
| Time-to-First-Audio (TTFA) full pipeline | — ms | ≤ 1200 ms |
| Memory command fast path | — ms | < 5 ms |
| Time/date fast path | — ms | < 5 ms |

### Memory Footprint

| Component | VRAM | RAM |
|---|---|---|
| Laya (FP16 CUDA) | ~850 MB | — |
| Ollama `qwen2.5:1.5b` (2048 ctx) | — | ~1.1 GB |
| ChromaDB | — | ~150 MB |
| **Total at rest** | **~850 MB** | **~1.5 GB** |

---

## 6. Adding New Benchmark Scenarios

When new tools are added in V1.2+, extend the evaluation in this order:

1. Add the seed query to `docs/INTENT_EVALUATION_QUESTIONS.md` with the correct expected route and tool
2. The `test_evaluation.py` parser automatically picks up new rows from the markdown table
3. Verify the new test passes before merging the new tool

**Do not write a separate test file per tool.** All evaluation scenarios live in the shared markdown table and are run by `test_evaluation.py`.

---

## 7. Test Scenarios Reference (`Test-senerios.md`)

`docs/Test-senerios.md` describes scenarios but is not connected to any test function. Until formal test files are written for each scenario category, treat this file as a planning reference only.

**V1.2 target:** Create `tests/integration/` directory with test files that implement the scenarios from `Test-senerios.md`:

| Scenario Category | Target File |
|---|---|
| Tool argument extraction | `tests/integration/test_tool_args.py` |
| Routing accuracy | `tests/integration/test_routing.py` |
| Permission tier enforcement | `tests/integration/test_policy.py` |
| Undo framework | `tests/integration/test_undo.py` |
| Skin switching | `tests/integration/test_skins.py` |

---

## 8. Test Environment Requirements

| Requirement | Value |
|---|---|
| Ollama running | `ollama serve` + `qwen2.5:1.5b` loaded with 2048 ctx Modelfile |
| GPU available | CUDA for Laya inference (tests fail if GPU unavailable without `not hardware` mark) |
| Test DB | Isolated per test session — use `tmp_path` pytest fixture for SQLite path |
| ChromaDB | Use in-memory mode in tests: `chromadb.Client()` not `chromadb.PersistentClient()` |

### Isolating the Test Database

```python
@pytest.fixture
async def app(tmp_path):
    """PoiesisApp with an isolated per-test SQLite database."""
    test_db = tmp_path / "test_poiesis.db"
    os.environ["SQLITE_PATH"] = str(test_db)
    poiesis_app = PoiesisApp()
    await poiesis_app.initialize()
    yield poiesis_app
    await poiesis_app.shutdown()
    import torch
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    # tmp_path is cleaned up automatically by pytest
```

> [!NOTE]
> Using a separate `tmp_path` database per test session prevents test pollution — a failed `create_task` test cannot leave stale data that causes a `list_tasks` test to fail.
