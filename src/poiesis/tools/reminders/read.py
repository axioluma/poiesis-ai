"""
Reminder reading and querying tools for Organizer agent (TASK-034).
Lists upcoming reminders or searches reminders by title.
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from poiesis.core.time_service import get_time_service
from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.models import ReminderModel
from poiesis.observability.logging import get_logger
from poiesis.tools.reminders.common import get_db, resolve_reminder_by_id_or_title

from pydantic import BaseModel, Field, AliasChoices

logger = get_logger("tools.reminders.read")


class GetReminderInput(BaseModel):
    reminder_id: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("reminder_id", "id"),
        description="The unique ID of the reminder.",
    )
    title: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("title", "title_query", "query", "name"),
        description="Search reminder by title.",
    )


class ListRemindersInput(BaseModel):
    upcoming_only: bool = Field(
        True,
        validation_alias=AliasChoices("upcoming_only", "upcoming", "pending_only"),
        description="If true (default), returns only active/upcoming reminders.",
    )
    query: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("query", "search", "keyword", "title"),
        description="Filter reminders by keyword.",
    )
    date: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("date", "date_filter", "target_date", "day"),
        description="Filter reminders by specific day (e.g. 'today', 'tomorrow', '2026-10-14').",
    )


async def get_reminder(
    reminder_id: Optional[str] = None,
    title: Optional[str] = None,
    db: Optional[Database] = None,
) -> Optional[ReminderModel]:
    """Retrieve a single reminder by ID or title search."""
    active_db = await get_db(db)
    async with active_db.transaction() as conn:
        row = await resolve_reminder_by_id_or_title(conn, reminder_id=reminder_id, title=title)
        if row:
            return ReminderModel.from_row(row)
    return None


async def list_reminders(
    upcoming_only: bool = True,
    query: Optional[str] = None,
    date: Optional[str] = None,
    db: Optional[Database] = None,
) -> List[ReminderModel]:
    """List reminders matching filters."""
    active_db = await get_db(db)
    ts = get_time_service()

    sql = "SELECT * FROM reminders WHERE 1=1"
    params: List[Any] = []

    if upcoming_only:
        sql += " AND (is_done = 0 OR is_recurring = 1)"

    if query:
        sql += " AND LOWER(title) LIKE ?"
        params.append(f"%{query.lower().strip()}%")

    sql += " ORDER BY is_done ASC, remind_at ASC;"

    async with active_db.transaction() as conn:
        cursor = await conn.execute(sql, params)
        rows = await cursor.fetchall()
        models = [ReminderModel.from_row(dict(r)) for r in rows]

        if date:
            d_str = date.strip().lower()
            today_local = ts.today()
            target_date = None
            if d_str == "today":
                target_date = today_local
            elif d_str == "tomorrow":
                from datetime import timedelta
                target_date = today_local + timedelta(days=1)
            else:
                try:
                    from datetime import date as dt_date
                    target_date = dt_date.fromisoformat(d_str[:10])
                except Exception:
                    pass

            if target_date:
                models = [
                    m for m in models
                    if ts.from_utc(m.remind_at).date() == target_date
                ]

        return models


class GetReminderTool(BaseTool):
    """Tier 1 tool for retrieving a single reminder."""
    name: str = "get_reminder"
    description: str = "Retrieve reminder details by ID or title search."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="get_reminder",
        description="Retrieve reminder details by ID or title search.",
        parameters={
            "type": "object",
            "properties": {
                "reminder_id": {"type": "string", "description": "The unique ID of the reminder."},
                "title": {"type": "string", "description": "Search reminder by title."},
            },
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(self, reminder_id: Optional[str] = None, title: Optional[str] = None, **kwargs: Any) -> ToolResult:
        try:
            raw_payload = dict(kwargs)
            if reminder_id is not None:
                raw_payload["reminder_id"] = reminder_id
            if title is not None:
                raw_payload["title"] = title
            validated = GetReminderInput.model_validate(raw_payload)

            reminder = await get_reminder(reminder_id=validated.reminder_id, title=validated.title, db=self.db)
            if not reminder:
                return ToolResult(status="error", error_message=f"Reminder not found (id='{validated.reminder_id}', title='{validated.title}').")
            ts = get_time_service()
            local_dt = ts.from_utc(reminder.remind_at)
            time_str = local_dt.strftime("%A, %b %d at %I:%M %p").replace(" 0", " ")
            r_dict = reminder.model_dump(mode="json")
            r_dict["remind_at_local"] = time_str
            return ToolResult(
                status="success",
                data={
                    "reminder": r_dict,
                    "id": reminder.id,
                    "title": reminder.title,
                    "remind_at_local": time_str,
                    "message": f"Reminder '{reminder.title}' is set for {time_str}.",
                },
            )
        except Exception as exc:
            logger.error("Error retrieving reminder", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))


class ListRemindersTool(BaseTool):
    """Tier 1 tool for listing reminders."""
    name: str = "list_reminders"
    description: str = "List upcoming or pending reminders."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="list_reminders",
        description="List upcoming or pending reminders.",
        parameters={
            "type": "object",
            "properties": {
                "upcoming_only": {
                    "type": "boolean",
                    "description": "If true (default), returns only active/upcoming reminders.",
                },
                "query": {"type": "string", "description": "Filter reminders by keyword."},
                "date": {"type": "string", "description": "Filter reminders by day (e.g. 'today', 'tomorrow')."},
            },
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(self, upcoming_only: bool = True, query: Optional[str] = None, date: Optional[str] = None, **kwargs: Any) -> ToolResult:
        try:
            raw_payload = dict(kwargs)
            if "upcoming_only" not in raw_payload and upcoming_only is not None:
                raw_payload["upcoming_only"] = upcoming_only
            if query is not None:
                raw_payload["query"] = query
            if date is not None:
                raw_payload["date"] = date
            validated = ListRemindersInput.model_validate(raw_payload)

            reminders = await list_reminders(
                upcoming_only=validated.upcoming_only,
                query=validated.query,
                date=validated.date,
                db=self.db,
            )
            ts = get_time_service()
            formatted = []
            reminder_dicts = []
            for r in reminders:
                local_dt = ts.from_utc(r.remind_at)
                time_str = local_dt.strftime("%A, %b %d at %I:%M %p").replace(" 0", " ")
                formatted.append(f"{r.title} ({time_str})")
                r_dict = r.model_dump(mode="json")
                r_dict["remind_at_local"] = time_str
                reminder_dicts.append(r_dict)

            if formatted:
                summary = ", ".join(formatted)
            elif validated.date:
                d_lower = validated.date.lower().strip()
                if d_lower in ("today", "tomorrow"):
                    summary = f"No upcoming reminders scheduled for {d_lower}."
                else:
                    summary = f"No upcoming reminders scheduled for {validated.date}."
            else:
                summary = "No upcoming reminders."

            return ToolResult(
                status="success",
                data={
                    "reminders": reminder_dicts,
                    "count": len(reminders),
                    "summary": summary,
                    "message": f"Found {len(reminders)} reminders: {summary}",
                },
            )
        except Exception as exc:
            logger.error("Error listing reminders", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))

