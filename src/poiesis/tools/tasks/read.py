"""
Task reading and listing tools for Organizer agent (TASK-031).
Enables querying tasks by ID, title, status, priority, and due dates.
"""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, AliasChoices

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.models import Priority, TaskModel, TaskStatus
from poiesis.observability.logging import get_logger
from poiesis.core.time_service import get_time_service
from poiesis.tools.tasks.common import (
    compute_deadline_flag,
    format_task_due_local,
    get_db,
    parse_due_date,
    resolve_task_by_id_or_title,
)

logger = get_logger("tools.tasks.read")


class GetTaskInput(BaseModel):
    task_id: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("task_id", "id"),
        description="The unique ID of the task.",
    )
    title: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("title", "title_query", "name", "task", "task_name", "query"),
        description="Search for task by title.",
    )


class ListTasksInput(BaseModel):
    status: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("status", "state", "filter"),
        description="Filter by status.",
    )
    priority: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("priority", "importance", "level"),
        description="Filter by priority.",
    )
    due_date: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("due_date", "due_at", "date", "day", "due"),
        description="Filter tasks due on a specific day (e.g. 'today', 'tomorrow', '2026-09-30').",
    )
    due_before: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("due_before", "before", "deadline"),
        description="Filter tasks due on or before date/time (e.g. '2026-09-30').",
    )
    query: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("query", "search", "keyword", "title"),
        description="Search keyword in task title or description.",
    )
    limit: int = Field(
        50,
        validation_alias=AliasChoices("limit", "count", "max_results"),
        description="Max number of tasks to return (default 50).",
    )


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
            raw_payload = dict(kwargs)
            if task_id is not None:
                raw_payload["task_id"] = task_id
            if title is not None:
                raw_payload["title"] = title
            validated = GetTaskInput.model_validate(raw_payload)

            task = await get_task(task_id=validated.task_id, title=validated.title, db=self.db)
            if not task:
                return ToolResult(
                    status="error",
                    error_message=f"Task not found (query: id='{validated.task_id}', title='{validated.title}').",
                )
            task_dict = task.model_dump(mode="json")
            ts = get_time_service()
            flag = compute_deadline_flag(task.due_at, is_done=(task.status == TaskStatus.DONE), time_service=ts)
            due_local_str = format_task_due_local(task.due_at, time_service=ts)
            if due_local_str and "at" not in due_local_str:
                task_dict["due_at"] = due_local_str
            task_dict["flag"] = flag
            task_dict["due_date_local"] = due_local_str

            details = [f"status: {task.status.value}"]
            if due_local_str:
                details.append(f"due {due_local_str}")
            if task.priority and task.priority.value not in ("none", "normal"):
                details.append(f"priority: {task.priority.value}")
            if flag == "overdue":
                details.append("OVERDUE")
            if task.description:
                details.append(f"description: {task.description}")
            msg = f"Task '{task.title}' ({', '.join(details)})."

            return ToolResult(
                status="success",
                data={
                    "task": task_dict,
                    "id": task.id,
                    "title": task.title,
                    "flag": flag,
                    "due_date_local": due_local_str,
                    "message": msg,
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
            raw_payload = dict(kwargs)
            if status is not None:
                raw_payload["status"] = status
            if priority is not None:
                raw_payload["priority"] = priority
            if due_date is not None:
                raw_payload["due_date"] = due_date
            if due_before is not None:
                raw_payload["due_before"] = due_before
            if query is not None:
                raw_payload["query"] = query
            if "limit" not in raw_payload and limit is not None:
                raw_payload["limit"] = limit
            validated = ListTasksInput.model_validate(raw_payload)

            tasks = await list_tasks(
                status=validated.status,
                priority=validated.priority,
                due_date=validated.due_date,
                due_before=validated.due_before,
                query=validated.query,
                limit=validated.limit,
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
                t_dict["due_date_local"] = format_task_due_local(t.due_at, time_service=ts)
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

            task_summaries = []
            spoken_items = []
            for t_dict in task_dicts:
                title = t_dict.get("title", "Untitled")
                details = []
                if t_dict.get("due_date_local"):
                    details.append(f"due {t_dict['due_date_local']}")
                if t_dict.get("priority") and t_dict["priority"] not in ("none", "normal"):
                    details.append(f"{t_dict['priority']} priority")
                if t_dict.get("flag") == "overdue":
                    details.append("OVERDUE")
                elif t_dict.get("flag") == "due_today":
                    details.append("due today")
                detail_str = f" ({', '.join(details)})" if details else ""
                task_summaries.append(f"Task: \"{title}\"{detail_str}")

                parts = [f"\"{title}\""]
                if t_dict.get("priority") and t_dict["priority"] not in ("none", "normal"):
                    parts.append(f"({t_dict['priority']} priority)")
                if t_dict.get("due_date_local"):
                    parts.append(f"due {t_dict['due_date_local']}")
                spoken_items.append(" ".join(parts))

            summary = "; ".join(task_summaries) if task_summaries else "No tasks found."
            msg = f"Found {len(tasks)} tasks{note_str}: {summary}." if tasks else "No tasks found."

            spoken_summary = ""
            if tasks:
                if len(spoken_items) == 1:
                    spoken_summary = f"You have 1 active task: {spoken_items[0]}."
                else:
                    items_joined = ", and ".join(spoken_items) if len(spoken_items) == 2 else (", ".join(spoken_items[:-1]) + f", and {spoken_items[-1]}")
                    spoken_summary = f"You have {len(tasks)} active tasks: {items_joined}."

            return ToolResult(
                status="success",
                data={
                    "tasks": task_dicts,
                    "count": len(tasks),
                    "overdue_count": overdue_count,
                    "due_today_count": due_today_count,
                    "summary": summary,
                    "message": msg,
                    "spoken_message": spoken_summary or msg,
                },
            )
        except Exception as exc:
            logger.error("Error listing tasks", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
