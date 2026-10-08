"""
Task prioritization tool for Organizer agent (TASK-031).
Updates the priority level of an existing task.
"""
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Union
from pydantic import BaseModel, Field, AliasChoices

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.models import Priority, TaskModel
from poiesis.observability.logging import get_logger
from poiesis.tools.tasks.common import InvalidTaskError, TaskNotFoundError, get_db, resolve_task_by_id_or_title

logger = get_logger("tools.tasks.prioritize")


class PrioritizeTaskInput(BaseModel):
    priority: Union[Priority, str] = Field(
        Priority.HIGH,
        validation_alias=AliasChoices("priority", "importance", "level"),
        description="New priority level.",
    )
    task_id: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("task_id", "id"),
        description="The unique ID of the task.",
    )
    title: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("title", "title_query", "name", "task", "task_name", "query"),
        description="Search task by title.",
    )


async def set_priority(
    task_id: Optional[str] = None,
    title: Optional[str] = None,
    priority: Union[Priority, str] = Priority.HIGH,
    db: Optional[Database] = None,
) -> TaskModel:
    """Set the priority of a task in SQLite."""
    p_val = Priority(priority.lower()) if isinstance(priority, str) else priority

    active_db = await get_db(db)
    async with active_db.transaction() as conn:
        existing = await resolve_task_by_id_or_title(conn, task_id=task_id, title=title)
        if not existing:
            raise TaskNotFoundError(f"Task not found (id='{task_id}', title='{title}').")

        target_id = existing["id"]
        now = datetime.now(timezone.utc).isoformat()

        query = "UPDATE tasks SET priority = ?, updated_at = ? WHERE id = ?;"
        await conn.execute(query, (p_val.value, now, target_id))

        cursor = await conn.execute("SELECT * FROM tasks WHERE id = ?;", (target_id,))
        row = await cursor.fetchone()
        updated_model = TaskModel.from_row(dict(row))

    logger.info("Task priority updated", task_id=target_id, priority=p_val.value)
    return updated_model


class PrioritizeTaskTool(BaseTool):
    """Tier 2 tool for setting task priority."""
    name: str = "set_priority"
    description: str = "Set or change the priority level of a task (low, medium, high, critical)."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.MEDIUM

    schema: ToolSchema = ToolSchema(
        name="set_priority",
        description="Set or change the priority level of a task (low, medium, high, critical).",
        parameters={
            "type": "object",
            "properties": {
                "priority": {
                    "type": "string",
                    "enum": ["low", "medium", "high", "critical"],
                    "description": "New priority level.",
                },
                "task_id": {"type": "string", "description": "The unique ID of the task."},
                "title": {"type": "string", "description": "Search task by title."},
            },
            "required": ["priority"],
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(
        self,
        priority: Optional[str] = None,
        task_id: Optional[str] = None,
        title: Optional[str] = None,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            raw_payload = dict(kwargs)
            if priority is not None:
                raw_payload["priority"] = priority
            if task_id is not None:
                raw_payload["task_id"] = task_id
            if title is not None:
                raw_payload["title"] = title
            validated = PrioritizeTaskInput.model_validate(raw_payload)

            task = await set_priority(task_id=validated.task_id, title=validated.title, priority=validated.priority, db=self.db)
            return ToolResult(
                status="success",
                data={
                    "task": task.model_dump(mode="json"),
                    "id": task.id,
                    "title": task.title,
                    "priority": task.priority.value,
                    "message": f"Task '{task.title}' priority set to {task.priority.value}.",
                },
            )
        except Exception as exc:
            logger.error("Error setting task priority", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
