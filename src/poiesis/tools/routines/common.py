"""
Shared utilities, exceptions, RRULE parsing, and database helpers for routine tools (TASK-032).
"""
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
import re
from typing import Any, Dict, Optional
from uuid import uuid4
import aiosqlite

from poiesis.config import settings
from poiesis.database.connection import Database
from poiesis.database.models import RoutineModel


class ToolError(Exception):
    """Base exception for routine tool execution errors."""
    pass


class RoutineNotFoundError(ToolError):
    """Raised when a routine with the specified ID or title is not found."""
    pass


class InvalidRoutineError(ToolError):
    """Raised when routine parameters fail validation."""
    pass


async def get_db(db: Optional[Database] = None) -> Database:
    """Resolve active database connection or connect to default SQLite path."""
    if db is not None:
        if db._connection is None:
            await db.connect()
        return db
    default_db = Database(settings.SQLITE_PATH)
    await default_db.connect()
    return default_db


def parse_recurrence_rule(rule_or_text: str) -> str:
    """
    Normalize natural language or partial string into standard RFC 5545 RRULE format.
    Examples:
    - 'FREQ=DAILY;BYHOUR=7' -> 'FREQ=DAILY;BYHOUR=7;BYMINUTE=0'
    - 'daily at 7 AM' -> 'FREQ=DAILY;BYHOUR=7;BYMINUTE=0'
    - 'every day at 6:30 PM' -> 'FREQ=DAILY;BYHOUR=18;BYMINUTE=30'
    """
    clean = rule_or_text.strip()
    if clean.upper().startswith("RRULE:"):
        clean = clean[6:].strip()

    if "FREQ=" in clean.upper():
        normalized = clean.upper()
        if "BYMINUTE=" not in normalized:
            normalized += ";BYMINUTE=0"
        return normalized

    lower = clean.lower()
    hour = 7
    minute = 0

    time_match = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", lower)
    if time_match:
        h = int(time_match.group(1))
        m = int(time_match.group(2)) if time_match.group(2) else 0
        ampm = time_match.group(3)
        if ampm == "pm" and h < 12:
            h += 12
        elif ampm == "am" and h == 12:
            h = 0
        hour = h
        minute = m

    freq = "DAILY"
    if "weekly" in lower or "week" in lower:
        freq = "WEEKLY"
    elif "monthly" in lower or "month" in lower:
        freq = "MONTHLY"

    return f"FREQ={freq};BYHOUR={hour};BYMINUTE={minute}"


def compute_next_run(rrule_str: str, from_dt: Optional[datetime] = None) -> datetime:
    """Compute the next occurrence timestamp in UTC based on recurrence rule."""
    base = from_dt or datetime.now(timezone.utc)
    hour = 7
    minute = 0

    h_match = re.search(r"BYHOUR=(\d+)", rrule_str, re.IGNORECASE)
    if h_match:
        hour = int(h_match.group(1))

    m_match = re.search(r"BYMINUTE=(\d+)", rrule_str, re.IGNORECASE)
    if m_match:
        minute = int(m_match.group(1))

    candidate = base.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if candidate <= base:
        candidate += timedelta(days=1)
    return candidate


async def resolve_routine_by_id_or_title(
    conn: aiosqlite.Connection,
    routine_id: Optional[str] = None,
    title: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Find routine row by ID or case-insensitive title search."""
    if routine_id:
        cursor = await conn.execute("SELECT * FROM routines WHERE id = ?;", (routine_id,))
        row = await cursor.fetchone()
        if row:
            return dict(row)

    if title:
        clean_title = title.strip()
        cursor = await conn.execute("SELECT * FROM routines WHERE LOWER(title) = LOWER(?);", (clean_title,))
        row = await cursor.fetchone()
        if row:
            return dict(row)

        cursor = await conn.execute(
            "SELECT * FROM routines WHERE LOWER(title) LIKE ? ORDER BY updated_at DESC LIMIT 1;",
            (f"%{clean_title.lower()}%",),
        )
        row = await cursor.fetchone()
        if row:
            return dict(row)

    return None


async def sync_routine_scheduler_job(
    conn: aiosqlite.Connection,
    routine_id: str,
    next_run_at: Optional[datetime],
    status: str = "active",
) -> None:
    """Sync or create a recurring job row in scheduler_jobs table."""
    cursor = await conn.execute(
        "SELECT id FROM scheduler_jobs WHERE entity_id = ? AND job_type = 'routine';",
        (routine_id,),
    )
    row = await cursor.fetchone()
    now_iso = datetime.now(timezone.utc).isoformat()
    trigger_iso = next_run_at.isoformat() if next_run_at else now_iso

    if row:
        job_id = row[0]
        await conn.execute(
            "UPDATE scheduler_jobs SET trigger_at = ?, status = ? WHERE id = ?;",
            (trigger_iso, status, job_id),
        )
    else:
        new_job_id = str(uuid4())
        await conn.execute(
            """
            INSERT INTO scheduler_jobs (id, job_type, entity_id, trigger_at, is_recurring, status)
            VALUES (?, 'routine', ?, ?, 1, ?);
            """,
            (new_job_id, routine_id, trigger_iso, status),
        )
