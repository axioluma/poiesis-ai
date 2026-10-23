"""
Routine reading and listing tools for Organizer agent (TASK-032).
Retrieves routines by ID, title, active status, or search query.
"""
import re
from typing import Any, Dict, List, Optional

from poiesis.core.time_service import get_time_service
from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.models import RoutineModel
from poiesis.observability.logging import get_logger
from poiesis.tools.routines.common import ROUTINE_STOPWORDS, get_db, resolve_routine_by_id_or_title

from pydantic import BaseModel, Field, AliasChoices

logger = get_logger("tools.routines.read")


class GetRoutineInput(BaseModel):
    routine_id: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("routine_id", "id"),
        description="The unique ID of the routine.",
    )
    title: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("title", "title_query", "name", "routine_name", "query"),
        description="Search routine by title.",
    )


class ListRoutinesInput(BaseModel):
    active_only: bool = Field(
        False,
        validation_alias=AliasChoices("active_only", "active"),
        description="If true, returns only active routines.",
    )
    query: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("query", "search", "title", "keyword"),
        description="Filter routines by title or description keyword.",
    )


async def get_routine(
    routine_id: Optional[str] = None,
    title: Optional[str] = None,
    title_query: Optional[str] = None,
    db: Optional[Database] = None,
) -> Optional[RoutineModel]:
    """Retrieve a single routine by ID or title search."""
    active_db = await get_db(db)
    search_title = (title_query or title or "").strip() or None
    clean_id = routine_id.strip() if routine_id and routine_id.strip() and routine_id.strip().lower() != "none" else None

    async with active_db.transaction() as conn:
        row = await resolve_routine_by_id_or_title(conn, routine_id=clean_id, title=search_title)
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

    if query and query.strip():
        sql += " AND (LOWER(title) LIKE ? OR LOWER(COALESCE(description, '')) LIKE ?)"
        pattern = f"%{query.lower().strip()}%"
        params.extend([pattern, pattern])

    sql += " ORDER BY is_active DESC, next_run_at ASC, created_at DESC;"

    async with active_db.transaction() as conn:
        cursor = await conn.execute(sql, params)
        rows = await cursor.fetchall()
        results = [RoutineModel.from_row(dict(r)) for r in rows]

        # If direct substring match yields nothing, attempt content word matching
        if not results and query and query.strip():
            stripped_words = [w for w in re.findall(r"\b\w+\b", query.lower()) if w not in ROUTINE_STOPWORDS]
            if stripped_words:
                fallback_sql = "SELECT * FROM routines WHERE 1=1"
                fallback_params: List[Any] = []
                if active_only:
                    fallback_sql += " AND is_active = 1"
                word_clauses = []
                for sw in stripped_words:
                    word_clauses.append("(LOWER(title) LIKE ? OR LOWER(COALESCE(description, '')) LIKE ?)")
                    p = f"%{sw}%"
                    fallback_params.extend([p, p])
                fallback_sql += f" AND ({' OR '.join(word_clauses)})"
                fallback_sql += " ORDER BY is_active DESC, next_run_at ASC, created_at DESC;"
                c2 = await conn.execute(fallback_sql, fallback_params)
                r2 = await c2.fetchall()
                results = [RoutineModel.from_row(dict(r)) for r in r2]

        return results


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
                "title_query": {"type": "string", "description": "Alternative title query parameter."},
            },
        },
    )

    def __init__(self, db: Optional[Database] = None) -> None:
        self.db = db

    async def execute(
        self,
        routine_id: Optional[str] = None,
        title: Optional[str] = None,
        title_query: Optional[str] = None,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            raw_payload = dict(kwargs)
            if routine_id is not None:
                raw_payload["routine_id"] = routine_id
            if title is not None:
                raw_payload["title"] = title
            if title_query is not None:
                raw_payload["title_query"] = title_query
            validated = GetRoutineInput.model_validate(raw_payload)

            clean_id = validated.routine_id.strip() if validated.routine_id and validated.routine_id.strip() and validated.routine_id.strip().lower() != "none" else None
            search_title = validated.title

            routine = await get_routine(routine_id=clean_id, title=search_title, title_query=search_title, db=self.db)
            if not routine:
                return ToolResult(
                    status="error",
                    error_message=f"Routine not found (query: id='{clean_id}', title='{search_title}').",
                )
            ts = get_time_service()
            r_dict = routine.model_dump(mode="json")
            if routine.next_run_at:
                local_next = ts.from_utc(routine.next_run_at)
                r_dict["next_run_local"] = local_next.strftime("%b %d at %I:%M %p").replace(" 0", " ")

            # Format concise voice-first summary
            time_str = ""
            h_match = re.search(r"BYHOUR=(\d+)", routine.recurrence_rule or "", re.IGNORECASE)
            m_match = re.search(r"BYMINUTE=(\d+)", routine.recurrence_rule or "", re.IGNORECASE)
            if h_match:
                h = int(h_match.group(1))
                m = int(m_match.group(1)) if m_match else 0
                ampm = "AM" if h < 12 else "PM"
                h_12 = h if 1 <= h <= 12 else (h - 12 if h > 12 else 12)
                time_str = f" at {h_12}:{m:02d} {ampm}" if m else f" at {h_12} {ampm}"

            freq_str = "daily"
            if "WEEKLY" in (routine.recurrence_rule or "").upper():
                freq_str = "weekly"
            elif "MONTHLY" in (routine.recurrence_rule or "").upper():
                freq_str = "monthly"

            spoken = f"Your {routine.title} routine is set for {freq_str}{time_str}."

            return ToolResult(
                status="success",
                data={
                    "routine": r_dict,
                    "id": routine.id,
                    "title": routine.title,
                    "spoken_message": spoken,
                    "message": spoken,
                },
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
            raw_payload = dict(kwargs)
            if "active_only" not in raw_payload and active_only is not None:
                raw_payload["active_only"] = active_only
            if query is not None:
                raw_payload["query"] = query
            validated = ListRoutinesInput.model_validate(raw_payload)

            routines = await list_routines(active_only=validated.active_only, query=validated.query, db=self.db)
            ts = get_time_service()
            routine_dicts = []
            formatted_list = []
            for r in routines:
                rd = r.model_dump(mode="json")
                if r.next_run_at:
                    local_next = ts.from_utc(r.next_run_at)
                    rd["next_run_local"] = local_next.strftime("%b %d at %I:%M %p").replace(" 0", " ")
                routine_dicts.append(rd)

                time_str = ""
                h_match = re.search(r"BYHOUR=(\d+)", r.recurrence_rule or "", re.IGNORECASE)
                m_match = re.search(r"BYMINUTE=(\d+)", r.recurrence_rule or "", re.IGNORECASE)
                if h_match:
                    h = int(h_match.group(1))
                    m = int(m_match.group(1)) if m_match else 0
                    ampm = "AM" if h < 12 else "PM"
                    h_12 = h if 1 <= h <= 12 else (h - 12 if h > 12 else 12)
                    time_str = f" at {h_12}:{m:02d} {ampm}" if m else f" at {h_12} {ampm}"
                freq_str = "daily"
                if "BYDAY=MO,TU,WE,TH,FR" in (r.recurrence_rule or "").upper() or "WEEKDAY" in (r.recurrence_rule or "").upper():
                    freq_str = "every weekday"
                elif "WEEKLY" in (r.recurrence_rule or "").upper():
                    freq_str = "weekly"
                elif "MONTHLY" in (r.recurrence_rule or "").upper():
                    freq_str = "monthly"
                status_str = "" if r.is_active else " (paused)"
                formatted_list.append(f"{r.title}{status_str} {freq_str}{time_str}".strip())

            if routines:
                summary = ", ".join(formatted_list)
                routine_word = "routine" if len(routines) == 1 else "routines"
                msg = f"You have {len(routines)} active {routine_word}: {summary}."
            else:
                summary = "No active routines."
                msg = "You don't have any active routines set up."

            return ToolResult(
                status="success",
                data={
                    "routines": routine_dicts,
                    "count": len(routines),
                    "summary": summary,
                    "spoken_message": msg,
                    "message": msg,
                },
            )
        except Exception as exc:
            logger.error("Error listing routines", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
