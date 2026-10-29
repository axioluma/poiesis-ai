"""
Reminder creation tool for Organizer agent (TASK-034).
Creates single or recurring reminders, persists to SQLite, and schedules alerts in scheduler_jobs.
"""
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Union
from uuid import uuid4
from pydantic import AliasChoices, BaseModel, Field

from poiesis.core.time_service import get_time_service
from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.models import ReminderModel
from poiesis.observability.logging import get_logger
from poiesis.tools.reminders.common import (
    InvalidReminderError,
    get_db,
    parse_remind_time,
    sync_reminder_scheduler_job,
)

logger = get_logger("tools.reminders.create")


class CreateReminderInput(BaseModel):
    title: str = Field(
        min_length=1,
        description="What to be reminded about.",
        validation_alias=AliasChoices("title", "name", "message", "content", "text"),
    )
    remind_at: Optional[str] = Field(
        default=None,
        description="When to fire the reminder (e.g. '8 PM', 'tomorrow at 9 AM', 'every Monday at 9 AM').",
        validation_alias=AliasChoices("remind_at", "time", "at", "due_at", "remind_time", "when"),
    )
    in_minutes: Optional[Union[int, float, str]] = Field(
        default=None,
        description="Relative delay in minutes.",
        validation_alias=AliasChoices("in_minutes", "delay_minutes", "delay", "minutes"),
    )
    is_recurring: bool = Field(
        default=False,
        description="Whether this reminder repeats periodically.",
        validation_alias=AliasChoices("is_recurring", "recurring", "repeat"),
    )
    recurrence_rule: Optional[str] = Field(
        default=None,
        description="Optional recurrence rule (e.g. 'FREQ=WEEKLY;BYDAY=MO').",
        validation_alias=AliasChoices("recurrence_rule", "rrule", "frequency"),
    )


async def create_reminder(
    title: str,
    remind_at: Union[str, datetime],
    is_recurring: bool = False,
    recurrence_rule: Optional[str] = None,
    db: Optional[Database] = None,
) -> ReminderModel:
    """Create a new reminder and register it in SQLite and scheduler_jobs."""
    if not title or not title.strip():
        raise InvalidReminderError("Reminder title cannot be empty.")

    remind_dt = parse_remind_time(remind_at)
    if not remind_dt:
        raise InvalidReminderError(f"Could not parse reminder time from: {remind_at}")

    # Detect recurrence from text if not explicitly flagged
    recurring_flag = is_recurring
    lower_input = (f"{title} {remind_at}").lower()
    rrule_val = recurrence_rule
    if not recurring_flag and ("every " in lower_input or "daily" in lower_input or "weekly" in lower_input):
        recurring_flag = True
        if "every monday" in lower_input:
            rrule_val = rrule_val or "FREQ=WEEKLY;BYDAY=MO"
        elif "every day" in lower_input or "daily" in lower_input:
            rrule_val = rrule_val or "FREQ=DAILY"

    reminder_id = str(uuid4())
    now = datetime.now(timezone.utc)

    reminder = ReminderModel(
        id=reminder_id,
        title=title.strip(),
        remind_at=remind_dt,
        is_recurring=recurring_flag,
        recurrence_rule=rrule_val,
        is_done=False,
        created_at=now,
    )

    active_db = await get_db(db)
    rec = reminder.to_record()

    query = """
        INSERT INTO reminders (id, title, remind_at, is_recurring, recurrence_rule, is_done, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?);
    """
    params = (
        rec["id"],
        rec["title"],
        rec["remind_at"],
        rec["is_recurring"],
        rec["recurrence_rule"],
        rec["is_done"],
        rec["created_at"],
    )

    async with active_db.transaction() as conn:
        # Supersede / expire any past stale reminders with the same title so duplicate records do not linger
        now_iso = datetime.now(timezone.utc).isoformat()
        await conn.execute(
            "UPDATE reminders SET is_done = 1 WHERE is_done = 0 AND is_recurring = 0 AND LOWER(title) = LOWER(?) AND datetime(remind_at) <= datetime(?);",
            (reminder.title, now_iso),
        )
        await conn.execute(query, params)
        await sync_reminder_scheduler_job(
            conn,
            reminder_id=reminder.id,
            trigger_at=reminder.remind_at,
            is_recurring=reminder.is_recurring,
            status="active",
        )

    logger.info("Reminder created successfully", reminder_id=reminder.id, title=reminder.title, remind_at=reminder.remind_at)
    return reminder


class CreateReminderTool(BaseTool):
    """Tier 2 tool for creating reminders."""
    name: str = "create_reminder"
    description: str = "Create a single or recurring reminder with a title and target time."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.MEDIUM

    schema: ToolSchema = ToolSchema(
        name="create_reminder",
        description="Create a single or recurring reminder with a title and target time.",
        parameters={
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "What to be reminded about (e.g. 'Take my medicine')."},
                "remind_at": {
                    "type": "string",
                    "description": "When to alert (e.g. '8 PM', 'tomorrow at 9 AM', 'every Monday at 9 AM').",
                },
                "in_minutes": {
                    "type": "integer",
                    "description": "Relative delay in minutes from now (e.g. 10, 30, 45).",
                },
                "is_recurring": {"type": "boolean", "description": "Set to true if reminder repeats."},
                "recurrence_rule": {"type": "string", "description": "Optional recurrence rule (e.g. 'FREQ=WEEKLY;BYDAY=MO')."},
            },
            "required": ["title"],
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(
        self,
        title: Optional[str] = None,
        remind_at: Optional[str] = None,
        in_minutes: Optional[Union[int, float, str]] = None,
        is_recurring: bool = False,
        recurrence_rule: Optional[str] = None,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            raw_payload: Dict[str, Any] = dict(kwargs)
            if title is not None:
                raw_payload["title"] = title
            if remind_at is not None:
                raw_payload["remind_at"] = remind_at
            if in_minutes is not None:
                raw_payload["in_minutes"] = in_minutes
            if is_recurring:
                raw_payload["is_recurring"] = is_recurring
            if recurrence_rule is not None:
                raw_payload["recurrence_rule"] = recurrence_rule

            validated = CreateReminderInput.model_validate(raw_payload)
            target_time = validated.remind_at
            if not target_time and validated.in_minutes:
                target_time = f"in {validated.in_minutes} minutes"
            if not target_time:
                target_time = "in 10 minutes"

            reminder = await create_reminder(
                title=validated.title,
                remind_at=target_time,
                is_recurring=validated.is_recurring,
                recurrence_rule=validated.recurrence_rule,
                db=self.db,
            )
            time_svc = get_time_service()
            local_dt = time_svc.from_utc(reminder.remind_at)
            time_str = local_dt.strftime("%A, %b %d at %I:%M %p").replace(" 0", " ")
            rec_str = " (repeating)" if reminder.is_recurring else ""
            return ToolResult(
                status="success",
                data={
                    "reminder": reminder.model_dump(mode="json"),
                    "id": reminder.id,
                    "title": reminder.title,
                    "remind_at": reminder.remind_at.isoformat(),
                    "is_recurring": reminder.is_recurring,
                    "message": f"Reminder set for '{reminder.title}' at {time_str}{rec_str}.",
                },
            )
        except Exception as exc:
            logger.error("Error creating reminder", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
