"""
Routine deletion tool for Organizer agent (TASK-032).
Removes a routine and cancels its associated scheduler job.
"""
from typing import Any, Dict, Optional

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.observability.logging import get_logger
from poiesis.tools.routines.common import RoutineNotFoundError, get_db, resolve_routine_by_id_or_title

logger = get_logger("tools.routines.delete")


async def delete_routine(
    routine_id: Optional[str] = None,
    title: Optional[str] = None,
    db: Optional[Database] = None,
) -> None:
    """Delete a routine and cancel its scheduler job in SQLite."""
    active_db = await get_db(db)

    async with active_db.transaction() as conn:
        existing = await resolve_routine_by_id_or_title(conn, routine_id=routine_id, title=title)
        if not existing:
            raise RoutineNotFoundError(f"Routine not found to delete (id='{routine_id}', title='{title}').")

        target_id = existing["id"]
        # Delete from routines
        await conn.execute("DELETE FROM routines WHERE id = ?;", (target_id,))
        # Cancel scheduler job
        await conn.execute("DELETE FROM scheduler_jobs WHERE entity_id = ? AND job_type = 'routine';", (target_id,))

    logger.info("Routine deleted", routine_id=target_id, title=existing["title"])


class DeleteRoutineTool(BaseTool):
    """Tier 3 tool for deleting a routine."""
    name: str = "delete_routine"
    description: str = "Delete a recurring routine and remove its scheduled runs."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.HIGH

    schema: ToolSchema = ToolSchema(
        name="delete_routine",
        description="Delete a recurring routine and remove its scheduled runs.",
        parameters={
            "type": "object",
            "properties": {
                "routine_id": {"type": "string", "description": "The unique ID of the routine to delete."},
                "title": {"type": "string", "description": "Search routine by title to delete."},
            },
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(
        self,
        routine_id: Optional[str] = None,
        title: Optional[str] = None,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            await delete_routine(routine_id=routine_id, title=title, db=self.db)
            return ToolResult(
                status="success",
                data={
                    "routine_id": routine_id,
                    "title": title,
                    "message": "Routine deleted successfully.",
                },
            )
        except Exception as exc:
            logger.error("Error deleting routine", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
