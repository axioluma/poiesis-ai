"""
Calendar event update tool for Organizer agent (TASK-033).
Updates event title, timing, description, or location in SQLite.
"""
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Union

from pydantic import AliasChoices, BaseModel, Field

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.models import CalendarEventModel
from poiesis.observability.logging import get_logger
from poiesis.tools.calendar.common import (
    EventNotFoundError,
    get_db,
    parse_datetime_or_relative,
    resolve_event_by_id_or_title,
)

logger = get_logger("tools.calendar.update")


class UpdateEventInput(BaseModel):
    event_id: Optional[str] = Field(
        default=None,
        description="The unique ID of the event to update.",
        validation_alias=AliasChoices("event_id", "id"),
    )
    title_query: Optional[str] = Field(
        default=None,
        description="Search event by title if ID is unknown.",
        validation_alias=AliasChoices("title_query", "title", "query", "event_name", "name", "event"),
    )
    title: Optional[str] = Field(
        default=None,
        description="New title for the event.",
        validation_alias=AliasChoices("new_title", "title", "name"),
    )
    start_at: Optional[str] = Field(
        default=None,
        description="New start time.",
        validation_alias=AliasChoices("start_at", "start_time", "start_date", "time", "start", "at", "new_time", "date"),
    )
    end_at: Optional[str] = Field(
        default=None,
        description="New end time.",
        validation_alias=AliasChoices("end_at", "end_time", "end_date", "end", "new_end"),
    )
    description: Optional[str] = Field(
        default=None,
        description="New description or notes.",
        validation_alias=AliasChoices("description", "notes", "agenda"),
    )
    location: Optional[str] = Field(
        default=None,
        description="New location.",
        validation_alias=AliasChoices("location", "place", "where"),
    )
    is_all_day: Optional[bool] = Field(
        default=None,
        description="Whether event is full day.",
        validation_alias=AliasChoices("is_all_day", "all_day"),
    )


async def update_event(
    event_id: Optional[str] = None,
    title_query: Optional[str] = None,
    title: Optional[str] = None,
    start_at: Optional[Union[str, datetime]] = None,
    end_at: Optional[Union[str, datetime]] = None,
    description: Optional[str] = None,
    location: Optional[str] = None,
    is_all_day: Optional[bool] = None,
    db: Optional[Database] = None,
) -> CalendarEventModel:
    """Update an existing calendar event in SQLite."""
    active_db = await get_db(db)

    async with active_db.transaction() as conn:
        existing = await resolve_event_by_id_or_title(conn, event_id=event_id, title=title_query)
        if not existing:
            raise EventNotFoundError(f"Event not found (id='{event_id}', search='{title_query}').")

        target_id = existing["id"]
        now = datetime.now(timezone.utc)

        new_title = title.strip() if title and title.strip() else existing["title"]
        new_desc = description.strip() if description is not None else existing.get("description")
        new_loc = location.strip() if location is not None else existing.get("location")
        new_all_day = 1 if (is_all_day if is_all_day is not None else existing.get("is_all_day")) else 0

        new_start = existing["start_at"]
        parsed_start = None
        if start_at:
            parsed_start = parse_datetime_or_relative(start_at)
            if parsed_start:
                new_start = parsed_start.isoformat()

        new_end = existing["end_at"]
        if end_at:
            parsed_end = parse_datetime_or_relative(end_at)
            if parsed_end:
                new_end = parsed_end.isoformat()
        elif start_at and parsed_start:
            # Preserve original duration if end_at was not explicitly specified
            try:
                old_start_dt = datetime.fromisoformat(existing["start_at"].replace("Z", "+00:00"))
                old_end_dt = datetime.fromisoformat(existing["end_at"].replace("Z", "+00:00"))
                dur = old_end_dt - old_start_dt
                if dur.total_seconds() > 0:
                    new_end = (parsed_start + dur).isoformat()
                else:
                    new_end = (parsed_start + timedelta(hours=1)).isoformat()
            except Exception:
                new_end = (parsed_start + timedelta(hours=1)).isoformat()

        query = """
            UPDATE calendar_events
            SET title = ?, start_at = ?, end_at = ?, description = ?, location = ?, is_all_day = ?, updated_at = ?
            WHERE id = ?;
        """
        params = (
            new_title,
            new_start,
            new_end,
            new_desc,
            new_loc,
            new_all_day,
            now.isoformat(),
            target_id,
        )
        await conn.execute(query, params)

        cursor = await conn.execute("SELECT * FROM calendar_events WHERE id = ?;", (target_id,))
        row = await cursor.fetchone()
        updated_model = CalendarEventModel.from_row(dict(row))

    logger.info("Calendar event updated", event_id=target_id, title=updated_model.title)
    return updated_model


class UpdateEventTool(BaseTool):
    """Tier 2 tool for updating calendar events."""
    name: str = "update_event"
    description: str = "Update an existing calendar event's title, time, location, or notes."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.MEDIUM

    schema: ToolSchema = ToolSchema(
        name="update_event",
        description="Update an existing calendar event's title, time, location, or notes.",
        parameters={
            "type": "object",
            "properties": {
                "event_id": {"type": "string", "description": "The unique ID of the event to update."},
                "title_query": {"type": "string", "description": "Search event by title if ID is unknown."},
                "title": {"type": "string", "description": "New title for the event."},
                "start_at": {"type": "string", "description": "New start time."},
                "start_time": {"type": "string", "description": "New start time (alias for start_at)."},
                "end_at": {"type": "string", "description": "New end time."},
                "description": {"type": "string", "description": "New description or notes."},
                "location": {"type": "string", "description": "New location."},
            },
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(
        self,
        event_id: Optional[str] = None,
        title_query: Optional[str] = None,
        title: Optional[str] = None,
        start_at: Optional[str] = None,
        end_at: Optional[str] = None,
        description: Optional[str] = None,
        location: Optional[str] = None,
        is_all_day: Optional[bool] = None,
        start_time: Optional[str] = None,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            raw_payload: Dict[str, Any] = dict(kwargs)
            if event_id is not None:
                raw_payload["event_id"] = event_id
            if title_query is not None:
                raw_payload["title_query"] = title_query
            if title is not None:
                raw_payload["title"] = title
            if start_at is not None:
                raw_payload["start_at"] = start_at
            elif start_time is not None:
                raw_payload["start_at"] = start_time
            if end_at is not None:
                raw_payload["end_at"] = end_at
            if description is not None:
                raw_payload["description"] = description
            if location is not None:
                raw_payload["location"] = location
            if is_all_day is not None:
                raw_payload["is_all_day"] = is_all_day

            validated = UpdateEventInput.model_validate(raw_payload)

            event = await update_event(
                event_id=validated.event_id,
                title_query=validated.title_query,
                title=validated.title,
                start_at=validated.start_at,
                end_at=validated.end_at,
                description=validated.description,
                location=validated.location,
                is_all_day=validated.is_all_day,
                db=self.db,
            )
            return ToolResult(
                status="success",
                data={
                    "event": event.model_dump(mode="json"),
                    "id": event.id,
                    "title": event.title,
                    "message": f"Event '{event.title}' updated successfully.",
                },
            )
        except Exception as exc:
            logger.error("Error updating calendar event", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
