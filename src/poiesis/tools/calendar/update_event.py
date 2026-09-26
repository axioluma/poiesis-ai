"""
Calendar event update tool for Organizer agent (TASK-033).
Updates event title, timing, description, or location in SQLite.
"""
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Union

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
        if start_at:
            parsed_start = parse_datetime_or_relative(start_at)
            if parsed_start:
                new_start = parsed_start.isoformat()

        new_end = existing["end_at"]
        if end_at:
            parsed_end = parse_datetime_or_relative(end_at)
            if parsed_end:
                new_end = parsed_end.isoformat()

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
        **kwargs: Any,
    ) -> ToolResult:
        try:
            event = await update_event(
                event_id=event_id,
                title_query=title_query,
                title=title,
                start_at=start_at,
                end_at=end_at,
                description=description,
                location=location,
                is_all_day=is_all_day,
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
