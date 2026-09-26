"""
Routine reading and listing tools for Organizer agent (TASK-032).
Retrieves routines by ID, title, active status, or search query.
"""
from typing import Any, Dict, List, Optional

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.models import RoutineModel
from poiesis.observability.logging import get_logger
from poiesis.tools.routines.common import get_db, resolve_routine_by_id_or_title

logger = get_logger("tools.routines.read")


async def get_routine(
    routine_id: Optional[str] = None,
    title: Optional[str] = None,
    db: Optional[Database] = None,
) -> Optional[RoutineModel]:
    """Retrieve a single routine by ID or title search."""
    active_db = await get_db(db)
    async with active_db.transaction() as conn:
        row = await resolve_routine_by_id_or_title(conn, routine_id=routine_id, title=title)
        if row:
            return RoutineModel.from_row(row)
    return None


async def list_routines(
    active_only: bool = False,
    query: Optional[str] = None,
    db: Optional[Database] = None,
) -> List[RoutineModel]:
    """List routines with optional active_only filter or query search."""
    active_db = await get_db(db)
    sql = "SELECT * FROM routines WHERE 1=1"
    params: List[Any] = []

    if active_only:
        sql += " AND is_active = 1"

    if query:
        sql += " AND (LOWER(title) LIKE ? OR LOWER(COALESCE(description, '')) LIKE ?)"
        pattern = f"%{query.lower().strip()}%"
        params.extend([pattern, pattern])

    sql += " ORDER BY is_active DESC, next_run_at ASC, created_at DESC;"

    async with active_db.transaction() as conn:
        cursor = await conn.execute(sql, params)
        rows = await cursor.fetchall()
        return [RoutineModel.from_row(dict(r)) for r in rows]


class GetRoutineTool(BaseTool):
    """Tier 1 tool for retrieving a single routine by ID or title."""
    name: str = "get_routine"
    description: str = "Retrieve routine details by ID or title search."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="get_routine",
        description="Retrieve routine details by ID or title search.",
        parameters={
            "type": "object",
            "properties": {
                "routine_id": {"type": "string", "description": "The unique ID of the routine."},
                "title": {"type": "string", "description": "Search routine by title."},
            },
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(self, routine_id: Optional[str] = None, title: Optional[str] = None, **kwargs: Any) -> ToolResult:
        try:
            routine = await get_routine(routine_id=routine_id, title=title, db=self.db)
            if not routine:
                return ToolResult(
                    status="error",
                    error_message=f"Routine not found (query: id='{routine_id}', title='{title}').",
                )
            return ToolResult(
                status="success",
                data={"routine": routine.model_dump(mode="json"), "id": routine.id, "title": routine.title},
            )
        except Exception as exc:
            logger.error("Error retrieving routine", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))


class ListRoutinesTool(BaseTool):
    """Tier 1 tool for listing routines."""
    name: str = "list_routines"
    description: str = "List routines with optional active_only filter or title search."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="list_routines",
        description="List routines with optional active_only filter or title search.",
        parameters={
            "type": "object",
            "properties": {
                "active_only": {"type": "boolean", "description": "If true, returns only active routines."},
                "query": {"type": "string", "description": "Filter routines by title or description keyword."},
            },
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(self, active_only: bool = False, query: Optional[str] = None, **kwargs: Any) -> ToolResult:
        try:
            routines = await list_routines(active_only=active_only, query=query, db=self.db)
            return ToolResult(
                status="success",
                data={
                    "routines": [r.model_dump(mode="json") for r in routines],
                    "count": len(routines),
                    "message": f"Found {len(routines)} routines.",
                },
            )
        except Exception as exc:
            logger.error("Error listing routines", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
