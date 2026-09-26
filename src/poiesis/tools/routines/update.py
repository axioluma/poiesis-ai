"""
Routine update tool for Organizer agent (TASK-032).
Updates routine title, description, recurrence rule, or active status.
"""
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.models import RoutineModel
from poiesis.observability.logging import get_logger
from poiesis.tools.routines.common import (
    RoutineNotFoundError,
    compute_next_run,
    get_db,
    parse_recurrence_rule,
    resolve_routine_by_id_or_title,
    sync_routine_scheduler_job,
)

logger = get_logger("tools.routines.update")


async def update_routine(
    routine_id: Optional[str] = None,
    title_query: Optional[str] = None,
    title: Optional[str] = None,
    description: Optional[str] = None,
    recurrence_rule: Optional[str] = None,
    is_active: Optional[bool] = None,
    db: Optional[Database] = None,
) -> RoutineModel:
    """Update fields on an existing routine and sync scheduler job."""
    active_db = await get_db(db)

    async with active_db.transaction() as conn:
        existing = await resolve_routine_by_id_or_title(conn, routine_id=routine_id, title=title_query)
        if not existing:
            raise RoutineNotFoundError(f"Routine not found (id='{routine_id}', search='{title_query}').")

        target_id = existing["id"]
        now = datetime.now(timezone.utc)

        new_title = title.strip() if title and title.strip() else existing["title"]
        new_desc = description.strip() if description is not None else existing.get("description")

        if recurrence_rule is not None:
            new_rrule = parse_recurrence_rule(recurrence_rule)
            new_next_run = compute_next_run(new_rrule, from_dt=now)
        else:
            new_rrule = existing["recurrence_rule"]
            new_next_run = compute_next_run(new_rrule, from_dt=now)

        new_active = is_active if is_active is not None else bool(existing["is_active"])

        query = """
            UPDATE routines
            SET title = ?, description = ?, recurrence_rule = ?, next_run_at = ?, is_active = ?, updated_at = ?
            WHERE id = ?;
        """
        params = (
            new_title,
            new_desc,
            new_rrule,
            new_next_run.isoformat() if new_next_run else None,
            1 if new_active else 0,
            now.isoformat(),
            target_id,
        )
        await conn.execute(query, params)

        # Sync scheduler job
        job_status = "active" if new_active else "paused"
        await sync_routine_scheduler_job(conn, routine_id=target_id, next_run_at=new_next_run, status=job_status)

        cursor = await conn.execute("SELECT * FROM routines WHERE id = ?;", (target_id,))
        row = await cursor.fetchone()
        updated_model = RoutineModel.from_row(dict(row))

    logger.info("Routine updated", routine_id=target_id, title=updated_model.title, active=updated_model.is_active)
    return updated_model


class UpdateRoutineTool(BaseTool):
    """Tier 2 tool for updating an existing routine."""
    name: str = "update_routine"
    description: str = "Update an existing routine's title, description, recurrence rule, or active status."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.MEDIUM

    schema: ToolSchema = ToolSchema(
        name="update_routine",
        description="Update an existing routine's title, description, recurrence rule, or active status.",
        parameters={
            "type": "object",
            "properties": {
                "routine_id": {"type": "string", "description": "The unique ID of the routine to update."},
                "title_query": {"type": "string", "description": "Search routine by title if ID is not known."},
                "title": {"type": "string", "description": "New title for the routine."},
                "description": {"type": "string", "description": "New description or notes."},
                "recurrence_rule": {"type": "string", "description": "New recurrence rule (RRULE or natural language)."},
                "is_active": {"type": "boolean", "description": "Set active status (true/false)."},
            },
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(
        self,
        routine_id: Optional[str] = None,
        title_query: Optional[str] = None,
        title: Optional[str] = None,
        description: Optional[str] = None,
        recurrence_rule: Optional[str] = None,
        is_active: Optional[bool] = None,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            routine = await update_routine(
                routine_id=routine_id,
                title_query=title_query,
                title=title,
                description=description,
                recurrence_rule=recurrence_rule,
                is_active=is_active,
                db=self.db,
            )
            return ToolResult(
                status="success",
                data={
                    "routine": routine.model_dump(mode="json"),
                    "id": routine.id,
                    "title": routine.title,
                    "message": f"Routine '{routine.title}' updated successfully.",
                },
            )
        except Exception as exc:
            logger.error("Error updating routine", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
