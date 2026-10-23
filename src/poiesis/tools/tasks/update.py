"""
Task update tool for Organizer agent (TASK-031).
Updates task title, description, priority, due date, or status.
"""
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Union
from pydantic import BaseModel, Field, AliasChoices

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.models import Priority, TaskModel, TaskStatus
from poiesis.observability.logging import get_logger
from poiesis.core.time_service import get_time_service
from poiesis.tools.tasks.common import (
    TaskNotFoundError,
    format_task_due_local,
    get_db,
    parse_due_date,
    resolve_task_by_id_or_title,
)

logger = get_logger("tools.tasks.update")


class UpdateTaskInput(BaseModel):
    task_id: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("task_id", "id"),
        description="The unique ID or task name/title of the task to update.",
    )
    title_query: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("title_query", "query", "search", "task_name"),
        description="Search keyword or task name if ID is not known.",
    )
    title: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("title", "new_title", "name"),
        description="New title for the task (if renaming).",
    )
    description: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("description", "notes", "details"),
        description="New description or notes.",
    )
    priority: Optional[Union[str, Priority]] = Field(
        None,
        validation_alias=AliasChoices("priority", "importance", "level"),
        description="New priority level.",
    )
    due_at: Optional[Union[str, datetime]] = Field(
        None,
        validation_alias=AliasChoices("due_at", "due_date", "due", "deadline", "date"),
        description="New due date or time (e.g. 'Friday', 'tomorrow', '2026-10-02').",
    )
    status: Optional[Union[str, TaskStatus]] = Field(
        None,
        validation_alias=AliasChoices("status", "state"),
        description="New status.",
    )


async def update_task(
    task_id: Optional[str] = None,
    title_query: Optional[str] = None,
    title: Optional[str] = None,
    description: Optional[str] = None,
    priority: Optional[Union[str, Priority]] = None,
    due_at: Optional[Union[str, datetime]] = None,
    status: Optional[Union[str, TaskStatus]] = None,
    db: Optional[Database] = None,
) -> TaskModel:
    """Update fields on an existing task in SQLite."""
    active_db = await get_db(db)

    async with active_db.transaction() as conn:
        existing = await resolve_task_by_id_or_title(conn, task_id=task_id, title=title_query or title)
        if not existing:
            raise TaskNotFoundError(f"Task not found (id='{task_id}', search='{title_query or title}').")

        target_id = existing["id"]
        now = datetime.now(timezone.utc)

        if title and title.strip():
            if title_query or (task_id and task_id == existing["id"]):
                new_title = title.strip()
            else:
                new_title = existing["title"]
        else:
            new_title = existing["title"]
        new_desc = description.strip() if description is not None else existing.get("description")

        if priority is not None:
            p_val = Priority(priority.lower()) if isinstance(priority, str) else priority
            new_priority = p_val.value
        else:
            new_priority = existing["priority"]

        if due_at is not None:
            parsed_due = parse_due_date(due_at)
            new_due = parsed_due.isoformat() if parsed_due else None
        else:
            new_due = existing.get("due_at")

        new_status = existing["status"]
        new_completed = existing.get("completed_at")

        if status is not None:
            s_val = TaskStatus(status.lower()) if isinstance(status, str) else status
            new_status = s_val.value
            if s_val == TaskStatus.DONE and not existing.get("completed_at"):
                new_completed = now.isoformat()
            elif s_val != TaskStatus.DONE:
                new_completed = None

        query = """
            UPDATE tasks
            SET title = ?, description = ?, priority = ?, due_at = ?, status = ?, completed_at = ?, updated_at = ?
            WHERE id = ?;
        """
        params = (
            new_title,
            new_desc,
            new_priority,
            new_due,
            new_status,
            new_completed,
            now.isoformat(),
            target_id,
        )
        await conn.execute(query, params)

        cursor = await conn.execute("SELECT * FROM tasks WHERE id = ?;", (target_id,))
        row = await cursor.fetchone()
        updated_model = TaskModel.from_row(dict(row))

    logger.info("Task updated", task_id=target_id, title=updated_model.title, status=updated_model.status.value)
    return updated_model


class UpdateTaskTool(BaseTool):
    """Tier 2 tool for updating an existing task."""
    name: str = "update_task"
    description: str = "Update an existing task's title, description, priority, due date, or status."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.MEDIUM

    schema: ToolSchema = ToolSchema(
        name="update_task",
        description="Update an existing task's title, description, priority, due date, or status.",
        parameters={
            "type": "object",
            "properties": {
                "title_query": {"type": "string", "description": "Required title keyword or name of the task to update (e.g. 'report', 'database')."},
                "task_id": {"type": "string", "description": "The unique ID or task name/title of the task to update."},
                "title": {"type": "string", "description": "New title for the task (if renaming)."},
                "description": {"type": "string", "description": "New description or notes."},
                "priority": {
                    "type": "string",
                    "enum": ["low", "medium", "high", "critical"],
                    "description": "New priority level.",
                },
                "due_at": {"type": "string", "description": "New due date or time (e.g. 'Friday', 'tomorrow', '2026-10-02')."},
                "status": {
                    "type": "string",
                    "enum": ["todo", "in_progress", "done"],
                    "description": "New status.",
                },
            },
            "required": ["title_query"],
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(
        self,
        task_id: Optional[str] = None,
        title_query: Optional[str] = None,
        title: Optional[str] = None,
        description: Optional[str] = None,
        priority: Optional[str] = None,
        due_at: Optional[str] = None,
        status: Optional[str] = None,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            raw_payload = dict(kwargs)
            if task_id is not None:
                raw_payload["task_id"] = task_id
            if title_query is not None:
                raw_payload["title_query"] = title_query
            if title is not None:
                raw_payload["title"] = title
            if description is not None:
                raw_payload["description"] = description
            if priority is not None:
                raw_payload["priority"] = priority
            if due_at is not None:
                raw_payload["due_at"] = due_at
            if status is not None:
                raw_payload["status"] = status
            validated = UpdateTaskInput.model_validate(raw_payload)

            task = await update_task(
                task_id=validated.task_id,
                title_query=validated.title_query,
                title=validated.title,
                description=validated.description,
                priority=validated.priority,
                due_at=validated.due_at,
                status=validated.status,
                db=self.db,
            )
            ts = get_time_service()
            due_local = format_task_due_local(task.due_at, time_service=ts)
            task_dict = task.model_dump(mode="json")
            if due_local and "at" not in due_local:
                task_dict["due_at"] = due_local
            task_dict["due_date_local"] = due_local
            return ToolResult(
                status="success",
                data={
                    "task": task_dict,
                    "id": task.id,
                    "title": task.title,
                    "due_date_local": due_local,
                    "message": f"Task '{task.title}' updated successfully.",
                },
            )
        except Exception as exc:
            logger.error("Error updating task", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
