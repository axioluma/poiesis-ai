"""
Task deletion tools for Organizer agent (TASK-031).
Provides single task deletion (Tier 3) and bulk deletion (Tier 4 with confirmation).
"""
import json
from typing import Any, Dict, List, Optional, Union
from pydantic import BaseModel, Field, AliasChoices

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.observability.logging import get_logger
from poiesis.tools.tasks.common import (
    TaskNotFoundError,
    cancel_task_deadline_job,
    get_db,
    resolve_task_by_id_or_title,
)

logger = get_logger("tools.tasks.delete")


class DeleteTaskInput(BaseModel):
    task_id: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("task_id", "id"),
        description="The unique ID of the task to delete.",
    )
    title: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("title", "title_query", "name", "task", "task_name", "query"),
        description="Search task by title to delete.",
    )


class BulkDeleteTasksInput(BaseModel):
    ids: Optional[Union[List[str], str]] = Field(
        None,
        validation_alias=AliasChoices("ids", "task_ids", "id_list"),
        description="List of task IDs to delete.",
    )
    status: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("status", "state", "filter"),
        description="Optional status to delete all tasks with that status (use 'done' to clear completed/finished tasks).",
    )
    all_tasks: Union[bool, str] = Field(
        False,
        validation_alias=AliasChoices("all_tasks", "all", "clear_all"),
        description="Set to true to delete all tasks.",
    )


async def delete_task(
    task_id: Optional[str] = None,
    title: Optional[str] = None,
    db: Optional[Database] = None,
) -> None:
    """Delete a task from SQLite by ID or title search. Cleans up duplicate entries matching the title."""
    active_db = await get_db(db)

    async with active_db.transaction() as conn:
        existing = await resolve_task_by_id_or_title(conn, task_id=task_id, title=title)
        if not existing:
            query_desc = f"id='{task_id}'" if task_id else f"title='{title}'"
            raise TaskNotFoundError(f"Task not found to delete ({query_desc}).")

        target_id = existing["id"]
        deleted_title = existing["title"]

        if task_id and not title:
            cursor = await conn.execute("DELETE FROM tasks WHERE id = ?;", (target_id,))
            count = cursor.rowcount
        else:
            cursor = await conn.execute("DELETE FROM tasks WHERE LOWER(title) = LOWER(?);", (deleted_title,))
            count = cursor.rowcount

        await cancel_task_deadline_job(conn, task_id=target_id)

    logger.info("Task deleted successfully", task_id=target_id, title=deleted_title, count=count)


async def bulk_delete_tasks(
    ids: Optional[Union[List[str], str]] = None,
    status: Optional[str] = None,
    all_tasks: Union[bool, str] = False,
    db: Optional[Database] = None,
) -> int:
    """Bulk delete tasks from SQLite. Returns count of deleted rows."""
    active_db = await get_db(db)
    deleted_count = 0

    # 1. Normalize all_tasks boolean / status='all'
    is_all = False
    if isinstance(all_tasks, str):
        is_all = all_tasks.lower().strip() in {"true", "1", "yes"}
    elif bool(all_tasks) is True:
        is_all = True

    if status and isinstance(status, str):
        if status.lower().strip() in {"all", "all_tasks", "everything"}:
            is_all = True
        elif status.lower().strip() in {"done", "completed", "todo", "in_progress"}:
            # Status-specific filtering takes precedence over ambiguous all_tasks flag
            is_all = False

    # 2. Normalize and sanitize ids list
    valid_ids: List[str] = []
    if ids:
        if isinstance(ids, str):
            try:
                parsed = json.loads(ids)
                if isinstance(parsed, list):
                    valid_ids = [str(x).strip() for x in parsed if str(x).strip()]
                elif str(parsed).strip() and str(parsed).strip() not in ("[]", "{}"):
                    valid_ids = [str(parsed).strip()]
            except Exception:
                cleaned = ids.strip("[]'\" ")
                valid_ids = [x.strip(" '\"") for x in cleaned.split(",") if x.strip(" '\"")]
        elif isinstance(ids, list):
            valid_ids = [str(x).strip() for x in ids if str(x).strip()]

    async with active_db.transaction() as conn:
        if is_all:
            cursor = await conn.execute("DELETE FROM tasks;")
            deleted_count = cursor.rowcount
        elif valid_ids:
            placeholders = ",".join("?" for _ in valid_ids)
            cursor = await conn.execute(f"DELETE FROM tasks WHERE id IN ({placeholders});", tuple(valid_ids))
            deleted_count = cursor.rowcount
        elif status:
            clean_status = status.lower().strip()
            if clean_status in {"done", "completed", "complete", "finished"}:
                clean_status = "done"
            elif clean_status in {"todo", "to-do", "pending"}:
                clean_status = "todo"
            elif clean_status in {"in_progress", "inprogress", "in progress", "doing"}:
                clean_status = "in_progress"

            if clean_status in {"todo", "in_progress", "done"}:
                cursor = await conn.execute("DELETE FROM tasks WHERE status = ?;", (clean_status,))
                deleted_count = cursor.rowcount
            else:
                logger.warning("Unrecognized status for bulk deletion, no tasks deleted", status=status)
                deleted_count = 0

    logger.info("Bulk deleted tasks", count=deleted_count)
    return deleted_count


class DeleteTaskTool(BaseTool):
    """Tier 3 tool for deleting a single task."""
    name: str = "delete_task"
    description: str = "Delete a task from the database by ID or title search."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.HIGH

    schema: ToolSchema = ToolSchema(
        name="delete_task",
        description="Delete a task from the database by ID or title search.",
        parameters={
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "The unique ID of the task to delete."},
                "title": {"type": "string", "description": "Search task by title to delete."},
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
            validated = DeleteTaskInput.model_validate(raw_payload)

            await delete_task(task_id=validated.task_id, title=validated.title, db=self.db)
            return ToolResult(
                status="success",
                data={
                    "task_id": validated.task_id,
                    "title": validated.title,
                    "message": "Task deleted successfully.",
                },
            )
        except Exception as exc:
            logger.error("Error deleting task", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))


class BulkDeleteTasksTool(BaseTool):
    """Tier 4 tool for bulk deleting multiple tasks (requires confirmation)."""
    name: str = "bulk_delete_tasks"
    description: str = "Delete multiple tasks by a list of IDs or clear/delete completed tasks by status (e.g. status='done' to clear completed tasks)."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.CRITICAL

    schema: ToolSchema = ToolSchema(
        name="bulk_delete_tasks",
        description="Delete multiple tasks by a list of IDs or clear/delete completed tasks by status (e.g. status='done' to clear/delete all completed or finished tasks). Tier 4 - requires confirmation.",
        parameters={
            "type": "object",
            "properties": {
                "ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of task IDs to delete.",
                },
                "status": {
                    "type": "string",
                    "enum": ["todo", "in_progress", "done"],
                    "description": "Optional status to delete all tasks with that status (use 'done' to clear completed/finished tasks).",
                },
                "all_tasks": {
                    "type": "boolean",
                    "description": "Set to true to delete all tasks.",
                },
            },
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(
        self,
        ids: Optional[Union[List[str], str]] = None,
        status: Optional[str] = None,
        all_tasks: Union[bool, str] = False,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            raw_payload = dict(kwargs)
            if ids is not None:
                raw_payload["ids"] = ids
            if status is not None:
                raw_payload["status"] = status
            if "all_tasks" not in raw_payload and all_tasks is not None:
                raw_payload["all_tasks"] = all_tasks
            validated = BulkDeleteTasksInput.model_validate(raw_payload)

            count = await bulk_delete_tasks(ids=validated.ids, status=validated.status, all_tasks=validated.all_tasks, db=self.db)
            return ToolResult(
                status="success",
                data={
                    "deleted_count": count,
                    "message": f"Successfully deleted {count} tasks.",
                },
            )
        except Exception as exc:
            logger.error("Error bulk deleting tasks", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
