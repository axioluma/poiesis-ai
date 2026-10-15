"""
Routine pause tool for Organizer agent (TASK-032).
Sets is_active=False on routine and marks scheduler job as paused.
"""
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field, AliasChoices

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.models import RoutineModel
from poiesis.observability.logging import get_logger
from poiesis.tools.routines.common import (
    RoutineNotFoundError,
    get_db,
    resolve_routine_by_id_or_title,
    sync_routine_scheduler_job,
)

logger = get_logger("tools.routines.pause")


class PauseRoutineInput(BaseModel):
    routine_id: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("routine_id", "id"),
        description="The unique ID of the routine to pause.",
    )
    title: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("title", "title_query", "name", "routine_name", "query"),
        description="Search routine by title to pause.",
    )


async def pause_routine(
    routine_id: Optional[str] = None,
    title: Optional[str] = None,
    title_query: Optional[str] = None,
    db: Optional[Database] = None,
) -> RoutineModel:
    """Pause a routine and set scheduler job to paused."""
    active_db = await get_db(db)

    search_title = (title_query or title or "").strip() or None
    clean_id = routine_id.strip() if routine_id and routine_id.strip() and routine_id.strip().lower() != "none" else None

    async with active_db.transaction() as conn:
        existing = await resolve_routine_by_id_or_title(conn, routine_id=clean_id, title=search_title)
        if not existing:
            raise RoutineNotFoundError(f"Routine not found to pause (id='{routine_id}', title='{search_title}').")

        target_id = existing["id"]
        now = datetime.now(timezone.utc).isoformat()

        query = "UPDATE routines SET is_active = 0, updated_at = ? WHERE id = ?;"
        await conn.execute(query, (now, target_id))

        # Cancel/pause scheduler job
        await sync_routine_scheduler_job(conn, routine_id=target_id, next_run_at=None, status="paused")

        cursor = await conn.execute("SELECT * FROM routines WHERE id = ?;", (target_id,))
        row = await cursor.fetchone()
        paused_model = RoutineModel.from_row(dict(row))

    logger.info("Routine paused", routine_id=target_id, title=paused_model.title)
    return paused_model


class PauseRoutineTool(BaseTool):
    """Tier 2 tool for pausing a recurring routine."""
    name: str = "pause_routine"
    description: str = "Pause an active recurring routine by ID or title search."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.MEDIUM

    schema: ToolSchema = ToolSchema(
        name="pause_routine",
        description="Pause an active recurring routine by ID or title search.",
        parameters={
            "type": "object",
            "properties": {
                "routine_id": {"type": "string", "description": "The unique ID of the routine to pause."},
                "title": {"type": "string", "description": "Search routine by title to pause."},
                "title_query": {"type": "string", "description": "Alternative title query parameter to pause."},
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
            validated = PauseRoutineInput.model_validate(raw_payload)

            clean_id = validated.routine_id.strip() if validated.routine_id and validated.routine_id.strip() and validated.routine_id.strip().lower() != "none" else None
            search_title = validated.title
            routine = await pause_routine(routine_id=clean_id, title=search_title, title_query=search_title, db=self.db)
            spoken = f"Paused your {routine.title} routine."
            return ToolResult(
                status="success",
                data={
                    "routine": routine.model_dump(mode="json"),
                    "id": routine.id,
                    "title": routine.title,
                    "is_active": False,
                    "message": f"Routine '{routine.title}' has been paused.",
                    "spoken_message": spoken,
                },
            )
        except Exception as exc:
            logger.error("Error pausing routine", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
