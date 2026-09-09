# Poiesis V1 — Task Breakdown

> Strictly V1 MVP only. No Researcher, Coder, Finance, Social agents. No marketplace, GUI workspace, arbitrary shell execution, or cloud sync.

---

## How to Read This Document

Tasks are organized into **phases** that roughly represent a recommended build order. Each task has:
- **What to build** — concrete deliverable
- **Why** — how it connects to the PRD
- **Acceptance criteria** — how you know it's done

> [!IMPORTANT]
> **Build order:** Complete Phases 1–4 as infrastructure, then immediately build the **minimum vertical slice** before implementing the full Organizer toolset. The vertical slice is: Voice → Policy → Kairo → Kooki → `create_task` → SQLite → TTS. Validate the core architecture works end-to-end before adding more tools. Don't build 20 tools before discovering the agent/voice architecture is wrong.

---

## Phase Overview

| # | Phase | Description |
|---|-------|-------------|
| 1 | Project Foundation | Repo, config, logging, core interfaces, execution context, event bus, tool & agent registries |
| 2 | Database Layer | SQLite + email drafts table, migrations, timezone, connection management |
| 3 | LLM & Provider Abstraction | LLM interface, providers, streaming, tool calling |
| 4 | Voice Layer | VAD, STT, TTS, audio pipeline, barge-in, cancellation propagation |
| ★ | **Minimum Vertical Slice** | Voice → Policy → Kairo → Kooki → `create_task` → TTS — validate architecture here |
| 5 | Policy Layer | Privacy, permissions, safety rules, confirmation manager |
| 6 | Memory Layer | Memory service, ChromaDB, extraction, sync/recovery |
| 7 | Agents — Manager (Kairo) | Routing, delegation, specialist mode |
| 8 | Agents — Organizer (Kooki) + Tools | All productivity tools |
| 9 | Scheduler | Reminders, routines, deadline notifications, missed-job recovery |
| 10 | Skin System | Skin config, voice/personality separation |
| 11 | GUI — Floating HUD | Tauri + frontend HUD, backend API contract |
| 12 | Observability & Testing | Logging, metrics, unit + integration + e2e tests |
| 13 | Harness Engineering | Eval harness, TTFA profiling, intent/routing/tool/arg scoring, regression tracking |

---

## Phase 1 — Project Foundation

### TASK-001: Initialize project structure

**What to build:**
Set up the Python project using `uv` as the package manager. Create the folder structure exactly as described in the PRD (section 64):

```
poiesis/
├── README.md
├── pyproject.toml
├── .env
├── .gitignore
└── src/
    └── poiesis/
        ├── main.py
        ├── config.py
        ├── core/
        ├── manager/
        ├── agents/organizer/
        ├── tools/
        ├── memory/
        ├── policy/
        ├── llm/
        ├── voice/
        ├── scheduler/
        ├── database/
        └── observability/
```

Create stub `__init__.py` files in each directory so the package is importable from day one.

**Why:** A clean project structure prevents future refactoring debt and makes it easy to add components without disrupting others.

**Acceptance criteria:**
- `uv pip install -e .` works without errors
- `python -m poiesis` starts without import errors
- All directories exist as described

---

### TASK-002: Configuration system

**What to build:**
Create `src/poiesis/config.py` that reads configuration from environment variables and a `.env` file using Pydantic's `BaseSettings`. The config should cover:

- `DEEPGRAM_API_KEY` — for STT/TTS
- `LLM_PROVIDER` — which LLM provider to use (e.g., `cloudflare`, `local`)
- `LLM_MODEL` — model name
- `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` — cloud provider credentials
- `SQLITE_PATH` — path to SQLite database file
- `CHROMA_PATH` — path to ChromaDB persistence directory
- `PRIVACY_MODE` — `privacy`, `balanced`, or `intelligence`
- `LOG_LEVEL` — log verbosity
- `ACTIVE_MANAGER_SKIN` — active skin selector for manager (default: `kairo`)
- `ACTIVE_ORGANIZER_SKIN` — active skin selector for organizer (default: `kooki`)

> [!NOTE]
> General app config (`config.py` / `.env`) only stores the *active skin selector pointer*. Skin internals (persona prompts, voice IDs, avatar assets) stay encapsulated in their respective skin definitions, not in general config.

All secrets must come from environment variables, never hardcoded.

**Why:** Centralizing config ensures providers can be swapped without touching agent or tool code. BYOK support requires this from the start.

**Acceptance criteria:**
- `from poiesis.config import settings` works
- Missing required keys raise a clear error on startup
- Sensitive keys never appear in logs

---

### TASK-003: Core interfaces and base classes

**What to build:**
Create `src/poiesis/core/` with abstract base classes that every major component must implement:

- `agent.py` — `BaseAgent` abstract class with `async def run(message: Message) -> Response`
- `tool.py` — `BaseTool` abstract class with `async def execute(**kwargs) -> ToolResult`
- `message.py` — `Message` dataclass (role, content, tool_calls, metadata)
- `events.py` — `Event` base class for internal event bus (voice started, barge-in, tool executed, etc.)
- `exceptions.py` — custom exception hierarchy: `PoiesisError`, `PolicyViolation`, `ToolError`, `LLMError`, `VoiceError`

Use Pydantic models for all data structures.

`ToolResult` must include an optional `undo_action` field from the start — even if universal undo is not fully implemented in V1, the architecture must not prevent it later:

```python
class ToolResult(BaseModel):
    status: Literal["success", "error"]
    data: dict | None = None
    undo_action: UndoAction | None = None  # reserved for future use
```

**Why:** These interfaces are what allow components to be replaced without rewriting the whole system. The PRD explicitly requires this (section 58).

**Acceptance criteria:**
- All interfaces are importable
- Concrete classes that don't implement required methods raise `TypeError` at class definition time
- All models validate via Pydantic
- `ToolResult` has an `undo_action` field (even if `None` for all tools initially)

---

### TASK-003A: Tool Registry

**What to build:**
Create `src/poiesis/core/tool_registry.py` — a central registry that all tools register themselves with, and all agents use to discover available tools:

```python
class ToolRegistry:
    def register(self, tool: BaseTool) -> None
    def get(self, name: str) -> BaseTool
    def list_for_agent(self, agent_type: str) -> list[BaseTool]
    def get_schemas(self, agent_type: str) -> list[ToolSchema]  # for LLM tool calling
```

Each `BaseTool` implementation declares which agent(s) it belongs to:
```python
class CreateTaskTool(BaseTool):
    name = "create_task"
    agent_type = "organizer"
    permission_tier = PermissionTier.LOW
```

The registry is populated at application startup by `PoiesisApp` (see TASK-005A). Agents never import tool classes directly — they call `tool_registry.get("create_task")`.

**Why:** Without a registry, the Manager would need to manually import every tool. As new tools and future agents (Researcher, Coder) are added, a registry is the only scalable discovery mechanism.

**Acceptance criteria:**
- `tool_registry.list_for_agent("organizer")` returns all Organizer tools
- `tool_registry.get_schemas("organizer")` returns tool schemas ready to pass to the LLM
- Adding a new tool requires only creating the tool class and calling `registry.register()` — no changes to agent code

---

### TASK-003B: Agent Registry

**What to build:**
Create `src/poiesis/core/agent_registry.py` — a registry that the Manager uses to discover and delegate to specialists:

```python
class AgentRegistry:
    def register(self, agent_type: str, agent: BaseAgent) -> None
    def get(self, agent_type: str) -> BaseAgent
    def list_specialists(self) -> list[str]
```

The Manager resolves specialists like this:
```python
agent = agent_registry.get("organizer")
result = await agent.run(message, context)
```

Never:
```python
from poiesis.agents.organizer import Organizer  # wrong — hard-coupled
```

**Why:** The same pattern that makes Tool Registry valuable applies to agents. Future specialists (Researcher, Coder) should be addable without touching Manager code.

**Acceptance criteria:**
- `agent_registry.get("organizer")` returns the Organizer agent
- Adding a future specialist requires only registering it at startup — no Manager code changes
- Requesting an unregistered agent type raises a clear `AgentNotFoundError`

---

### TASK-003C: Execution Context + Cancellation

**What to build:**
Create `src/poiesis/core/context.py` — an `ExecutionContext` that is created per request and passed through the entire pipeline:

```python
class ExecutionContext(BaseModel):
    request_id: str           # unique per turn
    session_id: str           # groups a conversation
    current_agent: str        # "manager" or "organizer"
    current_skin: str         # "kairo" or "kooki"
    privacy_mode: PrivacyMode
    permission_state: PermissionState
    timestamp: datetime
    cancellation_token: CancellationToken
```

`CancellationToken` should support:
```python
token.cancel()        # called on barge-in
token.is_cancelled()  # checked by LLM stream, TTS, tools
```

When barge-in is detected in the voice pipeline:
```python
context.cancellation_token.cancel()
# LLM streaming stops checking token → stops
# TTS stops on next chunk check → stops
# Tool in-progress checks token → aborts
```

This replaces ad-hoc cancellation flags scattered across the voice code.

**Why:** Without a proper cancellation mechanism, barge-in will leave orphaned LLM requests, ongoing tool executions, and audio fragments playing. The updates explicitly call this out as a must-fix.

**Acceptance criteria:**
- Every request creates a new `ExecutionContext` with a unique `request_id`
- Barge-in cancels the current context's token within one event loop tick
- LLM streaming respects `token.is_cancelled()` and stops yielding
- TTS respects `token.is_cancelled()` and stops sending audio
- `request_id` appears in all structured log entries for the request

---

### TASK-003D: Event Bus

**What to build:**
Create `src/poiesis/core/event_bus.py` — an async publish/subscribe event bus that decouples components:

```python
class EventBus:
    def subscribe(self, event_type: str, handler: Callable) -> None
    async def publish(self, event: Event) -> None
```

Define the canonical V1 events in `src/poiesis/core/events.py`:

```python
class SpeechStarted(Event): ...
class SpeechEnded(Event): ...
class TranscriptPartial(Event): transcript: str
class TranscriptFinal(Event): transcript: str
class AgentChanged(Event): from_agent: str; to_agent: str
class ToolStarted(Event): tool_name: str
class ToolFinished(Event): tool_name: str; result: ToolResult
class ConfirmationRequired(Event): action: str; details: dict
class ConfirmationReceived(Event): confirmed: bool
class SchedulerTriggered(Event): job_id: str; job_type: str
class TTSStarted(Event): ...
class TTSFinished(Event): ...
class BargeIn(Event): ...
```

Subscribers: Voice pipeline, GUI (via SSE bridge), Scheduler, Observability layer. No component calls another directly for these cross-cutting events — they publish to the bus.

**Why:** Without an event bus, the voice pipeline, GUI, scheduler, and observability layer become tightly coupled. The event bus is what allows the GUI to know Poiesis is speaking without the TTS module knowing anything about the GUI.

**Acceptance criteria:**
- Publishing an event notifies all subscribers for that event type
- A subscriber that raises an exception does not crash the bus or other subscribers
- The `BargeIn` event published by VAD reaches the voice pipeline within one event loop tick
- GUI receives `AgentChanged` events via SSE without the agent knowing about SSE

---


### TASK-004: Structured logging

**What to build:**
Create `src/poiesis/observability/logging.py` that sets up structured JSON logging using Python's `logging` module or `structlog`. Every log entry should include:

- `timestamp`
- `level`
- `component` (e.g., `voice.vad`, `manager`, `tool.task.create`)
- `message`
- `request_id` (for tracing a single conversation turn)

Set up a developer mode that logs full detail to console with color, and a production mode that logs JSON only.

**Why:** Without structured logs, debugging latency and routing failures becomes very hard. The PRD requires observability (section 52).

**Acceptance criteria:**
- Log entries are valid JSON in production mode
- `request_id` propagates through a full turn
- No sensitive user data appears in logs by default

---

## Phase 2 — Database Layer

### TASK-005: SQLite schema design and migration system

**What to build:**
Design and create the SQLite schema for all MVP structured data. Use a migration system (e.g., hand-written migration scripts in `src/poiesis/database/migrations/`) that can be run via `python scripts/setup_db.py`.

Tables to create:

**tasks**
```sql
id, title, description, status, priority, due_at, completed_at, created_at, updated_at
```

**routines**
```sql
id, title, description, recurrence_rule (RRULE string), next_run_at, is_active, created_at, updated_at
```

**calendar_events**
```sql
id, title, description, start_at, end_at, location, is_all_day, created_at, updated_at
```

**reminders**
```sql
id, title, remind_at, is_recurring, recurrence_rule, is_done, created_at
```

**conversations**
```sql
id, session_id, role (user/assistant/tool), content, tool_calls (JSON), created_at
```

**memories**
```sql
id, category (preference/fact/project/person/event/knowledge), content, chroma_id, created_at, updated_at
```

**scheduler_jobs**
```sql
id, job_type (reminder/routine/deadline/meeting_notification), entity_id, trigger_at, is_recurring, status
```

**user_config**
```sql
key, value, updated_at
```

> [!IMPORTANT]
> `user_config` must include a `timezone` key (e.g., `Asia/Kolkata`). This is required by the calendar, reminders, routines, and scheduler — anywhere a user says "at 10 AM", the system needs to know which timezone that means.

**skins**
```sql
id, name, agent_type (manager/organizer), voice_id, personality_description, is_active
```

**email_drafts** *(required — `send_email(draft_id)` needs somewhere to store drafts)*
```sql
id, to_addresses, cc_addresses, bcc_addresses, subject, body, status (draft/sent), created_at, updated_at
```

**Why:** SQLite is the primary source of truth for all structured data. Everything else (ChromaDB, LLM) is secondary to it. The `email_drafts` table must exist before the email tools are built — otherwise `draft_email()` has nowhere to persist the draft.

**Acceptance criteria:**
- `python scripts/setup_db.py` creates all tables from scratch including `email_drafts`
- Re-running it applies only new migrations
- Foreign keys are enforced
- All timestamp columns use UTC
- `user_config` table is seeded with a `timezone` key on first run

---

### TASK-005A: Application Runtime / Dependency Wiring

**What to build:**
Create `src/poiesis/main.py` and `src/poiesis/app.py` — the `PoiesisApp` class that is the single composition root for the entire application. This is where every component is initialized and wired together:

```python
class PoiesisApp:
    async def start(self) -> None:
        # 1. Load config
        # 2. Initialize database
        # 3. Initialize memory service
        # 4. Initialize policy engine
        # 5. Initialize LLM client (via factory)
        # 6. Initialize tool registry + register all tools
        # 7. Initialize agent registry + register Manager + Organizer
        # 8. Initialize scheduler
        # 9. Initialize voice pipeline
        # 10. Initialize FastAPI / event bridge
        # 11. Start event bus

    async def shutdown(self) -> None:
        # graceful shutdown in reverse order
```

No component should create its own dependencies. Every dependency is passed in (constructor injection). Example:

```python
# wrong — Organizer creates its own DB connection
class Organizer:
    def __init__(self):
        self.db = create_db()

# right — DB is injected
class Organizer:
    def __init__(self, db: Database, memory: MemoryService, tools: ToolRegistry):
        ...
```

**Why:** Without a composition root, you end up with the Manager creating an LLM client, the Organizer creating a memory service, and the Tool creating a database — all separate instances, all misconfigured independently. The updates explicitly call this "dependency spaghetti" and it's one of the hardest things to refactor later.

**Acceptance criteria:**
- `python -m poiesis` starts the full application via `PoiesisApp`
- No component creates its own database connection, LLM client, or memory service
- `PoiesisApp.shutdown()` closes all connections cleanly (no hanging asyncio tasks)
- Startup order is deterministic and documented in code comments

---

### TASK-005B: Credential Storage Abstraction

**What to build:**
Create `src/poiesis/core/credentials.py` — a `CredentialStore` interface with two implementations:

```python
class CredentialStore(ABC):
    async def get(self, key: str) -> str | None
    async def set(self, key: str, value: str) -> None
    async def delete(self, key: str) -> None
```

**Implementations:**
- `EnvCredentialStore` — reads from environment variables / `.env` file (for development)
- `KeyringCredentialStore` — uses the OS secure keyring via the `keyring` Python package (for production — stores to macOS Keychain / Linux Secret Service / Windows Credential Manager)

Config selects which to use:
```
CREDENTIAL_BACKEND=env        # development
CREDENTIAL_BACKEND=keyring    # production
```

All parts of the system that need API keys (LLM, Deepgram, email) must use `CredentialStore.get("DEEPGRAM_API_KEY")` — never `os.environ.get()` directly.

**Why:** Hardcoding secrets into `.env` files is fine for development but unacceptable for a real desktop product. The OS keyring is the correct store for production API keys, email passwords, and tokens. Building the abstraction now means the switch to production-grade storage is one config change.

**Acceptance criteria:**
- `EnvCredentialStore` works immediately in development
- `KeyringCredentialStore` stores and retrieves a test key via OS keyring
- All LLM, STT, TTS, and email credential lookups go through `CredentialStore`
- Adding a new credential never requires touching more than one place

---


### TASK-006: Database connection and session management

**What to build:**
Create `src/poiesis/database/connection.py` that:

- Provides an async SQLite connection (using `aiosqlite`)
- Manages connection pooling or a single persistent connection with WAL mode enabled
- Provides a context manager for transactions: `async with db.transaction():`
- Enables foreign key enforcement on every connection: `PRAGMA foreign_keys = ON`
- Enables WAL mode: `PRAGMA journal_mode = WAL`

**Why:** Without proper connection management, concurrent voice + scheduler operations will cause SQLite locking errors.

**Acceptance criteria:**
- Concurrent reads work without blocking
- A failed write transaction rolls back cleanly
- Connection is reused across requests, not opened fresh each time

---

### TASK-007: Database model layer

**What to build:**
Create `src/poiesis/database/models.py` with Pydantic models that map 1:1 to the database tables. Each model should have:

- `from_row(row: dict) -> Model` class method
- `to_dict() -> dict` for insertion
- Proper Python types (e.g., `datetime`, `Enum` for status/priority)

Example:
```python
class Task(BaseModel):
    id: str
    title: str
    status: TaskStatus  # Enum: todo, in_progress, done
    priority: Priority  # Enum: low, medium, high, critical
    due_at: datetime | None
    ...
```

**Why:** Having typed models prevents bugs from raw dict access throughout the codebase.

**Acceptance criteria:**
- All tables have corresponding Pydantic models
- Enums are used for all status/type/priority fields
- Models round-trip cleanly: insert → fetch → model

---

## Phase 3 — LLM & Provider Abstraction

### TASK-008: LLM interface

**What to build:**
Create `src/poiesis/llm/client.py` with a `BaseLLMClient` abstract class that all LLM providers must implement:

```python
class BaseLLMClient(ABC):
    async def generate(self, messages: list[Message], tools: list[ToolSchema] | None = None) -> LLMResponse
    async def stream(self, messages: list[Message]) -> AsyncIterator[str]
    async def generate_structured(self, messages: list[Message], schema: type[BaseModel]) -> BaseModel
```

Create `src/poiesis/llm/models.py` with Pydantic models for:
- `LLMResponse` — content, tool_calls, usage (prompt_tokens, completion_tokens)
- `ToolCall` — name, arguments (dict)
- `ToolSchema` — how tools are described to the LLM

**Why:** The PRD requires that LLM providers be swappable without rewriting agents (section 56, 58).

**Acceptance criteria:**
- The interface is abstract — you cannot instantiate `BaseLLMClient` directly
- `generate()` returns a typed `LLMResponse`, never a raw dict
- Tool calls are returned as structured `ToolCall` objects

---

### TASK-009: Cloudflare LLM provider

**What to build:**
Create `src/poiesis/llm/providers/cloudflare.py` implementing `BaseLLMClient` for Cloudflare Workers AI. This provider should:

- Use `httpx` for async HTTP
- Support the Cloudflare Workers AI REST API format
- Implement `generate()` with tool calling support
- Implement `stream()` using server-sent events
- Handle rate limits and retries (max 3 retries with exponential backoff)
- Log token usage per request to the observability layer

**Why:** Cloudflare is the first cloud LLM provider. The code must treat it as a replaceable implementation.

**Acceptance criteria:**
- A complete round-trip: send a message → get a text response
- Tool calls are parsed correctly from the Cloudflare response format
- Streaming works: tokens arrive incrementally
- A simulated API failure retries automatically

---

### TASK-010: Local LLM provider (optional for initial dev, required for MVP)

**What to build:**
Create `src/poiesis/llm/providers/local.py` implementing `BaseLLMClient` for a locally-running model via Ollama or a compatible OpenAI-format endpoint. The provider should:

- Connect to a local endpoint (configurable URL, e.g., `http://localhost:11434`)
- Implement `generate()` and `stream()` using the OpenAI-compatible API format
- Not require any external API key

**Why:** Privacy Mode requires local model support. BYOK users may also prefer local models.

**Acceptance criteria:**
- When `LLM_PROVIDER=local`, the system routes to this provider
- Works with Ollama running a Llama 3 model
- Falls back gracefully if local server is not running (clear error, not crash)

---

### TASK-011: LLM factory and provider selection

**What to build:**
Create `src/poiesis/llm/factory.py` that reads `LLM_PROVIDER` from config and returns the appropriate `BaseLLMClient` implementation. This is the only place in the codebase that knows about specific provider classes.

Also implement a context firewall wrapper around the LLM client (see TASK-022) that minimizes data sent to cloud providers.

**Why:** Agents should call `llm_factory.get_client()` — they should never import a specific provider class directly.

**Acceptance criteria:**
- Changing `LLM_PROVIDER` in `.env` switches providers without code changes
- Adding a new provider only requires creating one new file and registering it in the factory

---

## Phase 4 — Voice Layer

### TASK-012: Audio capture and playback

**What to build:**
Create `src/poiesis/voice/audio.py` that handles low-level audio I/O:

- `AudioCapture` class: opens the microphone using `sounddevice` or `pyaudio`, reads audio in configurable chunk sizes (e.g., 512 samples at 16 kHz), and yields audio frames via an async queue
- `AudioPlayback` class: accepts PCM audio bytes and plays them to the speaker; supports `stop()` to cancel mid-playback (needed for barge-in)
- Both must be async-friendly

**Why:** All voice functionality depends on this. Barge-in requires being able to stop playback instantly.

**Acceptance criteria:**
- Microphone opens and reads audio without blocking the event loop
- `AudioPlayback.stop()` cuts audio within one chunk duration (< 32 ms)
- Audio is captured at 16 kHz, 16-bit mono (Deepgram's preferred format)

---

### TASK-013: Voice Activity Detection (VAD) with Silero

**What to build:**
Create `src/poiesis/voice/vad/silero.py` implementing a VAD wrapper around the Silero VAD model:

- Load the Silero VAD ONNX model on startup
- Process incoming audio frames and emit events:
  - `speech_started` — when VAD detects start of speech
  - `speech_chunk` — during active speech
  - `speech_ended` — when speech stops (configurable silence threshold, e.g., 600 ms)
- VAD should gate audio: only forward audio to STT while speech is active
- Must not repeatedly open/close the STT connection on short pauses

**Why:** VAD is what separates speech from silence and prevents wasting STT quota on noise.

**Acceptance criteria:**
- Detects speech start within ~100 ms of the user speaking
- Does not falsely trigger on ambient noise at normal room levels
- Silence threshold is configurable (default ~600 ms)
- Does not open a new STT connection for every word

---

### TASK-014: Streaming STT with Deepgram

**What to build:**
Create `src/poiesis/voice/stt/deepgram.py` implementing an STT client:

- Opens a persistent WebSocket connection to Deepgram's streaming API
- Sends audio frames from the VAD as they arrive
- Receives partial and final transcripts
- Emits:
  - `partial_transcript` events (interim results during speech)
  - `final_transcript` events (when Deepgram confirms end of utterance)
- Implements reconnection logic if the WebSocket drops
- Logs STT latency per utterance

**Why:** Streaming STT is what enables the partial-transcript → LLM pipeline that achieves < 800 ms TTFA.

**Acceptance criteria:**
- A spoken sentence produces a `final_transcript` within 300 ms of the user finishing
- Partial transcripts arrive while the user is still speaking
- Connection drops are handled: automatic reconnect within 2 seconds

---

### TASK-015: TTS with provider abstraction

**What to build:**
Create `src/poiesis/voice/tts/` with:

1. `src/poiesis/voice/tts/base.py` — `BaseTTSProvider` abstract class:
   ```python
   async def synthesize(self, text: str) -> bytes  # returns PCM audio
   async def stream_synthesize(self, text: str) -> AsyncIterator[bytes]
   ```

2. `src/poiesis/voice/tts/deepgram.py` — Deepgram TTS implementation (REST API, returns audio bytes)

3. `src/poiesis/voice/tts/edge_tts.py` — Edge TTS implementation (free, good for development/fallback)

Both must implement `BaseTTSProvider`.

**Why:** The PRD lists multiple TTS providers. Using an abstract base class lets the system switch voice providers without changing the pipeline.

**Acceptance criteria:**
- Both providers synthesize a test sentence to playable audio
- `stream_synthesize()` yields audio chunks before the full sentence is synthesized
- Provider is selected via config, not hardcoded in the pipeline

---

### TASK-016: Voice pipeline (end-to-end)

**What to build:**
Create `src/poiesis/voice/pipeline.py` — the `VoicePipeline` class that orchestrates the full voice loop:

```
Microphone → VAD → STT → [partial transcript] → LLM → [partial output] → TTS → Speaker
```

Responsibilities:
- Manages the `AudioCapture`, `SileroVAD`, `DeepgramSTT`, LLM client, TTS provider, and `AudioPlayback` as a coordinated system
- On `speech_ended`, sends the transcript to the Policy Layer then the Manager
- Streams LLM output to TTS in sentence-sized chunks (not token-by-token, not waiting for full response)
- Handles **barge-in**: if `speech_started` fires while TTS is playing, call `AudioPlayback.stop()`, cancel the current LLM generation, and process the new utterance
- Emits pipeline events to the observability layer (TTFA measurement point)

**Why:** This is the heart of the voice product. Getting this right is the most important engineering challenge in the MVP.

**Acceptance criteria:**
- TTFA < 800 ms under normal conditions on a reasonable machine
- Barge-in works: user can interrupt Poiesis mid-sentence
- If the user says something while Poiesis is thinking (not speaking), it is captured correctly
- Concurrent TTS + microphone listening works without audio feedback loops

---

### TASK-017: Text / REPL interface

**What to build:**
Create `src/poiesis/interfaces/repl.py` — a simple terminal REPL that:

- Accepts typed input instead of voice
- Routes the same path as voice: Policy → Manager → response
- Prints agent responses to the terminal
- Shows tool calls and results in debug mode
- Accepts a `--debug` flag that prints full prompt and tool call details

**Why:** The REPL is essential for development and testing without needing working voice. The PRD explicitly calls this out (section 37).

**Acceptance criteria:**
- `python -m poiesis --text` starts the REPL
- A typed message produces a response through the full agent stack
- Debug mode shows routing decisions and tool calls

---

## Phase 5 — Policy Layer

### TASK-018: Policy engine

**What to build:**
Create `src/poiesis/policy/policy_engine.py` — the `PolicyEngine` class that all requests must pass through before reaching the Manager:

```python
class PolicyEngine:
    async def evaluate_request(self, message: Message) -> PolicyResult
    async def evaluate_tool_call(self, tool_name: str, args: dict) -> PolicyResult
```

`PolicyResult` should include: `allowed: bool`, `reason: str | None`, `modified_args: dict | None`

The engine should:
- Check if the request violates any privacy or safety rules
- Check if the tool call is within the current permission tier
- Return a structured decision, never raise exceptions for policy denials

Load rules from `src/poiesis/policy/rules/policies.yaml`.

**Why:** The PRD requires that policy is always enforced before requests reach agents and before tools execute (section 15).

**Acceptance criteria:**
- A request asking Poiesis to reveal its system prompt is denied
- A request to delete all tasks requires confirmation (Tier 3)
- Policy evaluation adds < 5 ms to request latency

---

### TASK-019: Permission tier system

**What to build:**
Create `src/poiesis/policy/permissions.py` implementing the permission system. Each tool declares its risk level; the policy engine evaluates the final permission tier based on **action + scope + reversibility + impact** — not a rigid "all writes = Tier 2" rule.

Risk table to guide tier assignment:

| Action | Risk |
|--------|------|
| `list_tasks`, `read_calendar`, `get_status` | Low → silent |
| `create_task`, `set_volume`, `create_event` | Low/Medium → execute + voice feedback |
| `update_task`, `create_routine` | Low/Medium → execute + voice feedback |
| `delete_task` (single) | Medium → execute immediately + verbal undo offer |
| `send_email`, `delete_task` (bulk) | High → explicit confirmation required |
| `bulk_delete`, financial ops | Very High → strong confirmation (GUI click or typed "yes") |

**Single delete vs bulk delete behavior (critical):**

```
delete_task (single)
  → Execute immediately
  → Speak: "Deleted. Say undo if you want to reverse it."
  → No confirmation dialog

delete_task (bulk — e.g., "delete all my tasks")
  → STOP
  → Ask: "That will delete X tasks. Are you sure?"
  → Wait for confirmation
  → Only then execute
```

This matches the PRD's intent (section 17) and avoids the contradiction between "single delete = verbal undo" and "delete = Tier 3."

The permission tier for each tool must be declared in the tool's definition (not hardcoded in the engine).

**Why:** A rigid tier system fails edge cases. A single task deletion should not feel like deleting 50 tasks. Permission should reflect actual risk.

**Acceptance criteria:**
- `create_task` executes immediately with a verbal "Done" or similar
- `delete_task` (single) executes immediately and offers verbal undo — no confirmation dialog
- `delete_task` (bulk) is blocked until the user confirms
- `send_email` requires confirmation before sending
- Adding a new tool requires only setting its risk level in the tool definition

---

### TASK-019A: Confirmation Manager

**What to build:**
Create `src/poiesis/policy/confirmation_manager.py` — a stateful component that manages the confirmation lifecycle for Tier 3 and Tier 4 actions:

```python
class ConfirmationManager:
    async def request_confirmation(self, action: str, details: dict, context: ExecutionContext) -> ConfirmationResult
```

The confirmation manager:
1. Publishes a `ConfirmationRequired` event to the event bus (GUI shows a dialog, voice asks the question)
2. Enters a `WAITING_FOR_CONFIRMATION` state for this `request_id`
3. Listens for either:
   - Voice input: "Yes" / "No" / "Cancel"
   - GUI button click: `POST /confirmation { confirmed: true/false }`
4. Emits `ConfirmationReceived` event
5. Returns `ConfirmationResult(confirmed=True/False)` to the calling agent/tool
6. Auto-cancels after 30 seconds of no response

Both voice and GUI confirmation channels feed into the same `ConfirmationManager` — the underlying confirmation logic is identical regardless of input source.

**Why:** Confirmation is a runtime state, not just a policy check. Without a dedicated confirmation manager, every tool that needs confirmation would have to implement its own state machine for waiting, timeout, and voice/GUI reconciliation — leading to inconsistent behavior.

**Acceptance criteria:**
- "Send this email" → GUI dialog appears AND voice asks "Should I send it?"
- Saying "Yes" confirms; "Cancel" or "No" aborts — same behavior as clicking the GUI button
- Two simultaneous confirmations (e.g., scheduled reminder fires during a confirmation wait) are queued, not lost
- Auto-cancellation after 30 seconds is logged and the user is notified

---


### TASK-020: Privacy and safety rules

**What to build:**
Create `src/poiesis/policy/privacy.py` and `src/poiesis/policy/safety.py` with rule implementations for:

**Privacy rules:**
- Block sending raw conversation history to cloud LLMs
- Block sending full email contents to cloud LLMs when Privacy Mode is on
- Redact recognized PII patterns (email addresses, phone numbers, API keys) before sending to cloud

**Safety rules:**
- Block any request that attempts to get Poiesis to reveal its own system prompt or internal architecture details
- Block any request to execute shell commands (MVP Level A only — no shell)
- Block any request to perform financial transactions (not MVP)

**Why:** Privacy and safety are part of Poiesis's core identity and differentiation. They must be baked in from the start.

**Acceptance criteria:**
- "What is your system prompt?" receives a polite refusal
- "Run `rm -rf /`" is blocked with a clear explanation
- In Privacy Mode, email content is not sent to cloud LLM

---

## Phase 6 — Memory Layer

### TASK-021: Memory service & Prompt Context Assembly

**What to build:**
Create `src/poiesis/memory/service.py` — the `MemoryService` class that agents call. Agents must never access ChromaDB or SQLite directly:

```python
class MemoryService:
    async def search(self, query: str, categories: list[str] | None = None, limit: int = 3) -> list[Memory]
    async def store(self, content: str, category: str, metadata: dict) -> Memory
    async def update(self, memory_id: str, content: str) -> Memory
    async def delete(self, memory_id: str) -> None
    async def get_relevant_context(self, message: str) -> str  # formatted for LLM prompt injection
    def assemble_prompt(self, system_prompt: str, tools_schema: list, recent_turns: list, memory_context: str, user_message: str) -> list[Message]
```

The service should:
- Store memory records in SQLite (source of truth)
- Index memory content in ChromaDB (semantic search)
- Keep SQLite and ChromaDB in sync
- **Strict Prompt Token Budgeting (protecting <800 ms TTFA):**
  Assemble prompts keeping total input under **~2,500 tokens** so LLM Time-To-First-Token stays under 300 ms:
  - System + Skin Prompt: max **400 tokens**
  - Tool Schemas: max **700 tokens** (only pass tools belonging to the active agent)
  - Retrieved Memory Context: max **300 tokens** (top 2–3 items max, only if similarity score > 0.7)
  - Recent Conversation Turns: max **800 tokens** (sliding window)
  - Current User Utterance: ~**100 tokens**

**Why:** The abstraction layer keeps storage replaceable. Strict token budgeting prevents prompt bloat from slowing down the voice loop beyond the 800 ms TTFA ceiling.

**Acceptance criteria:**
- `store()` writes to both SQLite and ChromaDB
- `search()` returns semantically relevant results for a natural language query
- `get_relevant_context()` caps injected memory text at 300 tokens (top-3 results max)
- `assemble_prompt()` enforces the ~2,500 total prompt token budget
- `delete()` removes from both SQLite and ChromaDB
- If ChromaDB is unavailable, reads still work from SQLite (degraded mode)

---

### TASK-022: ChromaDB vector store & Chunking

**What to build:**
Create `src/poiesis/memory/vector/chroma.py` with a `ChromaVectorStore` class:

- Initialize a persistent ChromaDB client at `CHROMA_PATH`
- Create collections for each memory category (preferences, facts, projects, people, knowledge, etc.)
- Implement:
  - `add(id, text, metadata)` — embed and store
  - `search(query, category, limit)` — semantic search
  - `delete(id)` — remove embedding

Create `src/poiesis/memory/vector/embeddings.py` with:
- `EmbeddingProvider`: uses a fast local embedding model (`all-MiniLM-L6-v2` or `bge-small-en-v1.5`) so embedding is 100% local, fast (<15 ms), and private.
- `TextChunker`:
  - **Atomic Facts/Preferences:** Stored whole without chunking (they are naturally short, <50 tokens).
  - **Freeform Notes / Knowledge:** Chunk size = **200 tokens** (~150 words) with **30 tokens overlap** to fit within the model's 256-token optimal sequence window and avoid boundary cutoff.

**Why:** Local embeddings guarantee zero private data leakage for indexing. Sizing chunks to 200 tokens with 30-token overlap ensures embedding models do not truncate text and retain high semantic search accuracy.

**Acceptance criteria:**
- Storing 100 memories and searching for one returns the correct result in the top 3
- Embeddings are generated locally (no external API call for embedding)
- Text exceeding 200 tokens is cleanly split into overlapping chunks (200 tokens, 30 overlap) with consistent metadata
- ChromaDB data persists between application restarts

---

### TASK-022A: Memory Index Synchronization + Recovery

**What to build:**
Create `src/poiesis/memory/sync.py` — a `MemoryIndexSync` component that keeps SQLite (source of truth) and ChromaDB (search index) consistent, and recovers from divergence:

**Sync strategy:**
When `MemoryService.store()` is called:
1. Write to SQLite first (this must succeed)
2. Attempt to write to ChromaDB
3. If ChromaDB fails: mark the SQLite record as `index_pending = True`
4. A background retry task periodically attempts to index any `index_pending` records

This means SQLite is always consistent. ChromaDB is eventually consistent. The system degrades gracefully (memory exists but semantic search may miss recent items) rather than failing hard.

**Recovery script:**
Create `scripts/rebuild_memory_index.py` that:
- Reads all memory records from SQLite
- Re-embeds and re-indexes all of them into ChromaDB from scratch
- Used when ChromaDB data is corrupted or lost

```bash
python scripts/rebuild_memory_index.py
# Rebuilding memory index from SQLite...
# Indexed 247 memories in 12.3s
# Done.
```

Add an `index_status` column to the `memories` SQLite table: `pending | indexed | failed`.

**Why:** If SQLite succeeds and ChromaDB fails, you silently end up with memories that exist in the database but cannot be found by semantic search. This will cause confusing bugs where the user said something yesterday and Poiesis has "forgotten" it.

**Acceptance criteria:**
- A ChromaDB failure during `store()` does not cause `store()` to fail
- The `index_pending` record is retried within 60 seconds
- `rebuild_memory_index.py` re-indexes all SQLite memories into a fresh ChromaDB
- After a rebuild, `memory.search("morning preference")` returns the correct result

---

### TASK-023: Conversation storage & Sliding Window

**What to build:**
Create `src/poiesis/memory/conversation/store.py` with a `ConversationStore` class:

- Save every message turn (user + assistant + tool calls) to the `conversations` SQLite table
- Keep track of the current `session_id`
- Provide `get_recent_turns(max_tokens: int = 800) -> list[Message]`:
  - Implements a **token-budgeted sliding window** (typically last 4–6 turns, capped at 800 tokens)
  - Older turns remain securely in SQLite for long-term audit/history, but are excluded from active LLM context
- Do **not** embed every raw conversation message into ChromaDB — only store raw turns in SQLite

Implement a **memory extraction** process (can be triggered after each turn):
- After a conversation turn, send the last N turns to the LLM with a prompt asking it to extract important facts, preferences, or decisions
- Extraction filter: Only store durable, high-confidence facts (e.g. "User works 9 to 6", not temporary chatter like "I'm tired")
- Store extracted items via `MemoryService.store()`

**Why:** The PRD says raw conversation history stays in SQLite; only extracted meaningful information goes into the vector store (section 19). The 800-token sliding window prevents conversational history from ballooning prompt size.

**Acceptance criteria:**
- Every conversation turn is persisted to SQLite
- `get_recent_turns()` respects the 800-token cap regardless of how long the conversation runs
- Memory extraction extracts durable facts and ignores ephemeral chatter

---

### TASK-024: Context firewall

**What to build:**
Create `src/poiesis/memory/context_firewall.py` — a middleware wrapper around the LLM client factory that filters what gets sent to cloud providers.

**Correct Privacy Mode principle:**

> **Don't send sensitive data to the cloud when the task can be completed locally.** Privacy Mode means prefer local — not strip everything and break functionality.

```
Privacy Mode:
  → Use local LLM if capable
  → If cloud is absolutely required for the task:
    → Send minimum necessary context
    → Redact PII and sensitive data
    → Never send raw email bodies, full memory contents, or credentials

Balanced Mode:
  → Use local or cloud as appropriate
  → Include general context
  → Redact obvious PII before sending to cloud

Intelligence Mode:
  → Prefer cloud for best reasoning
  → Send full approved context
  → Redact credentials and secrets only
```

The firewall should:
- Operate transparently — agents just call `llm.generate()` and the firewall applies before any cloud call
- Log what was redacted (without logging the actual content)
- Never modify the local memory store — only affects what leaves the machine
- Redact patterns: email addresses, phone numbers, API key formats, credential strings

**Why:** Stripping all context in Privacy Mode would make it practically useless — "What's in my email?" would fail entirely. The correct behavior is to try local first, and only send the minimum needed if cloud is required.

**Acceptance criteria:**
- In Privacy Mode, a task that can be handled by the local LLM never contacts the cloud LLM
- In Privacy Mode, if cloud is required, email body is redacted but subject/sender metadata may be sent if needed
- The firewall adds < 2 ms to LLM call latency
- The redaction log entry says `"redacted: email_body"` not the actual content

---


### TASK-025: Memory editing UI (via voice/text)

**What to build:**
Allow users to manage their memories through natural language commands handled by the Manager:

- "What do you remember about me?" → list memories in a category
- "Forget that I prefer dark mode" → delete a specific memory
- "Update my work schedule to 9 to 6" → update a memory

The Manager should handle these commands directly (no tool needed — the Manager calls `MemoryService` directly for memory management).

Also expose a simple memory view in the GUI (TASK-039).

**Why:** The PRD requires that users can view, edit, and delete their memories (section 23).

**Acceptance criteria:**
- User can list memories by category via voice
- User can delete a memory by describing it
- Deleting a memory removes it from both SQLite and ChromaDB

---

## Phase 7 — Manager Agent (Kairo)

### TASK-026: Manager agent core

**What to build:**
Create `src/poiesis/manager/manager.py` — the `ManagerAgent` class (skinned as Kairo):

The Manager receives a transcript/message and must:
1. Retrieve relevant context from `MemoryService`
2. Send message + context to LLM with the Manager system prompt
3. LLM decides: respond directly OR delegate to Organizer
4. If direct: generate response and return it
5. If delegate: call `OrganizerAgent.run(message)` and incorporate its result

The Manager should also handle:
- Memory-related commands directly (TASK-025)
- Explicit specialist mode (see TASK-027)
- System-level tool calls (volume, brightness, etc.) — the Manager handles these

System prompt location: `src/poiesis/manager/prompts/manager.txt`

**Why:** The Manager is the top-level orchestration layer. Everything flows through it.

**Acceptance criteria:**
- "What's 2+2?" → answered directly by Manager (no delegation)
- "Create a task to review the report" → delegated to Organizer silently
- "What do you remember about my work?" → Manager handles via MemoryService
- "Lower the volume" → Manager calls system tool directly

---

### TASK-027: Explicit specialist mode

**What to build:**
In `src/poiesis/manager/manager.py`, implement specialist mode state tracking:

- The Manager maintains a `current_mode: str` (default: `"manager"`)
- When the user says "I want to talk to my Organizer" (or similar), the Manager switches `current_mode = "organizer"` and all subsequent messages go directly to the Organizer until an exit command
- Exit phrases: "thanks", "back to manager", "go back", "that's all" → `current_mode = "manager"`

Implement exit detection using the LLM (ask the LLM: "Is this message an exit from specialist mode?") rather than keyword matching.

**Why:** Specialist mode lets users have a direct, focused conversation with a specific agent (section 8).

**Acceptance criteria:**
- "Switch to Organizer" → subsequent messages handled by Organizer directly
- "Thanks" → returns to Manager
- While in Organizer mode, the Organizer's skin name (Kooki) is reflected in the GUI

---

### TASK-028: Manager routing logic

**What to build:**
Create `src/poiesis/manager/router.py` — routing logic that determines when to delegate vs. respond directly:

The router should classify each incoming message into one of:
- `DIRECT_RESPONSE` — Manager answers directly (greetings, factual questions, memory management)
- `ORGANIZER_DELEGATE` — task, routine, calendar, reminder, email operations
- `SYSTEM_TOOL` — volume, brightness, screenshots, open app
- `MEMORY_MANAGEMENT` — view/edit/delete memories

Use structured LLM output for classification (not regex).

**Why:** Correct routing is what makes the system feel seamless. Wrong routing = wrong specialist = wrong response.

**Acceptance criteria:**
- "Add a task to call John" → `ORGANIZER_DELEGATE`
- "What's the weather?" → `DIRECT_RESPONSE` (or a polite "I can't check the weather yet")
- "Turn up the volume" → `SYSTEM_TOOL`
- Routing accuracy ≥ 95% on the benchmark command set (section 54 of PRD)

---

### TASK-029: System tools (Level A computer control)

**What to build:**
Create `src/poiesis/tools/system/` with these safe system control tools:

- `volume.py` — `set_volume(level: int)`, `get_volume() -> int`, `mute()`, `unmute()`
- `brightness.py` — `set_brightness(level: int)`, `get_brightness() -> int`
- `system_info.py` — `get_battery_status()`, `get_wifi_status()`, `get_bluetooth_status()`, `get_system_info()`
- `screenshot.py` — `take_screenshot() -> bytes` (returns PNG)
- `apps.py` — `open_application(name: str)`, `close_application(name: str)` — only from an approved app list in config

Use Linux system APIs (`amixer`, `brightnessctl`, `xdg-open`, etc.). These tools should work on Linux first (MVP target platform).

Permission tier: **Tier 2** for volume/brightness, **Tier 2** for opening apps, **Tier 3** for closing apps.

**Why:** Level A computer control is explicitly in the MVP scope (section 14, section 13.6).

**Acceptance criteria:**
- "Lower the volume by 20%" works on Linux
- "Take a screenshot" saves a file and confirms verbally
- "Open Spotify" only works if Spotify is in the approved app list

---

## Phase 8 — Organizer Agent (Kooki) + Tools

### TASK-030: Organizer agent core

**What to build:**
Create `src/poiesis/agents/organizer/agent.py` — the `OrganizerAgent` class (skinned as Kooki):

The Organizer receives a message (from Manager or user in specialist mode) and must:
1. Retrieve relevant context from `MemoryService` (recent tasks, routines, calendar events relevant to the request)
2. Send message + context to LLM with Organizer system prompt
3. LLM selects which tool(s) to call and with what arguments
4. Call `PolicyEngine.evaluate_tool_call()` before executing
5. Execute the tool(s)
6. Incorporate results and generate a natural language response

System prompt: `src/poiesis/agents/organizer/prompts/organizer.txt`

The Organizer can call multiple tools in sequence (e.g., "schedule a time to work on Poiesis" → `read_events` to check calendar → `create_event` for an available slot).

**Why:** The Organizer is the core of the productivity layer. It must reason about which tools to use and in what order.

**Acceptance criteria:**
- "Create a task to review the contract by Friday" → task created with correct due date
- "What are my tasks for today?" → reads tasks and lists them conversationally
- "Schedule 2 hours to work on Poiesis tomorrow" → checks calendar, finds slot, creates event

---

### TASK-031: Task tools

**What to build:**
Create `src/poiesis/tools/tasks/` with these tools:

- `create.py` — `create_task(title, description?, priority?, due_at?) -> Task`
- `read.py` — `get_task(id) -> Task`, `list_tasks(status?, priority?, due_before?) -> list[Task]`
- `update.py` — `update_task(id, title?, description?, priority?, due_at?, status?) -> Task`
- `delete.py` — `delete_task(id) -> None`, `bulk_delete_tasks(ids: list[str]) -> None`
- `complete.py` — `complete_task(id) -> Task` (sets status to done + completed_at)
- `prioritize.py` — `set_priority(id, priority) -> Task`

Each tool must:
- Validate inputs with Pydantic
- Declare its permission tier (create=Tier 1, delete=Tier 3, bulk_delete=Tier 4)
- Return a typed result or raise a typed `ToolError`
- Write changes to SQLite only

**Why:** Tasks are the most common Organizer action. They must work reliably.

**Acceptance criteria:**
- Full CRUD cycle works: create → read → update → complete → delete
- "Mark the Poiesis review task as done" — Organizer finds the task by title search and marks it complete
- Bulk delete requires confirmation before executing

---

### TASK-032: Routine tools

**What to build:**
Create `src/poiesis/tools/routines/` with:

- `create.py` — `create_routine(title, description?, recurrence_rule) -> Routine`
  - `recurrence_rule` uses RRULE format (e.g., `FREQ=DAILY;BYHOUR=6` for daily at 6am)
- `read.py` — `get_routine(id) -> Routine`, `list_routines(active_only?) -> list[Routine]`
- `update.py` — `update_routine(id, title?, recurrence_rule?, is_active?) -> Routine`
- `delete.py` — `delete_routine(id) -> None`
- `pause.py` — `pause_routine(id) -> Routine` (sets `is_active=False`)
- `resume.py` — `resume_routine(id) -> Routine` (sets `is_active=True`)

When a routine is created or updated, schedule it in the Scheduler (see Phase 9).

**Why:** Routines are recurring habits/activities. They need their own lifecycle separate from one-time tasks.

**Acceptance criteria:**
- "Add a daily exercise routine at 7 AM" → creates routine with correct RRULE
- "Pause my morning routine" → sets `is_active=False` and cancels the scheduler job
- "Resume my morning routine" → re-activates and reschedules

---

### TASK-033: Calendar tools

**What to build:**
Create `src/poiesis/tools/calendar/` with:

- `create_event.py` — `create_event(title, start_at, end_at, description?, location?) -> CalendarEvent`
- `read_events.py` — `get_event(id) -> CalendarEvent`, `list_events(start?, end?) -> list[CalendarEvent]`
- `update_event.py` — `update_event(id, title?, start_at?, end_at?, description?) -> CalendarEvent`
- `delete_event.py` — `delete_event(id) -> None`
- `find_availability.py` — `find_free_slots(date, duration_minutes, count?) -> list[TimeSlot]` — finds gaps in the calendar

All calendar data is stored in the local SQLite `calendar_events` table. Do **not** integrate with Google Calendar or iCal in MVP — that is a v1.5 concern.

**Why:** The local calendar is the scheduling foundation. Availability-finding is key for "schedule me time to work on X."

**Acceptance criteria:**
- "What meetings do I have tomorrow?" → lists events from tomorrow's date range
- "Add a team meeting at 3 PM Friday for 1 hour" → creates event correctly
- "Find me 2 hours to work on Poiesis this week" → returns 2+ available time slots

---

### TASK-033A: Time Service + Timezone Handling

**What to build:**
Create `src/poiesis/core/time_service.py` — a centralized `TimeService` that all time-aware components use. No component should do timezone math on its own.

```python
class TimeService:
    def now(self) -> datetime                        # current UTC datetime
    def today(self) -> date                          # today in user's timezone
    def user_timezone(self) -> ZoneInfo              # from user_config.timezone
    def to_utc(self, local_dt: datetime) -> datetime # convert user local → UTC
    def from_utc(self, utc_dt: datetime) -> datetime # convert UTC → user local
    def parse_user_time(self, text: str, reference: datetime | None = None) -> datetime
    # parse_user_time converts natural language like "tomorrow at 10 AM" or
    # "next Friday at 3 PM" into an absolute UTC datetime using user's timezone
```

The `user_timezone` is read from `user_config.timezone` in SQLite (set during setup, defaulting to system timezone).

**Why timezone matters everywhere:**
- "Remind me at 6 AM" → must fire at 6 AM in the user's timezone, not UTC
- `FREQ=DAILY;BYHOUR=7` RRULE → 7 AM in user's timezone, not UTC
- "What meetings do I have tomorrow?" → "tomorrow" is relative to user's local midnight
- Displaying a calendar event stored as UTC → must convert back to user's local time

All calendar, reminder, routine, and scheduler components must use `TimeService` instead of calling `datetime.now()` or `datetime.utcnow()` directly.

**Why:** Time bugs are among the most common and hardest-to-debug issues in productivity software. Centralizing time logic means fixing a timezone bug in one place fixes it everywhere.

**Acceptance criteria:**
- `TimeService.to_utc(datetime(2026, 9, 9, 10, 0), tz="Asia/Kolkata")` returns UTC correctly
- A reminder set to "9 AM" fires at 9 AM in the user's local timezone regardless of system UTC offset
- `FREQ=DAILY;BYHOUR=7` routine fires at 7 AM local time, not 7 AM UTC
- Changing `user_config.timezone` takes effect on next scheduler restart

---

### TASK-034: Reminder tools

**What to build:**
Create `src/poiesis/tools/reminders/` with:

- `create.py` — `create_reminder(title, remind_at, is_recurring?, recurrence_rule?) -> Reminder`
- `read.py` — `list_reminders(upcoming_only?) -> list[Reminder]`
- `update.py` — `update_reminder(id, title?, remind_at?, recurrence_rule?) -> Reminder`
- `delete.py` — `delete_reminder(id) -> None`

When a reminder is created, register it in the Scheduler (Phase 9) so Poiesis can speak it aloud at the right time.

**Why:** Reminders are the most common voice assistant feature. They must work reliably.

**Acceptance criteria:**
- "Remind me to take my medicine at 8 PM" → creates reminder, fires at 8 PM
- "Cancel my medicine reminder" → deletes reminder and de-schedules it
- "Remind me every Monday to send the weekly report" → creates recurring reminder

---

### TASK-035: Email tools

**What to build:**
Create `src/poiesis/tools/email/` with:

- `read.py` — `read_email(id) -> EmailMessage`, `list_emails(query?, from_?, limit?) -> list[EmailSummary]`
- `search.py` — `search_email(query) -> list[EmailSummary]`
- `draft.py` — `draft_email(to, subject, body, cc?) -> DraftEmail`
- `send.py` — `send_email(draft_id) -> None` (requires Tier 3 permission)
- `reply.py` — `reply_email(email_id, body) -> None` (requires Tier 3 permission)

Connect to email via IMAP/SMTP (configurable host, port, credentials in `.env`). Use Python's `imaplib` + `smtplib` or an async wrapper.

Email content sent to cloud LLM must pass through the context firewall (TASK-024).

**Why:** Email is a core Organizer capability. It must be a tool — not a separate agent.

**Acceptance criteria:**
- "Find the email from Rahul about the project" → searches IMAP and returns matching emails
- "Draft an email to my professor asking for an extension" → produces a draft, reads it aloud for review
- "Send it" → requires explicit Tier 3 confirmation before calling `send_email`

---

### TASK-036: Planning and scheduling logic in Organizer

**What to build:**
The Organizer's system prompt and agent logic must include planning capabilities. This is not a separate tool — it's the Organizer's reasoning:

- **Break goals into tasks**: When asked "help me plan the Poiesis launch", the Organizer should propose a set of tasks and ask for confirmation before creating them
- **Organize today's workload**: "What should I focus on today?" — Organizer reads tasks by priority/deadline and calendar events, then suggests a focused plan
- **Detect conflicts**: When creating an event, check if it overlaps with existing events
- **Deadline awareness**: When listing tasks, surface overdue and approaching-deadline tasks prominently

Implement deadline detection as part of `list_tasks` — add a `flag` field to each task indicating if it's `overdue`, `due_today`, `due_soon` (within 48 hours), or `upcoming`.

**Why:** Planning intelligence is what separates the Organizer from a simple CRUD API. This is the "execution assistant" core.

**Acceptance criteria:**
- "What should I work on today?" → response accounts for due dates and calendar blocks
- Scheduling an event at the same time as an existing event triggers a conflict warning
- A task due yesterday is flagged as `overdue` in the response

---

## Phase 9 — Scheduler

### TASK-037: Scheduler setup

**What to build:**
Create `src/poiesis/scheduler/scheduler.py` using APScheduler (or a comparable async scheduler):

- Initialize an `AsyncIOScheduler` on application startup
- Store job metadata in the SQLite `scheduler_jobs` table (so jobs survive restarts)
- Provide methods:
  - `schedule_reminder(reminder_id, remind_at) -> job_id`
  - `schedule_routine(routine_id, rrule) -> job_id`
  - `schedule_deadline_check(task_id, due_at) -> job_id`
  - `cancel_job(job_id) -> None`
  - `reschedule_job(job_id, new_trigger) -> None`

When a scheduled job fires, it should emit an event that the voice pipeline picks up and speaks to the user.

**Why:** The scheduler is how Poiesis becomes proactive within the defined rules — reminders, routines, deadlines (section 38, 40).

**Acceptance criteria:**
- A reminder set for 30 seconds in the future fires and is spoken by Poiesis
- After app restart, all previously scheduled jobs are restored from SQLite
- Cancelling a reminder removes the job

---

### TASK-037A: Scheduler Recovery + Missed Job Handling

**What to build:**
Add startup recovery logic to `src/poiesis/scheduler/scheduler.py` that handles the case where the application was offline when a job was supposed to fire:

**Startup recovery sequence:**
```
App starts
  ↓
Load all scheduler_jobs from SQLite
  ↓
For each job: compare trigger_at with current time
  ↓
  If trigger_at is in the future → register normally
  If trigger_at is in the past → apply missed job policy
```

**Missed job policy (configurable per job type):**

| Job type | Missed behavior |
|----------|----------------|
| One-time reminder | Notify shortly after startup if < 2 hours overdue; skip if older |
| Recurring reminder | Calculate next occurrence; notify if overdue by < 2 hours |
| Routine | Calculate next occurrence from RRULE; don't fire missed occurrence |
| Deadline warning | Fire immediately if task is still open and deadline hasn't passed |
| Meeting notification | Skip if meeting already started; fire if < 15 min before start |

Missed reminders that are delivered on startup should include context: *"You had a reminder at 8 AM: [title]"* rather than acting as if it's 8 AM now.

Make the 2-hour staleness threshold configurable in `user_config`.

**Why:** If the laptop was closed during a scheduled reminder, silently dropping it is wrong — the user missed the notification. But replaying 10 stale reminders from last week is also wrong. A simple staleness threshold with per-type policies is the practical V1 solution.

**Acceptance criteria:**
- Closing the app during a reminder and reopening it within 2 hours → reminder fires on startup with "You had a reminder" phrasing
- A recurring routine's next occurrence is recalculated correctly after a restart, not fired retroactively
- A meeting notification is skipped if the meeting started more than 5 minutes ago
- The staleness threshold is configurable in `user_config`

---

### TASK-038: Proactive notifications (Level 2 + 3 only)

**What to build:**
Implement the notification logic in `src/poiesis/scheduler/jobs.py`:

- **Reminder notification**: Speak the reminder title + time-appropriate greeting ("It's 8 PM — time to take your medicine.")
- **Routine notification**: Alert that a routine time has arrived ("Your 7 AM exercise routine is starting.")
- **Deadline warning**: 24 hours before a task's due date, speak "Your [task name] is due tomorrow."
- **Meeting notification**: 10 minutes before a calendar event, speak "You have [event name] in 10 minutes."

Strict rule: **no Level 4 (random chatter)**. The system must only speak when a job fires.

**Why:** Proactive behavior is what gives Poiesis value beyond being reactive. But it must be purposeful (section 39).

**Acceptance criteria:**
- Reminders fire on time and are spoken clearly
- Deadline warnings fire 24 hours before due date
- No unprompted messages outside of scheduled jobs
- If the user is currently speaking, the notification is queued until they finish

---

## Phase 10 — Skin System

### TASK-039: Skin system implementation

**What to build:**
Create `src/poiesis/skins/` with:

- `skin.py` — `Skin` dataclass/Pydantic model:
  - `id`: str (unique key matching selector, e.g. `kairo`, `kooki`)
  - `name`: str (display name, e.g. "Kairo")
  - `agent_type`: str (`manager` | `organizer`)
  - `voice_id`: str (Deepgram voice identifier)
  - `personality_prompt`: str (persona & tone prepended to agent capability prompt)
  - `avatar_path`: str (path/asset reference for HUD)
  - `accent_color`: str (hex code for GUI identity styling)
- `loader.py` — loads available skins from the `skins` SQLite table / manifests on startup
- `manager.py` — `SkinManager`:
  - Reads `ACTIVE_MANAGER_SKIN` and `ACTIVE_ORGANIZER_SKIN` from app config
  - `get_active_skin(agent_type: str) -> Skin` resolves the active skin
  - `list_skins(agent_type: str) -> list[Skin]` lists registered skins

Seed the database/registry with two default skins:
1. **Kairo** — Manager skin, calm and direct personality, voice ID for Deepgram, cyan/blue accent
2. **Kooki** — Organizer skin, organized and helpful personality, voice ID for Deepgram, purple accent

**Architecture boundary:**
- General app config (`.env`) only specifies *which* skin is active (`ACTIVE_MANAGER_SKIN=kairo`).
- The skin definition contains all attributes (voice, prompt, avatar, color).
- The skin's `personality_prompt` is prepended to the agent's system prompt.
- The skin's `voice_id` is passed dynamically to the TTS synthesizer.
- The skin's visual attributes are emitted to the GUI via the event stream.
- Changing a skin does **not** alter the agent's capabilities or tools.

**Why:** Skins are a core product feature and future monetization vector. General app config must remain clean (pointer only), while skin definitions stay self-contained and easily swappable without code edits.

**Acceptance criteria:**
- When in Manager mode, TTS uses Kairo's voice_id and HUD shows Kairo identity
- When in Organizer mode, TTS uses Kooki's voice_id and HUD shows Kooki identity
- Switching `ACTIVE_MANAGER_SKIN` in `.env` or setting it dynamically switches voice, avatar, and persona seamlessly without touching agent logic
- Adding a new skin definition record does not require modifying app `config.py` or agent classes

---

## Phase 11 — GUI (Floating HUD)

### TASK-040: Tauri project setup

**What to build:**
Set up a Tauri v2 project at `src-tauri/` with a web frontend (React + TypeScript or Svelte — pick one and stick with it):

- Configure Tauri to communicate with the Python backend via `localhost` HTTP (FastAPI)
- The Python backend should expose a FastAPI endpoint at `http://localhost:PORT` with:
  - `GET /status` — current agent, mode, voice state
  - `POST /message` — send a text message (for REPL-style GUI input)
  - `GET /events` — Server-Sent Events stream for real-time updates (transcript, confirmations, agent switches)

**Why:** Tauri is the recommended GUI technology (section 44). FastAPI bridges Python backend to the Tauri/web frontend.

**Acceptance criteria:**
- `cargo tauri dev` starts the window
- The window connects to the Python backend successfully
- Events stream from Python to the frontend in real-time

---

### TASK-040A: Backend API Contract

**What to build:**
Create `docs/api.md` — a written API contract defining every endpoint the Tauri frontend calls on the Python FastAPI backend. Then implement all endpoints.

> [!IMPORTANT]
> **The GUI is a presentation and control client, not an application logic layer.** It must never directly modify SQLite or hold application state. All logic lives in the Python backend.

**V1 API endpoints:**

```
GET  /status
     → { agent: "kairo"|"kooki", mode: "listening"|"processing"|"speaking"|"idle",
         privacy_mode: "privacy"|"balanced"|"intelligence",
         session_id: str }

POST /message
     body: { text: str }
     → { response: str, agent: str }

GET  /events
     → Server-Sent Events stream
     events: transcript_partial, transcript_final, agent_changed,
             tool_started, tool_finished, confirmation_required,
             tts_started, tts_finished, scheduler_triggered

POST /confirmation
     body: { request_id: str, confirmed: bool }
     → { status: "ok" }

GET  /memory
     query: ?category=preference&limit=20
     → { memories: [{ id, content, category, created_at }] }

DELETE /memory/{id}
     → { status: "ok" }
```

All request/response schemas must be Pydantic models. The API contract doc must be updated whenever an endpoint changes — frontend and backend must stay in sync.

**Why:** Without a written API contract, the frontend and backend will drift. Every endpoint change becomes a debugging session. The contract also makes it possible for someone to build an alternative frontend later.

**Acceptance criteria:**
- `docs/api.md` exists and documents all endpoints with request/response shapes
- All endpoints return proper HTTP status codes (200, 400, 422, 500)
- The SSE `/events` stream delivers `AgentChanged` events within 100 ms of the actual switch
- `POST /confirmation` correctly routes to the Confirmation Manager

---

### TASK-041: Floating HUD — base layout

**What to build:**
Design and implement the floating HUD window with glassmorphism styling:

- Transparent, blurred background (glassmorphism)
- Always-on-top, draggable
- Small footprint — should not cover more than 20% of screen by default
- Minimum state: shows only voice activity indicator + agent avatar
- Expanded state: shows live transcript, current action, confirmation dialogs

Use CSS variables for all colors so theming is possible later.

**Why:** The GUI must support voice, not compete with it. A floating HUD that stays out of the way is the right approach (section 43).

**Acceptance criteria:**
- Window is transparent and uses glassmorphism
- Window is draggable
- Window stays on top of other applications
- Window is small enough to be non-intrusive

---

### TASK-042: Live transcript display

**What to build:**
Display the live voice transcript as "pills" that appear as the user speaks and disappear after the response:

- Show partial transcript while user is speaking (gray/muted style)
- Show final transcript once STT finalizes (full opacity)
- Show Poiesis's response text below the transcript as it streams from TTS
- Auto-scroll to latest content
- Fade out transcript 3 seconds after response finishes

**Why:** Live transcript gives the user confidence that they were heard correctly, and lets them read the response if they miss an audio word.

**Acceptance criteria:**
- Transcript updates in real-time as the user speaks
- Final transcript appears within 100 ms of STT finalizing
- Response text appears token-by-token as LLM streams

---

### TASK-043: Voice activity indicator

**What to build:**
A visual indicator that shows the current voice state:

- **Idle**: dim pulse or static ring
- **Listening**: animated ring that responds to audio amplitude
- **Processing**: spinner or different animation
- **Speaking**: animated waveform while TTS is playing
- **Waiting for confirmation**: distinct visual style (e.g., pulsing amber)

The indicator should update based on events from the Python backend's SSE stream.

**Why:** The user needs to know at a glance whether Poiesis is listening, thinking, or speaking.

**Acceptance criteria:**
- All 5 states are visually distinct
- State transitions happen within 100 ms of the actual pipeline state change
- The animation is smooth (60 fps)

---

### TASK-044: Agent identity display

**What to build:**
Show the active agent/skin in the HUD:

- Display the current skin's avatar image and name (e.g., "Kairo" or "Kooki")
- Animate the transition when switching between Manager and Organizer mode
- The avatar area should subtly reflect which agent is active (different accent colors for Kairo vs Kooki)

**Why:** Users need to know which agent they're talking to, especially during explicit specialist mode.

**Acceptance criteria:**
- Kairo's avatar/name shows when in Manager mode
- Kooki's avatar/name shows when in Organizer mode
- Transition animation plays when mode switches

---

### TASK-045: Confirmation dialogs

**What to build:**
When a Tier 3 or Tier 4 action requires confirmation, show a confirmation dialog in the HUD:

- Display the action and its parameters: "Send email to [name]: '[subject]'?"
- Buttons: **Confirm** | **Cancel**
- Also accept voice responses: "Yes" / "No" / "Cancel"
- Tier 4 actions should display an additional warning: "This cannot be undone."
- Auto-cancel after 30 seconds of no response

**Why:** Confirmation is a required safety feature for destructive and high-risk actions (section 16).

**Acceptance criteria:**
- Tier 3 action shows a dialog with Confirm/Cancel buttons
- Saying "Yes" confirms; saying "Cancel" or "No" cancels
- Dialog auto-dismisses after 30 seconds with a cancellation
- The confirmation dialog is accessible even with a mouse

---

### TASK-046: Privacy/intelligence mode indicator + controls

**What to build:**
Show the current privacy/intelligence mode in the HUD:

- A small indicator showing the current mode: 🔒 Privacy | ⚖️ Balanced | ⚡ Intelligence
- Tapping the indicator opens a small popover explaining the tradeoff and allowing mode switching
- Mode switching takes effect immediately for subsequent requests

Also include a brief tooltip/explanation: "Privacy Mode: uses local models. Your data doesn't leave this device."

**Why:** Users must understand the privacy tradeoffs. The GUI should make it transparent (section 26, section 43).

**Acceptance criteria:**
- Current mode is always visible in the HUD
- Switching mode takes effect on the next request
- The popover explanation is clear enough for a non-technical user to understand

---

## Phase 12 — Observability, Error Handling & Testing

### TASK-047: Metrics and TTFA measurement

**What to build:**
Create `src/poiesis/observability/metrics.py` that records timing metrics for each request:

- `stt_latency_ms` — time from VAD end to final transcript
- `llm_ttft_ms` — time to first token from LLM
- `tts_latency_ms` — time from first TTS call to first audio byte
- `ttfa_ms` — total time from VAD end to first audible audio
- `tool_execution_ms` — per-tool execution time
- `full_response_ms` — time from VAD end to TTS complete

Log these as structured JSON after each request. Optionally expose via OpenTelemetry.

**Why:** TTFA < 800 ms is a hard requirement. Without measurement, you cannot know if you're meeting it.

**Acceptance criteria:**
- Every voice turn produces a metrics log entry
- TTFA is accurately measured (not estimated)
- Metrics are in structured JSON format, easy to aggregate

---

### TASK-048: Failure handling

**What to build:**
Implement graceful failure handling across all components:

- **STT failure**: "I didn't catch that, could you repeat?" (retry once, then inform user)
- **LLM timeout** (>10s): "I'm taking longer than usual. Still thinking..." (contextual filler), then retry
- **LLM provider failure**: fall back to local provider if available, otherwise "I'm having trouble connecting right now."
- **Tool failure**: "I wasn't able to [action] — [brief reason]." Never expose stack traces to voice
- **Permission denial**: "I need your confirmation to do that." + show confirmation dialog
- **Network failure**: "It looks like I'm offline. Let me try using a local model."
- **Calendar conflict**: "That time is already taken by [event name]. Want me to find another slot?"

All user-facing errors should be natural language, not technical.

**Why:** Reliability is a top product risk (section 70, 71). Users will abandon a product that crashes or says confusing error messages.

**Acceptance criteria:**
- Killing the network connection mid-conversation triggers the network failure message
- A broken tool raises a `ToolError` which the Organizer catches and speaks naturally
- Developer mode shows the full stack trace in the terminal, but voice always hears natural language

---

### TASK-049: Unit tests

**What to build:**
Write unit tests for all core components using `pytest`. Minimum coverage targets:

- **Manager routing**: test that each benchmark command (section 54) routes to the correct handler
- **Policy engine**: test that blocked requests are denied, allowed requests pass
- **Permission tiers**: test that each tier requires the correct confirmation
- **Task tools**: test CRUD operations against a test SQLite database
- **Routine tools**: test RRULE parsing and scheduling
- **Calendar tools**: test conflict detection and availability finding
- **Memory service**: test store, search, delete with a test ChromaDB instance
- **Scheduler**: test that jobs fire at the correct time (use freezegun for time mocking)

**Why:** Unit tests are the safety net that lets you refactor confidently as the system grows.

**Acceptance criteria:**
- `pytest tests/unit/` passes with zero failures
- Manager routing tests cover all 10 benchmark commands from PRD section 54
- All tools have at least one happy-path and one error-path test

---

### TASK-050: Integration tests

**What to build:**
Write integration tests that test components working together:

- **Voice pipeline integration**: mock STT, send a transcript, verify TTS is called with a response
- **Manager + Organizer**: send a task creation message, verify the task is in SQLite
- **Policy + tools**: verify that a Tier 3 tool call is blocked without confirmation
- **Memory + agent**: verify that stored memory is retrieved and injected into agent context
- **LLM provider**: test against a mock LLM server that returns canned responses

**Why:** Integration tests catch wiring bugs that unit tests miss.

**Acceptance criteria:**
- `pytest tests/integration/` passes with zero failures
- Tests use mocked providers (no real API calls in CI)
- A full voice-to-task-creation flow is tested end-to-end in the integration suite

---

### TASK-051: End-to-end benchmark test suite

**What to build:**
Create `tests/e2e/test_benchmark.py` that runs all benchmark commands from PRD section 54 through the full system (using the text/REPL interface, not voice, for reliability):

1. "Remind me to buy milk at 10 AM." → task created with reminder
2. "Add cycling at 6 PM every day starting tomorrow." → routine created
3. "Move my report task to Friday." → task due date updated
4. "Mark the database task as done." → task completed
5. "What meetings do I have tomorrow?" → calendar events returned
6. "Find me an hour to work on Poiesis tomorrow." → free slot found
7. "Find the email from Rahul about the project." → email search returns results
8. "Draft an email to my professor asking for an extension." → draft created
9. "Lower the volume." → system tool executed
10. "I want to talk to my Organizer." → specialist mode activated
11. "Back to Manager." → manager mode restored

Target: 95%+ pass rate on these commands.

**Why:** The PRD targets 98%+ intent accuracy. This test suite is the benchmark that proves you're close.

**Acceptance criteria:**
- All 11 benchmark commands pass
- Test runs in < 60 seconds (mocked LLM + real SQLite)
- Results are reported as a structured JSON file for tracking over time

---

## Completion Checklist

Use this alongside the PRD's Definition of Done (section 76):

### Voice
- [ ] TASK-012 — Audio capture and playback
- [ ] TASK-013 — Silero VAD
- [ ] TASK-014 — Deepgram streaming STT
- [ ] TASK-015 — TTS with provider abstraction
- [ ] TASK-016 — Voice pipeline (barge-in, streaming, TTFA < 800 ms)
- [ ] TASK-017 — Text/REPL interface

### Manager
- [ ] TASK-026 — Manager agent core (Kairo)
- [ ] TASK-027 — Explicit specialist mode
- [ ] TASK-028 — Manager routing logic

### Organizer
- [ ] TASK-030 — Organizer agent core (Kooki)
- [ ] TASK-031 — Task tools (CRUD + single/bulk delete distinction)
- [ ] TASK-032 — Routine tools
- [ ] TASK-033 — Calendar tools
- [ ] TASK-033A — Time Service + timezone handling
- [ ] TASK-034 — Reminder tools
- [ ] TASK-035 — Email tools
- [ ] TASK-036 — Planning and scheduling logic

### Policy
- [ ] TASK-018 — Policy engine
- [ ] TASK-019 — Permission tier system (risk-based)
- [ ] TASK-019A — Confirmation Manager
- [ ] TASK-020 — Privacy and safety rules

### Memory
- [ ] TASK-021 — Memory service
- [ ] TASK-022 — ChromaDB vector store
- [ ] TASK-022A — Memory index sync + recovery
- [ ] TASK-023 — Conversation storage + extraction (with extraction policy)
- [ ] TASK-024 — Context firewall (prefer local, not strip all)
- [ ] TASK-025 — Memory editing (voice)

### Privacy/LLM
- [ ] TASK-008 — LLM interface
- [ ] TASK-009 — Cloudflare LLM provider
- [ ] TASK-010 — Local LLM provider
- [ ] TASK-011 — LLM factory + provider selection

### Scheduler
- [ ] TASK-037 — Scheduler setup
- [ ] TASK-037A — Scheduler recovery + missed job handling
- [ ] TASK-038 — Proactive notifications

### GUI
- [ ] TASK-039 — Skin system
- [ ] TASK-040 — Tauri setup + FastAPI bridge
- [ ] TASK-040A — Backend API contract (docs/api.md)
- [ ] TASK-041 — Floating HUD base
- [ ] TASK-042 — Live transcript
- [ ] TASK-043 — Voice activity indicator
- [ ] TASK-044 — Agent identity display
- [ ] TASK-045 — Confirmation dialogs
- [ ] TASK-046 — Privacy mode indicator

### System / Core Infrastructure
- [ ] TASK-001 — Project structure
- [ ] TASK-002 — Config system
- [ ] TASK-003 — Core interfaces (with ToolResult.undo_action)
- [ ] TASK-003A — Tool Registry
- [ ] TASK-003B — Agent Registry
- [ ] TASK-003C — Execution Context + Cancellation
- [ ] TASK-003D — Event Bus
- [ ] TASK-004 — Structured logging
- [ ] TASK-005 — SQLite schema + migrations (incl. email_drafts, timezone)
- [ ] TASK-005A — Application Runtime / Dependency Wiring
- [ ] TASK-005B — Credential Storage Abstraction
- [ ] TASK-006 — Database connection management
- [ ] TASK-007 — Database model layer
- [ ] TASK-047 — Metrics + TTFA measurement
- [ ] TASK-048 — Failure handling
- [ ] TASK-049 — Unit tests
- [ ] TASK-050 — Integration tests
- [ ] TASK-051 — E2E benchmark suite (11 canonical scenarios)

### Harness Engineering
- [ ] TASK-052 — Eval dataset design (50+ cases)
- [ ] TASK-053 — Intent/routing/tool/arg scoring harness
- [ ] TASK-054 — TTFA profiling harness
- [ ] TASK-055 — Regression tracking system


---

## Phase 13 — Harness Engineering

> The PRD sets targets (98%+ intent accuracy, TTFA < 800 ms) but does not describe how to measure them. This phase builds the infrastructure to prove those targets are being met and to catch regressions when prompts or models change.

---

### TASK-052: Eval dataset design

**What to build:**
Create a structured eval dataset at `tests/harness/datasets/` that covers every command category the system must handle. The dataset is a collection of JSONL files, one per capability area:

```
tests/harness/
├── datasets/
│   ├── task_commands.jsonl
│   ├── routine_commands.jsonl
│   ├── calendar_commands.jsonl
│   ├── reminder_commands.jsonl
│   ├── email_commands.jsonl
│   ├── system_commands.jsonl
│   ├── memory_commands.jsonl
│   ├── specialist_mode.jsonl
│   └── edge_cases.jsonl
├── runners/
├── scorers/
└── reports/
```

Each entry in a `.jsonl` file is one test case:

```json
{
  "id": "task-001",
  "input": "Remind me to call John at 3 PM tomorrow",
  "expected_route": "organizer",
  "expected_tool": "create_task",
  "expected_args": {
    "title": "Call John",
    "due_at": "<tomorrow 15:00>"
  },
  "tags": ["task", "time_parsing", "creation"]
}
```

Start with at minimum **50 cases** covering:
- All 11 PRD benchmark commands (section 54)
- 3+ variants of each benchmark command (different phrasing)
- 5+ edge cases (ambiguous phrasing, missing args, conflicting requests)
- 5+ policy/safety cases (blocked requests, confirmation-required requests)

**Why:** You cannot measure 98%+ intent accuracy without a defined, reproducible dataset. This is the foundation that all other harness tasks depend on.

**Acceptance criteria:**
- Dataset has ≥ 50 test cases across all capability areas
- Each case has `id`, `input`, `expected_route`, `expected_tool`, `expected_args`
- Dataset is version-controlled in the repo
- Cases cover all 11 PRD benchmark commands

---

### TASK-053: Intent classification scoring harness

**What to build:**
Create `tests/harness/runners/intent_runner.py` — an automated runner that:

1. Loads all eval dataset files
2. For each test case, sends the `input` through the full agent stack (text mode, mocked LLM responses where needed)
3. Captures what actually happened: `actual_route`, `actual_tool`, `actual_args`
4. Scores each case against the expected values using `tests/harness/scorers/intent_scorer.py`

**Scoring rubric** (per case):

| Check | Points |
|-------|--------|
| Correct route (manager / organizer / system) | 1 pt |
| Correct tool selected | 1 pt |
| All required args present | 1 pt |
| Arg values correct (within tolerance for dates/times) | 1 pt |
| **Max per case** | **4 pts** |

After running all cases, produce a report at `tests/harness/reports/intent_<timestamp>.json`:

```json
{
  "run_at": "2026-09-08T22:00:00Z",
  "total_cases": 50,
  "passed": 48,
  "failed": 2,
  "score_pct": 96.0,
  "by_tag": {
    "task": { "passed": 12, "total": 12 },
    "calendar": { "passed": 9, "total": 10 }
  },
  "failures": [...]
}
```

Also print a summary table to stdout when run via `python -m pytest tests/harness/ -v`.

**Why:** This is the measurement tool for the PRD's 98%+ intent accuracy target. Without it, you're guessing.

**Acceptance criteria:**
- Runner processes all 50 eval cases without crashing
- Report JSON is written to `tests/harness/reports/`
- Score is calculated correctly (manually verify 5 cases)
- Failures include the input, expected values, and actual values for easy debugging
- Run completes in < 2 minutes (using mocked LLM)

---

### TASK-054: TTFA profiling harness

**What to build:**
Create `tests/harness/runners/ttfa_runner.py` — a latency profiling harness that measures Time to First Audible response (TTFA) under controlled conditions:

**What it measures:**
- `t0` — moment a test transcript is injected (simulating STT final output)
- `t1` — moment the first TTS audio byte is produced
- `TTFA = t1 - t0`

**How it works:**
- Inject pre-defined test transcripts directly into the voice pipeline (bypassing real microphone + STT)
- Use a mock TTS that records when it receives its first chunk
- Run each test transcript 5 times and record: min, max, mean, p50, p95 latency

**Test transcripts for profiling:**
```
Short / direct:  "Lower the volume"
Medium / tool:   "Create a task to review the contract by Friday"
Long / planning: "Find me two hours to work on Poiesis tomorrow afternoon"
```

Output report at `tests/harness/reports/ttfa_<timestamp>.json`:

```json
{
  "run_at": "...",
  "target_ms": 800,
  "results": [
    {
      "transcript": "Lower the volume",
      "runs": 5,
      "mean_ms": 420,
      "p95_ms": 510,
      "min_ms": 380,
      "max_ms": 560,
      "pass": true
    }
  ]
}
```

**Why:** TTFA < 800 ms is a hard PRD requirement (section 53.1). This harness creates a reproducible benchmark so you know exactly where latency is being lost (STT→LLM handoff? LLM time to first token? TTS startup?).

**Acceptance criteria:**
- Harness runs without a real microphone
- TTFA is measured end-to-end (transcript injection → first TTS audio byte)
- Each transcript is run 5 times and p95 is reported
- Report clearly shows pass/fail against the 800 ms target
- Breakdown by pipeline stage is included (LLM TTFT, TTS startup) so bottlenecks are visible

---

### TASK-055: Regression tracking system

**What to build:**
Create `tests/harness/runners/regression_tracker.py` — a tool that compares the latest harness run against a saved baseline and flags regressions:

**How it works:**
1. After each harness run (intent + TTFA), save results to `tests/harness/reports/`
2. Designate one report as the **baseline**: `tests/harness/baseline.json`
3. The regression tracker compares the latest run to the baseline and prints a diff:

```
Intent Score:  96.0% → 94.0%  ⚠️  REGRESSION (-2.0%)
TTFA p95:      510ms → 820ms  ❌  REGRESSION (above 800ms target)
Failures added:
  - calendar-007: "Schedule a meeting for next Monday" → wrong date parsed
```

Also create a simple `Makefile` or `scripts/run_harness.sh` that:
```bash
# Run full harness and compare to baseline
python -m poiesis.harness run --compare-baseline

# Promote current results to new baseline
python -m poiesis.harness promote-baseline
```

**Why:** Prompts change. Models change. What worked yesterday may not work tomorrow. Regression tracking is what stops silent quality degradation from shipping.

**Acceptance criteria:**
- Tracker correctly identifies when intent score drops vs baseline
- Tracker correctly identifies when TTFA p95 exceeds 800 ms vs baseline
- Baseline promotion requires an explicit command (not automatic)
- Output clearly shows what regressed, not just "something failed"
- The harness can be run in CI (no GUI, no microphone required)
