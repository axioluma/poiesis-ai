"""
Reminder update tool for Organizer agent (TASK-034).
Updates title, trigger time, recurrence, or completion status.
"""
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Union
from pydantic import AliasChoices, BaseModel, Field

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.models import ReminderModel
from poiesis.observability.logging import get_logger
from poiesis.tools.reminders.common import (
    ReminderNotFoundError,
    get_db,
    parse_remind_time,
    resolve_reminder_by_id_or_title,
    sync_reminder_scheduler_job,
)

logger = get_logger("tools.reminders.update")


class UpdateReminderInput(BaseModel):
    reminder_id: Optional[str] = Field(
        default=None,
        description="The unique ID of the reminder to update.",
        validation_alias=AliasChoices("reminder_id", "id"),
    )
    title_query: Optional[str] = Field(
        default=None,
        description="Search keyword or title if ID is not known.",
        validation_alias=AliasChoices("title_query", "title", "name", "query", "reminder"),
    )
    title: Optional[str] = Field(
        default=None,
        description="New title for the reminder.",
        validation_alias=AliasChoices("new_title", "title", "name"),
    )
    remind_at: Optional[str] = Field(
        default=None,
        description="New alert time.",
        validation_alias=AliasChoices("remind_at", "time", "at", "new_time", "when"),
    )
    delay_minutes: Optional[Union[int, float, str]] = Field(
        default=None,
        description="Postpone or delay minutes.",
        validation_alias=AliasChoices("delay_minutes", "delay", "in_minutes", "postpone_minutes", "postpone_by"),
    )
    is_recurring: Optional[bool] = Field(
        default=None,
        description="Whether reminder repeats.",
        validation_alias=AliasChoices("is_recurring", "recurring"),
    )
    recurrence_rule: Optional[str] = Field(
        default=None,
        description="Optional recurrence rule.",
        validation_alias=AliasChoices("recurrence_rule", "rrule"),
    )
    is_done: Optional[bool] = Field(
        default=None,
        description="Mark reminder as done/dismissed.",
        validation_alias=AliasChoices("is_done", "done", "completed"),
    )


async def update_reminder(
    reminder_id: Optional[str] = None,
    title_query: Optional[str] = None,
    title: Optional[str] = None,
    remind_at: Optional[Union[str, datetime]] = None,
    is_recurring: Optional[bool] = None,
    recurrence_rule: Optional[str] = None,
    is_done: Optional[bool] = None,
    db: Optional[Database] = None,
) -> ReminderModel:
    """Update fields on an existing reminder in SQLite and sync scheduler_jobs."""
    active_db = await get_db(db)

    async with active_db.transaction() as conn:
        existing = await resolve_reminder_by_id_or_title(conn, reminder_id=reminder_id, title=title_query)
        if not existing:
            raise ReminderNotFoundError(f"Reminder not found (id='{reminder_id}', search='{title_query}').")

        target_id = existing["id"]

        new_title = title.strip() if title and title.strip() else existing["title"]
        new_rec = 1 if (is_recurring if is_recurring is not None else existing["is_recurring"]) else 0
        new_rule = recurrence_rule if recurrence_rule is not None else existing.get("recurrence_rule")
        new_done = 1 if (is_done if is_done is not None else existing["is_done"]) else 0

        new_remind_at = existing["remind_at"]
        parsed_dt = None
        if remind_at:
            parsed_dt = parse_remind_time(remind_at)
            if parsed_dt:
                new_remind_at = parsed_dt.isoformat()

        query = """
            UPDATE reminders
            SET title = ?, remind_at = ?, is_recurring = ?, recurrence_rule = ?, is_done = ?
            WHERE id = ?;
        """
        params = (new_title, new_remind_at, new_rec, new_rule, new_done, target_id)
        await conn.execute(query, params)

        # Sync scheduler job
        if parsed_dt or new_rec != existing["is_recurring"] or new_done != existing["is_done"]:
            job_status = "completed" if new_done else "active"
            trigger_dt = parsed_dt or datetime.fromisoformat(new_remind_at)
            await sync_reminder_scheduler_job(
                conn,
                reminder_id=target_id,
                trigger_at=trigger_dt,
                is_recurring=bool(new_rec),
                status=job_status,
            )

        cursor = await conn.execute("SELECT * FROM reminders WHERE id = ?;", (target_id,))
        row = await cursor.fetchone()
        updated_model = ReminderModel.from_row(dict(row))

    logger.info("Reminder updated", reminder_id=target_id, title=updated_model.title)
    return updated_model


class UpdateReminderTool(BaseTool):
    """Tier 2 tool for updating reminders."""
    name: str = "update_reminder"
    description: str = "Update an existing reminder's title, time, recurrence, or completion status."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.MEDIUM

    schema: ToolSchema = ToolSchema(
        name="update_reminder",
        description="Update an existing reminder's title, time, recurrence, or completion status.",
        parameters={
            "type": "object",
            "properties": {
                "reminder_id": {"type": "string", "description": "The unique ID of the reminder if known. Do NOT guess or invent an ID; leave null if unknown."},
                "title_query": {"type": "string", "description": "Search keyword or title of the reminder to update if ID is unknown."},
                "title": {"type": "string", "description": "New title for the reminder."},
                "remind_at": {"type": "string", "description": "New alert time."},
                "delay_minutes": {"type": "integer", "description": "Postpone or delay reminder by minutes (e.g. 15, 30)."},
                "is_recurring": {"type": "boolean", "description": "Whether reminder repeats."},
                "is_done": {"type": "boolean", "description": "Mark reminder as done/dismissed."},
            },
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(
        self,
        reminder_id: Optional[str] = None,
        title_query: Optional[str] = None,
        title: Optional[str] = None,
        remind_at: Optional[str] = None,
        delay_minutes: Optional[Union[int, float, str]] = None,
        is_recurring: Optional[bool] = None,
        recurrence_rule: Optional[str] = None,
        is_done: Optional[bool] = None,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            raw_payload: Dict[str, Any] = dict(kwargs)
            if reminder_id is not None:
                raw_payload["reminder_id"] = reminder_id
            if title_query is not None:
                raw_payload["title_query"] = title_query
            if title is not None:
                raw_payload["title"] = title
            if remind_at is not None:
                raw_payload["remind_at"] = remind_at
            if delay_minutes is not None:
                raw_payload["delay_minutes"] = delay_minutes
            if is_recurring is not None:
                raw_payload["is_recurring"] = is_recurring
            if recurrence_rule is not None:
                raw_payload["recurrence_rule"] = recurrence_rule
            if is_done is not None:
                raw_payload["is_done"] = is_done

            validated = UpdateReminderInput.model_validate(raw_payload)
            target_remind_at = validated.remind_at
            if not target_remind_at and validated.delay_minutes is not None:
                target_remind_at = f"in {validated.delay_minutes} minutes"

            reminder = await update_reminder(
                reminder_id=validated.reminder_id,
                title_query=validated.title_query,
                title=validated.title,
                remind_at=target_remind_at,
                is_recurring=validated.is_recurring,
                recurrence_rule=validated.recurrence_rule,
                is_done=validated.is_done,
                db=self.db,
            )
            return ToolResult(
                status="success",
                data={
                    "reminder": reminder.model_dump(mode="json"),
                    "id": reminder.id,
                    "title": reminder.title,
                    "message": f"Reminder '{reminder.title}' updated successfully.",
                },
            )
        except Exception as exc:
            logger.error("Error updating reminder", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
