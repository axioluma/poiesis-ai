"""
Reminder management tools package for Organizer agent (TASK-034).
Exports reminder CRUD tools, scheduling hooks, and registration helper.
"""
from typing import Optional
from poiesis.core.tool_registry import ToolRegistry
from poiesis.database.connection import Database
from poiesis.tools.reminders.common import (
    InvalidReminderError,
    ReminderNotFoundError,
    ToolError,
    parse_remind_time,
)
from poiesis.tools.reminders.create import CreateReminderTool, create_reminder
from poiesis.tools.reminders.delete import DeleteReminderTool, delete_reminder
from poiesis.tools.reminders.read import GetReminderTool, ListRemindersTool, get_reminder, list_reminders
from poiesis.tools.reminders.update import UpdateReminderTool, update_reminder

__all__ = [
    # Functions
    "create_reminder",
    "get_reminder",
    "list_reminders",
    "update_reminder",
    "delete_reminder",
    "parse_remind_time",
    # Tools
    "CreateReminderTool",
    "GetReminderTool",
    "ListRemindersTool",
    "UpdateReminderTool",
    "DeleteReminderTool",
    # Exceptions
    "ToolError",
    "ReminderNotFoundError",
    "InvalidReminderError",
    # Registration
    "register_reminder_tools",
]


def register_reminder_tools(registry: ToolRegistry, db: Optional[Database] = None) -> None:
    """Register all reminder tools with the ToolRegistry for the Organizer agent."""
    tools = [
        CreateReminderTool(db=db),
        GetReminderTool(db=db),
        ListRemindersTool(db=db),
        UpdateReminderTool(db=db),
        DeleteReminderTool(db=db),
    ]
    for tool in tools:
        if tool.name not in registry._tools:
            registry.register(tool, schema=getattr(tool, "schema", None))
