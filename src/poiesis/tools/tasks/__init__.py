"""
Task management tools package for Organizer agent (TASK-031).
Exports task CRUD tools and registration helper.
"""
from typing import Optional
from poiesis.core.tool_registry import ToolRegistry
from poiesis.database.connection import Database
from poiesis.tools.tasks.common import (
    InvalidTaskError,
    TaskNotFoundError,
    ToolError,
    compute_deadline_flag,
)
from poiesis.tools.tasks.complete import CompleteTaskTool, complete_task
from poiesis.tools.tasks.create import CreateTaskTool, create_task
from poiesis.tools.tasks.delete import BulkDeleteTasksTool, DeleteTaskTool, bulk_delete_tasks, delete_task
from poiesis.tools.tasks.prioritize import PrioritizeTaskTool, set_priority
from poiesis.tools.tasks.read import GetTaskTool, ListTasksTool, get_task, list_tasks
from poiesis.tools.tasks.update import UpdateTaskTool, update_task

__all__ = [
    # Functions
    "create_task",
    "get_task",
    "list_tasks",
    "compute_deadline_flag",
    "update_task",
    "complete_task",
    "set_priority",
    "delete_task",
    "bulk_delete_tasks",
    # Tools
    "CreateTaskTool",
    "GetTaskTool",
    "ListTasksTool",
    "UpdateTaskTool",
    "CompleteTaskTool",
    "PrioritizeTaskTool",
    "DeleteTaskTool",
    "BulkDeleteTasksTool",
    # Exceptions
    "ToolError",
    "TaskNotFoundError",
    "InvalidTaskError",
    # Registration
    "register_task_tools",
]


def register_task_tools(registry: ToolRegistry, db: Optional[Database] = None) -> None:
    """Register all task management tools with the ToolRegistry for the Organizer agent."""
    tools = [
        CreateTaskTool(db=db),
        GetTaskTool(db=db),
        ListTasksTool(db=db),
        UpdateTaskTool(db=db),
        CompleteTaskTool(db=db),
        PrioritizeTaskTool(db=db),
        DeleteTaskTool(db=db),
        BulkDeleteTasksTool(db=db),
    ]
    for tool in tools:
        if tool.name not in registry._tools:
            registry.register(tool, schema=getattr(tool, "schema", None))
