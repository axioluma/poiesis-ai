"""
Reminder deletion and cancellation tool for Organizer agent (TASK-034).
Deletes reminder and cancels associated scheduler alert jobs.
"""
from typing import Any, Dict, Optional

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.observability.logging import get_logger
from poiesis.tools.reminders.common import (
    ReminderNotFoundError,
    cancel_reminder_scheduler_job,
    get_db,
    resolve_reminder_by_id_or_title,
)

logger = get_logger("tools.reminders.delete")


async def delete_reminder(
    reminder_id: Optional[str] = None,
    title: Optional[str] = None,
    db: Optional[Database] = None,
) -> None:
    """Delete a reminder from SQLite and cancel its scheduler job."""
    active_db = await get_db(db)

    async with active_db.transaction() as conn:
        existing = await resolve_reminder_by_id_or_title(conn, reminder_id=reminder_id, title=title)
        if not existing:
            raise ReminderNotFoundError(f"Reminder not found to delete (id='{reminder_id}', title='{title}').")

        target_id = existing["id"]
        # Delete from reminders
        await conn.execute("DELETE FROM reminders WHERE id = ?;", (target_id,))
        # Cancel scheduler job
        await cancel_reminder_scheduler_job(conn, reminder_id=target_id)

    logger.info("Reminder deleted and cancelled", reminder_id=target_id, title=existing["title"])


class DeleteReminderTool(BaseTool):
    """Tier 3 tool for deleting and cancelling a reminder."""
    name: str = "delete_reminder"
    description: str = "Delete or cancel a reminder and remove its scheduled alerts."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.HIGH

    schema: ToolSchema = ToolSchema(
        name="delete_reminder",
        description="Delete or cancel a reminder and remove its scheduled alerts.",
        parameters={
            "type": "object",
            "properties": {
                "reminder_id": {"type": "string", "description": "The unique ID of the reminder to cancel/delete."},
                "title": {"type": "string", "description": "Search reminder by title to cancel/delete (e.g. 'medicine')."},
            },
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(
        self,
        reminder_id: Optional[str] = None,
        title: Optional[str] = None,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            await delete_reminder(reminder_id=reminder_id, title=title, db=self.db)
            return ToolResult(
                status="success",
                data={
                    "reminder_id": reminder_id,
                    "title": title,
                    "message": "Reminder cancelled and deleted successfully.",
                },
            )
        except Exception as exc:
            logger.error("Error deleting reminder", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
