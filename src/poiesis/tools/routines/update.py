"""
Routine update tool for Organizer agent (TASK-032).
Updates routine title, description, recurrence rule, or active status.
"""
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field, AliasChoices, model_validator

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


class UpdateRoutineInput(BaseModel):
    routine_id: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("routine_id", "id"),
        description="The unique ID of the routine to update.",
    )
    title_query: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("title_query", "query", "search", "routine_name", "routine"),
        description="Search routine by title if ID is not known.",
    )
    title: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("title", "new_title", "name"),
        description="New title for the routine.",
    )
    description: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("description", "notes", "details"),
        description="New description or notes.",
    )
    recurrence_rule: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("recurrence_rule", "rrule", "frequency", "schedule", "repeat"),
        description="New recurrence rule (RRULE or natural language).",
    )
    time: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("time", "at", "start_time"),
        description="New time of day, e.g. '8 AM'.",
    )
    is_active: Optional[bool] = Field(
        None,
        validation_alias=AliasChoices("is_active", "active", "enabled"),
        description="Set active status (true/false).",
    )

    @model_validator(mode="after")
    def combine_time_and_recurrence(self) -> "UpdateRoutineInput":
        if self.time:
            if self.recurrence_rule:
                if self.time not in self.recurrence_rule:
                    self.recurrence_rule = f"{self.recurrence_rule} at {self.time}"
            else:
                self.recurrence_rule = f"daily at {self.time}"
        return self


async def update_routine(
    routine_id: Optional[str] = None,
    title_query: Optional[str] = None,
    title: Optional[str] = None,
    description: Optional[str] = None,
    recurrence_rule: Optional[str] = None,
    is_active: Optional[bool] = None,
    db: Optional[Database] = None,
    **kwargs: Any,
) -> RoutineModel:
    """Update fields on an existing routine and sync scheduler job."""
    active_db = await get_db(db)

    clean_id = routine_id.strip() if routine_id and routine_id.strip() and routine_id.strip().lower() != "none" else None
    search_query = (title_query or "").strip() or None

    async with active_db.transaction() as conn:
        existing = None
        if clean_id or search_query:
            existing = await resolve_routine_by_id_or_title(conn, routine_id=clean_id, title=search_query)
        elif title:
            # If only title is provided without title_query, try finding routine by title first
            existing = await resolve_routine_by_id_or_title(conn, routine_id=None, title=title)
            if existing and not kwargs.get("new_title"):
                # Title was used as the lookup phrase; preserve existing title unless new_title was specified
                title = None

        if not existing:
            err_target = search_query or title or clean_id
            raise RoutineNotFoundError(f"Routine not found (id='{routine_id}', search='{err_target}').")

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
                "time": {"type": "string", "description": "New time of day for the routine (e.g. '19:00', '7 PM')."},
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
        time: Optional[str] = None,
        is_active: Optional[bool] = None,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            raw_payload = dict(kwargs)
            if routine_id is not None:
                raw_payload["routine_id"] = routine_id
            if title_query is not None:
                raw_payload["title_query"] = title_query
            if title is not None:
                raw_payload["title"] = title
            if description is not None:
                raw_payload["description"] = description
            if recurrence_rule is not None:
                raw_payload["recurrence_rule"] = recurrence_rule
            if time is not None:
                raw_payload["time"] = time
            if is_active is not None:
                raw_payload["is_active"] = is_active
            validated = UpdateRoutineInput.model_validate(raw_payload)

            clean_id = validated.routine_id.strip() if validated.routine_id and validated.routine_id.strip() and validated.routine_id.strip().lower() != "none" else None
            search_query = validated.title_query

            routine = await update_routine(
                routine_id=clean_id,
                title_query=search_query,
                title=validated.title,
                description=validated.description,
                recurrence_rule=validated.recurrence_rule,
                is_active=validated.is_active,
                db=self.db,
                **kwargs,
            )
            spoken = f"Updated your {routine.title} routine to {validated.time}." if validated.time else f"Updated your {routine.title} routine."
            return ToolResult(
                status="success",
                data={
                    "routine": routine.model_dump(mode="json"),
                    "id": routine.id,
                    "title": routine.title,
                    "message": f"Routine '{routine.title}' updated successfully.",
                    "spoken_message": spoken,
                },
            )
        except Exception as exc:
            logger.error("Error updating routine", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
