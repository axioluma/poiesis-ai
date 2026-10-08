"""
Calendar reading and querying tools for Organizer agent (TASK-033).
Retrieves events by ID, title, date range, or keywords (e.g. 'tomorrow').
"""
from datetime import datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional, Union
from pydantic import AliasChoices, BaseModel, Field

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.models import CalendarEventModel
from poiesis.core.time_service import get_time_service
from poiesis.observability.logging import get_logger
from poiesis.tools.calendar.common import (
    get_db,
    parse_datetime_or_relative,
    resolve_event_by_id_or_title,
)

logger = get_logger("tools.calendar.read")


class GetEventInput(BaseModel):
    event_id: Optional[str] = Field(
        default=None,
        description="The unique ID of the event.",
        validation_alias=AliasChoices("event_id", "id"),
    )
    title: Optional[str] = Field(
        default=None,
        description="Search event by title.",
        validation_alias=AliasChoices("title", "title_query", "name", "query", "event"),
    )


class ListEventsInput(BaseModel):
    start: Optional[str] = Field(
        default=None,
        description="Start boundary or day keyword (e.g. 'tomorrow', 'today', '2026-09-28').",
        validation_alias=AliasChoices("start", "start_date", "start_at", "date", "day", "from_date", "since"),
    )
    end: Optional[str] = Field(
        default=None,
        description="Optional end boundary timestamp.",
        validation_alias=AliasChoices("end", "end_date", "end_at", "to_date", "until"),
    )
    query: Optional[str] = Field(
        default=None,
        description="Keyword search across event titles and notes.",
        validation_alias=AliasChoices("query", "search", "q", "title"),
    )


async def get_event(
    event_id: Optional[str] = None,
    title: Optional[str] = None,
    db: Optional[Database] = None,
) -> Optional[CalendarEventModel]:
    """Retrieve a single calendar event by ID or title."""
    active_db = await get_db(db)
    async with active_db.transaction() as conn:
        row = await resolve_event_by_id_or_title(conn, event_id=event_id, title=title)
        if row:
            return CalendarEventModel.from_row(row)
    return None


async def list_events(
    start: Optional[Union[str, datetime]] = None,
    end: Optional[Union[str, datetime]] = None,
    query: Optional[str] = None,
    db: Optional[Database] = None,
) -> List[CalendarEventModel]:
    """
    List calendar events matching date boundaries or keyword filters.
    Supports queries like start='tomorrow' to list all meetings for tomorrow.
    """
    active_db = await get_db(db)
    now = datetime.now(timezone.utc)

    start_dt: Optional[datetime] = None
    end_dt: Optional[datetime] = None

    ts = get_time_service()
    if isinstance(start, str) and start.lower().strip() in {"tomorrow"}:
        t_date = ts.today() + timedelta(days=1)
        start_dt = ts.to_utc(datetime.combine(t_date, time(0, 0, 0)))
        end_dt = ts.to_utc(datetime.combine(t_date, time(23, 59, 59)))
    elif isinstance(start, str) and start.lower().strip() in {"today"}:
        t_date = ts.today()
        start_dt = ts.to_utc(datetime.combine(t_date, time(0, 0, 0)))
        end_dt = ts.to_utc(datetime.combine(t_date, time(23, 59, 59)))
    else:
        if start:
            start_dt = parse_datetime_or_relative(start)
        if end:
            end_dt = parse_datetime_or_relative(end)

    sql = "SELECT * FROM calendar_events WHERE 1=1"
    params: List[Any] = []

    if start_dt:
        sql += " AND end_at >= ?"
        params.append(start_dt.isoformat())

    if end_dt:
        sql += " AND start_at <= ?"
        params.append(end_dt.isoformat())

    if query:
        sql += " AND (LOWER(title) LIKE ? OR LOWER(COALESCE(description, '')) LIKE ?)"
        pattern = f"%{query.lower().strip()}%"
        params.extend([pattern, pattern])

    sql += " ORDER BY start_at ASC;"

    async with active_db.transaction() as conn:
        cursor = await conn.execute(sql, params)
        rows = await cursor.fetchall()
        return [CalendarEventModel.from_row(dict(r)) for r in rows]


class GetEventTool(BaseTool):
    """Tier 1 tool for retrieving a single calendar event."""
    name: str = "get_event"
    description: str = "Retrieve event details by ID or title search."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="get_event",
        description="Retrieve event details by ID or title search.",
        parameters={
            "type": "object",
            "properties": {
                "event_id": {"type": "string", "description": "The unique ID of the event."},
                "title": {"type": "string", "description": "Search event by title."},
            },
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(self, event_id: Optional[str] = None, title: Optional[str] = None, **kwargs: Any) -> ToolResult:
        try:
            raw_payload: Dict[str, Any] = dict(kwargs)
            if event_id is not None:
                raw_payload["event_id"] = event_id
            if title is not None:
                raw_payload["title"] = title
            validated = GetEventInput.model_validate(raw_payload)

            event = await get_event(event_id=validated.event_id, title=validated.title, db=self.db)
            if not event:
                return ToolResult(status="error", error_message=f"Event not found (id='{validated.event_id}', title='{validated.title}').")
            ts = get_time_service()
            ev_dict = event.model_dump(mode="json")
            local_start = ts.from_utc(event.start_at)
            local_end = ts.from_utc(event.end_at)
            ev_dict["start_at_local"] = local_start.strftime("%Y-%m-%d %I:%M %p").replace(" 0", " ")
            ev_dict["end_at_local"] = local_end.strftime("%Y-%m-%d %I:%M %p").replace(" 0", " ")
            ev_dict["timezone"] = str(ts.user_timezone)
            time_str = local_start.strftime("%A, %b %d at %I:%M %p").replace(" 0", " ")
            return ToolResult(
                status="success",
                data={
                    "event": ev_dict,
                    "id": event.id,
                    "title": event.title,
                    "start_at_local": ev_dict["start_at_local"],
                    "end_at_local": ev_dict["end_at_local"],
                    "message": f"Event '{event.title}' is scheduled for {time_str}.",
                },
            )
        except Exception as exc:
            logger.error("Error retrieving event", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))


class ListEventsTool(BaseTool):
    """Tier 1 tool for querying calendar events."""
    name: str = "list_events"
    description: str = "List calendar events for a date range (e.g. 'tomorrow', 'today', or ISO timestamps)."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="list_events",
        description="List calendar events for a date range (e.g. 'tomorrow', 'today', or ISO timestamps).",
        parameters={
            "type": "object",
            "properties": {
                "start": {
                    "type": "string",
                    "description": "Start boundary or day keyword (e.g. 'tomorrow', 'today', '2026-09-28').",
                },
                "end": {
                    "type": "string",
                    "description": "Optional end boundary timestamp.",
                },
                "query": {"type": "string", "description": "Keyword search across event titles and notes."},
            },
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(
        self,
        start: Optional[str] = None,
        end: Optional[str] = None,
        query: Optional[str] = None,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            raw_payload: Dict[str, Any] = dict(kwargs)
            if start is not None:
                raw_payload["start"] = start
            if end is not None:
                raw_payload["end"] = end
            if query is not None:
                raw_payload["query"] = query
            validated = ListEventsInput.model_validate(raw_payload)

            ts = get_time_service()
            events = await list_events(start=validated.start, end=validated.end, query=validated.query, db=self.db)
            events_dicts = []
            if events:
                formatted_list = []
                for ev in events:
                    local_start = ts.from_utc(ev.start_at)
                    local_end = ts.from_utc(ev.end_at)
                    time_str = local_start.strftime("%I:%M %p").lstrip("0")
                    formatted_list.append(f"{ev.title} at {time_str}")
                    ev_dict = ev.model_dump(mode="json")
                    ev_dict["start_at_local"] = local_start.strftime("%Y-%m-%d %I:%M %p").replace(" 0", " ")
                    ev_dict["end_at_local"] = local_end.strftime("%Y-%m-%d %I:%M %p").replace(" 0", " ")
                    ev_dict["timezone"] = str(ts.user_timezone)
                    events_dicts.append(ev_dict)
                summary = ", ".join(formatted_list)
                event_word = "event" if len(events) == 1 else "events"
                msg = f"You have {len(events)} {event_word} scheduled: {summary}."
            else:
                summary = "No events scheduled."
                day_word = start.strip().lower() if isinstance(start, str) and start.strip().lower() in {"today", "tomorrow"} else "that time"
                msg = f"You don't have any events scheduled for {day_word}."

            return ToolResult(
                status="success",
                data={
                    "events": events_dicts,
                    "count": len(events),
                    "summary": summary,
                    "message": msg,
                },
            )
        except Exception as exc:
            logger.error("Error listing calendar events", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
