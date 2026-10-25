# Poiesis — Database Schema Reference

**Version:** V1.1  
**Database:** SQLite (`./data/poiesis.db`)  
**Migration file:** `src/poiesis/database/migrations/001_initial_schema.sql`  
**Migration runner:** `src/poiesis/database/migrations.py` (applies files in alphabetical order)

All timestamps are **ISO8601 UTC strings** (e.g. `2026-10-23T15:00:00Z`). All primary keys are **TEXT UUIDs** generated at the application layer.

---

## ERD

```mermaid
erDiagram
    tasks {
        TEXT id PK
        TEXT title
        TEXT description
        TEXT status
        TEXT priority
        TEXT due_at
        TEXT completed_at
        TEXT created_at
        TEXT updated_at
    }
    routines {
        TEXT id PK
        TEXT title
        TEXT description
        TEXT recurrence_rule
        TEXT next_run_at
        INTEGER is_active
        TEXT created_at
        TEXT updated_at
    }
    calendar_events {
        TEXT id PK
        TEXT title
        TEXT description
        TEXT start_at
        TEXT end_at
        TEXT location
        INTEGER is_all_day
        TEXT created_at
        TEXT updated_at
    }
    reminders {
        TEXT id PK
        TEXT title
        TEXT remind_at
        INTEGER is_recurring
        TEXT recurrence_rule
        INTEGER is_done
        TEXT created_at
    }
    conversations {
        TEXT id PK
        TEXT session_id
        TEXT role
        TEXT content
        TEXT tool_calls
        TEXT created_at
    }
    memories {
        TEXT id PK
        TEXT category
        TEXT content
        TEXT chroma_id
        TEXT index_status
        TEXT created_at
        TEXT updated_at
    }
    scheduler_jobs {
        TEXT id PK
        TEXT job_type
        TEXT entity_id
        TEXT trigger_at
        INTEGER is_recurring
        TEXT status
    }
    user_config {
        TEXT key PK
        TEXT value
        TEXT updated_at
    }
    skins {
        TEXT id PK
        TEXT name
        TEXT agent_type
        TEXT voice_id
        TEXT personality_description
        TEXT accent_color
        TEXT avatar_path
        INTEGER is_active
    }
    email_drafts {
        TEXT id PK
        TEXT to_addresses
        TEXT cc_addresses
        TEXT bcc_addresses
        TEXT subject
        TEXT body
        TEXT status
        TEXT created_at
        TEXT updated_at
    }
    schema_migrations {
        TEXT filename PK
        TEXT applied_at
    }

    scheduler_jobs ||--o{ tasks : "entity_id→tasks.id"
    scheduler_jobs ||--o{ reminders : "entity_id→reminders.id"
    memories }o--|| chroma_id : "synced to ChromaDB"
```

---

## Table Reference

### `tasks`

**Purpose:** User's task and to-do list. The primary unit of Kooki's task management domain.  
**Written by:** `create_task`, `update_task`, `complete_task`, `delete_task` tools  
**Read by:** `get_tasks`, `list_tasks`, `get_task` tools; Kooki context assembly

| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
| `id` | TEXT PK | No | — | UUID generated at application layer |
| `title` | TEXT | No | — | Task title (user-provided) |
| `description` | TEXT | Yes | NULL | Optional additional details |
| `status` | TEXT | No | `'todo'` | Enum: `todo`, `in_progress`, `done` |
| `priority` | TEXT | No | `'medium'` | Enum: `low`, `medium`, `high`, `critical` |
| `due_at` | TEXT | Yes | NULL | ISO8601 UTC deadline |
| `completed_at` | TEXT | Yes | NULL | ISO8601 UTC when marked done |
| `created_at` | TEXT | No | — | ISO8601 UTC creation timestamp |
| `updated_at` | TEXT | No | — | ISO8601 UTC last-modified timestamp |

**Indexes:** `idx_tasks_status` on `status`, `idx_tasks_due_at` on `due_at`

---

### `routines`

**Purpose:** Recurring habits and daily routines with RRULE-based scheduling.  
**Written by:** `create_routine`, `update_routine`, `delete_routine` tools  
**Read by:** `get_routines`, `list_routines` tools; Scheduler for next-run computation

| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
| `id` | TEXT PK | No | — | UUID |
| `title` | TEXT | No | — | Routine name |
| `description` | TEXT | Yes | NULL | Optional details |
| `recurrence_rule` | TEXT | No | — | RRULE string (e.g. `FREQ=DAILY;BYHOUR=7`) |
| `next_run_at` | TEXT | Yes | NULL | ISO8601 UTC next scheduled run |
| `is_active` | INTEGER | No | `1` | Boolean: `1` = active, `0` = paused |
| `created_at` | TEXT | No | — | ISO8601 UTC |
| `updated_at` | TEXT | No | — | ISO8601 UTC |

---

### `calendar_events`

**Purpose:** Point-in-time and all-day events on the user's calendar.  
**Written by:** `create_event`, `update_event`, `delete_event` tools  
**Read by:** `get_calendar`, `list_events` tools

| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
| `id` | TEXT PK | No | — | UUID |
| `title` | TEXT | No | — | Event title |
| `description` | TEXT | Yes | NULL | Optional details |
| `start_at` | TEXT | No | — | ISO8601 UTC start time |
| `end_at` | TEXT | No | — | ISO8601 UTC end time |
| `location` | TEXT | Yes | NULL | Optional location string |
| `is_all_day` | INTEGER | No | `0` | Boolean: `1` = all-day event |
| `created_at` | TEXT | No | — | ISO8601 UTC |
| `updated_at` | TEXT | No | — | ISO8601 UTC |

**Indexes:** `idx_calendar_start` on `start_at`

---

### `reminders`

**Purpose:** Time-triggered alerts. Simpler than calendar events — just a title and a fire-time.  
**Written by:** `create_reminder`, `update_reminder`, `delete_reminder`, `mark_reminder_done` tools  
**Read by:** `get_reminders`, `list_reminders` tools; Scheduler for firing

| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
| `id` | TEXT PK | No | — | UUID |
| `title` | TEXT | No | — | Reminder text |
| `remind_at` | TEXT | No | — | ISO8601 UTC when to fire |
| `is_recurring` | INTEGER | No | `0` | Boolean: `1` = recurring |
| `recurrence_rule` | TEXT | Yes | NULL | RRULE string (if recurring) |
| `is_done` | INTEGER | No | `0` | Boolean: `1` = dismissed/completed |
| `created_at` | TEXT | No | — | ISO8601 UTC |

**Indexes:** `idx_reminders_remind_at` on `remind_at`

---

### `conversations`

**Purpose:** Audit store of all conversation turns. Used for recent-turn injection into prompts and for conversation history review.  
**Written by:** Manager and Organizer agents after every turn (`conversation_store.save_turn()`)  
**Read by:** `ConversationStore.get_recent_turns(max_tokens=800, session_id=...)` for prompt assembly

| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
| `id` | TEXT PK | No | — | UUID |
| `session_id` | TEXT | No | — | Groups turns belonging to one session |
| `role` | TEXT | No | — | Enum: `user`, `assistant`, `system`, `tool` |
| `content` | TEXT | No | — | Turn text content |
| `tool_calls` | TEXT | Yes | NULL | JSON-encoded tool call list |
| `created_at` | TEXT | No | — | ISO8601 UTC |

**Indexes:** `idx_conversations_session` on `session_id`

---

### `memories`

**Purpose:** Semantic long-term memory. SQLite holds the raw record; ChromaDB holds the vector embedding. Both must stay in sync.  
**Written by:** Memory tools (`store_memory`, `store_preference`)  
**Read by:** `memory_service.assemble_prompt()` via ChromaDB similarity search; `chroma_id` links back to this table

| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
| `id` | TEXT PK | No | — | UUID |
| `category` | TEXT | No | — | Enum: `preference`, `fact`, `project`, `person`, `event`, `knowledge` |
| `content` | TEXT | No | — | The memory text |
| `chroma_id` | TEXT | Yes | NULL | ChromaDB document ID (set after indexing) |
| `index_status` | TEXT | No | `'pending'` | Enum: `pending`, `indexed`, `failed` |
| `created_at` | TEXT | No | — | ISO8601 UTC |
| `updated_at` | TEXT | No | — | ISO8601 UTC |

**Indexes:** `idx_memories_category` on `category`, `idx_memories_index_status` on `index_status`

---

### `scheduler_jobs`

**Purpose:** Persisted timer registry for reminders, routine triggers, and missed-job recovery on app restart.  
**Written by:** Scheduler service when reminders/routines are created  
**Read by:** Scheduler on startup (missed-job recovery) and on polling tick

| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
| `id` | TEXT PK | No | — | UUID |
| `job_type` | TEXT | No | — | Enum: `reminder`, `routine`, `deadline`, `meeting_notification` |
| `entity_id` | TEXT | No | — | FK → `reminders.id`, `routines.id`, etc. (not enforced at DB level) |
| `trigger_at` | TEXT | No | — | ISO8601 UTC when to fire |
| `is_recurring` | INTEGER | No | `0` | Boolean: `1` = re-schedules itself after firing |
| `status` | TEXT | No | `'active'` | Enum: `active`, `paused`, `completed`, `cancelled` |

**Indexes:** `idx_scheduler_trigger` on `trigger_at`

---

### `user_config`

**Purpose:** Key-value store for user preferences and system settings.  
**Written by:** Config tools, app initialization (seeds `timezone` and `privacy_mode`)  
**Read by:** TimeService, PrivacyEvaluator, and anywhere settings are needed at runtime

| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
| `key` | TEXT PK | No | — | Config key (e.g. `timezone`, `privacy_mode`) |
| `value` | TEXT | No | — | Config value (always TEXT — parse in application) |
| `updated_at` | TEXT | No | — | ISO8601 UTC |

**Seeded values:**

| Key | Seed Value |
|---|---|
| `timezone` | `Asia/Kolkata` |
| `privacy_mode` | `balanced` |

---

### `skins`

**Purpose:** Agent persona registry. Defines identity, voice, and personality for each agent slot.  
**Written by:** Developer migrations (skin creation is developer-only in V1.x; user-importable YAML planned for V1.5)  
**Read by:** `SkinManager.get_active_skin()`, `SkinManager.apply_skin_to_prompt()`

| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
| `id` | TEXT PK | No | — | Slug identifier (e.g. `kairo`, `kooki`) |
| `name` | TEXT | No | — | Display name (e.g. `Kairo`) |
| `agent_type` | TEXT | No | — | Enum: `manager`, `organizer` (and future specialist types) |
| `voice_id` | TEXT | No | — | TTS voice identifier (e.g. `aura-asteria-en`, `af_sarah`) |
| `personality_description` | TEXT | No | — | Layer 2 persona prompt — injected before base rules every turn |
| `accent_color` | TEXT | Yes | `'#4A9EFF'` | Hex color for HUD theming |
| `avatar_path` | TEXT | Yes | NULL | Relative path to avatar asset |
| `is_active` | INTEGER | No | `1` | Boolean: `1` = available to activate |

**Seeded rows:**

| id | name | agent_type | voice_id | accent_color |
|---|---|---|---|---|
| `kairo` | `Kairo` | `manager` | `aura-asteria-en` | `#4A9EFF` |
| `kooki` | `Kooki` | `organizer` | `aura-luna-en` | `#A78BFA` |

> [!NOTE]
> The `personality_description` column is what the gap analysis calls `personality_prompt`. In code, `Skin.personality_prompt` is populated from this column. The field name difference is a historical naming inconsistency — treat them as the same field.

---

### `email_drafts`

**Purpose:** Holds email drafts in a "draft hold" state before they are sent. Supports the pre-send review window.  
**Written by:** `compose_email`, `draft_email` tools  
**Read by:** `send_email` tool (reads draft before transmitting); `list_email_drafts`

| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
| `id` | TEXT PK | No | — | UUID |
| `to_addresses` | TEXT | No | — | JSON array or comma-separated recipient list |
| `cc_addresses` | TEXT | Yes | NULL | CC recipients |
| `bcc_addresses` | TEXT | Yes | NULL | BCC recipients |
| `subject` | TEXT | No | — | Email subject line |
| `body` | TEXT | No | — | Email body (plain text) |
| `status` | TEXT | No | `'draft'` | Enum: `draft`, `sent`, `discarded` |
| `created_at` | TEXT | No | — | ISO8601 UTC |
| `updated_at` | TEXT | No | — | ISO8601 UTC |

---

### `schema_migrations`

**Purpose:** Tracks which migration files have been applied. Prevents double-application.  
**Written by:** `migrations.py` runner on each startup  
**Read by:** `migrations.py` runner to determine which files need applying

| Column | Type | Nullable | Default | Description |
|---|---|---|---|---|
| `filename` | TEXT PK | No | — | SQL filename (e.g. `001_initial_schema.sql`) |
| `applied_at` | TEXT | No | — | ISO8601 UTC when the migration ran |

**Migration ordering:** Files are applied in **alphabetical order** by filename. Use a numeric prefix to control order (e.g. `001_`, `002_`, `003_`).

---

## Naming Conventions

| Convention | Rule |
|---|---|
| Primary keys | `TEXT`, UUID generated at app layer (not SQLite `ROWID`) |
| Timestamps | `TEXT`, ISO8601 UTC (`2026-10-23T15:00:00Z`) — never store local time |
| Booleans | `INTEGER`, `1` = true, `0` = false (SQLite has no native BOOL) |
| Enums | `TEXT`, enforced at application layer — not SQLite `CHECK` constraints |
| Foreign keys | Named by convention (`entity_id`, `chroma_id`) — not enforced by SQLite FK pragma |

---

## Migration Log

| File | Applied In | What It Added |
|---|---|---|
| `001_initial_schema.sql` | V1.0 | All 10 tables + indexes + seed data (skins + user_config) |

---

## V1.2 Planned Additions

The following tables will be added via new migration files in V1.2. **Do not add them to `001_initial_schema.sql`** — create a new numbered file.

### `undo_log`

Full specification in `docs/Architecture/undo-reversibility-spec.md`.

```sql
CREATE TABLE undo_log (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    tool_args TEXT NOT NULL,        -- JSON of original arguments
    inverse_tool TEXT NOT NULL,     -- tool to call to reverse this action
    inverse_args TEXT NOT NULL,     -- JSON of reversal arguments
    original_state TEXT,            -- JSON snapshot of affected record before mutation
    executed_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,       -- executed_at + 5 min TTL
    status TEXT NOT NULL DEFAULT 'pending'  -- pending, used, expired
);
CREATE INDEX IF NOT EXISTS idx_undo_session ON undo_log(session_id, status);
CREATE INDEX IF NOT EXISTS idx_undo_expires ON undo_log(expires_at);
```

### `capabilities`

```sql
CREATE TABLE capabilities (
    id TEXT PRIMARY KEY,
    agent_owner TEXT NOT NULL,      -- manager, organizer, researcher, etc.
    tool_name TEXT NOT NULL UNIQUE,
    version TEXT NOT NULL DEFAULT '1.0.0',
    enabled INTEGER NOT NULL DEFAULT 1,
    metadata TEXT                   -- JSON for extra capability config
);
```

### `integrations`

```sql
CREATE TABLE integrations (
    id TEXT PRIMARY KEY,
    type TEXT NOT NULL,             -- mcp_server, skill, native_tool
    name TEXT NOT NULL UNIQUE,
    enabled INTEGER NOT NULL DEFAULT 1,
    config_json TEXT,               -- JSON integration config
    installed_at TEXT NOT NULL
);
```

### `execution_log`

```sql
CREATE TABLE execution_log (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    turn_id TEXT,
    tool_name TEXT NOT NULL,
    tool_args TEXT NOT NULL,        -- JSON
    result TEXT,                    -- JSON result or error
    duration_ms REAL,
    status TEXT NOT NULL,           -- success, error, timeout, policy_denied
    error_message TEXT,
    executed_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_execlog_session ON execution_log(session_id);
CREATE INDEX IF NOT EXISTS idx_execlog_tool ON execution_log(tool_name);
```
