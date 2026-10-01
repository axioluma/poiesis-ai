"""
Unit tests for TASK-031: Task management tools (create, read, update, complete, prioritize, delete, bulk delete).
Verifies:
1. Full CRUD lifecycle (create -> read -> update -> complete -> delete)
2. Acceptance Criterion: Finding task by title and completing ("Mark the Poiesis review task as done")
3. Permission tiers across all tools (Tier 1/2 for read/write, Tier 3 for delete, Tier 4 for bulk delete)
4. Filters in list_tasks (status, priority, due_before, search query)
5. Pydantic validation and error handling for missing/invalid tasks
6. End-to-end execution through OrganizerAgent and ToolRegistry
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pytest

from poiesis.agents.organizer.agent import OrganizerAgent
from poiesis.core.message import Message, Role, ToolCall
from poiesis.core.tool import PermissionTier
from poiesis.core.tool_registry import ToolRegistry
from poiesis.database.connection import Database
from poiesis.database.migrations import run_migrations
from poiesis.database.models import Priority, TaskStatus
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.models import LLMResponse
from poiesis.tools.tasks import (
    BulkDeleteTasksTool,
    CompleteTaskTool,
    CreateTaskTool,
    DeleteTaskTool,
    GetTaskTool,
    InvalidTaskError,
    ListTasksTool,
    PrioritizeTaskTool,
    TaskNotFoundError,
    UpdateTaskTool,
    bulk_delete_tasks,
    complete_task,
    create_task,
    delete_task,
    get_task,
    list_tasks,
    register_task_tools,
    set_priority,
    update_task,
)
from poiesis.tools.tasks.common import format_task_due_local, resolve_task_by_id_or_title


async def setup_task_env(tmp_path: Path) -> Database:
    """Setup a dedicated SQLite database with migrations for task tests."""
    db_file = tmp_path / "test_tasks.db"
    run_migrations(db_file)
    db = Database(db_file)
    await db.connect()
    return db


@pytest.mark.asyncio
async def test_task_full_crud_cycle(tmp_path: Path):
    """
    Acceptance criterion:
    Full CRUD cycle works: create -> read -> update -> complete -> delete
    """
    db = await setup_task_env(tmp_path)
    try:
        # 1. CREATE
        task = await create_task(
            title="Review contract",
            description="Review clauses 3 and 4",
            priority="high",
            due_at="2026-09-30T17:00:00Z",
            db=db,
        )
        assert task.id is not None
        assert task.title == "Review contract"
        assert task.priority == Priority.HIGH
        assert task.status == TaskStatus.TODO
        assert task.due_at is not None
        assert task.due_at.year == 2026

        # 2. READ (get_task)
        fetched = await get_task(task_id=task.id, db=db)
        assert fetched is not None
        assert fetched.id == task.id
        assert fetched.title == "Review contract"
        assert fetched.description == "Review clauses 3 and 4"

        # 3. UPDATE
        updated = await update_task(
            task_id=task.id,
            title="Review NDA and contract",
            priority="critical",
            db=db,
        )
        assert updated.title == "Review NDA and contract"
        assert updated.priority == Priority.CRITICAL

        # 4. COMPLETE
        completed = await complete_task(task_id=task.id, db=db)
        assert completed.status == TaskStatus.DONE
        assert completed.completed_at is not None

        # 5. DELETE
        await delete_task(task_id=task.id, db=db)
        after_del = await get_task(task_id=task.id, db=db)
        assert after_del is None
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_find_by_title_and_complete(tmp_path: Path):
    """
    Acceptance criterion:
    'Mark the Poiesis review task as done' — Organizer finds the task by title search and marks it complete.
    """
    db = await setup_task_env(tmp_path)
    try:
        t1 = await create_task(title="Prepare slides", db=db)
        t2 = await create_task(title="Poiesis review task", priority="high", db=db)

        # Complete using partial title
        completed = await complete_task(title="poiesis review", db=db)
        assert completed.id == t2.id
        assert completed.status == TaskStatus.DONE
        assert completed.completed_at is not None

        # Verify state in DB
        refreshed_t1 = await get_task(task_id=t1.id, db=db)
        assert refreshed_t1.status == TaskStatus.TODO
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_delete_task_by_title_cleans_up_duplicates(tmp_path: Path):
    """Verify that delete_task by title cleans up duplicate rows with matching title."""
    db = await setup_task_env(tmp_path)
    try:
        t1 = await create_task(title="Review security patch", priority="high", db=db)
        t2 = await create_task(title="Review security patch", priority="high", db=db)
        t3 = await create_task(title="Buy groceries", priority="medium", db=db)

        # Delete by title should remove both duplicate security patch tasks
        await delete_task(title="review security patch", db=db)

        remaining = await list_tasks(db=db)
        assert len(remaining) == 1
        assert remaining[0].id == t3.id
        assert remaining[0].title == "Buy groceries"
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_list_tasks_filtering(tmp_path: Path):
    """Verify list_tasks with status, priority, due_before, and query filters."""
    db = await setup_task_env(tmp_path)
    try:
        now = datetime.now(timezone.utc)
        t_tomorrow = (now + timedelta(days=1)).isoformat()
        t_next_week = (now + timedelta(days=7)).isoformat()

        await create_task(title="Buy milk", priority="low", due_at=t_tomorrow, db=db)
        await create_task(title="Buy groceries", priority="medium", due_at=t_next_week, db=db)
        t_done = await create_task(title="Submit expense report", priority="high", db=db)
        await complete_task(task_id=t_done.id, db=db)

        # 1. Filter by status
        todos = await list_tasks(status="todo", db=db)
        assert len(todos) == 2
        dones = await list_tasks(status="done", db=db)
        assert len(dones) == 1
        assert dones[0].title == "Submit expense report"

        # 2. Filter by priority
        highs = await list_tasks(priority="high", db=db)
        assert len(highs) == 1

        # 3. Filter by query
        buys = await list_tasks(query="buy", db=db)
        assert len(buys) == 2

        # 4. Filter by due_before (tomorrow)
        due_soon = await list_tasks(due_before="tomorrow", db=db)
        assert len(due_soon) >= 1
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_prioritize_task(tmp_path: Path):
    """Verify set_priority changes priority by ID and title."""
    db = await setup_task_env(tmp_path)
    try:
        task = await create_task(title="Write documentation", priority="low", db=db)
        assert task.priority == Priority.LOW

        updated = await set_priority(task_id=task.id, priority="high", db=db)
        assert updated.priority == Priority.HIGH

        # By title search
        updated_title = await set_priority(title="Write documentation", priority="critical", db=db)
        assert updated_title.priority == Priority.CRITICAL
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_bulk_delete_tasks(tmp_path: Path):
    """Verify bulk_delete_tasks deletes multiple tasks by IDs or status."""
    db = await setup_task_env(tmp_path)
    try:
        t1 = await create_task(title="Task 1", db=db)
        t2 = await create_task(title="Task 2", db=db)
        t3 = await create_task(title="Task 3", db=db)

        # Delete specific IDs
        del_count = await bulk_delete_tasks(ids=[t1.id, t2.id], db=db)
        assert del_count == 2

        remaining = await list_tasks(db=db)
        assert len(remaining) == 1
        assert remaining[0].id == t3.id

        # Complete remaining and bulk delete by status ('completed' synonym for 'done')
        await complete_task(task_id=t3.id, db=db)
        del_status = await bulk_delete_tasks(status="completed", db=db)
        assert del_status == 1

        empty_list = await list_tasks(db=db)
        assert len(empty_list) == 0
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_task_tools_permission_tiers(tmp_path: Path):
    """Verify declared permission tiers match PRD and safety specs."""
    db = await setup_task_env(tmp_path)
    try:
        assert CreateTaskTool(db=db).permission_tier == PermissionTier.MEDIUM
        assert GetTaskTool(db=db).permission_tier == PermissionTier.LOW
        assert ListTasksTool(db=db).permission_tier == PermissionTier.LOW
        assert UpdateTaskTool(db=db).permission_tier == PermissionTier.MEDIUM
        assert CompleteTaskTool(db=db).permission_tier == PermissionTier.MEDIUM
        assert PrioritizeTaskTool(db=db).permission_tier == PermissionTier.MEDIUM
        assert DeleteTaskTool(db=db).permission_tier == PermissionTier.HIGH
        assert BulkDeleteTasksTool(db=db).permission_tier == PermissionTier.CRITICAL
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_task_tools_error_handling(tmp_path: Path):
    """Verify clean exceptions and ToolResult errors on missing or invalid tasks."""
    db = await setup_task_env(tmp_path)
    try:
        # 1. Empty title validation error
        with pytest.raises(InvalidTaskError):
            await create_task(title="", db=db)

        # 2. Tool execution on non-existent task returns error ToolResult
        get_tool = GetTaskTool(db=db)
        res_get = await get_tool.execute(task_id="non_existent_id")
        assert res_get.status == "error"
        assert "not found" in res_get.error_message.lower()

        complete_tool = CompleteTaskTool(db=db)
        res_comp = await complete_tool.execute(title="non existent task")
        assert res_comp.status == "error"
        assert "not found" in res_comp.error_message.lower()
    finally:
        await db.disconnect()


class MockOrganizerLLM(BaseLLMClient):
    def __init__(self, responses):
        self.responses = list(responses)

    async def generate(self, messages, tools=None, context=None):
        return self.responses.pop(0)

    async def stream(self, messages, context=None):
        yield "mock"

    async def generate_structured(self, messages, schema, context=None):
        return schema()


@pytest.mark.asyncio
async def test_task_tools_via_organizer_agent(tmp_path: Path):
    """Verify OrganizerAgent discovers registered task tools and executes them end-to-end."""
    db = await setup_task_env(tmp_path)
    try:
        registry = ToolRegistry()
        register_task_tools(registry, db=db)

        # 1. Mock creating a task through Organizer
        step1 = LLMResponse(
            tool_calls=[
                ToolCall(
                    id="call_create",
                    name="create_task",
                    arguments={"title": "Review the contract", "priority": "high"},
                )
            ]
        )
        step2 = LLMResponse(content="Task 'Review the contract' has been created.")
        mock_llm = MockOrganizerLLM([step1, step2])

        agent = OrganizerAgent(llm=mock_llm, tool_registry=registry)
        res = await agent.run(Message(role=Role.USER, content="Create a task to review the contract with high priority"))

        assert "created" in res.content.lower()
        assert len(res.tool_calls) == 1
        assert res.tool_calls[0].name == "create_task"

        # Verify task actually exists in DB
        tasks = await list_tasks(db=db)
        assert len(tasks) == 1
        assert tasks[0].title == "Review the contract"
        assert tasks[0].priority == Priority.HIGH
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_resolve_task_stemmed_and_voice_variations(tmp_path: Path):
    """
    Verify voice variation and stem resolution:
    - 'grocery shopping' matches 'Buy groceries'
    - 'grocery' matches 'Buy groceries'
    - 'security patch' matches 'Review security patch'
    - task_id passed as text name falls back cleanly to title lookup
    """
    db = await setup_task_env(tmp_path)
    try:
        t1 = await create_task(title="Buy groceries", priority="medium", db=db)
        t2 = await create_task(title="Review security patch", priority="high", db=db)

        async with db.transaction() as conn:
            # 1. 'grocery shopping' -> 'Buy groceries'
            m1 = await resolve_task_by_id_or_title(conn, title="grocery shopping")
            assert m1 is not None
            assert m1["id"] == t1.id

            # 2. 'grocery' -> 'Buy groceries'
            m2 = await resolve_task_by_id_or_title(conn, title="grocery")
            assert m2 is not None
            assert m2["id"] == t1.id

            # 3. 'security patch' -> 'Review security patch'
            m3 = await resolve_task_by_id_or_title(conn, title="security patch")
            assert m3 is not None
            assert m3["id"] == t2.id

            # 4. Fallback when model passes task_id="grocery shopping"
            m4 = await resolve_task_by_id_or_title(conn, task_id="grocery shopping")
            assert m4 is not None
            assert m4["id"] == t1.id

        # 5. Delete by voice variation 'grocery'
        await delete_task(title="grocery", db=db)
        remaining = await list_tasks(db=db)
        assert len(remaining) == 1
        assert remaining[0].id == t2.id
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_bulk_delete_tasks_string_coercion_and_all_flag(tmp_path: Path):
    """
    Verify bulk delete handles LLM string coercion:
    - all_tasks='true' as string
    - status='all_tasks' as string
    - ids='[]' as string representation
    """
    db = await setup_task_env(tmp_path)
    try:
        await create_task(title="Task A", db=db)
        await create_task(title="Task B", db=db)
        await create_task(title="Task C", db=db)
        tasks = await list_tasks(db=db)
        assert len(tasks) == 3

        # Exactly simulates LLM function calling arguments from live test:
        # arguments={'status': 'all_tasks', 'ids': '[]', 'all_tasks': 'true'}
        tool = BulkDeleteTasksTool(db=db)
        res = await tool.execute(status="all_tasks", ids="[]", all_tasks="true")
        assert res.status == "success"
        assert res.data["deleted_count"] == 3

        after = await list_tasks(db=db)
        assert len(after) == 0
    finally:
        await db.disconnect()


def test_format_task_due_local_suppresses_1159_pm():
    """Verify that end-of-day sentinels (23:59:59) suppress artificial '11:59 PM' timestamps."""
    from poiesis.core.time_service import TimeService
    ts = TimeService(timezone_str="Asia/Kolkata")

    # EOD datetime (e.g. 23:59:59 local)
    target_d = datetime(2026, 9, 30, 23, 59, 59, tzinfo=ts.user_timezone)
    target_utc = ts.to_utc(target_d)

    formatted = format_task_due_local(target_utc, time_service=ts)
    assert formatted is not None
    assert "11:59" not in formatted
    assert "Wednesday, Sep 30, 2026" in formatted

    # Timed datetime (e.g. 5:00 PM local)
    timed_d = datetime(2026, 9, 30, 17, 0, 0, tzinfo=ts.user_timezone)
    timed_utc = ts.to_utc(timed_d)
    formatted_timed = format_task_due_local(timed_utc, time_service=ts)
    assert formatted_timed is not None
    assert "5:00 PM" in formatted_timed
    assert "Wednesday, Sep 30, 2026 at 5:00 PM" in formatted_timed


def test_parse_due_date_guards_against_past_year():
    """Verify that parse_due_date defends against hallucinated past years (e.g. 2024)."""
    from poiesis.core.time_service import get_time_service
    from poiesis.tools.tasks.common import parse_due_date

    ts = get_time_service()
    curr_year = ts.local_now().year

    # Passing a 2024 timestamp should be corrected to current year
    parsed = parse_due_date("2024-03-22T04:30:00Z")
    assert parsed is not None
    local_parsed = ts.from_utc(parsed)
    assert local_parsed.year == curr_year


