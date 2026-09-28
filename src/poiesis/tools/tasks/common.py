"""
Shared utilities, exceptions, and database helpers for task tools (TASK-031).
"""
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
import re
from typing import Any, Dict, Optional, Union
import aiosqlite

from poiesis.config import settings
from poiesis.core.time_service import TimeService, get_time_service
from poiesis.database.connection import Database
from poiesis.database.models import Priority, TaskModel, TaskStatus


class ToolError(Exception):
    """Base exception for task tool execution errors."""
    pass


class TaskNotFoundError(ToolError):
    """Raised when a task with the specified ID or title is not found."""
    pass


class InvalidTaskError(ToolError):
    """Raised when task parameters fail validation."""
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


def parse_due_date(
    val: Optional[Union[str, datetime]],
    time_service: Optional[TimeService] = None,
) -> Optional[datetime]:
    """Parse string or datetime into UTC datetime object using user's timezone."""
    if val is None:
        return None
    ts = time_service or get_time_service()
    if isinstance(val, datetime):
        if val.tzinfo is None:
            return val.replace(tzinfo=ts.user_timezone).astimezone(timezone.utc)
        return val.astimezone(timezone.utc)

    val_str = str(val).strip()
    if not val_str:
        return None

    # Try ISO parsing first
    try:
        # Handles 2026-09-28, 2026-09-28T17:00:00, etc.
        dt = datetime.fromisoformat(val_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=ts.user_timezone)
        return dt.astimezone(timezone.utc)
    except Exception:
        pass

    # Relative day calculations via TimeService
    clean_lower = re.sub(r"^(by|on|at|due)\s+", "", val_str.lower().strip()).strip()
    parsed = ts.parse_user_time(clean_lower)
    if parsed:
        return parsed

    return None


def compute_deadline_flag(
    due_at: Optional[Union[datetime, str]],
    is_done: bool = False,
    now: Optional[datetime] = None,
    time_service: Optional[TimeService] = None,
) -> Optional[str]:
    """
    Compute deadline status flag for a task relative to user's local timezone:
    - 'overdue': due_at is before now (and not done)
    - 'due_today': due_at is within today's local date
    - 'due_soon': due_at is within the next 48 hours
    - 'upcoming': due_at is further in the future
    - None: no due_at specified or task already completed
    """
    if not due_at or is_done:
        return None

    ts = time_service or get_time_service()
    dt = parse_due_date(due_at, time_service=ts) if isinstance(due_at, str) else due_at
    if not dt:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)

    # Convert UTC dt and now to user's local timezone
    local_due = ts.from_utc(dt)
    if now:
        local_now = ts.from_utc(now) if now.tzinfo else now.replace(tzinfo=ts.user_timezone)
    else:
        local_now = ts.local_now()

    if local_due < local_now:
        return "overdue"
    if local_due.date() == local_now.date():
        return "due_today"
    if now and dt.date() == now.date():
        return "due_today"
    if local_due <= local_now + timedelta(hours=48):
        return "due_soon"
    return "upcoming"


async def resolve_task_by_id_or_title(
    conn: aiosqlite.Connection,
    task_id: Optional[str] = None,
    title: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Find a task row by ID or case-insensitive title search.
    Enables commands like 'Mark the Poiesis review task as done' by finding the task by title.
    """
    if task_id:
        cursor = await conn.execute("SELECT * FROM tasks WHERE id = ?;", (task_id,))
        row = await cursor.fetchone()
        if row:
            return dict(row)

    if title:
        clean_title = title.strip()
        # 1. Exact match
        cursor = await conn.execute("SELECT * FROM tasks WHERE LOWER(title) = LOWER(?);", (clean_title,))
        row = await cursor.fetchone()
        if row:
            return dict(row)

        # 2. Substring match
        cursor = await conn.execute(
            "SELECT * FROM tasks WHERE LOWER(title) LIKE ? ORDER BY updated_at DESC LIMIT 1;",
            (f"%{clean_title.lower()}%",),
        )
        row = await cursor.fetchone()
        if row:
            return dict(row)

    return None
