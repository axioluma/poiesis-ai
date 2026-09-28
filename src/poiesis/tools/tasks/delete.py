"""
Task deletion tools for Organizer agent (TASK-031).
Provides single task deletion (Tier 3) and bulk deletion (Tier 4 with confirmation).
"""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.observability.logging import get_logger
from poiesis.tools.tasks.common import TaskNotFoundError, get_db, resolve_task_by_id_or_title

logger = get_logger("tools.tasks.delete")


async def delete_task(
    task_id: Optional[str] = None,
    title: Optional[str] = None,
    db: Optional[Database] = None,
) -> None:
    """Delete a task from SQLite by ID or title search. Cleans up duplicate entries matching the title."""
    active_db = await get_db(db)

    async with active_db.transaction() as conn:
        if task_id:
            cursor = await conn.execute("SELECT id, title FROM tasks WHERE id = ?;", (task_id,))
            row = await cursor.fetchone()
            if not row:
                raise TaskNotFoundError(f"Task with ID '{task_id}' not found to delete.")
            target_id, deleted_title = row[0], row[1]
            await conn.execute("DELETE FROM tasks WHERE id = ?;", (task_id,))
            count = 1
        elif title:
            clean_title = title.strip()
            # 1. Exact match
            cursor = await conn.execute(
                "SELECT id, title FROM tasks WHERE LOWER(title) = LOWER(?);",
                (clean_title,),
            )
            rows = await cursor.fetchall()
            if not rows:
                # 2. Substring match fallback
                cursor = await conn.execute(
                    "SELECT id, title FROM tasks WHERE LOWER(title) LIKE ?;",
                    (f"%{clean_title.lower()}%",),
                )
                rows = await cursor.fetchall()

            if not rows:
                raise TaskNotFoundError(f"Task not found to delete (title='{title}').")

            matched_ids = [r[0] for r in rows]
            placeholders = ",".join("?" for _ in matched_ids)
            await conn.execute(f"DELETE FROM tasks WHERE id IN ({placeholders});", tuple(matched_ids))
            target_id = matched_ids[0]
            deleted_title = rows[0][1]
            count = len(matched_ids)
        else:
            raise TaskNotFoundError("Must provide task_id or title to delete.")

    logger.info("Task deleted successfully", task_id=target_id, title=deleted_title, count=count)


async def bulk_delete_tasks(
    ids: Optional[List[str]] = None,
    status: Optional[str] = None,
    all_tasks: bool = False,
    db: Optional[Database] = None,
) -> int:
    """Bulk delete tasks from SQLite. Returns count of deleted rows."""
    active_db = await get_db(db)
    deleted_count = 0

    async with active_db.transaction() as conn:
        if ids:
            placeholders = ",".join("?" for _ in ids)
            cursor = await conn.execute(f"DELETE FROM tasks WHERE id IN ({placeholders});", tuple(ids))
            deleted_count = cursor.rowcount
        elif status:
            cursor = await conn.execute("DELETE FROM tasks WHERE status = ?;", (status.lower(),))
            deleted_count = cursor.rowcount
        elif all_tasks:
            cursor = await conn.execute("DELETE FROM tasks;")
            deleted_count = cursor.rowcount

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
            await delete_task(task_id=task_id, title=title, db=self.db)
            return ToolResult(
                status="success",
                data={
                    "task_id": task_id,
                    "title": title,
                    "message": "Task deleted successfully.",
                },
            )
        except Exception as exc:
            logger.error("Error deleting task", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))


class BulkDeleteTasksTool(BaseTool):
    """Tier 4 tool for bulk deleting multiple tasks (requires confirmation)."""
    name: str = "bulk_delete_tasks"
    description: str = "Delete multiple tasks by a list of IDs or delete tasks by status."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.CRITICAL

    schema: ToolSchema = ToolSchema(
        name="bulk_delete_tasks",
        description="Delete multiple tasks by a list of IDs or delete tasks by status (Tier 4 - requires confirmation).",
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
                    "description": "Optional status to delete all tasks with that status (e.g. 'done').",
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
        ids: Optional[List[str]] = None,
        status: Optional[str] = None,
        all_tasks: bool = False,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            count = await bulk_delete_tasks(ids=ids, status=status, all_tasks=all_tasks, db=self.db)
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
