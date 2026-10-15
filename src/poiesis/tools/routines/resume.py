"""
Routine resume tool for Organizer agent (TASK-032).
Re-activates a paused routine and reschedules its next run.
"""
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field, AliasChoices

from poiesis.core.time_service import get_time_service
from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.models import RoutineModel
from poiesis.observability.logging import get_logger
from poiesis.tools.routines.common import (
    RoutineNotFoundError,
    compute_next_run,
    get_db,
    resolve_routine_by_id_or_title,
    sync_routine_scheduler_job,
)

logger = get_logger("tools.routines.resume")


class ResumeRoutineInput(BaseModel):
    routine_id: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("routine_id", "id"),
        description="The unique ID of the routine to resume.",
    )
    title: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("title", "title_query", "name", "routine_name", "query"),
        description="Search routine by title to resume.",
    )


async def resume_routine(
    routine_id: Optional[str] = None,
    title: Optional[str] = None,
    title_query: Optional[str] = None,
    db: Optional[Database] = None,
) -> RoutineModel:
    """Re-activate a paused routine and reschedule its next run."""
    active_db = await get_db(db)

    search_title = (title_query or title or "").strip() or None
    clean_id = routine_id.strip() if routine_id and routine_id.strip() and routine_id.strip().lower() != "none" else None

    async with active_db.transaction() as conn:
        existing = await resolve_routine_by_id_or_title(conn, routine_id=clean_id, title=search_title)
        if not existing:
            raise RoutineNotFoundError(f"Routine not found to resume (id='{routine_id}', title='{search_title}').")

        target_id = existing["id"]
        now = datetime.now(timezone.utc)
        next_run = compute_next_run(existing["recurrence_rule"], from_dt=now)

        query = """
            UPDATE routines
            SET is_active = 1, next_run_at = ?, updated_at = ?
            WHERE id = ?;
        """
        await conn.execute(query, (next_run.isoformat(), now.isoformat(), target_id))

        # Re-activate scheduler job
        await sync_routine_scheduler_job(conn, routine_id=target_id, next_run_at=next_run, status="active")

        cursor = await conn.execute("SELECT * FROM routines WHERE id = ?;", (target_id,))
        row = await cursor.fetchone()
        resumed_model = RoutineModel.from_row(dict(row))

    logger.info("Routine resumed", routine_id=target_id, title=resumed_model.title, next_run=resumed_model.next_run_at)
    return resumed_model


class ResumeRoutineTool(BaseTool):
    """Tier 2 tool for resuming a paused routine."""
    name: str = "resume_routine"
    description: str = "Resume a paused recurring routine by ID or title search."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.MEDIUM

    schema: ToolSchema = ToolSchema(
        name="resume_routine",
        description="Resume a paused recurring routine by ID or title search.",
        parameters={
            "type": "object",
            "properties": {
                "routine_id": {"type": "string", "description": "The unique ID of the routine to resume."},
                "title": {"type": "string", "description": "Search routine by title to resume."},
                "title_query": {"type": "string", "description": "Alternative title query parameter to resume."},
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
            validated = ResumeRoutineInput.model_validate(raw_payload)

            clean_id = validated.routine_id.strip() if validated.routine_id and validated.routine_id.strip() and validated.routine_id.strip().lower() != "none" else None
            search_title = validated.title

            routine = await resume_routine(routine_id=clean_id, title=search_title, title_query=search_title, db=self.db)
            ts = get_time_service()
            next_str = ts.from_utc(routine.next_run_at).strftime("%A, %b %d at %I:%M %p").replace(" 0", " ") if routine.next_run_at else "scheduled"
            spoken = f"Resumed your {routine.title} routine."
            return ToolResult(
                status="success",
                data={
                    "routine": routine.model_dump(mode="json"),
                    "id": routine.id,
                    "title": routine.title,
                    "is_active": True,
                    "next_run_at": routine.next_run_at.isoformat() if routine.next_run_at else None,
                    "message": f"Routine '{routine.title}' has been resumed (next run: {next_str}).",
                    "spoken_message": spoken,
                },
            )
        except Exception as exc:
            logger.error("Error resuming routine", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
