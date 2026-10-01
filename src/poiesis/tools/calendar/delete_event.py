"""
Calendar event deletion tool for Organizer agent (TASK-033).
Removes an event from SQLite by ID or title search.
"""
from typing import Any, Dict, Optional

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.observability.logging import get_logger
from poiesis.tools.calendar.common import (
    EventNotFoundError,
    cancel_event_scheduler_job,
    get_db,
    resolve_event_by_id_or_title,
)

logger = get_logger("tools.calendar.delete")


async def delete_event(
    event_id: Optional[str] = None,
    title: Optional[str] = None,
    db: Optional[Database] = None,
) -> None:
    """Delete a calendar event from SQLite."""
    active_db = await get_db(db)

    async with active_db.transaction() as conn:
        existing = await resolve_event_by_id_or_title(conn, event_id=event_id, title=title)
        if not existing:
            raise EventNotFoundError(f"Event not found to delete (id='{event_id}', title='{title}').")

        target_id = existing["id"]
        await conn.execute("DELETE FROM calendar_events WHERE id = ?;", (target_id,))
        await cancel_event_scheduler_job(conn, event_id=target_id)

    logger.info("Calendar event deleted", event_id=target_id, title=existing["title"])


class DeleteEventTool(BaseTool):
    """Tier 3 tool for deleting a calendar event."""
    name: str = "delete_event"
    description: str = "Delete a calendar event by ID or title search."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.HIGH

    schema: ToolSchema = ToolSchema(
        name="delete_event",
        description="Delete a calendar event by ID or title search.",
        parameters={
            "type": "object",
            "properties": {
                "event_id": {"type": "string", "description": "The unique ID of the event to delete."},
                "title": {"type": "string", "description": "Search event by title to delete."},
            },
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(
        self,
        event_id: Optional[str] = None,
        title: Optional[str] = None,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            await delete_event(event_id=event_id, title=title, db=self.db)
            return ToolResult(
                status="success",
                data={
                    "event_id": event_id,
                    "title": title,
                    "message": "Event deleted successfully.",
                },
            )
        except Exception as exc:
            logger.error("Error deleting calendar event", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
