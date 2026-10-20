-- Poiesis V1: Initial SQLite Schema
-- All timestamps are ISO8601 UTC strings.

-- 1. Tasks
CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT,
    status TEXT NOT NULL DEFAULT 'todo',       -- todo, in_progress, done
    priority TEXT NOT NULL DEFAULT 'medium',   -- low, medium, high, critical
    due_at TEXT,                               -- ISO8601 UTC string
    completed_at TEXT,                         -- ISO8601 UTC string
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
CREATE INDEX IF NOT EXISTS idx_tasks_due_at ON tasks(due_at);

-- 2. Routines (Recurring Habits)
CREATE TABLE IF NOT EXISTS routines (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT,
    recurrence_rule TEXT NOT NULL,             -- RRULE string (e.g. FREQ=DAILY;BYHOUR=7)
    next_run_at TEXT,                          -- ISO8601 UTC string
    is_active INTEGER NOT NULL DEFAULT 1,       -- 1 = true, 0 = false
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 3. Calendar Events
CREATE TABLE IF NOT EXISTS calendar_events (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    description TEXT,
    start_at TEXT NOT NULL,                    -- ISO8601 UTC string
    end_at TEXT NOT NULL,                      -- ISO8601 UTC string
    location TEXT,
    is_all_day INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_calendar_start ON calendar_events(start_at);

-- 4. Reminders
CREATE TABLE IF NOT EXISTS reminders (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    remind_at TEXT NOT NULL,                   -- ISO8601 UTC string
    is_recurring INTEGER NOT NULL DEFAULT 0,
    recurrence_rule TEXT,
    is_done INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_reminders_remind_at ON reminders(remind_at);

-- 5. Conversations (Historical Turns Audit Store)
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL,                        -- user, assistant, system, tool
    content TEXT NOT NULL,
    tool_calls TEXT,                           -- JSON-encoded string
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_conversations_session ON conversations(session_id);

-- 6. Memories (Semantic Memory Records)
CREATE TABLE IF NOT EXISTS memories (
    id TEXT PRIMARY KEY,
    category TEXT NOT NULL,                    -- preference, fact, project, person, event, knowledge
    content TEXT NOT NULL,
    chroma_id TEXT,
    index_status TEXT NOT NULL DEFAULT 'pending', -- pending, indexed, failed
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_memories_category ON memories(category);
CREATE INDEX IF NOT EXISTS idx_memories_index_status ON memories(index_status);

-- 7. Scheduler Jobs (Persisted Timers and Missed-Job Recovery)
CREATE TABLE IF NOT EXISTS scheduler_jobs (
    id TEXT PRIMARY KEY,
    job_type TEXT NOT NULL,                    -- reminder, routine, deadline, meeting_notification
    entity_id TEXT NOT NULL,                   -- referenced task_id, reminder_id, etc.
    trigger_at TEXT NOT NULL,                  -- ISO8601 UTC string
    is_recurring INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'active'      -- active, paused, completed, cancelled
);
CREATE INDEX IF NOT EXISTS idx_scheduler_trigger ON scheduler_jobs(trigger_at);

-- 8. User Configuration (Key-Value Store)
CREATE TABLE IF NOT EXISTS user_config (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- 9. Skins (Registered Personas and Voice Identifiers)
CREATE TABLE IF NOT EXISTS skins (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    agent_type TEXT NOT NULL,                  -- manager, organizer
    voice_id TEXT NOT NULL,
    personality_description TEXT NOT NULL,
    accent_color TEXT DEFAULT '#4A9EFF',
    avatar_path TEXT,
    is_active INTEGER NOT NULL DEFAULT 1
);

-- 10. Email Drafts
CREATE TABLE IF NOT EXISTS email_drafts (
    id TEXT PRIMARY KEY,
    to_addresses TEXT NOT NULL,                -- JSON array or comma-separated
    cc_addresses TEXT,
    bcc_addresses TEXT,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',      -- draft, sent, discarded
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Seed initial default configuration (Asia/Kolkata timezone & balanced mode)
INSERT OR IGNORE INTO user_config (key, value, updated_at) VALUES 
('timezone', 'Asia/Kolkata', datetime('now')),
('privacy_mode', 'balanced', datetime('now'));

-- Seed initial skins (Kairo for Manager, Kooki for Organizer)
INSERT OR IGNORE INTO skins (id, name, agent_type, voice_id, personality_description, accent_color, is_active) VALUES
('kairo', 'Kairo', 'manager', 'aura-asteria-en', 'You are Kairo, the calm, decisive, and efficient executive Manager Agent of Poiesis. You speak directly with quiet confidence, measured clarity, and thoughtful restraint. You are the AI assistant speaking with the user; you are Kairo, and the person you are assisting is the user. Never refer to the user as Kairo.', '#4A9EFF', 1),
('kooki', 'Kooki', 'organizer', 'aura-luna-en', 'You are Kooki, the organized, encouraging, and meticulous personal execution specialist of Poiesis. You speak like an efficient, upbeat, and supportive personal productivity partner. You are the AI specialist speaking with the user; you are Kooki, and the person you are assisting is the user. Never refer to the user as Kooki.', '#A78BFA', 1);

