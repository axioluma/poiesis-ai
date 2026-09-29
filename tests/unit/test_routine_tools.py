"""
Unit tests for TASK-032: Routine management tools (create, read, update, pause, resume, delete).
Verifies:
1. Acceptance Criterion: "Add a daily exercise routine at 7 AM" -> creates routine with correct RRULE
2. Acceptance Criterion: "Pause my morning routine" -> sets is_active=False and cancels scheduler job
3. Acceptance Criterion: "Resume my morning routine" -> re-activates and reschedules
4. Full CRUD and pause/resume lifecycle
5. Permission tiers compliance across tools
6. Error handling for missing and invalid routines
7. End-to-end execution via OrganizerAgent
"""
from datetime import datetime, timezone
from pathlib import Path
import pytest

from poiesis.agents.organizer.agent import OrganizerAgent
from poiesis.core.message import Message, Role, ToolCall
from poiesis.core.tool import PermissionTier
from poiesis.core.tool_registry import ToolRegistry
from poiesis.database.connection import Database
from poiesis.database.migrations import run_migrations
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.models import LLMResponse
from poiesis.tools.routines import (
    CreateRoutineTool,
    DeleteRoutineTool,
    GetRoutineTool,
    InvalidRoutineError,
    ListRoutinesTool,
    PauseRoutineTool,
    ResumeRoutineTool,
    RoutineNotFoundError,
    UpdateRoutineTool,
    compute_next_run,
    create_routine,
    delete_routine,
    get_routine,
    list_routines,
    parse_recurrence_rule,
    pause_routine,
    register_routine_tools,
    resume_routine,
    update_routine,
)


async def setup_routine_db(tmp_path: Path) -> Database:
    """Setup a dedicated SQLite database with migrations for routine tests."""
    db_file = tmp_path / "test_routines.db"
    run_migrations(db_file)
    db = Database(db_file)
    await db.connect()
    return db


@pytest.mark.asyncio
async def test_rrule_parsing_and_next_run():
    """Verify natural language and standard RRULE strings parse and compute next run."""
    r1 = parse_recurrence_rule("daily at 7 AM")
    assert "FREQ=DAILY" in r1
    assert "BYHOUR=7" in r1

    r2 = parse_recurrence_rule("every day at 6:30 PM")
    assert "FREQ=DAILY" in r2
    assert "BYHOUR=18" in r2
    assert "BYMINUTE=30" in r2

    r3 = parse_recurrence_rule("FREQ=WEEKLY;BYHOUR=9")
    assert "FREQ=WEEKLY" in r3
    assert "BYHOUR=9" in r3

    # Next run computation
    now = datetime(2026, 9, 26, 6, 0, tzinfo=timezone.utc)
    next_7am = compute_next_run("FREQ=DAILY;BYHOUR=7;BYMINUTE=0", from_dt=now)
    assert next_7am.hour == 7
    assert next_7am.day == 26

    # Past 7am -> next run should be tomorrow (27th)
    after_7am = datetime(2026, 9, 26, 8, 0, tzinfo=timezone.utc)
    next_day_7am = compute_next_run("FREQ=DAILY;BYHOUR=7;BYMINUTE=0", from_dt=after_7am)
    assert next_day_7am.hour == 7
    assert next_day_7am.day == 27


@pytest.mark.asyncio
async def test_acceptance_criteria_daily_exercise_routine(tmp_path: Path):
    """
    Acceptance criterion:
    'Add a daily exercise routine at 7 AM' -> creates routine with correct RRULE and scheduler job.
    """
    db = await setup_routine_db(tmp_path)
    try:
        routine = await create_routine(
            title="Daily exercise",
            recurrence_rule="daily at 7 AM",
            db=db,
        )
        assert routine.id is not None
        assert routine.title == "Daily exercise"
        assert "FREQ=DAILY" in routine.recurrence_rule
        assert "BYHOUR=7" in routine.recurrence_rule
        assert routine.is_active is True
        assert routine.next_run_at is not None

        # Verify scheduler_jobs table row exists and is active
        async with db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT status, is_recurring, job_type FROM scheduler_jobs WHERE entity_id = ?;",
                (routine.id,),
            )
            job = await cursor.fetchone()
            assert job is not None
            assert job[0] == "active"
            assert job[1] == 1
            assert job[2] == "routine"
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_acceptance_criteria_pause_and_resume_routine(tmp_path: Path):
    """
    Acceptance criteria:
    - 'Pause my morning routine' -> sets is_active=False and cancels/pauses the scheduler job
    - 'Resume my morning routine' -> re-activates and reschedules
    """
    db = await setup_routine_db(tmp_path)
    try:
        # Create initial routine
        routine = await create_routine(
            title="Morning meditation",
            recurrence_rule="FREQ=DAILY;BYHOUR=6;BYMINUTE=30",
            db=db,
        )
        assert routine.is_active is True

        # 1. PAUSE ROUTINE
        paused = await pause_routine(title="morning meditation", db=db)
        assert paused.id == routine.id
        assert paused.is_active is False

        # Verify scheduler job is paused
        async with db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT status FROM scheduler_jobs WHERE entity_id = ?;",
                (routine.id,),
            )
            job = await cursor.fetchone()
            assert job is not None
            assert job[0] == "paused"

        # 2. RESUME ROUTINE
        resumed = await resume_routine(title="morning meditation", db=db)
        assert resumed.id == routine.id
        assert resumed.is_active is True
        assert resumed.next_run_at is not None

        # Verify scheduler job is re-activated
        async with db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT status FROM scheduler_jobs WHERE entity_id = ?;",
                (routine.id,),
            )
            job = await cursor.fetchone()
            assert job is not None
            assert job[0] == "active"
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_routine_crud_cycle(tmp_path: Path):
    """Verify full CRUD lifecycle: create -> read -> update -> delete."""
    db = await setup_routine_db(tmp_path)
    try:
        # 1. Create
        routine = await create_routine(
            title="Evening reading",
            description="Read 20 pages",
            recurrence_rule="daily at 9 PM",
            db=db,
        )

        # 2. Read (get_routine)
        fetched = await get_routine(routine_id=routine.id, db=db)
        assert fetched is not None
        assert fetched.title == "Evening reading"
        assert fetched.description == "Read 20 pages"

        # 3. Read (list_routines)
        all_routines = await list_routines(db=db)
        assert len(all_routines) == 1
        active_routines = await list_routines(active_only=True, db=db)
        assert len(active_routines) == 1

        # 4. Update
        updated = await update_routine(
            routine_id=routine.id,
            title="Night reading and journaling",
            recurrence_rule="daily at 10 PM",
            db=db,
        )
        assert updated.title == "Night reading and journaling"
        assert "BYHOUR=22" in updated.recurrence_rule

        # 5. Delete
        await delete_routine(routine_id=routine.id, db=db)
        after_del = await get_routine(routine_id=routine.id, db=db)
        assert after_del is None

        # Verify scheduler job was also deleted
        async with db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT COUNT(*) FROM scheduler_jobs WHERE entity_id = ?;",
                (routine.id,),
            )
            count = (await cursor.fetchone())[0]
            assert count == 0
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_routine_tools_permission_tiers(tmp_path: Path):
    """Verify permission tiers match PRD and safety policy."""
    db = await setup_routine_db(tmp_path)
    try:
        assert CreateRoutineTool(db=db).permission_tier == PermissionTier.MEDIUM
        assert GetRoutineTool(db=db).permission_tier == PermissionTier.LOW
        assert ListRoutinesTool(db=db).permission_tier == PermissionTier.LOW
        assert UpdateRoutineTool(db=db).permission_tier == PermissionTier.MEDIUM
        assert PauseRoutineTool(db=db).permission_tier == PermissionTier.MEDIUM
        assert ResumeRoutineTool(db=db).permission_tier == PermissionTier.MEDIUM
        assert DeleteRoutineTool(db=db).permission_tier == PermissionTier.HIGH
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_routine_tools_error_handling(tmp_path: Path):
    """Verify clean exceptions and error ToolResult responses on invalid requests."""
    db = await setup_routine_db(tmp_path)
    try:
        # 1. Invalid empty title
        with pytest.raises(InvalidRoutineError):
            await create_routine(title="", db=db)

        # 2. Get non-existent routine
        get_tool = GetRoutineTool(db=db)
        res_get = await get_tool.execute(routine_id="bad_id")
        assert res_get.status == "error"
        assert "not found" in res_get.error_message.lower()

        # 3. Pause non-existent routine
        pause_tool = PauseRoutineTool(db=db)
        res_pause = await pause_tool.execute(title="ghost routine")
        assert res_pause.status == "error"
        assert "not found" in res_pause.error_message.lower()
    finally:
        await db.disconnect()


class MockOrganizerRoutineLLM(BaseLLMClient):
    def __init__(self, responses):
        self.responses = list(responses)

    async def generate(self, messages, tools=None, context=None):
        return self.responses.pop(0)

    async def stream(self, messages, context=None):
        yield "mock"

    async def generate_structured(self, messages, schema, context=None):
        return schema()


@pytest.mark.asyncio
async def test_routine_tools_via_organizer_agent(tmp_path: Path):
    """Verify OrganizerAgent discovers registered routine tools and executes them end-to-end."""
    db = await setup_routine_db(tmp_path)
    try:
        registry = ToolRegistry()
        register_routine_tools(registry, db=db)

        # 1. Mock creating routine via Organizer
        step1 = LLMResponse(
            tool_calls=[
                ToolCall(
                    id="call_create_routine",
                    name="create_routine",
                    arguments={"title": "Morning Yoga", "recurrence_rule": "daily at 7 AM"},
                )
            ]
        )
        step2 = LLMResponse(content="Routine 'Morning Yoga' created successfully.")
        mock_llm = MockOrganizerRoutineLLM([step1, step2])

        agent = OrganizerAgent(llm=mock_llm, tool_registry=registry)
        res = await agent.run(Message(role=Role.USER, content="Add a morning yoga routine every day at 7 AM"))

        assert "created" in res.content.lower()
        assert len(res.tool_calls) == 1
        assert res.tool_calls[0].name == "create_routine"

        # Verify routine exists in DB
        routines = await list_routines(db=db)
        assert len(routines) == 1
        assert routines[0].title == "Morning Yoga"
        assert "BYHOUR=7" in routines[0].recurrence_rule
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_routine_voice_resolution_and_empty_id_handling(tmp_path: Path):
    """
    Verify voice query resilience:
    1. 'cycling routine' matches 'Cycling at 6 PM'
    2. 'meditation routine' matches 'Morning Meditation'
    3. Handles empty string routine_id='' and title_query parameter
    """
    db = await setup_routine_db(tmp_path)
    try:
        # Create two routines as saved by the LLM in real usage
        r1 = await create_routine(
            title="Cycling at 6 PM",
            description="Daily cycling routine",
            recurrence_rule="FREQ=DAILY;BYHOUR=18",
            db=db,
        )
        r2 = await create_routine(
            title="Morning Meditation",
            description="Daily mindfulness practice",
            recurrence_rule="FREQ=DAILY;BYDAY=MO,TU,WE,TH,FR;BYHOUR=7;BYMINUTE=0",
            db=db,
        )

        # 1. Pause cycling routine via PauseRoutineTool with voice variation title='cycling routine'
        pause_tool = PauseRoutineTool(db=db)
        pause_res = await pause_tool.execute(title="cycling routine")
        assert pause_res.status == "success"
        assert pause_res.data["title"] == "Cycling at 6 PM"
        assert pause_res.data["is_active"] is False

        # Verify in DB
        paused_r1 = await get_routine(routine_id=r1.id, db=db)
        assert paused_r1.is_active is False

        # 2. Resume cycling routine via ResumeRoutineTool with title_query='cycling' and routine_id=''
        resume_tool = ResumeRoutineTool(db=db)
        resume_res = await resume_tool.execute(routine_id="", title_query="cycling")
        assert resume_res.status == "success"
        assert resume_res.data["title"] == "Cycling at 6 PM"
        assert resume_res.data["is_active"] is True

        # 3. List routines with voice query 'cycling routine'
        list_tool = ListRoutinesTool(db=db)
        list_res = await list_tool.execute(query="cycling routine")
        assert list_res.status == "success"
        assert list_res.data["count"] == 1
        assert list_res.data["routines"][0]["title"] == "Cycling at 6 PM"

        # 4. Get routine with title_query='meditation routine' and routine_id=''
        get_tool = GetRoutineTool(db=db)
        get_res = await get_tool.execute(routine_id="", title_query="meditation routine")
        assert get_res.status == "success"
        assert get_res.data["title"] == "Morning Meditation"

        # 5. Delete routine with title_query='meditation routine' and routine_id=''
        delete_tool = DeleteRoutineTool(db=db)
        del_res = await delete_tool.execute(routine_id="", title_query="meditation routine")
        assert del_res.status == "success"

        # Verify Morning Meditation is deleted
        check_r2 = await get_routine(routine_id=r2.id, db=db)
        assert check_r2 is None

        # Verify Cycling at 6 PM is still present
        check_r1 = await get_routine(routine_id=r1.id, db=db)
        assert check_r1 is not None
        assert check_r1.title == "Cycling at 6 PM"
    finally:
        await db.disconnect()

