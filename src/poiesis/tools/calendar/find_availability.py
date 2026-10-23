import re
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple, Union
from pydantic import AliasChoices, BaseModel, Field

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.observability.logging import get_logger
from poiesis.core.time_service import get_time_service
from poiesis.tools.calendar.common import (
    TimeSlot,
    get_db,
    parse_datetime_or_relative,
)
from poiesis.tools.calendar.read_events import list_events

logger = get_logger("tools.calendar.find_availability")


class FindAvailabilityInput(BaseModel):
    date: Optional[str] = Field(
        default=None,
        description="Target day or date boundary.",
        validation_alias=AliasChoices("date", "day", "start_date", "start_at", "target_date"),
    )
    duration_minutes: Any = Field(
        default=60,
        description="Duration in minutes.",
        validation_alias=AliasChoices("duration_minutes", "duration", "minutes", "length"),
    )
    count: Any = Field(
        default=3,
        description="Number of available options to return.",
        validation_alias=AliasChoices("count", "limit", "slots", "num_slots"),
    )
    start_hour: Optional[Any] = Field(
        default=None,
        description="Earliest start hour.",
        validation_alias=AliasChoices("start_hour", "work_start_hour", "start_time", "earliest"),
    )
    end_hour: Optional[Any] = Field(
        default=None,
        description="Latest end hour.",
        validation_alias=AliasChoices("end_hour", "work_end_hour", "end_time", "latest"),
    )
    time_range: Optional[str] = Field(
        default=None,
        description="Optional time window constraint.",
        validation_alias=AliasChoices("time_range", "window", "range"),
    )


def _parse_int_safe(val: Any, default: int = 60) -> int:
    """Safely coerce int/str/float or human duration like '1 hour' into minutes integer."""
    if val is None:
        return default
    if isinstance(val, (int, float)):
        return max(1, int(val))
    s = str(val).strip()
    if not s:
        return default
    # match hours: e.g. "1 hour", "1.5 hours", "2 hr"
    m_hour = re.search(r"(\d+(?:\.\d+)?)\s*(?:hour|hr)", s, re.IGNORECASE)
    if m_hour:
        return max(1, int(float(m_hour.group(1)) * 60))
    # match minutes: e.g. "60 min", "30 mins", "45 minutes"
    m_min = re.search(r"(\d+)\s*(?:min|minute|m)?", s, re.IGNORECASE)
    if m_min:
        return max(1, int(m_min.group(1)))
    try:
        return max(1, int(float(s)))
    except (ValueError, TypeError):
        return default


def _parse_count_safe(val: Any, default: int = 3) -> int:
    """Safely coerce count parameter to positive integer."""
    if val is None:
        return default
    if isinstance(val, (int, float)):
        return max(1, int(val))
    try:
        digits = re.search(r"\d+", str(val))
        if digits:
            return max(1, int(digits.group(0)))
    except Exception:
        pass
    return default


def _parse_hour_safe(val: Any, default: int) -> int:
    """Safely parse hour integer from int or strings like '2 PM', '14:00', '9'."""
    if val is None:
        return default
    if isinstance(val, (int, float)):
        return max(0, min(23, int(val)))
    s = str(val).strip().lower()
    is_pm = "pm" in s
    is_am = "am" in s
    m = re.search(r"(\d{1,2})", s)
    if m:
        h = int(m.group(1))
        if is_pm and h < 12:
            h += 12
        elif is_am and h == 12:
            h = 0
        return max(0, min(23, h))
    return default


def _extract_time_window(text: Optional[str]) -> tuple[Optional[int], Optional[int], Optional[str]]:
    """
    Extract start and end hours if a window like 'between 2 pm and 6 pm' or 'from 2 to 6 pm' is present.
    Returns (start_hour, end_hour, cleaned_text).
    """
    if not text:
        return None, None, text

    s = str(text)
    # Check for "between X and Y"
    m = re.search(
        r"between\s+(\d{1,2}(?::\d{2})?\s*(?:am|pm)?)\s+and\s+(\d{1,2}(?::\d{2})?\s*(?:am|pm)?)",
        s,
        re.IGNORECASE,
    )
    if m:
        sh_str, eh_str = m.group(1), m.group(2)
        if ("pm" in eh_str.lower() or "am" in eh_str.lower()) and not ("pm" in sh_str.lower() or "am" in sh_str.lower()):
            sh_str += " " + ("pm" if "pm" in eh_str.lower() else "am")
        sh = _parse_hour_safe(sh_str, 9)
        eh = _parse_hour_safe(eh_str, 18)
        cleaned = re.sub(
            r"between\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?\s+and\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?",
            "",
            s,
            flags=re.IGNORECASE,
        ).strip()
        return sh, eh, cleaned or None

    # Check for "from X to Y"
    m2 = re.search(
        r"from\s+(\d{1,2}(?::\d{2})?\s*(?:am|pm)?)\s+to\s+(\d{1,2}(?::\d{2})?\s*(?:am|pm)?)",
        s,
        re.IGNORECASE,
    )
    if m2:
        sh_str, eh_str = m2.group(1), m2.group(2)
        if ("pm" in eh_str.lower() or "am" in eh_str.lower()) and not ("pm" in sh_str.lower() or "am" in sh_str.lower()):
            sh_str += " " + ("pm" if "pm" in eh_str.lower() else "am")
        sh = _parse_hour_safe(sh_str, 9)
        eh = _parse_hour_safe(eh_str, 18)
        cleaned = re.sub(
            r"from\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?\s+to\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?",
            "",
            s,
            flags=re.IGNORECASE,
        ).strip()
        return sh, eh, cleaned or None

    lower = s.lower()
    if "afternoon" in lower:
        cleaned = re.sub(r"\bafternoon\b", "", s, flags=re.IGNORECASE).strip()
        return 12, 17, cleaned or None
    elif "morning" in lower:
        cleaned = re.sub(r"\bmorning\b", "", s, flags=re.IGNORECASE).strip()
        return 9, 12, cleaned or None
    elif "evening" in lower:
        cleaned = re.sub(r"\bevening\b", "", s, flags=re.IGNORECASE).strip()
        return 17, 21, cleaned or None

    return None, None, text


def extract_recurring_busy_from_memories(
    memories: List[str],
    target_date: date,
    user_tz: Any,
) -> List[Tuple[datetime, datetime]]:
    """
    Parse recurring commitments from memory facts (e.g. 'our team standup is every weekday at 10 AM')
    into busy datetime intervals in UTC for the target date.
    """
    busy: List[Tuple[datetime, datetime]] = []
    is_weekday = target_date.weekday() < 5

    for mem in memories:
        lower = mem.lower().strip()
        applies = False
        if "every weekday" in lower or "on weekdays" in lower or "weekday" in lower:
            if is_weekday:
                applies = True
        elif "daily" in lower or "every day" in lower:
            applies = True
        else:
            day_map = {
                "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
                "friday": 4, "saturday": 5, "sunday": 6
            }
            for d_name, d_idx in day_map.items():
                if d_name in lower and target_date.weekday() == d_idx:
                    applies = True
                    break

        if not applies:
            continue

        m = re.search(r"(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", lower)
        if m:
            h = int(m.group(1))
            minute = int(m.group(2)) if m.group(2) else 0
            ampm = m.group(3)
            if ampm == "pm" and h < 12:
                h += 12
            elif ampm == "am" and h == 12:
                h = 0

            # Default duration: 30 minutes for standups/syncs/scrum, 60 minutes for others
            dur = 30 if any(k in lower for k in ["standup", "sync", "scrum", "quick", "stand-up"]) else 60
            local_start = datetime.combine(target_date, time(h, minute), tzinfo=user_tz)
            local_end = local_start + timedelta(minutes=dur)
            busy.append((local_start.astimezone(timezone.utc), local_end.astimezone(timezone.utc)))

    return busy


async def _get_memory_busy_intervals(
    db: Optional[Database],
    target_date: date,
    user_tz: Any,
) -> List[Tuple[datetime, datetime]]:
    """Fetch recurring commitments from memories table and return busy intervals in UTC."""
    try:
        active_db = await get_db(db)
        async with active_db.transaction() as conn:
            tbl_check = await conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='memories';"
            )
            if not await tbl_check.fetchone():
                return []
            cursor = await conn.execute(
                "SELECT content FROM memories WHERE category IN ('fact', 'routine') "
                "AND (content LIKE '%standup%' OR content LIKE '%meeting%' OR content LIKE '%sync%' OR content LIKE '%scrum%');"
            )
            rows = await cursor.fetchall()
            mems = [r[0] for r in rows if r[0]]
            return extract_recurring_busy_from_memories(mems, target_date, user_tz)
    except Exception as exc:
        logger.debug("Could not fetch memory busy intervals", error=str(exc))
        return []


async def find_free_slots(
    date: Optional[Union[str, datetime]] = None,
    duration_minutes: Any = 60,
    count: Any = 3,
    work_start_hour: Any = 9,
    work_end_hour: Any = 18,
    days_ahead: int = 7,
    db: Optional[Database] = None,
) -> List[TimeSlot]:
    """
    Search calendar for free, unbooked time slots of at least duration_minutes length.
    Coerces duration and count defensively to prevent type comparison errors.
    Searches during requested hours (e.g. between 2 PM and 6 PM, or daylight 9:00 AM to 6:00 PM).
    """
    dur_mins = _parse_int_safe(duration_minutes, default=60)
    cnt = _parse_count_safe(count, default=3)
    start_h = _parse_hour_safe(work_start_hour, default=9)
    end_h = _parse_hour_safe(work_end_hour, default=18)

    # If date string contains a window like "between 2 pm and 6 pm", extract it
    target_date_str = date
    if isinstance(date, str):
        w_sh, w_eh, clean_d = _extract_time_window(date)
        if w_sh is not None and w_eh is not None:
            if work_start_hour == 9 and work_end_hour == 18:
                start_h, end_h = w_sh, w_eh
            target_date_str = clean_d

    if start_h >= end_h:
        start_h, end_h = 9, 18

    time_svc = get_time_service()
    user_tz = time_svc.user_timezone
    local_now = time_svc.local_now()

    if target_date_str:
        parsed_utc = parse_datetime_or_relative(target_date_str)
        if parsed_utc:
            base_local_dt = time_svc.from_utc(parsed_utc)
        else:
            base_local_dt = local_now
    else:
        base_local_dt = local_now

    free_slots: List[TimeSlot] = []

    # Iterate over consecutive days
    num_days = 1 if (target_date_str and "week" not in str(target_date_str).lower()) else days_ahead

    for d_offset in range(num_days):
        current_local_date = (base_local_dt + timedelta(days=d_offset)).date()

        local_day_start = datetime.combine(current_local_date, time(start_h, 0), tzinfo=user_tz)
        local_day_end = datetime.combine(current_local_date, time(end_h, 0), tzinfo=user_tz)

        # Skip if day_end is already in the past in local time
        if local_day_end <= local_now:
            continue

        # Adjust start time if today and already past start_h in local time
        actual_local_start = max(local_day_start, local_now)
        # Round up actual_local_start to next 15-min boundary if minute > 0
        if actual_local_start.minute % 15 != 0:
            actual_local_start = actual_local_start + timedelta(minutes=(15 - (actual_local_start.minute % 15)))
        actual_local_start = actual_local_start.replace(second=0, microsecond=0)

        if actual_local_start >= local_day_end:
            continue

        # Convert boundaries to UTC for database querying
        day_start_utc = actual_local_start.astimezone(timezone.utc)
        day_end_utc = local_day_end.astimezone(timezone.utc)

        # Fetch all events on this day in UTC
        events = await list_events(
            start=day_start_utc.isoformat(),
            end=day_end_utc.isoformat(),
            db=db,
        )

        # Build busy intervals in UTC
        busy_intervals = []
        for ev in events:
            b_start = max(ev.start_at, day_start_utc)
            b_end = min(ev.end_at, day_end_utc)
            if b_start < b_end:
                busy_intervals.append((b_start, b_end))

        # Include recurring commitments from memories table (e.g. team standup on weekdays at 10 AM)
        mem_busy = await _get_memory_busy_intervals(db=db, target_date=current_local_date, user_tz=user_tz)
        for mb_start, mb_end in mem_busy:
            b_start = max(mb_start, day_start_utc)
            b_end = min(mb_end, day_end_utc)
            if b_start < b_end:
                busy_intervals.append((b_start, b_end))

        # Sort busy intervals
        busy_intervals.sort(key=lambda x: x[0])

        # Merge overlapping busy intervals
        merged_busy = []
        for b_start, b_end in busy_intervals:
            if not merged_busy:
                merged_busy.append([b_start, b_end])
            else:
                last_start, last_end = merged_busy[-1]
                if b_start <= last_end:
                    merged_busy[-1][1] = max(last_end, b_end)
                else:
                    merged_busy.append([b_start, b_end])

        # Find free gaps in UTC
        curr_time = day_start_utc
        for b_start, b_end in merged_busy:
            if b_start > curr_time:
                gap_mins = int((b_start - curr_time).total_seconds() / 60)
                if gap_mins >= dur_mins:
                    slot_end = curr_time + timedelta(minutes=dur_mins)
                    free_slots.append(
                        TimeSlot(
                            start_at=curr_time,
                            end_at=slot_end,
                            duration_minutes=dur_mins,
                        )
                    )
                    if len(free_slots) >= cnt:
                        return free_slots
            curr_time = max(curr_time, b_end)

        # Check gap between last busy interval and day_end_utc
        if curr_time < day_end_utc:
            gap_mins = int((day_end_utc - curr_time).total_seconds() / 60)
            if gap_mins >= dur_mins:
                slot_end = curr_time + timedelta(minutes=dur_mins)
                free_slots.append(
                    TimeSlot(
                        start_at=curr_time,
                        end_at=slot_end,
                        duration_minutes=dur_mins,
                    )
                )
                if len(free_slots) >= cnt:
                    return free_slots

    return free_slots


class FindAvailabilityTool(BaseTool):
    """Tier 1 tool for finding available calendar slots."""
    name: str = "find_availability"
    description: str = "Find free unbooked time slots in the calendar for focused work or meetings."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="find_availability",
        description=(
            "Find free unbooked time slots in the calendar for focused work or meetings. "
            "Returns slots with human-readable local times in 'summary' and 'start_time_local' / 'end_time_local'. "
            "Always present available times to the user in their local timezone from 'summary' or 'start_time_local', never read raw UTC timestamps."
        ),
        parameters={
            "type": "object",
            "properties": {
                "date": {
                    "type": "string",
                    "description": "Target date or timeframe (e.g. 'tomorrow', 'this week', '2026-09-28').",
                },
                "duration_minutes": {
                    "type": "integer",
                    "description": "Required slot duration in minutes (e.g. 60, 120, '1 hour'). Default: 60.",
                },
                "count": {
                    "type": "integer",
                    "description": "Number of available options to return (default: 3).",
                },
                "start_hour": {
                    "type": "integer",
                    "description": "Earliest start hour of search window (0-23, e.g. 14 for 2 PM). Default: 9.",
                },
                "end_hour": {
                    "type": "integer",
                    "description": "Latest end hour of search window (0-23, e.g. 18 for 6 PM). Default: 18.",
                },
                "time_range": {
                    "type": "string",
                    "description": "Optional time window constraint, e.g. 'between 2 pm and 6 pm'.",
                },
            },
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(
        self,
        date: Optional[str] = None,
        duration_minutes: Any = 60,
        count: Any = 3,
        start_hour: Optional[Any] = None,
        end_hour: Optional[Any] = None,
        time_range: Optional[str] = None,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            raw_payload: Dict[str, Any] = dict(kwargs)
            if date is not None:
                raw_payload["date"] = date
            if duration_minutes is not None:
                raw_payload["duration_minutes"] = duration_minutes
            if count is not None:
                raw_payload["count"] = count
            if start_hour is not None:
                raw_payload["start_hour"] = start_hour
            if end_hour is not None:
                raw_payload["end_hour"] = end_hour
            if time_range is not None:
                raw_payload["time_range"] = time_range

            validated = FindAvailabilityInput.model_validate(raw_payload)

            # Parse start_hour and end_hour from direct parameters, time_range, or kwargs
            w_sh = validated.start_hour if validated.start_hour is not None else kwargs.get("work_start_hour", kwargs.get("start_time"))
            w_eh = validated.end_hour if validated.end_hour is not None else kwargs.get("work_end_hour", kwargs.get("end_time"))

            # Check time_range or other text fields for window keywords
            time_window_src = validated.time_range or kwargs.get("time_of_day") or kwargs.get("window")
            if time_window_src:
                tr_sh, tr_eh, _ = _extract_time_window(str(time_window_src))
                if tr_sh is not None and w_sh is None:
                    w_sh = tr_sh
                if tr_eh is not None and w_eh is None:
                    w_eh = tr_eh

            target_date_arg = validated.date
            if target_date_arg:
                d_sh, d_eh, cleaned_d = _extract_time_window(str(target_date_arg))
                if d_sh is not None and w_sh is None:
                    w_sh = d_sh
                if d_eh is not None and w_eh is None:
                    w_eh = d_eh
                if cleaned_d:
                    target_date_arg = cleaned_d

            slots = await find_free_slots(
                date=target_date_arg,
                duration_minutes=validated.duration_minutes,
                count=validated.count,
                work_start_hour=w_sh if w_sh is not None else 9,
                work_end_hour=w_eh if w_eh is not None else 18,
                db=self.db,
            )
            formatted = [s.format_slot() for s in slots]
            summary = "; ".join(formatted) if formatted else "No free slots found matching criteria."

            ts = get_time_service()
            slot_dicts = []
            for s in slots:
                s_dict = s.model_dump(mode="json")
                local_start = ts.from_utc(s.start_at) if s.start_at.tzinfo else s.start_at
                local_end = ts.from_utc(s.end_at) if s.end_at.tzinfo else s.end_at
                s_dict["start_time_local"] = local_start.strftime("%I:%M %p").lstrip("0")
                s_dict["end_time_local"] = local_end.strftime("%I:%M %p").lstrip("0")
                s_dict["date_local"] = local_start.strftime("%A, %b %d, %Y")
                s_dict["formatted"] = s.format_slot()
                slot_dicts.append(s_dict)

            slot_times = [f"{s.get('start_time_local')} to {s.get('end_time_local')}" for s in slot_dicts[:2]]
            spoken_slots = " or ".join(slot_times) if slot_times else "an open slot"
            spoken_message = f"You have free time between {spoken_slots}. Would you like me to block one?" if slots else "You don't have any free slots matching that duration."

            return ToolResult(
                status="success",
                data={
                    "slots": slot_dicts,
                    "count": len(slots),
                    "summary": summary,
                    "spoken_message": spoken_message,
                    "message": spoken_message,
                },
            )
        except Exception as exc:
            logger.error("Error finding calendar availability", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
