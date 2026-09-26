"""
Routine management tools package for Organizer agent (TASK-032).
Exports routine CRUD, pause/resume tools, and registration helper.
"""
from typing import Optional
from poiesis.core.tool_registry import ToolRegistry
from poiesis.database.connection import Database
from poiesis.tools.routines.common import (
    InvalidRoutineError,
    RoutineNotFoundError,
    ToolError,
    compute_next_run,
    parse_recurrence_rule,
)
from poiesis.tools.routines.create import CreateRoutineTool, create_routine
from poiesis.tools.routines.delete import DeleteRoutineTool, delete_routine
from poiesis.tools.routines.pause import PauseRoutineTool, pause_routine
from poiesis.tools.routines.read import GetRoutineTool, ListRoutinesTool, get_routine, list_routines
from poiesis.tools.routines.resume import ResumeRoutineTool, resume_routine
from poiesis.tools.routines.update import UpdateRoutineTool, update_routine

__all__ = [
    # Functions
    "create_routine",
    "get_routine",
    "list_routines",
    "update_routine",
    "pause_routine",
    "resume_routine",
    "delete_routine",
    "parse_recurrence_rule",
    "compute_next_run",
    # Tools
    "CreateRoutineTool",
    "GetRoutineTool",
    "ListRoutinesTool",
    "UpdateRoutineTool",
    "PauseRoutineTool",
    "ResumeRoutineTool",
    "DeleteRoutineTool",
    # Exceptions
    "ToolError",
    "RoutineNotFoundError",
    "InvalidRoutineError",
    # Registration
    "register_routine_tools",
]


def register_routine_tools(registry: ToolRegistry, db: Optional[Database] = None) -> None:
    """Register all routine management tools with the ToolRegistry for the Organizer agent."""
    tools = [
        CreateRoutineTool(db=db),
        GetRoutineTool(db=db),
        ListRoutinesTool(db=db),
        UpdateRoutineTool(db=db),
        PauseRoutineTool(db=db),
        ResumeRoutineTool(db=db),
        DeleteRoutineTool(db=db),
    ]
    for tool in tools:
        if tool.name not in registry._tools:
            registry.register(tool, schema=getattr(tool, "schema", None))
