"""
Task completion tool for Organizer agent (TASK-031).
Marks a task as done by ID or title search and records completion timestamp.
"""
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field, AliasChoices

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.models import TaskModel, TaskStatus
from poiesis.observability.logging import get_logger
from poiesis.tools.tasks.common import (
    TaskNotFoundError,
    cancel_task_deadline_job,
    get_db,
    resolve_task_by_id_or_title,
)

logger = get_logger("tools.tasks.complete")


class CompleteTaskInput(BaseModel):
    task_id: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("task_id", "id"),
        description="The unique ID of the task to mark as complete.",
    )
    title: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("title", "title_query", "name", "task", "task_name", "query"),
        description="Search task by title to mark complete.",
    )


async def complete_task(
    task_id: Optional[str] = None,
    title: Optional[str] = None,
    db: Optional[Database] = None,
) -> TaskModel:
    """Mark a task as completed in SQLite."""
    active_db = await get_db(db)

    async with active_db.transaction() as conn:
        existing = await resolve_task_by_id_or_title(conn, task_id=task_id, title=title)
        if not existing:
            raise TaskNotFoundError(f"Task not found to complete (id='{task_id}', title='{title}').")

        target_id = existing["id"]
        now = datetime.now(timezone.utc).isoformat()

        query = """
            UPDATE tasks
            SET status = ?, completed_at = ?, updated_at = ?
            WHERE id = ?;
        """
        await conn.execute(query, (TaskStatus.DONE.value, now, now, target_id))
        await cancel_task_deadline_job(conn, task_id=target_id)

        cursor = await conn.execute("SELECT * FROM tasks WHERE id = ?;", (target_id,))
        row = await cursor.fetchone()
        completed_model = TaskModel.from_row(dict(row))

    logger.info("Task completed", task_id=target_id, title=completed_model.title)
    return completed_model


class CompleteTaskTool(BaseTool):
    """Tier 2 tool for completing a task by ID or title."""
    name: str = "complete_task"
    description: str = "Mark a task as done/completed by ID or title search."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.MEDIUM

    schema: ToolSchema = ToolSchema(
        name="complete_task",
        description="Mark a task as done/completed by ID or title search.",
        parameters={
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "The unique ID of the task to mark as complete."},
                "title": {"type": "string", "description": "Search task by title to mark complete."},
            },
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(
        self,
        task_id: Optional[str] = None,
        title: Optional[str] = None,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            raw_payload = dict(kwargs)
            if task_id is not None:
                raw_payload["task_id"] = task_id
            if title is not None:
                raw_payload["title"] = title
            validated = CompleteTaskInput.model_validate(raw_payload)

            task = await complete_task(task_id=validated.task_id, title=validated.title, db=self.db)
            return ToolResult(
                status="success",
                data={
                    "task": task.model_dump(mode="json"),
                    "id": task.id,
                    "title": task.title,
                    "status": task.status.value,
                    "message": f"Task '{task.title}' marked as completed.",
                },
            )
        except Exception as exc:
            logger.error("Error completing task", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
