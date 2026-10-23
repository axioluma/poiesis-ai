"""
Shared utilities, exceptions, datetime parsing, and database helpers for calendar tools (TASK-033).
"""
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Union
import aiosqlite
from pydantic import BaseModel, Field

from poiesis.config import settings
from poiesis.core.time_service import get_time_service
from poiesis.database.connection import Database
from poiesis.database.models import CalendarEventModel


class ToolError(Exception):
    """Base exception for calendar tool execution errors."""
    pass


class EventNotFoundError(ToolError):
    """Raised when a calendar event with the specified ID or title is not found."""
    pass


class InvalidEventError(ToolError):
    """Raised when calendar event parameters fail validation."""
    pass


class TimeSlot(BaseModel):
    """Represents an available free time slot on the calendar."""
    start_at: datetime
    end_at: datetime
    duration_minutes: int

    def format_slot(self) -> str:
        """Formatted human-readable time slot representation in user's local timezone."""
        from poiesis.core.time_service import get_time_service
        ts = get_time_service()
        local_start = ts.from_utc(self.start_at) if self.start_at.tzinfo else self.start_at
        local_end = ts.from_utc(self.end_at) if self.end_at.tzinfo else self.end_at

        date_str = local_start.strftime("%A, %b %d")
        start_str = local_start.strftime("%I:%M %p").lstrip("0")
        end_str = local_end.strftime("%I:%M %p").lstrip("0")
        return f"{date_str} from {start_str} to {end_str} ({self.duration_minutes} min)"


async def get_db(db: Optional[Database] = None) -> Database:
    """Resolve active database connection or connect to default SQLite path."""
    if db is not None:
        if db._connection is None:
            await db.connect()
        return db
    default_db = Database(settings.SQLITE_PATH)
    await default_db.connect()
    return default_db


def parse_datetime_or_relative(val: Optional[Union[str, datetime]]) -> Optional[datetime]:
    """Parse string or datetime into UTC datetime object."""
    if val is None:
        return None
    time_svc = get_time_service()
    if isinstance(val, datetime):
        if val.tzinfo is None:
            user_tz = time_svc.user_timezone
            val = user_tz.localize(val) if hasattr(user_tz, "localize") else val.replace(tzinfo=user_tz)
        return val.astimezone(timezone.utc)

    val_str = str(val).strip()
    if not val_str:
        return None

    # 1. Try ISO parsing first
    try:
        has_explicit_offset = re.search(r"[+-]\d{2}:\d{2}$", val_str) is not None
        if has_explicit_offset:
            dt = datetime.fromisoformat(val_str)
            return dt.astimezone(timezone.utc)

        # Naive or ending with 'Z' from LLM: bind wall-clock to user timezone
        naive_str = val_str.rstrip("Z").replace("+00:00", "")
        dt = datetime.fromisoformat(naive_str)
        if dt.tzinfo is None:
            user_tz = time_svc.user_timezone
            dt = user_tz.localize(dt) if hasattr(user_tz, "localize") else dt.replace(tzinfo=user_tz)
        curr_year = time_svc.local_now().year
        if dt.year < curr_year:
            try:
                dt = dt.replace(year=curr_year)
            except ValueError:
                pass
        return dt.astimezone(timezone.utc)
    except Exception:
        pass

    now = datetime.now(timezone.utc)
    lower = val_str.lower().strip()

    # Check relative duration (e.g. 'in 10 minutes', 'in 1 hour', 'in 30s')
    rel_duration = time_svc.parse_relative_duration(lower)
    if rel_duration is not None:
        return now + rel_duration

    # Extract time component if present (e.g. 'at 3 PM', 'at 15:30', '10am')
    target_hour = 9
    target_minute = 0
    time_match = re.search(r"(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", lower)
    if time_match:
        h = int(time_match.group(1))
        m = int(time_match.group(2)) if time_match.group(2) else 0
        ampm = time_match.group(3)
        if ampm == "pm" and h < 12:
            h += 12
        elif ampm == "am" and h == 12:
            h = 0
        target_hour = h
        target_minute = m

    local_now = time_svc.local_now()
    user_tz = time_svc.user_timezone

    # Relative day keywords
    if "today" in lower:
        cand = datetime.combine(local_now.date(), time(target_hour, target_minute), tzinfo=user_tz)
        return time_svc.to_utc(cand)
    elif "tomorrow" in lower:
        cand = datetime.combine((local_now + timedelta(days=1)).date(), time(target_hour, target_minute), tzinfo=user_tz)
        return time_svc.to_utc(cand)

    # Weekdays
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
                cand = datetime.combine(local_now.date(), time(target_hour, target_minute), tzinfo=user_tz)
                if cand <= local_now:
                    days_ahead = 7  # Next week's occurrence
            target_date = local_now.date() + timedelta(days=days_ahead)
            cand = datetime.combine(target_date, time(target_hour, target_minute), tzinfo=user_tz)
            return time_svc.to_utc(cand)

    # Default to today if time given
    if time_match:
        cand = datetime.combine(local_now.date(), time(target_hour, target_minute), tzinfo=user_tz)
        if cand <= local_now:
            cand = cand + timedelta(days=1)
        return time_svc.to_utc(cand)

    return None


async def resolve_event_by_id_or_title(
    conn: aiosqlite.Connection,
    event_id: Optional[str] = None,
    title: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Find a calendar event row by ID or case-insensitive title search."""
    if event_id:
        cursor = await conn.execute("SELECT * FROM calendar_events WHERE id = ?;", (str(event_id).strip(),))
        row = await cursor.fetchone()
        if row:
            return dict(row)
        if not title:
            title = str(event_id).strip()

    if title:
        raw_title = str(title).strip()
        cursor = await conn.execute(
            "SELECT * FROM calendar_events WHERE LOWER(title) = LOWER(?);",
            (raw_title,),
        )
        row = await cursor.fetchone()
        if row:
            return dict(row)

        clean_title = re.sub(
            r"^(?:meeting\s+with|event\s+with|sync\s+with|call\s+with|chat\s+with|meeting|event|sync|call)\s+",
            "",
            raw_title,
            flags=re.IGNORECASE,
        ).strip()

        now_iso = datetime.now(timezone.utc).isoformat()

        # 1. Search upcoming / active events first (end_at >= now) ordered by start_at ASC
        for cand in (raw_title, clean_title):
            if cand:
                cursor = await conn.execute(
                    "SELECT * FROM calendar_events WHERE end_at >= ? AND (LOWER(title) LIKE ? OR LOWER(COALESCE(description, '')) LIKE ?) ORDER BY start_at ASC LIMIT 1;",
                    (now_iso, f"%{cand.lower()}%", f"%{cand.lower()}%"),
                )
                row = await cursor.fetchone()
                if row:
                    return dict(row)

        # 2. Fall back to past events ordered by start_at DESC (most recent first)
        for cand in (raw_title, clean_title):
            if cand:
                cursor = await conn.execute(
                    "SELECT * FROM calendar_events WHERE LOWER(title) LIKE ? OR LOWER(COALESCE(description, '')) LIKE ? ORDER BY start_at DESC LIMIT 1;",
                    (f"%{cand.lower()}%", f"%{cand.lower()}%"),
                )
                row = await cursor.fetchone()
                if row:
                    return dict(row)

    return None


async def check_event_conflicts(
    conn: aiosqlite.Connection,
    start_at: datetime,
    end_at: datetime,
    exclude_event_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Find existing calendar events overlapping with the requested [start_at, end_at] window."""
    start_iso = start_at.isoformat()
    end_iso = end_at.isoformat()
    sql = """
        SELECT * FROM calendar_events
        WHERE start_at < ? AND end_at > ?
    """
    params: List[Any] = [end_iso, start_iso]
    if exclude_event_id:
        sql += " AND id != ?"
        params.append(exclude_event_id)
    sql += " ORDER BY start_at ASC;"

    cursor = await conn.execute(sql, params)
    rows = await cursor.fetchall()
    return [dict(r) for r in rows]


async def sync_event_scheduler_job(
    conn: aiosqlite.Connection,
    event_id: str,
    start_at: datetime,
    status: str = "active",
    minutes_before: int = 10,
) -> None:
    """Sync or register a meeting notification job 10 minutes prior to event start (TASK-038)."""
    norm_start = start_at if start_at.tzinfo else start_at.replace(tzinfo=timezone.utc)
    trigger_dt = norm_start - timedelta(minutes=minutes_before)
    trigger_iso = trigger_dt.isoformat()

    cursor = await conn.execute(
        "SELECT id FROM scheduler_jobs WHERE entity_id = ? AND job_type = 'meeting_notification';",
        (event_id,),
    )
    row = await cursor.fetchone()
    if row:
        job_id = row[0]
        await conn.execute(
            "UPDATE scheduler_jobs SET trigger_at = ?, status = ? WHERE id = ?;",
            (trigger_iso, status, job_id),
        )
    else:
        from uuid import uuid4
        job_id = str(uuid4())
        await conn.execute(
            """
            INSERT INTO scheduler_jobs (id, job_type, entity_id, trigger_at, is_recurring, status)
            VALUES (?, 'meeting_notification', ?, ?, 0, ?);
            """,
            (job_id, event_id, trigger_iso, status),
        )

    try:
        from poiesis.scheduler.scheduler import get_scheduler
        sched = get_scheduler()
        if sched and sched.is_running and status == "active":
            sched._register_apscheduler_job(job_id, "meeting_notification", event_id, trigger_dt)
    except Exception:
        pass


async def cancel_event_scheduler_job(
    conn: aiosqlite.Connection,
    event_id: str,
) -> None:
    """Delete or cancel the scheduler job associated with a calendar event."""
    try:
        from poiesis.scheduler.scheduler import get_scheduler
        sched = get_scheduler()
        if sched and sched.is_running and sched.scheduler:
            cursor = await conn.execute(
                "SELECT id FROM scheduler_jobs WHERE entity_id = ? AND job_type = 'meeting_notification';",
                (event_id,),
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
        "DELETE FROM scheduler_jobs WHERE entity_id = ? AND job_type = 'meeting_notification';",
        (event_id,),
    )
