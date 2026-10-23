"""
Routine creation tool for Organizer agent (TASK-032).
Parses recurrence rules (RRULE), computes next run times, and schedules recurring jobs.
"""
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from uuid import uuid4
from pydantic import BaseModel, Field, AliasChoices, model_validator

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.models import RoutineModel
from poiesis.observability.logging import get_logger
from poiesis.tools.routines.common import (
    InvalidRoutineError,
    compute_next_run,
    get_db,
    parse_recurrence_rule,
    sync_routine_scheduler_job,
)

logger = get_logger("tools.routines.create")


class CreateRoutineInput(BaseModel):
    title: str = Field(
        min_length=1,
        validation_alias=AliasChoices("title", "name", "routine_name"),
        description="Title of the recurring routine.",
    )
    description: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("description", "notes", "details"),
        description="Optional details about the routine.",
    )
    recurrence_rule: str = Field(
        default="FREQ=DAILY;BYHOUR=7;BYMINUTE=0",
        validation_alias=AliasChoices("recurrence_rule", "rrule", "frequency", "schedule", "repeat"),
        description="Recurrence rule (e.g. 'FREQ=DAILY;BYHOUR=7', 'daily at 7 AM', 'weekdays at 8 AM').",
    )
    time: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("time", "at", "start_time"),
        description="Optional time of day, e.g. '7 AM', '18:00'.",
    )

    @model_validator(mode="after")
    def combine_time_and_frequency(self) -> "CreateRoutineInput":
        if self.time and self.time not in self.recurrence_rule:
            if self.recurrence_rule == "FREQ=DAILY;BYHOUR=7;BYMINUTE=0":
                self.recurrence_rule = f"daily at {self.time}"
            else:
                self.recurrence_rule = f"{self.recurrence_rule} at {self.time}"
        return self


async def create_routine(
    title: str,
    description: Optional[str] = None,
    recurrence_rule: str = "FREQ=DAILY;BYHOUR=7;BYMINUTE=0",
    db: Optional[Database] = None,
) -> RoutineModel:
    """Create a new routine and register it in SQLite routines and scheduler_jobs."""
    if not title or not title.strip():
        raise InvalidRoutineError("Routine title cannot be empty.")

    rrule = parse_recurrence_rule(recurrence_rule)
    now = datetime.now(timezone.utc)
    next_run = compute_next_run(rrule, from_dt=now)
    routine_id = str(uuid4())

    routine = RoutineModel(
        id=routine_id,
        title=title.strip(),
        description=description.strip() if description else None,
        recurrence_rule=rrule,
        next_run_at=next_run,
        is_active=True,
        created_at=now,
        updated_at=now,
    )

    active_db = await get_db(db)
    rec = routine.to_record()

    query = """
        INSERT INTO routines (id, title, description, recurrence_rule, next_run_at, is_active, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?);
    """
    params = (
        rec["id"],
        rec["title"],
        rec["description"],
        rec["recurrence_rule"],
        rec["next_run_at"],
        rec["is_active"],
        rec["created_at"],
        rec["updated_at"],
    )

    async with active_db.transaction() as conn:
        await conn.execute(query, params)
        await sync_routine_scheduler_job(conn, routine_id=routine.id, next_run_at=next_run, status="active")

    logger.info("Routine created successfully", routine_id=routine.id, title=routine.title, rrule=routine.recurrence_rule)
    return routine


class CreateRoutineTool(BaseTool):
    """Tier 2 tool for creating a recurring routine."""
    name: str = "create_routine"
    description: str = "Create a recurring routine or habit with a title and recurrence rule."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.MEDIUM

    schema: ToolSchema = ToolSchema(
        name="create_routine",
        description="Create a recurring routine or habit with a title and recurrence rule.",
        parameters={
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Title of the routine (e.g. 'Daily exercise', 'Morning meditation')."},
                "description": {"type": "string", "description": "Optional notes or instructions."},
                "time": {"type": "string", "description": "Time of day (e.g. '18:00', '6 PM', '7 AM')."},
                "frequency": {"type": "string", "description": "Frequency of repetition (e.g. 'daily', 'weekdays', 'weekly')."},
                "recurrence_rule": {
                    "type": "string",
                    "description": "Recurrence rule in RRULE format or natural language (e.g. 'FREQ=DAILY;BYHOUR=7', 'daily at 7 AM').",
                },
            },
            "required": ["title"],
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(
        self,
        title: Optional[str] = None,
        description: Optional[str] = None,
        recurrence_rule: Optional[str] = None,
        time: Optional[str] = None,
        frequency: Optional[str] = None,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            raw_payload = dict(kwargs)
            if title is not None:
                raw_payload["title"] = title
            if description is not None:
                raw_payload["description"] = description
            if recurrence_rule is not None:
                raw_payload["recurrence_rule"] = recurrence_rule
            if time is not None:
                raw_payload["time"] = time
            if frequency is not None:
                raw_payload["frequency"] = frequency
            validated = CreateRoutineInput.model_validate(raw_payload)
            routine = await create_routine(
                title=validated.title,
                description=validated.description,
                recurrence_rule=validated.recurrence_rule,
                db=self.db,
            )
            return ToolResult(
                status="success",
                data={
                    "routine": routine.model_dump(mode="json"),
                    "id": routine.id,
                    "title": routine.title,
                    "recurrence_rule": routine.recurrence_rule,
                    "next_run_at": routine.next_run_at.isoformat() if routine.next_run_at else None,
                    "message": f"Routine '{routine.title}' created ({routine.recurrence_rule}).",
                },
            )
        except Exception as exc:
            logger.error("Error creating routine", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
