# Undo & Reversibility Architecture Specification

**Version:** V1.2  
**File:** `docs/Architecture/undo-reversibility-spec.md`

> [!CAUTION]
> **Live bug:** `permissions.py` currently sets `offer_verbal_undo=True` and speaks *"Say undo if you want to reverse it"* for single deletions, but there is **no `UndoManager` in the codebase**. Users are told they can undo — but they cannot. This spec must be implemented before V1.2 ships.

---

## 1. Design Goals

1. Every mutating tool call that succeeds writes a reversible record to SQLite before returning.
2. A user saying "undo that" / "undo it" / "cancel that" within 5 minutes is immediately reversed.
3. `send_email` is a special case — it cannot be undone once sent. The undo window is a **draft hold** (the email stays in `email_drafts` with `status='draft'` until the user explicitly confirms send).
4. Read tools are never undoable — they have no state to reverse.
5. The undo system is session-scoped — undo only applies to actions in the current session.

---

## 2. `undo_log` Table

Add via migration `002_undo_log.sql` in V1.2:

```sql
CREATE TABLE undo_log (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    tool_args TEXT NOT NULL,        -- JSON of the original call arguments
    inverse_tool TEXT NOT NULL,     -- name of the tool to call to reverse
    inverse_args TEXT NOT NULL,     -- JSON of the reversal arguments
    original_state TEXT,            -- JSON snapshot of the record BEFORE mutation
    executed_at TEXT NOT NULL,      -- ISO8601 UTC when the original tool ran
    expires_at TEXT NOT NULL,       -- executed_at + 5 minutes (TTL)
    status TEXT NOT NULL DEFAULT 'pending'  -- pending | used | expired
);
CREATE INDEX IF NOT EXISTS idx_undo_session ON undo_log(session_id, status);
CREATE INDEX IF NOT EXISTS idx_undo_expires ON undo_log(expires_at);
```

---

## 3. Tool Eligibility

### Undoable Tools

Every tool that mutates application state. The `inverse_tool` and `inverse_args` must be determinable from the original call:

| Tool | Inverse Tool | Inverse Args |
|---|---|---|
| `create_task` | `delete_task` | `{"task_id": <new_id>}` |
| `update_task` | `update_task` | `{...original fields...}` (from `original_state`) |
| `complete_task` | `update_task` | `{"task_id": <id>, "status": "todo"}` |
| `delete_task` | `create_task` | `{...original record...}` (from `original_state`) |
| `create_reminder` | `delete_reminder` | `{"reminder_id": <new_id>}` |
| `update_reminder` | `update_reminder` | `{...original fields...}` |
| `delete_reminder` | `create_reminder` | `{...original record...}` |
| `create_event` | `delete_event` | `{"event_id": <new_id>}` |
| `update_event` | `update_event` | `{...original fields...}` |
| `delete_event` | `create_event` | `{...original record...}` |
| `create_routine` | `delete_routine` | `{"routine_id": <new_id>}` |
| `update_routine` | `update_routine` | `{...original fields...}` |
| `delete_routine` | `create_routine` | `{...original record...}` |
| `store_memory` | `delete_memory` | `{"memory_id": <new_id>}` |

### Special Case: `send_email` — Draft Hold

`send_email` **cannot be undone once transmitted**. The undo architecture for email is a **pre-send hold**:

1. `compose_email` or `draft_email` writes to `email_drafts` with `status='draft'`
2. User asks to send → `send_email` tool is called → **PolicyEngine intercepts at Tier 3**
3. Confirmation prompt: *"Ready to send to [recipient] — shall I send it now?"*
4. User confirms → email is transmitted → `email_drafts.status` updated to `'sent'`
5. After `status='sent'`, **no undo is possible** — the `undo_log` entry is never written

> [!CAUTION]
> Never write an `undo_log` entry for `send_email`. The inverse operation does not exist once the SMTP call completes.

### Non-Undoable Tools (Read-Only)

| Category | Tools |
|---|---|
| Read | `get_tasks`, `list_tasks`, `get_task`, `get_calendar`, `get_reminders`, `list_reminders`, `get_routines`, `search_email`, `read_email` |
| System reads | `get_volume`, `get_brightness`, `get_battery`, `get_wifi_status` |
| Memory reads | `recall_memory`, `list_memories` |

---

## 4. `UndoManager` Interface

New class at `src/poiesis/tools/undo_manager.py`:

```python
class UndoManager:
    """
    Manages the undo_log table and executes reversal operations.
    Writes an undo record after every successful mutating tool call.
    Executes the inverse tool when the user triggers undo.
    """

    async def record(
        self,
        session_id: str,
        tool_name: str,
        tool_args: dict,
        inverse_tool: str,
        inverse_args: dict,
        original_state: Optional[dict] = None,
        ttl_minutes: int = 5,
    ) -> str:
        """Write an undo record after a successful tool execution. Returns the undo_log id."""

    async def pop_and_execute(
        self,
        session_id: str,
        tool_registry: ToolRegistry,
    ) -> Optional[str]:
        """
        Pop the most recent pending undo record for this session and execute the inverse tool.
        Returns a human-readable confirmation string, or None if nothing to undo.
        Marks the record as 'used'.
        """

    async def expire_session(self, session_id: str) -> int:
        """Mark all pending undo records for this session as 'expired'. Returns count."""

    async def cleanup_expired(self) -> int:
        """Mark all records past their expires_at as 'expired'. Called by Scheduler periodically."""
```

---

## 5. Integration Points

### 5.1 OrganizerAgent — Writing Undo Records

After every **successful** mutating tool call in `OrganizerAgent`, write to `undo_log`:

```python
# After tool.execute() succeeds in OrganizerAgent:
if tool_result.success and undo_manager and tool.is_undoable:
    await undo_manager.record(
        session_id=ctx.session_id,
        tool_name=tool.name,
        tool_args=tool_args,
        inverse_tool=tool.inverse_tool,
        inverse_args=tool.compute_inverse_args(tool_args, tool_result),
        original_state=tool_result.original_state,
    )
```

Each undoable `BaseTool` subclass must declare:
- `is_undoable: bool = True`
- `inverse_tool: str` — name of the reversal tool
- `compute_inverse_args(tool_args, result) -> dict` — compute reversal arguments

### 5.2 ManagerAgent — Detecting Undo Intent

The `FastInterruptDetector` (or equivalent fast-path in `ManagerAgent.run()`) must check for undo intent **before** calling Laya or the LLM:

**Undo trigger patterns** (add to fast-path regex checks):

```python
RE_UNDO_INTENT = re.compile(
    r"\b(undo|undo that|undo it|reverse that|cancel that|go back|take that back|never mind that)\b",
    re.IGNORECASE,
)
```

When matched:

```python
if RE_UNDO_INTENT.search(user_text):
    result_text = await undo_manager.pop_and_execute(
        session_id=ctx.session_id,
        tool_registry=self.tool_registry,
    )
    if result_text:
        return Response(content=result_text, agent_name=self.agent_type)
    else:
        return Response(
            content="There's nothing recent to undo.",
            agent_name=self.agent_type,
        )
```

### 5.3 Scheduler — TTL Cleanup

Add a periodic job in the Scheduler to expire stale undo records:

```python
# Every 5 minutes:
await undo_manager.cleanup_expired()
```

This prevents the `undo_log` table from growing indefinitely.

### 5.4 Session End — Session Expiry

When a session ends (app shutdown or explicit session close):

```python
await undo_manager.expire_session(ctx.session_id)
```

---

## 6. TTL & Retention Policy

| Setting | Value | Rationale |
|---|---|---|
| Default TTL | 5 minutes | Long enough for a user to notice a mistake; short enough to not accumulate forever |
| Session scope | Session ends → all pending records expire | Undo is conversational — doesn't persist across restarts |
| Cleanup frequency | Every 5 minutes | Background Scheduler job |
| Max depth | Last 1 action per session | `pop_and_execute()` only reverses the single most recent action |

> [!NOTE]
> V1.2 implements single-level undo (last action only). Multi-level undo (stack of N actions) is future work for V1.3+.

---

## 7. Voice Feedback Strings

| Scenario | Spoken Response |
|---|---|
| Single delete succeeds | `"Deleted. Say undo if you want to reverse it."` |
| Create succeeds | `"Done. Say undo to remove it."` |
| Update succeeds | `"Updated. Say undo to revert."` |
| Undo succeeds | `"Done, I've reversed that."` |
| Nothing to undo | `"There's nothing recent to undo."` |
| Undo expired (>5 min) | `"That's too old to undo — it's been more than 5 minutes."` |
| Email (draft hold) | `"I've drafted that for you. Say 'send it' when you're ready, or 'discard' to cancel."` |

---

## 8. Fixing the Live Bug

The `offer_verbal_undo=True` flag in `permissions.py` is already being set and the confirmation speech is already being spoken. The missing piece is:

1. `UndoManager` class does not exist → **create it** (Step 5.1 above)
2. `OrganizerAgent` does not write undo records after tool execution → **add the write** (Step 5.1)
3. `ManagerAgent` does not check for undo intent → **add the regex fast-path** (Step 5.2)
4. `BaseTool` does not declare `is_undoable`, `inverse_tool`, or `compute_inverse_args` → **add the interface** to `src/poiesis/core/tool.py`

All four are V1.2 Phase 1 work (see `docs/Tasks/Poiesis_V1.2_Tasks.md`, Phase 1).

---

## 9. Testing Requirements

| Test | Assertion |
|---|---|
| `create_task` → `undo` | Task is deleted; `undo_log` status → `used` |
| `delete_task` → `undo` | Task is recreated with original fields; `undo_log` status → `used` |
| `update_task` → `undo` | Task reverts to pre-update values |
| `undo` with nothing pending | Returns `"There's nothing recent to undo."` |
| `undo` after 5 minutes | Returns expired message; does not execute |
| `send_email` | No `undo_log` record written; undo returns `"There's nothing recent to undo."` |
| Session end cleanup | All pending records for session → `expired` |

> [!IMPORTANT]
> Test teardown must close the SQLite connection and delete the test database file. Never leave `undo_log` rows in a shared test database between test runs.
