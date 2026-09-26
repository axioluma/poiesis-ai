"""
Unit tests for TASK-033: Calendar management tools (create, read, update, delete, find availability).
Verifies:
1. Acceptance Criterion 1: "What meetings do I have tomorrow?" -> lists events from tomorrow's date range
2. Acceptance Criterion 2: "Add a team meeting at 3 PM Friday for 1 hour" -> creates event with correct times
3. Acceptance Criterion 3: "Find me 2 hours to work on Poiesis this week" -> returns 2+ available time slots
4. Full CRUD cycle (create -> read -> update -> delete)
5. Permission tiers compliance across calendar tools
6. Error handling for missing or invalid calendar events
7. Multi-step chaining through OrganizerAgent (find availability -> schedule event)
"""
from datetime import datetime, time, timedelta, timezone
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
from poiesis.tools.calendar import (
    CreateEventTool,
    DeleteEventTool,
    EventNotFoundError,
    FindAvailabilityTool,
    GetEventTool,
    InvalidEventError,
    ListEventsTool,
    TimeSlot,
    UpdateEventTool,
    create_event,
    delete_event,
    find_free_slots,
    get_event,
    list_events,
    parse_datetime_or_relative,
    register_calendar_tools,
    update_event,
)


async def setup_calendar_db(tmp_path: Path) -> Database:
    """Setup a dedicated SQLite database with migrations for calendar tests."""
    db_file = tmp_path / "test_calendar.db"
    run_migrations(db_file)
    db = Database(db_file)
    await db.connect()
    return db


@pytest.mark.asyncio
async def test_acceptance_criteria_team_meeting_creation(tmp_path: Path):
    """
    Acceptance criterion 2:
    'Add a team meeting at 3 PM Friday for 1 hour' -> creates event correctly.
    """
    db = await setup_calendar_db(tmp_path)
    try:
        event = await create_event(
            title="Team meeting",
            start_at="Friday at 3 PM",
            db=db,
        )
        assert event.id is not None
        assert event.title == "Team meeting"
        assert event.start_at.hour == 15
        assert event.start_at.minute == 0
        assert event.end_at.hour == 16  # default 1 hour duration
        assert event.end_at > event.start_at
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_acceptance_criteria_meetings_tomorrow(tmp_path: Path):
    """
    Acceptance criterion 1:
    'What meetings do I have tomorrow?' -> lists events from tomorrow's date range.
    """
    db = await setup_calendar_db(tmp_path)
    try:
        now = datetime.now(timezone.utc)
        today_date = now.date()
        tomorrow_date = (now + timedelta(days=1)).date()
        next_week_date = (now + timedelta(days=7)).date()

        # 1. Meeting today
        await create_event(
            title="Today Quick Sync",
            start_at=datetime.combine(today_date, time(10, 0), tzinfo=timezone.utc),
            end_at=datetime.combine(today_date, time(10, 30), tzinfo=timezone.utc),
            db=db,
        )
        # 2. Meetings tomorrow
        await create_event(
            title="Architecture Review",
            start_at=datetime.combine(tomorrow_date, time(11, 0), tzinfo=timezone.utc),
            end_at=datetime.combine(tomorrow_date, time(12, 0), tzinfo=timezone.utc),
            db=db,
        )
        await create_event(
            title="1:1 with Lead",
            start_at=datetime.combine(tomorrow_date, time(14, 0), tzinfo=timezone.utc),
            end_at=datetime.combine(tomorrow_date, time(14, 45), tzinfo=timezone.utc),
            db=db,
        )
        # 3. Meeting next week
        await create_event(
            title="Quarterly Planning",
            start_at=datetime.combine(next_week_date, time(15, 0), tzinfo=timezone.utc),
            end_at=datetime.combine(next_week_date, time(16, 0), tzinfo=timezone.utc),
            db=db,
        )

        # Query using keyword 'tomorrow'
        tomorrow_events = await list_events(start="tomorrow", db=db)
        assert len(tomorrow_events) == 2
        titles = [e.title for e in tomorrow_events]
        assert "Architecture Review" in titles
        assert "1:1 with Lead" in titles
        assert "Today Quick Sync" not in titles
        assert "Quarterly Planning" not in titles
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_acceptance_criteria_find_free_slots_this_week(tmp_path: Path):
    """
    Acceptance criterion 3:
    'Find me 2 hours to work on Poiesis this week' -> returns 2+ available time slots.
    """
    db = await setup_calendar_db(tmp_path)
    try:
        now = datetime.now(timezone.utc)
        day1 = (now + timedelta(days=1)).date()

        # Add a meeting occupying 10:00 to 11:30 tomorrow
        await create_event(
            title="Design Sync",
            start_at=datetime.combine(day1, time(10, 0), tzinfo=timezone.utc),
            end_at=datetime.combine(day1, time(11, 30), tzinfo=timezone.utc),
            db=db,
        )

        # Search for 2-hour (120 min) slots this week
        slots = await find_free_slots(
            date="this week",
            duration_minutes=120,
            count=3,
            days_ahead=5,
            db=db,
        )

        assert len(slots) >= 2
        for s in slots:
            assert isinstance(s, TimeSlot)
            assert s.duration_minutes == 120
            assert (s.end_at - s.start_at).total_seconds() == 7200
            # Must not overlap with the 10:00-11:30 meeting on day1
            if s.start_at.date() == day1:
                assert s.start_at >= datetime.combine(day1, time(11, 30), tzinfo=timezone.utc) or s.end_at <= datetime.combine(day1, time(10, 0), tzinfo=timezone.utc)
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_calendar_full_crud_cycle(tmp_path: Path):
    """Verify full CRUD lifecycle: create -> read -> update -> delete."""
    db = await setup_calendar_db(tmp_path)
    try:
        now = datetime.now(timezone.utc)
        start_time = (now + timedelta(days=2)).replace(hour=14, minute=0, second=0, microsecond=0)
        end_time = start_time + timedelta(hours=1)

        # 1. Create
        event = await create_event(
            title="Sprint retrospective",
            start_at=start_time,
            end_at=end_time,
            description="Discuss sprint takeaways",
            location="Room 402",
            db=db,
        )
        assert event.id is not None
        assert event.title == "Sprint retrospective"
        assert event.location == "Room 402"

        # 2. Read (get_event)
        fetched = await get_event(event_id=event.id, db=db)
        assert fetched is not None
        assert fetched.id == event.id
        assert fetched.title == "Sprint retrospective"

        # 3. Read (list_events)
        all_events = await list_events(query="retrospective", db=db)
        assert len(all_events) == 1

        # 4. Update
        updated = await update_event(
            event_id=event.id,
            title="Sprint retrospective & demo",
            location="Virtual (Meet link)",
            db=db,
        )
        assert updated.title == "Sprint retrospective & demo"
        assert updated.location == "Virtual (Meet link)"

        # 5. Delete
        await delete_event(event_id=event.id, db=db)
        after_del = await get_event(event_id=event.id, db=db)
        assert after_del is None
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_calendar_permission_tiers(tmp_path: Path):
    """Verify permission tiers match PRD and safety policy."""
    db = await setup_calendar_db(tmp_path)
    try:
        assert CreateEventTool(db=db).permission_tier == PermissionTier.MEDIUM
        assert GetEventTool(db=db).permission_tier == PermissionTier.LOW
        assert ListEventsTool(db=db).permission_tier == PermissionTier.LOW
        assert UpdateEventTool(db=db).permission_tier == PermissionTier.MEDIUM
        assert DeleteEventTool(db=db).permission_tier == PermissionTier.HIGH
        assert FindAvailabilityTool(db=db).permission_tier == PermissionTier.LOW
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_calendar_error_handling(tmp_path: Path):
    """Verify clean exceptions and ToolResult errors on invalid inputs."""
    db = await setup_calendar_db(tmp_path)
    try:
        # 1. Invalid empty title
        with pytest.raises(InvalidEventError):
            await create_event(title="", start_at="tomorrow at 10 AM", db=db)

        # 2. Get non-existent event
        tool_get = GetEventTool(db=db)
        res_get = await tool_get.execute(event_id="bad_id")
        assert res_get.status == "error"
        assert "not found" in res_get.error_message.lower()

        # 3. Update non-existent event
        tool_up = UpdateEventTool(db=db)
        res_up = await tool_up.execute(title_query="imaginary event", title="New Title")
        assert res_up.status == "error"
        assert "not found" in res_up.error_message.lower()
    finally:
        await db.disconnect()


class MockOrganizerCalendarLLM(BaseLLMClient):
    def __init__(self, responses):
        self.responses = list(responses)

    async def generate(self, messages, tools=None, context=None):
        return self.responses.pop(0)

    async def stream(self, messages, context=None):
        yield "mock"

    async def generate_structured(self, messages, schema, context=None):
        return schema()


@pytest.mark.asyncio
async def test_multi_step_calendar_scheduling_via_organizer_agent(tmp_path: Path):
    """
    Acceptance criterion:
    Multi-step: 'Schedule 2 hours to work on Poiesis tomorrow'
    Organizer checks availability -> finds slot -> schedules event.
    """
    db = await setup_calendar_db(tmp_path)
    try:
        registry = ToolRegistry()
        register_calendar_tools(registry, db=db)

        # Step 1: Model calls find_availability
        step1 = LLMResponse(
            tool_calls=[
                ToolCall(
                    id="call_avail",
                    name="find_availability",
                    arguments={"date": "tomorrow", "duration_minutes": 120, "count": 2},
                )
            ]
        )
        # Step 2: Model chooses first available slot (e.g. 14:00) and calls create_event
        step2 = LLMResponse(
            tool_calls=[
                ToolCall(
                    id="call_create_evt",
                    name="create_event",
                    arguments={
                        "title": "Work on Poiesis",
                        "start_at": "tomorrow at 2 PM",
                        "end_at": "tomorrow at 4 PM",
                    },
                )
            ]
        )
        # Step 3: Model confirms verbally
        step3 = LLMResponse(content="I've scheduled 2 hours to work on Poiesis tomorrow from 2:00 PM to 4:00 PM.")

        mock_llm = MockOrganizerCalendarLLM([step1, step2, step3])

        agent = OrganizerAgent(llm=mock_llm, tool_registry=registry)
        res = await agent.run(Message(role=Role.USER, content="Schedule 2 hours to work on Poiesis tomorrow"))

        assert "2:00 pm to 4:00 pm" in res.content.lower()
        assert len(res.tool_calls) == 2
        assert res.tool_calls[0].name == "find_availability"
        assert res.tool_calls[1].name == "create_event"

        # Verify event persisted in SQLite
        events = await list_events(query="Poiesis", db=db)
        assert len(events) == 1
        assert events[0].title == "Work on Poiesis"
    finally:
        await db.disconnect()
