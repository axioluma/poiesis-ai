"""
Unit tests for TASK-036: Planning and scheduling logic in Organizer (Kooki).
Verifies:
1. Acceptance Criterion 1: "What should I work on today?" -> response accounts for due dates and calendar blocks
2. Acceptance Criterion 2: Scheduling an event at the same time as an existing event triggers a conflict warning
3. Acceptance Criterion 3: A task due yesterday is flagged as 'overdue' in the response
4. Goal decomposition: "Help me plan the Poiesis launch" -> proposes tasks and asks for confirmation
5. Deadline detection: accurately flags 'overdue', 'due_today', 'due_soon', 'upcoming', and None for completed
"""
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
import pytest

from poiesis.agents.organizer.agent import OrganizerAgent
from poiesis.core.message import Message, Role, ToolCall
from poiesis.core.tool_registry import ToolRegistry
from poiesis.database.connection import Database
from poiesis.database.migrations import run_migrations
from poiesis.database.models import Priority, TaskStatus
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.models import LLMResponse
from poiesis.tools.calendar import (
    CreateEventTool,
    create_event,
    register_calendar_tools,
)
from poiesis.tools.tasks import (
    CreateTaskTool,
    GetTaskTool,
    ListTasksTool,
    compute_deadline_flag,
    create_task,
    register_task_tools,
)


async def setup_planning_db(tmp_path: Path) -> Database:
    """Setup a dedicated SQLite database with migrations for planning tests."""
    db_file = tmp_path / "test_planning.db"
    run_migrations(db_file)
    db = Database(db_file)
    await db.connect()
    return db


@pytest.mark.asyncio
async def test_criterion_3_task_due_yesterday_flagged_as_overdue(tmp_path: Path):
    """
    Acceptance Criterion 3:
    A task due yesterday is flagged as 'overdue' in the response.
    """
    db = await setup_planning_db(tmp_path)
    try:
        now = datetime.now(timezone.utc)
        yesterday = now - timedelta(days=1)

        # 1. Direct unit test of compute_deadline_flag
        flag = compute_deadline_flag(due_at=yesterday, is_done=False, now=now)
        assert flag == "overdue"

        # 2. Database integration test via create_task and list_tasks
        task = await create_task(
            title="Submit invoice to finance",
            due_at=yesterday,
            priority="high",
            db=db,
        )

        list_tool = ListTasksTool(db=db)
        res = await list_tool.execute()

        assert res.status == "success"
        tasks = res.data["tasks"]
        assert len(tasks) == 1
        assert tasks[0]["id"] == task.id
        assert tasks[0]["flag"] == "overdue"
        assert res.data["overdue_count"] == 1
        assert "overdue" in res.data["message"]

        # 3. Check get_task also surfaces flag
        get_tool = GetTaskTool(db=db)
        get_res = await get_tool.execute(task_id=task.id)
        assert get_res.status == "success"
        assert get_res.data["flag"] == "overdue"
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_deadline_flag_variations():
    """Verify compute_deadline_flag for due_today, due_soon, upcoming, and completed."""
    now = datetime.now(timezone.utc)

    # Overdue
    assert compute_deadline_flag(now - timedelta(hours=5), now=now) == "overdue"

    # Due today (later today)
    later_today = datetime.combine(now.date(), time(23, 59, 59), tzinfo=timezone.utc)
    if later_today > now:
        assert compute_deadline_flag(later_today, now=now) == "due_today"

    # Due soon (tomorrow / within 48h)
    tomorrow = now + timedelta(hours=30)
    assert compute_deadline_flag(tomorrow, now=now) == "due_soon"

    # Upcoming (next week)
    next_week = now + timedelta(days=7)
    assert compute_deadline_flag(next_week, now=now) == "upcoming"

    # Completed task (should be None)
    assert compute_deadline_flag(now - timedelta(days=2), is_done=True, now=now) is None

    # No due date
    assert compute_deadline_flag(None, now=now) is None


@pytest.mark.asyncio
async def test_criterion_2_scheduling_conflict_warning(tmp_path: Path):
    """
    Acceptance Criterion 2:
    Scheduling an event at the same time as an existing event triggers a conflict warning.
    """
    db = await setup_planning_db(tmp_path)
    try:
        now = datetime.now(timezone.utc)
        target_start = now + timedelta(days=2, hours=1)
        target_end = target_start + timedelta(hours=1)

        # 1. Schedule first event
        await create_event(
            title="Team Architecture Sync",
            start_at=target_start,
            end_at=target_end,
            db=db,
        )

        # 2. Attempt to schedule overlapping event using CreateEventTool
        tool = CreateEventTool(db=db)
        overlap_start = target_start + timedelta(minutes=30)
        overlap_end = overlap_start + timedelta(hours=1)

        res = await tool.execute(
            title="Vendor Product Demo",
            start_at=overlap_start.isoformat(),
            end_at=overlap_end.isoformat(),
        )

        assert res.status == "success"
        # Conflict detection assertions
        assert res.data["has_conflict"] is True
        assert res.data["conflict_warning"] is not None
        assert "conflict warning" in res.data["conflict_warning"].lower()
        assert "Team Architecture Sync" in res.data["conflict_warning"]
        assert "Vendor Product Demo" in res.data["message"]
        assert "conflict warning" in res.data["message"].lower()
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_criterion_1_what_should_i_work_on_today_fallback(tmp_path: Path):
    """
    Acceptance Criterion 1 (Deterministic fallback execution):
    'What should I work on today?' -> response accounts for due dates and calendar blocks.
    """
    db = await setup_planning_db(tmp_path)
    try:
        registry = ToolRegistry()
        register_task_tools(registry, db=db)
        register_calendar_tools(registry, db=db)

        now = datetime.now(timezone.utc)
        today_morning = datetime.combine(now.date(), time(10, 0), tzinfo=timezone.utc)
        today_afternoon = datetime.combine(now.date(), time(14, 0), tzinfo=timezone.utc)

        # Seed today's calendar events
        await create_event(
            title="Team Standup",
            start_at=today_morning,
            end_at=today_morning + timedelta(minutes=30),
            db=db,
        )
        await create_event(
            title="Client Quarterly Review",
            start_at=today_afternoon,
            end_at=today_afternoon + timedelta(hours=1),
            db=db,
        )

        # Seed tasks: an overdue task and a regular task
        yesterday = now - timedelta(days=1)
        await create_task(
            title="Urgent Security Patch",
            due_at=yesterday,
            priority="critical",
            db=db,
        )
        await create_task(
            title="Draft Architecture Diagram",
            priority="medium",
            db=db,
        )

        # Instantiate Organizer without LLM to trigger deterministic planning logic
        agent = OrganizerAgent(llm=None, tool_registry=registry)
        response = await agent.run(Message(role=Role.USER, content="What should I work on today?"))

        content_lower = response.content.lower()
        # Verify calendar blocks are accounted for
        assert "meeting(s) today" in content_lower
        assert "team standup" in content_lower or "client quarterly review" in content_lower
        # Verify due dates / overdue tasks are prioritized
        assert "urgent security patch" in content_lower
        assert "overdue" in content_lower
    finally:
        await db.disconnect()


class MockPlanningLLM(BaseLLMClient):
    """Mock LLM simulating tool calling for OrganizerAgent planning."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.last_tools = None

    async def generate(self, messages, tools=None, context=None):
        self.last_tools = tools
        return self.responses.pop(0)

    async def stream(self, messages, context=None):
        yield "mock"

    async def generate_structured(self, messages, schema, context=None):
        return schema()


@pytest.mark.asyncio
async def test_criterion_1_what_should_i_work_on_today_llm_mode(tmp_path: Path):
    """
    Acceptance Criterion 1 (LLM execution):
    Organizer calls list_events and list_tasks, then synthesizes a plan accounting for both.
    """
    db = await setup_planning_db(tmp_path)
    try:
        registry = ToolRegistry()
        register_task_tools(registry, db=db)
        register_calendar_tools(registry, db=db)

        # Seed database
        now = datetime.now(timezone.utc)
        yesterday = now - timedelta(days=1)
        await create_task(title="Fix payment gateway bug", due_at=yesterday, priority="critical", db=db)
        await create_event(title="Product Strategy Meeting", start_at="today at 2 PM", db=db)

        # Multi-step LLM trajectory:
        # Step 1: Call list_events and list_tasks
        step1 = LLMResponse(
            tool_calls=[
                ToolCall(id="call_ev", name="list_events", arguments={"date": "today"}),
                ToolCall(id="call_ts", name="list_tasks", arguments={"status": "todo"}),
            ]
        )
        # Step 2: Synthesize plan accounting for due dates and calendar blocks
        step2 = LLMResponse(
            content="Today you have a Product Strategy Meeting at 2:00 PM. Before that meeting, your top priority is the overdue task: 'Fix payment gateway bug'. After your meeting, you have open time for deep work.",
            tool_calls=[],
        )

        mock_llm = MockPlanningLLM([step1, step2])
        agent = OrganizerAgent(llm=mock_llm, tool_registry=registry)

        response = await agent.run(Message(role=Role.USER, content="What should I work on today?"))
        content_lower = response.content.lower()

        # Both calendar and overdue tasks must be accounted for
        assert "product strategy meeting" in content_lower
        assert "fix payment gateway bug" in content_lower
        assert "overdue" in content_lower
        assert len(response.tool_calls) == 2
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_goal_decomposition_proposal(tmp_path: Path):
    """
    Goal planning logic:
    'Help me plan the Poiesis launch' -> proposes structured tasks and asks for confirmation before creating them.
    """
    agent = OrganizerAgent(llm=None)
    response = await agent.run(Message(role=Role.USER, content="Help me plan the Poiesis launch"))

    content = response.content
    assert "proposed plan" in content.lower()
    assert "poiesis launch" in content.lower()
    assert "would you like me to create these tasks" in content.lower()
    # Confirm no tasks were automatically created without user consent
    assert len(response.tool_calls) == 0


@pytest.mark.asyncio
async def test_goal_decomposition_proposal_with_llm():
    """
    Verify that when an LLM is active, 'Help me plan the project launch' does not receive tools
    on the first turn, decomposes the goal into sub-tasks, and proposes them with zero tool calls.
    """
    llm = MockPlanningLLM([
        LLMResponse(content="For the project launch, I propose: 1) finalize checklist, 2) test release build, and 3) prepare announcement notes. Would you like me to add these tasks?")
    ])
    registry = ToolRegistry()
    registry.register(ListTasksTool())
    registry.register(CreateTaskTool())

    agent = OrganizerAgent(llm=llm, tool_registry=registry)
    response = await agent.run(Message(role=Role.USER, content="Help me plan the project launch"))

    assert llm.last_tools is None
    assert len(response.tool_calls) == 0
    assert "finalize checklist" in response.content.lower()
    assert "would you like me to add these tasks" in response.content.lower()


