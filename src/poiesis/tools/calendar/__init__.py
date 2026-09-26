"""
Calendar management tools package for Organizer agent (TASK-033).
Exports event CRUD, availability search tools, and registration helper.
"""
from typing import Optional
from poiesis.core.tool_registry import ToolRegistry
from poiesis.database.connection import Database
from poiesis.tools.calendar.common import (
    EventNotFoundError,
    InvalidEventError,
    TimeSlot,
    ToolError,
    parse_datetime_or_relative,
)
from poiesis.tools.calendar.create_event import CreateEventTool, create_event
from poiesis.tools.calendar.delete_event import DeleteEventTool, delete_event
from poiesis.tools.calendar.find_availability import FindAvailabilityTool, find_free_slots
from poiesis.tools.calendar.read_events import GetEventTool, ListEventsTool, get_event, list_events
from poiesis.tools.calendar.update_event import UpdateEventTool, update_event

__all__ = [
    # Functions
    "create_event",
    "get_event",
    "list_events",
    "update_event",
    "delete_event",
    "find_free_slots",
    "parse_datetime_or_relative",
    # Tools
    "CreateEventTool",
    "GetEventTool",
    "ListEventsTool",
    "UpdateEventTool",
    "DeleteEventTool",
    "FindAvailabilityTool",
    # Models & Exceptions
    "TimeSlot",
    "ToolError",
    "EventNotFoundError",
    "InvalidEventError",
    # Registration
    "register_calendar_tools",
]


def register_calendar_tools(registry: ToolRegistry, db: Optional[Database] = None) -> None:
    """Register all calendar management tools with the ToolRegistry for the Organizer agent."""
    tools = [
        CreateEventTool(db=db),
        GetEventTool(db=db),
        ListEventsTool(db=db),
        UpdateEventTool(db=db),
        DeleteEventTool(db=db),
        FindAvailabilityTool(db=db),
    ]
    for tool in tools:
        if tool.name not in registry._tools:
            registry.register(tool, schema=getattr(tool, "schema", None))
