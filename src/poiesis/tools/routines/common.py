"""
Shared utilities, exceptions, RRULE parsing, and database helpers for routine tools (TASK-032).
"""
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
import re
from typing import Any, Dict, Optional, Set
from uuid import uuid4
import aiosqlite

from poiesis.config import settings
from poiesis.core.time_service import get_time_service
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
    - 'every weekday at 7am' -> 'FREQ=WEEKLY;BYHOUR=7;BYMINUTE=0;BYDAY=MO,TU,WE,TH,FR'
    - 'every day at 6:30 PM' -> 'FREQ=DAILY;BYHOUR=18;BYMINUTE=30'
    """
    clean = rule_or_text.strip()
    if clean.upper().startswith("RRULE:"):
        clean = clean[6:].strip()

    lower = clean.lower()

    # Extract time component if present
    time_match = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", lower)
    hour: Optional[int] = None
    minute: Optional[int] = None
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

    # If already clean RRULE without appended natural language time
    if "FREQ=" in clean.upper() and " at " not in lower:
        normalized = clean.upper()
        if "BYMINUTE=" not in normalized:
            normalized += ";BYMINUTE=0"
        return normalized

    freq = "DAILY"
    byday = ""
    if "weekday" in lower or "weekdays" in lower:
        freq = "WEEKLY"
        byday = ";BYDAY=MO,TU,WE,TH,FR"
    elif "weekly" in lower or "week" in lower:
        freq = "WEEKLY"
    elif "monthly" in lower or "month" in lower:
        freq = "MONTHLY"

    final_h = hour if hour is not None else 7
    final_m = minute if minute is not None else 0

    return f"FREQ={freq};BYHOUR={final_h};BYMINUTE={final_m}{byday}"


def compute_next_run(rrule_str: str, from_dt: Optional[datetime] = None) -> datetime:
    """Compute the next occurrence timestamp in UTC based on recurrence rule and user timezone."""
    ts = get_time_service()
    hour = 7
    minute = 0
    h_match = re.search(r"BYHOUR=(\d+)", rrule_str, re.IGNORECASE)
    if h_match:
        hour = int(h_match.group(1))
    m_match = re.search(r"BYMINUTE=(\d+)", rrule_str, re.IGNORECASE)
    if m_match:
        minute = int(m_match.group(1))

    is_weekdays = "BYDAY=MO,TU,WE,TH,FR" in rrule_str or "WEEKDAY" in rrule_str.upper()

    if from_dt is not None:
        base = from_dt
        candidate = base.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate <= base:
            candidate += timedelta(days=1)
        if is_weekdays:
            while candidate.weekday() >= 5:
                candidate += timedelta(days=1)
        return candidate

    local_now = ts.local_now()
    cand_local = local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if cand_local <= local_now:
        cand_local += timedelta(days=1)
    if is_weekdays:
        while cand_local.weekday() >= 5:
            cand_local += timedelta(days=1)
    return ts.to_utc(cand_local)


ROUTINE_STOPWORDS = {
    "routine", "routines", "my", "the", "a", "an", "daily", "habit", "habits",
    "our", "this", "that", "for", "at", "every", "day", "please", "me", "item"
}


def stem_routine_word(w: str) -> str:
    """Normalize simple English plurals, gerunds, and verbal suffixes for routines."""
    w = re.sub(r"[^\w]", "", w.lower().strip())
    if not w:
        return ""
    if w.endswith("ies") and len(w) > 4:
        return w[:-3]
    if w.endswith("ing") and len(w) > 4:
        if w.endswith("ping") or w.endswith("ting") or w.endswith("ning") or w.endswith("ming"):
            return w[:-4]
        return w[:-3]
    if w.endswith("ation") and len(w) > 5:
        return w[:-5]
    if w.endswith("ed") and len(w) > 3:
        return w[:-2]
    if w.endswith("es") and len(w) > 4:
        return w[:-2]
    if w.endswith("s") and len(w) > 3 and not w.endswith("ss"):
        return w[:-1]
    if w.endswith("e") and len(w) > 3:
        return w[:-1]
    if w.endswith("y") and len(w) > 3:
        return w[:-1]
    return w


def tokenize_and_stem_routine(text: str) -> Set[str]:
    """Extract content words stemmed to their base form for routines."""
    words = re.findall(r"\b\w+\b", text.lower())
    stems = set()
    for w in words:
        if w not in ROUTINE_STOPWORDS:
            st = stem_routine_word(w)
            if st:
                stems.add(st)
    return stems


async def resolve_routine_by_id_or_title(
    conn: aiosqlite.Connection,
    routine_id: Optional[str] = None,
    title: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Find routine row by ID, title, substring, or token-overlap search.
    Handles voice variations like 'cycling routine' matching 'Cycling at 6 PM'
    or 'meditation routine' matching 'Morning Meditation'.
    """
    # 1. Clean routine_id (ignore empty strings, 'None', or dummy placeholder IDs)
    dummy_ids = {"routine_id", "cycle_routine_id", "existing-id", "id", "none", "null", ""}
    clean_id = routine_id.strip() if routine_id and routine_id.strip() and routine_id.strip().lower() != "none" else None
    if clean_id and clean_id.lower() in dummy_ids:
        clean_id = None

    if clean_id:
        cursor = await conn.execute("SELECT * FROM routines WHERE id = ?;", (clean_id,))
        row = await cursor.fetchone()
        if row:
            return dict(row)

    # 2. Determine search query (either title, or routine_id if it was passed as a name string)
    search_query = (title or "").strip()
    if not search_query and routine_id and routine_id.strip():
        raw_id = routine_id.strip()
        cleaned_id_kw = re.sub(r"[-_]?(?:routine[-_]?id|routine|id)$", "", raw_id, flags=re.IGNORECASE).replace("_", " ").strip()
        if cleaned_id_kw and cleaned_id_kw.lower() not in dummy_ids:
            search_query = cleaned_id_kw

    if not search_query or search_query.lower() == "none":
        # Check if there is only one routine or return latest routine
        cursor = await conn.execute("SELECT * FROM routines ORDER BY updated_at DESC LIMIT 1;")
        row = await cursor.fetchone()
        if row and not title:
            return dict(row)
        return None

    # 3. Exact title match (case-insensitive)
    cursor = await conn.execute("SELECT * FROM routines WHERE LOWER(title) = LOWER(?);", (search_query,))
    row = await cursor.fetchone()
    if row:
        return dict(row)

    # 4. Substring match in title or description
    cursor = await conn.execute(
        "SELECT * FROM routines WHERE LOWER(title) LIKE ? OR LOWER(COALESCE(description, '')) LIKE ? ORDER BY updated_at DESC LIMIT 1;",
        (f"%{search_query.lower()}%", f"%{search_query.lower()}%"),
    )
    row = await cursor.fetchone()
    if row:
        return dict(row)

    # 5. Reverse substring: check if routine title is contained within query
    cursor = await conn.execute("SELECT * FROM routines ORDER BY updated_at DESC;")
    all_rows = [dict(r) for r in await cursor.fetchall()]

    query_lower = search_query.lower()
    for r in all_rows:
        t_lower = (r.get("title") or "").lower()
        if t_lower and t_lower in query_lower:
            return r

    # 6. Stopwords-stripped query match (e.g. 'cycling routine' -> 'cycling')
    stripped_words = [w for w in re.findall(r"\b\w+\b", query_lower) if w not in ROUTINE_STOPWORDS]
    if stripped_words:
        stripped_phrase = " ".join(stripped_words)
        for r in all_rows:
            t_lower = (r.get("title") or "").lower()
            if stripped_phrase in t_lower or any(sw in t_lower for sw in stripped_words):
                return r

    # 7. Stemmed token-overlap match (e.g. 'cycling' matches 'Cycling at 6 PM', 'meditation' matches 'Morning Meditation')
    query_stems = tokenize_and_stem_routine(search_query)
    if query_stems:
        best_match = None
        best_overlap = 0

        for r in all_rows:
            title_stems = tokenize_and_stem_routine(r.get("title") or "")
            desc_stems = tokenize_and_stem_routine(r.get("description") or "")
            target_stems = title_stems | desc_stems

            overlap = len(query_stems & target_stems)
            if overlap > best_overlap:
                best_overlap = overlap
                best_match = r

        if best_match and best_overlap > 0:
            return best_match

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
        job_id = str(uuid4())
        await conn.execute(
            """
            INSERT INTO scheduler_jobs (id, job_type, entity_id, trigger_at, is_recurring, status)
            VALUES (?, 'routine', ?, ?, 1, ?);
            """,
            (job_id, routine_id, trigger_iso, status),
        )

    # Register in active running scheduler if present
    try:
        from poiesis.scheduler.scheduler import get_scheduler
        sched = get_scheduler()
        if sched and sched.is_running and status == "active" and next_run_at:
            norm_trigger = next_run_at if next_run_at.tzinfo else next_run_at.replace(tzinfo=timezone.utc)
            sched._register_apscheduler_job(job_id, "routine", routine_id, norm_trigger)
    except Exception:
        pass
