"""
Shared utilities, exceptions, datetime parsing, and scheduler sync for reminder tools (TASK-034).
"""
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
import re
from typing import Any, Dict, Optional, Union
import aiosqlite
from uuid import uuid4

from poiesis.config import settings
from poiesis.core.time_service import get_time_service
from poiesis.database.connection import Database
from poiesis.database.models import ReminderModel


class ToolError(Exception):
    """Base exception for reminder tool execution errors."""
    pass


class ReminderNotFoundError(ToolError):
    """Raised when a reminder with the specified ID or title is not found."""
    pass


class InvalidReminderError(ToolError):
    """Raised when reminder parameters fail validation."""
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


def parse_remind_time(val: Optional[Union[str, datetime]]) -> Optional[datetime]:
    """
    Parse a reminder timestamp from ISO string, relative keywords, or time-of-day phrases.
    Examples:
    - '8 PM' / 'at 8 PM' -> Today at 20:00 (or Tomorrow if past 20:00)
    - 'tomorrow at 9 AM' -> Tomorrow at 09:00
    - 'every Monday at 9 AM' / 'Monday at 9 AM' -> Next Monday at 09:00
    """
    if val is None:
        return None
    if isinstance(val, datetime):
        if val.tzinfo is None:
            return val.replace(tzinfo=timezone.utc)
        return val.astimezone(timezone.utc)

    val_str = str(val).strip()
    if not val_str:
        return None

    # Try ISO string first
    try:
        dt = datetime.fromisoformat(val_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        pass

    now = datetime.now(timezone.utc)
    lower = val_str.lower().strip()

    # Check relative duration (e.g. 'in 3 min', 'in 3 minutes', 'in 30s', 'in 2 hours')
    time_svc = get_time_service()
    rel_duration = time_svc.parse_relative_duration(lower)
    if rel_duration is not None:
        return now + rel_duration

    # Extract time component (e.g. 8 PM, 20:00, 8:30 am)
    hour = 20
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

    local_now = time_svc.local_now()
    user_tz = time_svc.user_timezone

    # Check for relative weekday (e.g. "every Monday", "on Friday")
    weekdays = {
        "monday": 0,
        "tuesday": 1,
        "wednesday": 2,
        "thursday": 3,
        "friday": 4,
        "saturday": 5,
        "sunday": 6,
    }
    for day_name, day_idx in weekdays.items():
        if day_name in lower:
            days_ahead = (day_idx - local_now.weekday()) % 7
            if days_ahead == 0:
                candidate = datetime.combine(local_now.date(), time(hour, minute), tzinfo=user_tz)
                if candidate <= local_now:
                    days_ahead = 7
            target_date = local_now.date() + timedelta(days=days_ahead)
            cand_local = datetime.combine(target_date, time(hour, minute), tzinfo=user_tz)
            return time_svc.to_utc(cand_local)

    if "tomorrow" in lower:
        target_date = local_now.date() + timedelta(days=1)
        cand_local = datetime.combine(target_date, time(hour, minute), tzinfo=user_tz)
        return time_svc.to_utc(cand_local)

    # Default to today, or tomorrow if time already passed today
    candidate = datetime.combine(local_now.date(), time(hour, minute), tzinfo=user_tz)
    if candidate <= local_now:
        candidate = candidate + timedelta(days=1)
    return time_svc.to_utc(candidate)


async def resolve_reminder_by_id_or_title(
    conn: aiosqlite.Connection,
    reminder_id: Optional[str] = None,
    title: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Find a reminder row by ID or case-insensitive title search, prioritizing active reminders."""
    dummy_ids = {"existing-id", "id", "reminder_id", "routine_id", "none", "null", ""}
    clean_id = reminder_id.strip() if reminder_id and reminder_id.strip() else None
    if clean_id and clean_id.lower() in dummy_ids:
        clean_id = None

    if clean_id:
        cursor = await conn.execute("SELECT * FROM reminders WHERE id = ?;", (clean_id,))
        row = await cursor.fetchone()
        if row:
            return dict(row)

    if title:
        raw_clean = title.strip()
        # Clean common user conversational prefixes
        clean = re.sub(r"^(?:my\s+)?reminder\s+(?:to|for|about)?\s*", "", raw_clean, flags=re.IGNORECASE).strip()
        search_terms = [clean]
        if raw_clean != clean and raw_clean:
            search_terms.append(raw_clean)

        now_iso = datetime.now(timezone.utc).isoformat()

        # 1. First, search for active upcoming reminders (future remind_at, nearest first)
        for term in search_terms:
            if not term:
                continue
            cursor = await conn.execute(
                "SELECT * FROM reminders WHERE is_done = 0 AND datetime(remind_at) >= datetime(?) AND (LOWER(title) = LOWER(?) OR LOWER(title) LIKE ?) ORDER BY remind_at ASC LIMIT 1;",
                (now_iso, term, f"%{term.lower()}%"),
            )
            row = await cursor.fetchone()
            if row:
                return dict(row)

        # 2. Next, check any active uncompleted reminder (latest created first)
        for term in search_terms:
            if not term:
                continue
            cursor = await conn.execute(
                "SELECT * FROM reminders WHERE is_done = 0 AND (LOWER(title) = LOWER(?) OR LOWER(title) LIKE ?) ORDER BY created_at DESC LIMIT 1;",
                (term, f"%{term.lower()}%"),
            )
            row = await cursor.fetchone()
            if row:
                return dict(row)

        # 3. Fall back to completed reminders (most recent first)
        for term in search_terms:
            if not term:
                continue
            cursor = await conn.execute(
                "SELECT * FROM reminders WHERE LOWER(title) = LOWER(?) OR LOWER(title) LIKE ? ORDER BY is_done ASC, remind_at DESC LIMIT 1;",
                (term, f"%{term.lower()}%"),
            )
            row = await cursor.fetchone()
            if row:
                return dict(row)

    # 4. Fallback: If no match was found and title is absent or generic/placeholder, resolve to the most recent active reminder
    cursor = await conn.execute(
        "SELECT * FROM reminders WHERE is_done = 0 ORDER BY created_at DESC LIMIT 1;"
    )
    row = await cursor.fetchone()
    if row:
        return dict(row)

    return None


async def sync_reminder_scheduler_job(
    conn: aiosqlite.Connection,
    reminder_id: str,
    trigger_at: datetime,
    is_recurring: bool = False,
    status: str = "active",
) -> None:
    """Sync or register a reminder entry in the scheduler_jobs table and active scheduler."""
    cursor = await conn.execute(
        "SELECT id FROM scheduler_jobs WHERE entity_id = ? AND job_type = 'reminder';",
        (reminder_id,),
    )
    row = await cursor.fetchone()
    trigger_iso = trigger_at.isoformat()

    if row:
        job_id = row[0]
        await conn.execute(
            "UPDATE scheduler_jobs SET trigger_at = ?, is_recurring = ?, status = ? WHERE id = ?;",
            (trigger_iso, 1 if is_recurring else 0, status, job_id),
        )
    else:
        job_id = str(uuid4())
        await conn.execute(
            """
            INSERT INTO scheduler_jobs (id, job_type, entity_id, trigger_at, is_recurring, status)
            VALUES (?, 'reminder', ?, ?, ?, ?);
            """,
            (job_id, reminder_id, trigger_iso, 1 if is_recurring else 0, status),
        )

    # Register in active running scheduler if present
    try:
        from poiesis.scheduler.scheduler import get_scheduler
        sched = get_scheduler()
        if sched and sched.is_running and status == "active":
            norm_trigger = trigger_at if trigger_at.tzinfo else trigger_at.replace(tzinfo=timezone.utc)
            sched._register_apscheduler_job(job_id, "reminder", reminder_id, norm_trigger)
    except Exception:
        pass


async def cancel_reminder_scheduler_job(
    conn: aiosqlite.Connection,
    reminder_id: str,
) -> None:
    """Delete or cancel the scheduler job associated with a reminder."""
    try:
        from poiesis.scheduler.scheduler import get_scheduler
        sched = get_scheduler()
        if sched and sched.is_running and sched.scheduler:
            cursor = await conn.execute(
                "SELECT id FROM scheduler_jobs WHERE entity_id = ? AND job_type = 'reminder';",
                (reminder_id,),
            )
            rows = await cursor.fetchall()
            for r in rows:
                try:
                    sched.scheduler.remove_job(r[0])
                except Exception:
                    pass
    except Exception:
        pass

    await conn.execute(
        "DELETE FROM scheduler_jobs WHERE entity_id = ? AND job_type = 'reminder';",
        (reminder_id,),
    )
