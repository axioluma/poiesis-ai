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
from poiesis.core.time_service import get_time_service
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
        time_svc = get_time_service()
        local_start = time_svc.from_utc(event.start_at)
        local_end = time_svc.from_utc(event.end_at)
        assert local_start.hour == 15
        assert local_start.minute == 0
        assert local_end.hour == 16  # default 1 hour duration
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
        time_svc = get_time_service()
        today_date = time_svc.today()
        tomorrow_date = today_date + timedelta(days=1)
        next_week_date = today_date + timedelta(days=7)

        # 1. Meeting today
        await create_event(
            title="Today Quick Sync",
            start_at=time_svc.to_utc(datetime.combine(today_date, time(10, 0), tzinfo=time_svc.user_timezone)),
            end_at=time_svc.to_utc(datetime.combine(today_date, time(10, 30), tzinfo=time_svc.user_timezone)),
            db=db,
        )
        # 2. Meetings tomorrow
        await create_event(
            title="Architecture Review",
            start_at=time_svc.to_utc(datetime.combine(tomorrow_date, time(11, 0), tzinfo=time_svc.user_timezone)),
            end_at=time_svc.to_utc(datetime.combine(tomorrow_date, time(12, 0), tzinfo=time_svc.user_timezone)),
            db=db,
        )
        await create_event(
            title="1:1 with Lead",
            start_at=time_svc.to_utc(datetime.combine(tomorrow_date, time(14, 0), tzinfo=time_svc.user_timezone)),
            end_at=time_svc.to_utc(datetime.combine(tomorrow_date, time(14, 45), tzinfo=time_svc.user_timezone)),
            db=db,
        )
        # 3. Meeting next week
        await create_event(
            title="Quarterly Planning",
            start_at=time_svc.to_utc(datetime.combine(next_week_date, time(15, 0), tzinfo=time_svc.user_timezone)),
            end_at=time_svc.to_utc(datetime.combine(next_week_date, time(16, 0), tzinfo=time_svc.user_timezone)),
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


@pytest.mark.asyncio
async def test_find_availability_string_coercion_and_time_window(tmp_path: Path):
    """
    Verify find_availability handles string durations, string counts, and time window parameters
    without raising TypeError: '>=' not supported between instances of 'int' and 'str'.
    """
    db = await setup_calendar_db(tmp_path)
    try:
        tool = FindAvailabilityTool(db=db)

        # 1. Test string duration_minutes='60' and count='1'
        res1 = await tool.execute(date="tomorrow", duration_minutes="60", count="1")
        assert res1.status == "success"
        assert res1.data["count"] == 1
        assert len(res1.data["slots"]) == 1

        # 2. Test natural language duration '1 hour' and time window 'between 2 pm and 6 pm'
        res2 = await tool.execute(
            date="tomorrow",
            duration_minutes="1 hour",
            count="2",
            time_range="between 2 pm and 6 pm",
        )
        assert res2.status == "success"
        from poiesis.core.time_service import get_time_service
        ts = get_time_service()
        for slot_data in res2.data["slots"]:
            slot_start = datetime.fromisoformat(slot_data["start_at"])
            slot_end = datetime.fromisoformat(slot_data["end_at"])
            local_start = ts.from_utc(slot_start)
            local_end = ts.from_utc(slot_end)
            assert local_start.hour >= 14
            assert local_end.hour <= 18
            assert "start_time_local" in slot_data
            assert "end_time_local" in slot_data
            assert "date_local" in slot_data

        # 3. Test time window embedded in date string: 'tomorrow between 2 pm and 6 pm'
        res3 = await tool.execute(
            date="tomorrow between 2 pm and 6 pm",
            duration_minutes="60",
            count="1",
        )
        assert res3.status == "success"
        assert len(res3.data["slots"]) >= 1
        start_dt = datetime.fromisoformat(res3.data["slots"][0]["start_at"])
        assert ts.from_utc(start_dt).hour >= 14
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_create_event_conflict_prevention(tmp_path: Path):
    """
    Verify create_event does NOT persist an event to SQLite when a conflict is detected,
    unless allow_conflict=True is explicitly specified.
    """
    db = await setup_calendar_db(tmp_path)
    try:
        now = datetime.now(timezone.utc)
        meeting_start = datetime.combine((now + timedelta(days=1)).date(), time(15, 0), tzinfo=timezone.utc)
        meeting_end = meeting_start + timedelta(hours=1)

        # 1. Create initial meeting: 'Meeting with Rahul' from 3 PM to 4 PM
        await create_event(
            title="Meeting with Rahul",
            start_at=meeting_start,
            end_at=meeting_end,
            db=db,
        )

        tool = CreateEventTool(db=db)
        conflict_start = meeting_start - timedelta(minutes=30)  # 2:30 PM
        conflict_end = conflict_start + timedelta(hours=1)      # 3:30 PM

        # 2. Attempt to create 'Design Review' from 2:30 PM to 3:30 PM with allow_conflict=False (default)
        res_conflict = await tool.execute(
            title="Design Review",
            start_at=conflict_start.isoformat(),
            end_at=conflict_end.isoformat(),
        )

        assert res_conflict.status == "success"
        assert res_conflict.data["has_conflict"] is True
        assert res_conflict.data["event_created"] is False
        assert "Meeting with Rahul" in res_conflict.data["conflict_warning"]
        assert "not scheduled" in res_conflict.data["message"].lower()

        # Verify 'Design Review' was NOT added to the database
        all_events = await list_events(db=db)
        titles = [e.title for e in all_events]
        assert "Design Review" not in titles
        assert len(all_events) == 1

        # 3. Explicitly allow conflict (force schedule)
        res_forced = await tool.execute(
            title="Design Review",
            start_at=conflict_start.isoformat(),
            end_at=conflict_end.isoformat(),
            allow_conflict=True,
        )
        assert res_forced.status == "success"
        assert res_forced.data["event_created"] is True
        assert res_forced.data["has_conflict"] is True

        # Verify 'Design Review' is now persisted
        all_events_after = await list_events(db=db)
        titles_after = [e.title for e in all_events_after]
        assert "Design Review" in titles_after
        assert len(all_events_after) == 2
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_find_availability_never_returns_past_slots_today(tmp_path: Path):
    """
    Verify find_availability never proposes slots that have already passed in the user's local time today.
    """
    db = await setup_calendar_db(tmp_path)
    try:
        from unittest.mock import patch
        from poiesis.core.time_service import get_time_service

        ts = get_time_service()
        # Mock local_now to 09:10 AM local time today
        mock_now = datetime.combine(ts.today(), time(9, 10), tzinfo=ts.user_timezone)

        with patch.object(ts, "local_now", return_value=mock_now):
            slots = await find_free_slots(
                date="today",
                duration_minutes=60,
                count=1,
                work_start_hour=9,
                work_end_hour=18,
                db=db,
            )
            assert len(slots) >= 1
            first_slot = slots[0]
            first_slot_local = ts.from_utc(first_slot.start_at)
            # Slot must NOT start at 9:00 AM because 9:10 has already passed
            assert first_slot_local >= mock_now
            # It should round up to 9:15 AM
            assert first_slot_local.hour == 9
            assert first_slot_local.minute == 15
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_find_availability_avoids_recurring_memory_commitments(tmp_path: Path):
    """
    Verify find_availability avoids overlapping with recurring commitments stored in memories table
    (e.g., 'our team standup is every weekday at 10 AM').
    """
    db = await setup_calendar_db(tmp_path)
    try:
        from unittest.mock import patch
        from poiesis.core.time_service import get_time_service

        # Insert recurring standup fact into memories table
        async with db.transaction() as conn:
            await conn.execute(
                "INSERT INTO memories (id, category, content, created_at, updated_at) "
                "VALUES ('mem-standup-1', 'fact', 'our team standup is every weekday at 10 AM', '2026-09-27T00:00:00Z', '2026-09-27T00:00:00Z');"
            )

        ts = get_time_service()
        # Mock local_now to 9:45 AM on Thursday (weekday)
        thursday_date = ts.today()
        while thursday_date.weekday() != 3:  # 3 = Thursday
            thursday_date = thursday_date + timedelta(days=1)

        mock_now = datetime.combine(thursday_date, time(9, 45), tzinfo=ts.user_timezone)

        with patch.object(ts, "local_now", return_value=mock_now):
            slots = await find_free_slots(
                date="today",
                duration_minutes=60,
                count=1,
                work_start_hour=9,
                work_end_hour=18,
                db=db,
            )
            assert len(slots) >= 1
            first_slot = slots[0]
            first_slot_local = ts.from_utc(first_slot.start_at)
            # Slot must NOT overlap with 10:00 AM standup (it should be 10:30 AM or later)
            assert first_slot_local >= datetime.combine(thursday_date, time(10, 30), tzinfo=ts.user_timezone)
    finally:
        await db.disconnect()


