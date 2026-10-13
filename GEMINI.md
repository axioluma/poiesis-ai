# Project Constitution & Engineering Rules: Poiesis / Aither

This document defines the permanent engineering standards, architectural principles, and operational rules governing the **Poiesis (Aither)** project. All AI agents and developers working on this codebase must strictly adhere to these rules.

---

## 1. File & Workspace Hygiene

- **No Unsolicited File Creation:** Do NOT create new files (scripts, test runners, scratch files, utility modules, mock data, or documentation) unless explicitly instructed by the user.
- **In-Place Modification:** Always edit existing files in-place. Never create duplicate variants (e.g., `_v2.py`, `_backup.py`, `_temp.py`, `test_scratch.py`).
- **No Orphaned or Dead Code:** When refactoring or replacing logic, completely delete obsolete functions, dead code paths, and unused imports. Never leave commented-out blocks.
- **No Scratch Clutter:** Never leave temporary scripts, logs, or test dumps inside the workspace.

---

## 2. Core Architectural Principles

- **Voice-First & Low-Latency Cadence:** Latency is a primary engineering constraint. Every component in the audio and turn loop must be optimized for sub-second Time-to-First-Audio (TTFA).
- **Local-First & Privacy by Default:** System capabilities must operate offline whenever possible. Zero private data (audio, transcripts, memories) leaves the local machine unless external cloud providers are explicitly selected by the user.
- **Strict Separation of Concerns:**
  - **Voice Pipeline:** Dedicated solely to physical audio I/O, Silero VAD gating, STT streaming, and TTS synthesis. It must not contain agent reasoning or database operations.
  - **Manager Agent:** Primary conversation leader and persona voice. Responsible for dialogue, context assembly, and high-level delegation.
  - **Organizer Agent:** Specialized deterministic execution agent. Responsible for structured task planning, calendar/email/reminder workflows, and tool execution.
  - **Tool Registry:** Self-contained, modular execution primitives. Tools must never contain dialogue logic or direct agent state management.
- **Single Source of Truth:** Never duplicate control logic, routing tables, or intent classifiers across multiple layers. A decision made at one layer must be trusted downstream.

---

## 3. Engineering & Implementation Standards

- **Root-Cause Engineering (No Patchwork):** Always fix the root architectural defect. Never implement superficial regex hacks, hardcoded string overrides, or band-aid wrappers to mask underlying bugs.
- **True End-to-End Streaming:** Tokens and audio packets must stream continuously through asynchronous generators. Never block the event loop or wrap full-turn completions inside artificial generators.
- **Pure Asynchronous Discipline:** Never introduce blocking calls (`time.sleep()`, synchronous HTTP clients, blocking subprocess calls) into the `asyncio` event loop. Use native async primitives and non-blocking I/O.
- **Strict Typing & Data Validation:** Use modern Python 3.11+ type annotations (`typing`) and Pydantic v2 schemas for all tool parameters, API payloads, and internal events.
- **Structured Observability:** Use structured logging via `structlog`. Include relevant contextual keys (`component`, `session_id`, `turn_id`) rather than unstructured string formatting.

---

## 4. Tool Execution & Safety Governance

- **Deterministic Tool Invocation:** All tools must validate arguments against strict Pydantic schemas before execution.
- **No Hallucinatory Fallbacks:** Never guess user intent or trigger arbitrary fallback tools when arguments are missing or ambiguous. Return an honest error or prompt the user for clarification.
- **Policy & Confirmation Enforcement:** Destructive or high-impact actions (deleting records, sending external communications, modifying critical system settings) must route through the `PolicyEngine` and require explicit user confirmation.

---

## 5. Verification & Quality Standards

- **Preserve Existing Functionality:** Code changes must not break existing interfaces, database schemas, or established test suites.
- **Verify Before Completion:** Always verify changes against the test suite (`pytest`) to ensure no regressions are introduced.
- **Mandatory Hardware, GPU & RAM Teardown:** Every test file or test fixture that interacts with hardware (audio sinks/mics), GPU VRAM (PyTorch/CUDA models), child processes (`subprocess`/`Popen`), database connections, or background workers MUST explicitly release and close them upon test teardown. Always clear GPU cache (`torch.cuda.empty_cache()`), terminate spawned processes, disconnect databases, and close WebSockets/sockets to prevent system RAM leaks, GPU exhaustion, or OS/IDE crashes.
- **Documentation Integrity:** Maintain existing inline comments, docstrings, and architectural rationales unless explicitly instructed to revise them.
