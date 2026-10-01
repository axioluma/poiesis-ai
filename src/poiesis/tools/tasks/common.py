"""
Shared utilities, exceptions, and database helpers for task tools (TASK-031).
"""
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
import re
from typing import Any, Dict, Optional, Set, Union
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
        # Defensive guard against LLM hallucinating past years (e.g. 2024 from benchmark/training data)
        curr_year = ts.local_now().year
        if dt.year < curr_year:
            try:
                dt = dt.replace(year=curr_year)
            except ValueError:
                pass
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


def format_task_due_local(dt: Optional[Union[datetime, str]], time_service: Optional[TimeService] = None) -> Optional[str]:
    """
    Format due datetime for human speech.
    If the deadline was set to end-of-day (23:59:59) or start-of-day (00:00:00),
    suppress the artificial 11:59 PM timestamp and display just the date.
    """
    if not dt:
        return None
    ts = time_service or get_time_service()
    if isinstance(dt, str):
        parsed = parse_due_date(dt, time_service=ts)
        if not parsed:
            return None
        dt_obj = parsed
    else:
        dt_obj = dt

    local_dt = ts.from_utc(dt_obj)
    if (local_dt.hour == 23 and local_dt.minute == 59) or (local_dt.hour == 0 and local_dt.minute == 0):
        return local_dt.strftime("%A, %b %d, %Y")
    time_str = local_dt.strftime("%I:%M %p").lstrip("0")
    return f"{local_dt.strftime('%A, %b %d, %Y')} at {time_str}"


def stem_word(w: str) -> str:
    """Normalize simple English plurals, gerunds, and past tense suffixes."""
    w = re.sub(r"[^\w]", "", w.lower().strip())
    if not w:
        return ""
    if w.endswith("ies") and len(w) > 4:  # groceries -> grocer
        return w[:-3]
    if w.endswith("ing") and len(w) > 4:  # shopping -> shop
        if w.endswith("ping") or w.endswith("ting") or w.endswith("ning") or w.endswith("ming"):
            return w[:-4]
        return w[:-3]
    if w.endswith("ed") and len(w) > 3:
        return w[:-2]
    if w.endswith("es") and len(w) > 4:
        return w[:-2]
    if w.endswith("s") and len(w) > 3 and not w.endswith("ss"):
        return w[:-1]
    if w.endswith("y") and len(w) > 3:   # grocery -> grocer
        return w[:-1]
    return w


TASK_STOPWORDS = {
    "the", "a", "an", "my", "to", "task", "tasks", "for", "of", "and", "in", "on", "at",
    "please", "me", "our", "this", "that", "it", "item"
}


def tokenize_and_stem(text: str) -> Set[str]:
    """Extract content words stemmed to their base form."""
    words = re.findall(r"\b\w+\b", text.lower())
    stems = set()
    for w in words:
        if w not in TASK_STOPWORDS:
            st = stem_word(w)
            if st:
                stems.add(st)
    return stems


async def resolve_task_by_id_or_title(
    conn: aiosqlite.Connection,
    task_id: Optional[str] = None,
    title: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Find a task row by ID, title, substring, or token-overlap search.
    Handles voice variations like 'grocery shopping' or 'grocery' matching 'Buy groceries'.
    """
    # 1. Try exact ID lookup
    if task_id:
        cursor = await conn.execute("SELECT * FROM tasks WHERE id = ?;", (task_id,))
        row = await cursor.fetchone()
        if row:
            return dict(row)

    # 2. Determine search query (either title, or task_id if it was passed as a name string)
    search_query = (title or "").strip()
    if not search_query and task_id:
        search_query = task_id.strip()

    if not search_query:
        return None

    # 3. Exact title match (case-insensitive)
    cursor = await conn.execute("SELECT * FROM tasks WHERE LOWER(title) = LOWER(?);", (search_query,))
    row = await cursor.fetchone()
    if row:
        return dict(row)

    # 4. Substring match in title or description
    cursor = await conn.execute(
        "SELECT * FROM tasks WHERE LOWER(title) LIKE ? OR LOWER(COALESCE(description, '')) LIKE ? ORDER BY updated_at DESC LIMIT 1;",
        (f"%{search_query.lower()}%", f"%{search_query.lower()}%"),
    )
    row = await cursor.fetchone()
    if row:
        return dict(row)

    # 5. Reverse substring: check if task title is contained within query
    cursor = await conn.execute("SELECT * FROM tasks ORDER BY updated_at DESC;")
    all_rows = [dict(r) for r in await cursor.fetchall()]

    query_lower = search_query.lower()
    for r in all_rows:
        t_lower = (r.get("title") or "").lower()
        if t_lower and t_lower in query_lower:
            return r

    # 6. Stemmed token-overlap match (e.g. 'grocery shopping' / 'grocery' matching 'Buy groceries')
    query_stems = tokenize_and_stem(search_query)
    if query_stems:
        best_match = None
        best_overlap = 0

        for r in all_rows:
            title_stems = tokenize_and_stem(r.get("title") or "")
            desc_stems = tokenize_and_stem(r.get("description") or "")
            target_stems = title_stems | desc_stems

            overlap = len(query_stems & target_stems)
            if overlap > best_overlap:
                best_overlap = overlap
                best_match = r

        if best_match and best_overlap > 0:
            return best_match

    return None


async def sync_task_deadline_job(
    conn: aiosqlite.Connection,
    task_id: str,
    due_at: Optional[datetime],
    status: str = "active",
) -> None:
    """Sync or register a deadline warning job 24 hours prior to due date (TASK-038)."""
    if not due_at:
        return

    norm_due = due_at if due_at.tzinfo else due_at.replace(tzinfo=timezone.utc)
    trigger_dt = norm_due - timedelta(hours=24)
    now_utc = datetime.now(timezone.utc)
    if trigger_dt <= now_utc:
        trigger_dt = now_utc + timedelta(seconds=2)

    trigger_iso = trigger_dt.isoformat()

    cursor = await conn.execute(
        "SELECT id FROM scheduler_jobs WHERE entity_id = ? AND job_type = 'deadline';",
        (task_id,),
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
            VALUES (?, 'deadline', ?, ?, 0, ?);
            """,
            (job_id, task_id, trigger_iso, status),
        )

    try:
        from poiesis.scheduler.scheduler import get_scheduler
        sched = get_scheduler()
        if sched and sched.is_running and status == "active":
            sched._register_apscheduler_job(job_id, "deadline", task_id, trigger_dt)
    except Exception:
        pass


async def cancel_task_deadline_job(
    conn: aiosqlite.Connection,
    task_id: str,
) -> None:
    """Delete or cancel the deadline warning job associated with a task."""
    try:
        from poiesis.scheduler.scheduler import get_scheduler
        sched = get_scheduler()
        if sched and sched.is_running and sched.scheduler:
            cursor = await conn.execute(
                "SELECT id FROM scheduler_jobs WHERE entity_id = ? AND job_type = 'deadline';",
                (task_id,),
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
        "DELETE FROM scheduler_jobs WHERE entity_id = ? AND job_type = 'deadline';",
        (task_id,),
    )
