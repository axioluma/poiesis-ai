# Poiesis V1.2 — Implementation Phases & Task Breakdown

> **Document type:** Engineering execution plan  
> **Derived from:** `docs/Architecture/v1.2-extension-layer-spec.md`, `docs/Architecture/undo-reversibility-spec.md`, `docs/Architecture/policy-permission-reference.md`, `docs/Database/schema-reference.md`  
> **Theme:** Extensible Platform — make the two-agent product extensible without adding new specialists yet.  
> **V1.1 baseline:** Reliable Kooki — correct tool selection, argument extraction, time parsing, error handling.

---

## Overview

V1.2 does not add new features for the user. It builds the infrastructure that makes every future version possible. All 11 phases must be completed before V1.3 (Researcher) development starts.

No phase should be started until the previous phase's acceptance criteria are fully verified.

```
Phase 1  → Undo Framework                (fix live bug + build UndoManager)
Phase 2  → Capability Registry           (SQLite table, agent declaration, Kairo lookup)
Phase 3  → Agent Lifecycle               (AgentRegistry, health checks, 3rd-agent scaffolding)
Phase 4  → MCP Integration Interface     (server registration, PolicyEngine pass-through)
Phase 5  → Skills Interface              (YAML definition, discovery, invocation)
Phase 6  → Integration Management        (install/enable/disable/update, voice + API)
Phase 7  → Credential Management         (keyring hardening, per-integration declaration)
Phase 8  → Policy Hardening              (FeedbackMode wiring, dead rule cleanup, session state)
Phase 9  → Memory + Cross-Agent Context  (structured events Kooki→Kairo, context firewall)
Phase 10 → Kooki V1.2 Capabilities       (task dependencies, projects, workload, conflict detection)
Phase 11 → Execution Logs + V1.2 Verification
```

---

## Phase 1 — Undo Framework

**Goal:** Fix the live bug where `offer_verbal_undo=True` is spoken but undo is impossible. Build the full undo system.  
**Entry requirement:** V1.1 test suite green (`uv run pytest tests/test_evaluation.py` — 5/5 pass).  
**Spec:** `docs/Architecture/undo-reversibility-spec.md`  
**Exit criteria:** Single-item delete → undo → item restored. `send_email` undo → "nothing to undo". TTL expiry works.

---

### Task 1.1 — Add `undo_log` table migration

**What to do:**  
Create `src/poiesis/database/migrations/002_undo_log.sql`:

```sql
CREATE TABLE undo_log (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    tool_args TEXT NOT NULL,
    inverse_tool TEXT NOT NULL,
    inverse_args TEXT NOT NULL,
    original_state TEXT,
    executed_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
);
CREATE INDEX IF NOT EXISTS idx_undo_session ON undo_log(session_id, status);
CREATE INDEX IF NOT EXISTS idx_undo_expires ON undo_log(expires_at);
```

**Verify:** App starts cleanly with the new migration applied. `schema_migrations` shows `002_undo_log.sql`.

---

### Task 1.2 — Add `is_undoable`, `inverse_tool`, `compute_inverse_args` to `BaseTool`

**What to do:**  
In `src/poiesis/core/tool.py`, add to `BaseTool`:

```python
is_undoable: bool = False
inverse_tool: str = ""

def compute_inverse_args(self, tool_args: dict, result: Any) -> dict:
    """Override in undoable tools to compute reversal arguments."""
    return {}
```

Then implement on each undoable tool class (see the eligibility table in the undo spec).

**Verify:** `create_task_tool.is_undoable == True`. `delete_task_tool.inverse_tool == "create_task"`.

---

### Task 1.3 — Implement `UndoManager`

**What to do:**  
Create `src/poiesis/tools/undo_manager.py` with `record()`, `pop_and_execute()`, `expire_session()`, and `cleanup_expired()` methods per the undo spec interface.

**Verify:** Unit test: `record()` writes a row to `undo_log`. `pop_and_execute()` reads it, calls the inverse tool, marks row `used`.

---

### Task 1.4 — Wire `OrganizerAgent` to write undo records

**What to do:**  
In `OrganizerAgent` after every successful mutating tool call: check `tool.is_undoable` → call `undo_manager.record()`.

**Verify:** After `create_task` succeeds, one row appears in `undo_log` with `status='pending'`.

---

### Task 1.5 — Wire `ManagerAgent` undo intent fast-path

**What to do:**  
Add `RE_UNDO_INTENT` regex check in `ManagerAgent.run()` before Step 1 (memory command check). When matched, call `undo_manager.pop_and_execute()` and return immediately.

**Verify:** Say "undo that" after creating a task → task is deleted → spoken "Done, I've reversed that."

---

### Task 1.6 — Add TTL cleanup to Scheduler

**What to do:**  
Add a periodic Scheduler job (every 5 minutes) that calls `undo_manager.cleanup_expired()`.

**Verify:** Records older than 5 minutes are marked `expired` by the next cleanup tick.

---

## Phase 2 — Capability Registry

**Goal:** Every tool has a declared owner agent. Kairo can ask the registry which agent owns a tool.  
**Entry requirement:** Phase 1 complete and tested.  
**Spec:** `docs/Architecture/v1.2-extension-layer-spec.md` Section 2  
**Exit criteria:** Both agents declare capabilities at startup. `registry.get_owner("create_task")` returns `"organizer"`.

---

### Task 2.1 — Add `capabilities` table migration

**What to do:**  
Create `src/poiesis/database/migrations/003_capabilities.sql`.

---

### Task 2.2 — Implement `CapabilityRegistry`

**What to do:**  
Create `src/poiesis/registry/capability_registry.py` with `declare()`, `get_owner()`, `list_by_agent()`, `enable()`, `disable()`.

---

### Task 2.3 — Call `declare()` from each agent's `initialize()` method

**What to do:**  
In `PoiesisApp.initialize()`, after agents are constructed, call `capability_registry.declare()` for all tools registered in each agent's `ToolRegistry`.

**Verify:** After startup, `capabilities` table has one row per registered tool.

---

## Phase 3 — Agent Lifecycle

**Goal:** Formal `AgentRegistry` with health checks. Foundation for adding specialists without breaking routing.  
**Entry requirement:** Phase 2 complete.  
**Spec:** `docs/Architecture/v1.2-extension-layer-spec.md` Section 3  
**Exit criteria:** `AgentRegistry.get("organizer")` returns Kooki. `AgentRegistry.get("researcher")` returns `None` (not yet registered). `shutdown_all()` cleanly tears down both agents.

---

### Task 3.1 — Add `health_check()` to `ManagerAgent` and `OrganizerAgent`

**What to do:**  
Implement `async def health_check(self) -> bool` on both agents. For Manager: check LLM connectivity. For Organizer: check SQLite is writable.

---

### Task 3.2 — Implement `AgentRegistry`

**What to do:**  
Create `src/poiesis/registry/agent_registry.py` with `register()`, `get()`, `list_agents()`, `suspend()`, `resume()`, `shutdown_all()`.

---

### Task 3.3 — Wire `PoiesisApp` to use `AgentRegistry`

**What to do:**  
In `PoiesisApp.initialize()`, register both agents. In `PoiesisApp.shutdown()`, call `agent_registry.shutdown_all()`.

In `ManagerAgent.run()`, replace direct `self.organizer` access with `agent_registry.get("organizer")`. This makes the third-agent pattern possible.

**Verify:** Removing Kooki from the registry causes Manager to return a graceful "Organizer unavailable" message rather than crashing.

---

## Phase 4 — MCP Integration Interface

**Goal:** An external MCP server can be registered, its tools can be called through PolicyEngine, and it can be enabled/disabled at runtime.  
**Entry requirement:** Phase 3 complete.  
**Spec:** `docs/Architecture/v1.2-extension-layer-spec.md` Section 4  
**Exit criteria:** A test MCP server exposes one tool. Poiesis can discover and call it. Calling it requires the same PolicyEngine tier check as a native tool.

---

### Task 4.1 — Add `integrations` table migration

Create `src/poiesis/database/migrations/004_integrations.sql`.

---

### Task 4.2 — Implement `MCPIntegration` adapter

Create `src/poiesis/integrations/mcp_integration.py` with `connect()`, `list_tools()`, `call_tool()`, `health_check()`, `disconnect()`.

---

### Task 4.3 — Implement `MCPToolAdapter(BaseTool)`

Wraps an MCP tool call as a `BaseTool` so it passes through `PolicyEngine` identically to native tools. Declares `permission_tier = TIER_3` by default for external tools.

---

### Task 4.4 — Register MCP tools in `ToolRegistry`

When an MCP integration is enabled, its tools are registered in the active agent's `ToolRegistry` via the `MCPToolAdapter`. When disabled, they are unregistered.

**Verify:** Enable a test MCP server → its tools appear in `capabilities` table. Disable it → tools disappear.

---

## Phase 5 — Skills Interface

**Goal:** A YAML-defined skill can be discovered, loaded, and executed by Kooki.  
**Entry requirement:** Phase 4 complete.  
**Spec:** `docs/Architecture/v1.2-extension-layer-spec.md` Section 5  
**Exit criteria:** A `morning_brief.yaml` skill file in `skills/` is auto-discovered. Saying "morning brief" triggers the multi-step skill and returns a synthesized voice summary.

---

### Task 5.1 — Implement `Skill` dataclass and YAML loader

Parse YAML skill files into typed `Skill` objects. Validate required fields. Support the step schema from the spec.

---

### Task 5.2 — Implement `SkillRegistry`

Create `src/poiesis/skills/skill_registry.py` with `load_from_directory()`, `get()`, `execute()`.

---

### Task 5.3 — Wire `OrganizerAgent` to check `SkillRegistry` before tool dispatch

If the user's intent matches a registered skill name, execute the skill instead of a single tool call.

**Verify:** `morning_brief` skill runs all three steps and returns a synthesized spoken summary in one turn.

---

## Phase 6 — Integration Management

**Goal:** The user can install, enable, disable, and update integrations via voice or the HUD.  
**Entry requirement:** Phase 5 complete.  
**Exit criteria:** Voice command "disable email" → email tools removed from `capabilities` → Kooki declines email requests gracefully.

---

### Task 6.1 — Implement `IntegrationManager`

Create `src/poiesis/integrations/integration_manager.py` with `install()`, `enable()`, `disable()`, `update()`, `update_all()`.

---

### Task 6.2 — Add voice command patterns for integration management

Add fast-path regex patterns in `ManagerAgent` for:
- "disable [integration name]"
- "enable [integration name]"

Route to `IntegrationManager` directly without LLM involvement.

---

### Task 6.3 — Add API endpoints for HUD integration management

```
GET  /api/integrations
POST /api/integrations/{name}/enable
POST /api/integrations/{name}/disable
DELETE /api/integrations/{name}
```

**Verify:** HUD can list, enable, and disable integrations via the API.

---

## Phase 7 — Credential Management

**Goal:** All API keys and secrets have a unified typed interface. Integrations declare their credential requirements.  
**Entry requirement:** Phase 6 complete.  
**Spec:** `docs/Architecture/v1.2-extension-layer-spec.md` Section 8  
**Exit criteria:** `CredentialStore.get("DEEPGRAM_API_KEY")` returns the key from env or keyring. Enabling an integration with missing credentials prompts the user instead of crashing.

---

### Task 7.1 — Implement `CredentialStore`

Create `src/poiesis/credentials/credential_store.py` with `get()`, `set()`, `delete()`, `exists()`, `list_keys()`. Support both `env` and `keyring` backends.

---

### Task 7.2 — Migrate existing raw `os.getenv()` calls to `CredentialStore`

Replace direct `os.getenv("DEEPGRAM_API_KEY")` etc. with `credential_store.get("DEEPGRAM_API_KEY")`.

---

### Task 7.3 — Add credential requirement declarations to integrations

Each integration config declares required credential keys. `IntegrationManager.enable()` checks all requirements before activating.

---

## Phase 8 — Policy Hardening

**Goal:** Fix the two known policy dead paths: `FeedbackMode` not wired, `_dynamic_rules` not evaluated.  
**Entry requirement:** Phase 7 complete.  
**Spec:** `docs/Architecture/policy-permission-reference.md` Sections 5 and 6  
**Exit criteria:** Tier 1 tool executes silently. Tier 2 tool speaks confirmation. Tier 3 tool shows confirmation prompt and waits. `FeedbackMode` drives all three paths. `_dynamic_rules` either implemented or cleanly removed.

---

### Task 8.1 — Wire `FeedbackMode.SILENT` and `VOICE_FEEDBACK` in `OrganizerAgent`

After PolicyEngine returns `PermissionAssessment`, check `assessment.feedback_mode`:
- `SILENT` → execute tool, publish event, return no TTS
- `VOICE_FEEDBACK` → execute tool, speak `assessment.verbal_response`

---

### Task 8.2 — Wire `FeedbackMode.CONFIRMATION` to HUD and voice

When `assessment.feedback_mode == CONFIRMATION`:
1. Speak `assessment.confirmation_prompt`
2. Emit SSE event to HUD (show confirmation modal)
3. Await user's `"yes"` / `"no"` or HUD click within 30 seconds
4. Execute or cancel accordingly

---

### Task 8.3 — Resolve `_dynamic_rules` dead code

Option A (Recommended): Delete `self._dynamic_rules` assignment in `PolicyEngine.load_rules()`. The static patterns (system prompt protection, shell protection, financial protection) are still loaded and used — only the `_dynamic_rules` dict is dead.

Option B: Implement a rule evaluator. Write the decision in an ADR first.

---

### Task 8.4 — Add session-level policy confirmation memory

Add `ctx.metadata["confirmed_this_session"] = set()`. After a Tier 3 confirmation is given, add the tool name to this set. Subsequent identical tool calls in the same session are downgraded to Tier 2.

Exceptions: `send_email`, bulk operations, Tier 4 operations — always require confirmation.

---

## Phase 9 — Memory + Cross-Agent Context

**Goal:** Structured events from Kooki to Kairo. Context firewall between agents.  
**Entry requirement:** Phase 8 complete.  
**Spec:** `docs/Architecture/v1.2-extension-layer-spec.md` Section 7  
**Exit criteria:** Kooki publishes a typed `OrganizerResultEvent` after tool execution. Kairo's `_synthesize_delegated_response()` reads the structured event rather than parsing raw strings.

---

### Task 9.1 — Define `OrganizerResultEvent` dataclass

In `src/poiesis/core/events.py`.

---

### Task 9.2 — Publish `OrganizerResultEvent` from `OrganizerAgent`

After each tool execution, publish the event to the event bus.

---

### Task 9.3 — Update `ManagerAgent._synthesize_delegated_response()` to consume typed events

Read `OrganizerResultEvent` from the event bus instead of parsing the `Response.content` string.

---

### Task 9.4 — Document and enforce context firewall

Add a `metadata` field convention: Kairo writes only `kairo_*` prefixed keys. Organizer ignores all `kairo_*` keys. Document in `docs/Architecture/v1.2-extension-layer-spec.md`.

---

## Phase 10 — Kooki V1.2 Capabilities

**Goal:** Kooki can handle task dependencies, projects, workload calculation, and conflict detection.  
**Entry requirement:** Phase 9 complete.  
**Exit criteria:** User can create a project with dependent tasks. Kooki warns on schedule conflicts. Workload estimate is available.

---

### Task 10.1 — Task dependencies schema

Add `depends_on` column to `tasks` table (comma-separated task IDs or JSON array). Migration: `005_task_dependencies.sql`.

---

### Task 10.2 — Projects

Add `projects` table. Tasks have an optional `project_id` FK. Tools: `create_project`, `list_projects`, `add_task_to_project`.

---

### Task 10.3 — Workload calculation

`calculate_workload(date_range)` tool: sum estimated durations of tasks due in range. Return simple spoken estimate ("You have about 6 hours of work this week").

---

### Task 10.4 — Conflict detection

When creating a new calendar event or task with a due_at, check for overlap with existing events. If conflict detected, warn the user: "That overlaps with your 3 PM meeting. Do you still want to add it?"

---

## Phase 11 — Execution Logs + V1.2 Verification

**Goal:** Every tool execution is logged. V1.2 passes its benchmark suite.  
**Entry requirement:** All previous phases complete and individually tested.  
**Exit criteria:** All V1.1 tests still pass. New V1.2 integration tests pass. Undo, capability registry, MCP, skills, credential management, and policy all have test coverage.

---

### Task 11.1 — Add `execution_log` table

Migration: `006_execution_log.sql` (schema in `docs/Database/schema-reference.md`).

---

### Task 11.2 — Wire `OrganizerAgent` to write execution log

After every tool call (success or failure), insert one row into `execution_log`.

---

### Task 11.3 — Write V1.2 integration tests

Create `tests/integration/` with test files covering:
- `test_undo.py` — undo for each undoable tool type
- `test_capability_registry.py` — declare, get_owner, enable/disable
- `test_policy.py` — FeedbackMode for each tier, bulk escalation
- `test_mcp.py` — mock MCP server, tool discovery and execution
- `test_skills.py` — skill YAML loading and multi-step execution
- `test_credentials.py` — get/set/delete, missing credential prompt

---

### Task 11.4 — Run full verification

```bash
uv run pytest tests/ -v
# V1.1 evaluation tests: 5/5 pass
# V1.2 integration tests: all pass
```

Fill in the V1.2 baseline columns in `docs/Testing/test-strategy-and-harness-guide.md`.

---

### Task 11.5 — Update `docs/DECISIONS/ADR-005` with a pointer

Add a one-line note at the top of `ADR-005` pointing to `docs/` master documentation plan.
