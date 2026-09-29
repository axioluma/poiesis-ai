"""
Task reading and listing tools for Organizer agent (TASK-031).
Enables querying tasks by ID, title, status, priority, and due dates.
"""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.models import Priority, TaskModel, TaskStatus
from poiesis.observability.logging import get_logger
from poiesis.core.time_service import get_time_service
from poiesis.tools.tasks.common import (
    compute_deadline_flag,
    get_db,
    parse_due_date,
    resolve_task_by_id_or_title,
)

logger = get_logger("tools.tasks.read")


async def get_task(
    task_id: Optional[str] = None,
    title: Optional[str] = None,
    db: Optional[Database] = None,
) -> Optional[TaskModel]:
    """Retrieve a single task by ID or title."""
    active_db = await get_db(db)
    async with active_db.transaction() as conn:
        row = await resolve_task_by_id_or_title(conn, task_id=task_id, title=title)
        if row:
            return TaskModel.from_row(row)
    return None


async def list_tasks(
    status: Optional[str] = None,
    priority: Optional[str] = None,
    due_date: Optional[str] = None,
    due_before: Optional[str] = None,
    query: Optional[str] = None,
    limit: int = 50,
    db: Optional[Database] = None,
) -> List[TaskModel]:
    """List tasks matching optional filters."""
    active_db = await get_db(db)
    sql = "SELECT * FROM tasks WHERE 1=1"
    params: List[Any] = []

    if status:
        sql += " AND status = ?"
        params.append(status.lower())

    if priority:
        sql += " AND priority = ?"
        params.append(priority.lower())

    ts = get_time_service()

    if due_date:
        day_range = ts.parse_user_day_range(due_date)
        if day_range:
            start_utc, end_utc = day_range
            sql += " AND due_at IS NOT NULL AND due_at >= ? AND due_at <= ?"
            params.extend([start_utc.isoformat(), end_utc.isoformat()])
    elif due_before:
        parsed_before = parse_due_date(due_before, time_service=ts)
        if parsed_before:
            sql += " AND due_at IS NOT NULL AND due_at <= ?"
            params.append(parsed_before.isoformat())

    if query:
        sql += " AND (LOWER(title) LIKE ? OR LOWER(COALESCE(description, '')) LIKE ?)"
        pattern = f"%{query.lower().strip()}%"
        params.extend([pattern, pattern])

    sql += " ORDER BY CASE status WHEN 'todo' THEN 1 WHEN 'in_progress' THEN 2 ELSE 3 END, due_at ASC, created_at DESC LIMIT ?"
    params.append(limit)

    async with active_db.transaction() as conn:
        cursor = await conn.execute(sql, params)
        rows = await cursor.fetchall()
        return [TaskModel.from_row(dict(r)) for r in rows]


class GetTaskTool(BaseTool):
    """Tier 1 tool for retrieving a single task by ID or title."""
    name: str = "get_task"
    description: str = "Retrieve task details by ID or title search."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="get_task",
        description="Retrieve task details by ID or title search.",
        parameters={
            "type": "object",
            "properties": {
                "task_id": {"type": "string", "description": "The unique ID of the task."},
                "title": {"type": "string", "description": "Search for task by title."},
            },
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(self, task_id: Optional[str] = None, title: Optional[str] = None, **kwargs: Any) -> ToolResult:
        try:
            task = await get_task(task_id=task_id, title=title, db=self.db)
            if not task:
                return ToolResult(
                    status="error",
                    error_message=f"Task not found (query: id='{task_id}', title='{title}').",
                )
            task_dict = task.model_dump(mode="json")
            ts = get_time_service()
            flag = compute_deadline_flag(task.due_at, is_done=(task.status == TaskStatus.DONE), time_service=ts)
            task_dict["flag"] = flag
            task_dict["due_date_local"] = ts.from_utc(task.due_at).strftime("%A, %b %d, %Y %I:%M %p") if task.due_at else None
            return ToolResult(
                status="success",
                data={
                    "task": task_dict,
                    "id": task.id,
                    "title": task.title,
                    "flag": flag,
                    "due_date_local": task_dict["due_date_local"],
                },
            )
        except Exception as exc:
            logger.error("Error retrieving task", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))


class ListTasksTool(BaseTool):
    """Tier 1 tool for querying tasks with filters."""
    name: str = "list_tasks"
    description: str = "List tasks with optional status, priority, or query filters."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="list_tasks",
        description="List tasks with optional status, priority, or query filters.",
        parameters={
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "enum": ["todo", "in_progress", "done"],
                    "description": "Filter by status.",
                },
                "priority": {
                    "type": "string",
                    "enum": ["low", "medium", "high", "critical"],
                    "description": "Filter by priority.",
                },
                "due_date": {
                    "type": "string",
                    "description": "Filter tasks due on a specific day (e.g. 'today', 'tomorrow', '2026-09-30'). Recommended for queries like 'what tasks are due tomorrow' or 'tasks for today'.",
                },
                "due_before": {
                    "type": "string",
                    "description": "Filter tasks due on or before date/time (e.g. '2026-09-30'). Only use when user explicitly asks for tasks due up until a deadline.",
                },
                "query": {"type": "string", "description": "Search keyword in task title or description."},
                "limit": {"type": "integer", "description": "Max number of tasks to return (default 50)."},
            },
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(
        self,
        status: Optional[str] = None,
        priority: Optional[str] = None,
        due_date: Optional[str] = None,
        due_before: Optional[str] = None,
        query: Optional[str] = None,
        limit: int = 50,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            tasks = await list_tasks(
                status=status,
                priority=priority,
                due_date=due_date,
                due_before=due_before,
                query=query,
                limit=limit,
                db=self.db,
            )
            task_dicts = []
            overdue_count = 0
            due_today_count = 0
            ts = get_time_service()
            for t in tasks:
                t_dict = t.model_dump(mode="json")
                flag = compute_deadline_flag(t.due_at, is_done=(t.status == TaskStatus.DONE), time_service=ts)
                t_dict["flag"] = flag
                t_dict["due_date_local"] = ts.from_utc(t.due_at).strftime("%A, %b %d, %Y %I:%M %p") if t.due_at else None
                if flag == "overdue":
                    overdue_count += 1
                elif flag == "due_today":
                    due_today_count += 1
                task_dicts.append(t_dict)

            status_notes = []
            if overdue_count > 0:
                status_notes.append(f"{overdue_count} overdue")
            if due_today_count > 0:
                status_notes.append(f"{due_today_count} due today")
            note_str = f" ({', '.join(status_notes)})" if status_notes else ""

            return ToolResult(
                status="success",
                data={
                    "tasks": task_dicts,
                    "count": len(tasks),
                    "overdue_count": overdue_count,
                    "due_today_count": due_today_count,
                    "message": f"Found {len(tasks)} tasks{note_str}.",
                },
            )
        except Exception as exc:
            logger.error("Error listing tasks", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
