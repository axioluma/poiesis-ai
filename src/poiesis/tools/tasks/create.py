"""
Task creation tool for Organizer agent (TASK-031).
Validates inputs with Pydantic and persists tasks to SQLite.
"""
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Union
from uuid import uuid4
from pydantic import BaseModel, Field, AliasChoices

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.models import Priority, TaskModel, TaskStatus
from poiesis.observability.logging import get_logger
from poiesis.core.time_service import get_time_service
from poiesis.tools.tasks.common import (
    InvalidTaskError,
    format_task_due_local,
    get_db,
    parse_due_date,
    sync_task_deadline_job,
)

logger = get_logger("tools.tasks.create")


class CreateTaskInput(BaseModel):
    title: str = Field(
        min_length=1,
        validation_alias=AliasChoices("title", "task", "task_name", "name", "content"),
        description="The title or description of the task.",
    )
    description: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("description", "notes", "details"),
        description="Optional extra details.",
    )
    priority: Priority = Field(
        default=Priority.MEDIUM,
        validation_alias=AliasChoices("priority", "importance", "level"),
        description="Task priority.",
    )
    due_at: Optional[Union[str, datetime]] = Field(
        default=None,
        validation_alias=AliasChoices("due_at", "due_date", "due", "deadline", "date"),
        description="Due date or time.",
    )


async def create_task(
    title: str,
    description: Optional[str] = None,
    priority: Union[Priority, str] = Priority.MEDIUM,
    due_at: Optional[Union[str, datetime]] = None,
    db: Optional[Database] = None,
) -> TaskModel:
    """
    Create a new task and write to SQLite tasks table.
    """
    if not title or not title.strip():
        raise InvalidTaskError("Task title cannot be empty.")

    p_val = Priority(priority.lower()) if isinstance(priority, str) else priority
    parsed_due = parse_due_date(due_at)

    task_id = str(uuid4())
    now = datetime.now(timezone.utc)

    task = TaskModel(
        id=task_id,
        title=title.strip(),
        description=description.strip() if description else None,
        status=TaskStatus.TODO,
        priority=p_val,
        due_at=parsed_due,
        completed_at=None,
        created_at=now,
        updated_at=now,
    )

    active_db = await get_db(db)
    rec = task.to_record()

    query = """
        INSERT INTO tasks (id, title, description, status, priority, due_at, completed_at, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
    """
    params = (
        rec["id"],
        rec["title"],
        rec["description"],
        rec["status"],
        rec["priority"],
        rec["due_at"],
        rec["completed_at"],
        rec["created_at"],
        rec["updated_at"],
    )

    async with active_db.transaction() as conn:
        await conn.execute(query, params)
        if task.due_at:
            await sync_task_deadline_job(conn, task_id=task.id, due_at=task.due_at)

    logger.info("Task created successfully", task_id=task.id, title=task.title, priority=task.priority.value)
    return task


class CreateTaskTool(BaseTool):
    """Tier 2 tool for creating a task in SQLite."""
    name: str = "create_task"
    description: str = "Create a new to-do task with a title, optional description, priority, and due date. Use this for to-do items on a task list, NOT for scheduling time on a calendar."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.MEDIUM

    schema: ToolSchema = ToolSchema(
        name="create_task",
        description="Create a new to-do task with a title, optional description, priority, and due date. Use this for to-do items on a task list, NOT for scheduling time on a calendar.",
        parameters={
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "The title or action of the task."},
                "description": {"type": "string", "description": "Optional notes or details."},
                "priority": {
                    "type": "string",
                    "enum": ["low", "medium", "high", "critical"],
                    "description": "Priority level (default: medium).",
                },
                "due_at": {
                    "type": "string",
                    "description": "Optional due date/time (e.g. '2026-09-28', 'tomorrow', 'Friday at 5 PM').",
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
        priority: Optional[str] = None,
        due_at: Optional[str] = None,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            raw_payload = dict(kwargs)
            if title is not None:
                raw_payload["title"] = title
            if description is not None:
                raw_payload["description"] = description
            if priority is not None:
                raw_payload["priority"] = priority
            if due_at is not None:
                raw_payload["due_at"] = due_at
            validated = CreateTaskInput.model_validate(raw_payload)

            task = await create_task(
                title=validated.title,
                description=validated.description,
                priority=validated.priority,
                due_at=validated.due_at,
                db=self.db,
            )
            ts = get_time_service()
            due_local_str = format_task_due_local(task.due_at, time_service=ts)
            due_str = f" due {due_local_str}" if due_local_str else ""
            task_dict = task.model_dump(mode="json")
            if due_local_str and "at" not in due_local_str:
                task_dict["due_at"] = due_local_str
            task_dict["due_date_local"] = due_local_str
            return ToolResult(
                status="success",
                data={
                    "task": task_dict,
                    "id": task.id,
                    "title": task.title,
                    "due_date_local": due_local_str,
                    "message": f"Task '{task.title}'{due_str} created successfully.",
                },
            )
        except Exception as exc:
            logger.error("Error creating task", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
