"""
Routine deletion tool for Organizer agent (TASK-032).
Removes a routine and cancels its associated scheduler job.
"""
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field, AliasChoices

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.observability.logging import get_logger
from poiesis.tools.routines.common import RoutineNotFoundError, get_db, resolve_routine_by_id_or_title

logger = get_logger("tools.routines.delete")


class DeleteRoutineInput(BaseModel):
    routine_id: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("routine_id", "id"),
        description="The unique ID of the routine to delete.",
    )
    title: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("title", "title_query", "name", "routine_name", "query"),
        description="Search routine by title to delete.",
    )


async def delete_routine(
    routine_id: Optional[str] = None,
    title: Optional[str] = None,
    title_query: Optional[str] = None,
    db: Optional[Database] = None,
) -> None:
    """Delete a routine and cancel its scheduler job in SQLite."""
    active_db = await get_db(db)

    search_title = (title_query or title or "").strip() or None
    clean_id = routine_id.strip() if routine_id and routine_id.strip() and routine_id.strip().lower() != "none" else None

    async with active_db.transaction() as conn:
        existing = await resolve_routine_by_id_or_title(conn, routine_id=clean_id, title=search_title)
        if not existing:
            raise RoutineNotFoundError(f"Routine not found to delete (id='{routine_id}', title='{search_title}').")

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
                "routine_id": {"type": "string", "description": "The unique ID of the routine to delete if known. Do NOT guess an ID; leave null if unknown."},
                "title": {"type": "string", "description": "Search routine by title to delete (e.g. 'cycling', 'morning workout')."},
                "title_query": {"type": "string", "description": "Alternative search query parameter for routine title."},
            },
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(
        self,
        routine_id: Optional[str] = None,
        title: Optional[str] = None,
        title_query: Optional[str] = None,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            raw_payload = dict(kwargs)
            if routine_id is not None:
                raw_payload["routine_id"] = routine_id
            if title is not None:
                raw_payload["title"] = title
            if title_query is not None:
                raw_payload["title_query"] = title_query
            validated = DeleteRoutineInput.model_validate(raw_payload)

            clean_id = validated.routine_id.strip() if validated.routine_id and validated.routine_id.strip() and validated.routine_id.strip().lower() != "none" else None
            search_title = validated.title

            await delete_routine(routine_id=clean_id, title=search_title, title_query=search_title, db=self.db)
            spoken = f"Removed {search_title or 'routine'} from your routines."
            return ToolResult(
                status="success",
                data={
                    "routine_id": clean_id,
                    "title": search_title,
                    "message": "Routine deleted successfully.",
                    "spoken_message": spoken,
                },
            )
        except Exception as exc:
            logger.error("Error deleting routine", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
