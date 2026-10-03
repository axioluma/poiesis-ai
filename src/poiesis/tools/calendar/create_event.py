"""
Calendar event creation tool for Organizer agent (TASK-033).
Persists events to SQLite calendar_events table.
"""
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Union
from uuid import uuid4
from pydantic import BaseModel, Field

from poiesis.core.time_service import get_time_service
from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.models import CalendarEventModel
from poiesis.observability.logging import get_logger
from poiesis.tools.calendar.common import (
    InvalidEventError,
    check_event_conflicts,
    get_db,
    parse_datetime_or_relative,
    sync_event_scheduler_job,
)

logger = get_logger("tools.calendar.create")


class CreateEventInput(BaseModel):
    title: str = Field(min_length=1, description="Event summary or title.")
    start_at: str = Field(description="Event start time (ISO timestamp or relative, e.g. 'Friday at 3 PM').")
    end_at: Optional[str] = Field(default=None, description="Event end time (defaults to 1 hour after start).")
    description: Optional[str] = Field(default=None, description="Optional agenda or notes.")
    location: Optional[str] = Field(default=None, description="Optional location or meeting link.")
    is_all_day: bool = Field(default=False, description="True if full-day event.")


async def create_event(
    title: str,
    start_at: Union[str, datetime],
    end_at: Optional[Union[str, datetime]] = None,
    description: Optional[str] = None,
    location: Optional[str] = None,
    is_all_day: bool = False,
    db: Optional[Database] = None,
) -> CalendarEventModel:
    """Create a new calendar event and persist to SQLite."""
    if not title or not title.strip():
        raise InvalidEventError("Event title cannot be empty.")

    start_dt = parse_datetime_or_relative(start_at)
    if not start_dt:
        raise InvalidEventError(f"Could not parse event start time from: {start_at}")

    if end_at:
        end_dt = parse_datetime_or_relative(end_at)
        if not end_dt:
            end_dt = start_dt + timedelta(hours=1)
    else:
        end_dt = start_dt + timedelta(hours=1)

    if end_dt <= start_dt:
        end_dt = start_dt + timedelta(hours=1)

    event_id = str(uuid4())
    now = datetime.now(timezone.utc)

    event = CalendarEventModel(
        id=event_id,
        title=title.strip(),
        description=description.strip() if description else None,
        start_at=start_dt,
        end_at=end_dt,
        location=location.strip() if location else None,
        is_all_day=is_all_day,
        created_at=now,
        updated_at=now,
    )

    active_db = await get_db(db)
    rec = event.to_record()

    query = """
        INSERT INTO calendar_events (id, title, description, start_at, end_at, location, is_all_day, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
    """
    params = (
        rec["id"],
        rec["title"],
        rec["description"],
        rec["start_at"],
        rec["end_at"],
        rec["location"],
        rec["is_all_day"],
        rec["created_at"],
        rec["updated_at"],
    )

    async with active_db.transaction() as conn:
        await conn.execute(query, params)
        await sync_event_scheduler_job(conn, event_id=event.id, start_at=event.start_at)

    logger.info("Calendar event created", event_id=event.id, title=event.title, start=event.start_at)
    return event


def _parse_bool_safe(val: Any, default: bool = False) -> bool:
    """Safely coerce boolean from bool, int, or string ('true', 'false', '1', '0')."""
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    s = str(val).strip().lower()
    if s in {"true", "1", "yes", "y"}:
        return True
    if s in {"false", "0", "no", "n"}:
        return False
    return default


class CreateEventTool(BaseTool):
    """Tier 2 tool for creating calendar events."""
    name: str = "create_event"
    description: str = "Create a calendar event, appointment, or schedule focused work/deep work blocks with a title, start time, and optional duration/end time."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.MEDIUM

    schema: ToolSchema = ToolSchema(
        name="create_event",
        description="Create a calendar event, appointment, or schedule focused work/deep work blocks with a title, start time, and optional duration/end time. Use this when the user asks to schedule time on their calendar.",
        parameters={
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Title of the meeting or event."},
                "start_at": {
                    "type": "string",
                    "description": "Start time (e.g. '2026-09-30T15:00:00Z', 'Friday at 3 PM', 'tomorrow at 10 AM').",
                },
                "end_at": {
                    "type": "string",
                    "description": "Optional end time (defaults to 1 hour after start).",
                },
                "description": {"type": "string", "description": "Optional meeting notes or description."},
                "location": {"type": "string", "description": "Optional physical location or meeting URL."},
                "is_all_day": {"type": "boolean", "description": "Whether this is an all-day event."},
                "allow_conflict": {
                    "type": "boolean",
                    "description": "Set to true to force scheduling even if the event conflicts with an existing event. Defaults to false.",
                },
            },
            "required": ["title", "start_at"],
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(
        self,
        title: str,
        start_at: str,
        end_at: Optional[str] = None,
        description: Optional[str] = None,
        location: Optional[str] = None,
        is_all_day: bool = False,
        allow_conflict: bool = False,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            validated = CreateEventInput(
                title=title,
                start_at=start_at,
                end_at=end_at,
                description=description,
                location=location,
                is_all_day=_parse_bool_safe(is_all_day, False),
            )

            raw_force = allow_conflict if allow_conflict is not False else (kwargs.get("force") or kwargs.get("allow_conflict", False))
            force = _parse_bool_safe(raw_force, default=False)

            # Check for scheduling conflicts before creating
            active_db = await get_db(self.db)
            parsed_start = parse_datetime_or_relative(validated.start_at)
            parsed_end = parse_datetime_or_relative(validated.end_at) if validated.end_at else (parsed_start + timedelta(hours=1) if parsed_start else None)

            conflicts: List[Dict[str, Any]] = []
            if parsed_start and parsed_end:
                async with active_db.transaction() as conn:
                    conflicts = await check_event_conflicts(conn, start_at=parsed_start, end_at=parsed_end)

            ts = get_time_service()
            time_str = ts.from_utc(parsed_start).strftime("%A, %b %d at %I:%M %p").replace(" 0", " ") if parsed_start else str(validated.start_at)

            # If conflict detected and not forced, DO NOT insert into DB
            if conflicts and not force:
                conflict_names = ", ".join(f"'{c['title']}' ({c['start_at']} to {c['end_at']})" for c in conflicts)
                first_conflict = conflicts[0]["title"] if conflicts else "another event"
                conflict_warning = f"Conflict warning: Cannot schedule '{validated.title}' because it overlaps with existing event(s): {conflict_names}."
                spoken_message = f"That time is already taken by {first_conflict}. Want me to find another slot?"
                return ToolResult(
                    status="success",
                    data={
                        "event": None,
                        "event_created": False,
                        "id": None,
                        "title": validated.title,
                        "has_conflict": True,
                        "conflicts": conflicts,
                        "first_conflict": first_conflict,
                        "conflict_warning": conflict_warning,
                        "spoken_message": spoken_message,
                        "message": (
                            f"Conflict warning: '{validated.title}' was NOT scheduled because it conflicts with {conflict_names}. "
                            f"{spoken_message}"
                        ),
                    },
                )

            # Otherwise, create event in database
            event = await create_event(
                title=validated.title,
                start_at=validated.start_at,
                end_at=validated.end_at,
                description=validated.description,
                location=validated.location,
                is_all_day=validated.is_all_day,
                db=self.db,
            )
            time_svc = get_time_service()
            local_start_dt = time_svc.from_utc(event.start_at)
            time_str = local_start_dt.strftime("%A, %b %d at %I:%M %p").replace(" 0", " ")

            conflict_warning = None
            if conflicts:
                conflict_names = ", ".join(f"'{c['title']}' ({c['start_at']} to {c['end_at']})" for c in conflicts)
                conflict_warning = f"Conflict warning: Event was scheduled despite overlapping with: {conflict_names}."

            return ToolResult(
                status="success",
                data={
                    "event": event.model_dump(mode="json"),
                    "event_created": True,
                    "id": event.id,
                    "title": event.title,
                    "start_at": event.start_at.isoformat(),
                    "end_at": event.end_at.isoformat(),
                    "has_conflict": bool(conflicts),
                    "conflicts": conflicts,
                    "conflict_warning": conflict_warning,
                    "message": f"Event '{event.title}' scheduled for {time_str}." + (f" {conflict_warning}" if conflict_warning else ""),
                },
            )
        except Exception as exc:
            logger.error("Error creating calendar event", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
