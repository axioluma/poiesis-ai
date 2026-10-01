"""
Unit tests for TASK-034: Reminder management tools (create, read, update, delete).
Verifies:
1. Acceptance Criterion 34A: "Remind me to take my medicine at 8 PM" creates reminder, fires/schedules at 8 PM
2. Acceptance Criterion 34B: "Cancel my medicine reminder" deletes reminder and de-schedules it
3. Acceptance Criterion 34C: "Remind me every Monday to send the weekly report" creates recurring reminder
4. Full CRUD cycle (create -> read -> update -> delete)
5. Permission tiers compliance across reminder tools
6. Error handling for non-existent reminders and invalid inputs
7. Scheduler job table synchronization on create, update, and cancel
8. Integration with OrganizerAgent and ToolRegistry
"""
from datetime import datetime, timezone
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
from poiesis.tools.reminders import (
    CreateReminderTool,
    DeleteReminderTool,
    GetReminderTool,
    InvalidReminderError,
    ListRemindersTool,
    ReminderNotFoundError,
    UpdateReminderTool,
    create_reminder,
    delete_reminder,
    get_reminder,
    list_reminders,
    parse_remind_time,
    register_reminder_tools,
    update_reminder,
)


async def setup_reminder_db(tmp_path: Path) -> Database:
    """Setup a dedicated SQLite database with migrations for reminder tests."""
    db_file = tmp_path / "test_reminders.db"
    run_migrations(db_file)
    db = Database(db_file)
    await db.connect()
    return db


@pytest.mark.asyncio
async def test_criterion_34a_create_reminder_at_8_pm(tmp_path: Path):
    """
    Acceptance Criterion 34A:
    'Remind me to take my medicine at 8 PM' -> creates reminder and schedules alert at 8 PM.
    """
    db = await setup_reminder_db(tmp_path)
    try:
        reminder = await create_reminder(
            title="Take my medicine",
            remind_at="8 PM",
            db=db,
        )
        assert reminder.title == "Take my medicine"
        time_svc = get_time_service()
        local_remind_at = time_svc.from_utc(reminder.remind_at)
        assert local_remind_at.hour == 20
        assert local_remind_at.minute == 0
        assert reminder.is_done is False
        assert reminder.is_recurring is False

        # Verify entry in reminders table
        fetched = await get_reminder(reminder_id=reminder.id, db=db)
        assert fetched is not None
        assert fetched.title == "Take my medicine"
        assert time_svc.from_utc(fetched.remind_at).hour == 20

        # Verify scheduler_jobs sync
        async with db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT * FROM scheduler_jobs WHERE entity_id = ? AND job_type = 'reminder';",
                (reminder.id,),
            )
            job = await cursor.fetchone()
            assert job is not None
            assert job["entity_id"] == reminder.id
            assert job["status"] == "active"
            assert job["is_recurring"] == 0
            job_trigger = datetime.fromisoformat(job["trigger_at"])
            assert time_svc.from_utc(job_trigger).hour == 20
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_criterion_34b_cancel_medicine_reminder(tmp_path: Path):
    """
    Acceptance Criterion 34B:
    'Cancel my medicine reminder' -> deletes reminder and de-schedules it.
    """
    db = await setup_reminder_db(tmp_path)
    try:
        reminder = await create_reminder(
            title="Take my medicine",
            remind_at="8 PM",
            db=db,
        )

        # Confirm it exists in both tables
        assert await get_reminder(reminder_id=reminder.id, db=db) is not None
        async with db.transaction() as conn:
            cursor = await conn.execute("SELECT COUNT(*) FROM scheduler_jobs WHERE entity_id = ?;", (reminder.id,))
            count = (await cursor.fetchone())[0]
            assert count == 1

        # Cancel reminder by title search
        tool = DeleteReminderTool(db=db)
        result = await tool.execute(title="medicine")
        assert result.status == "success"

        # Verify deleted from reminders
        assert await get_reminder(reminder_id=reminder.id, db=db) is None

        # Verify de-scheduled from scheduler_jobs
        async with db.transaction() as conn:
            cursor = await conn.execute("SELECT COUNT(*) FROM scheduler_jobs WHERE entity_id = ?;", (reminder.id,))
            count = (await cursor.fetchone())[0]
            assert count == 0
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_criterion_34c_recurring_weekly_report_reminder(tmp_path: Path):
    """
    Acceptance Criterion 34C:
    'Remind me every Monday to send the weekly report' -> creates recurring reminder.
    """
    db = await setup_reminder_db(tmp_path)
    try:
        tool = CreateReminderTool(db=db)
        result = await tool.execute(
            title="Send the weekly report",
            remind_at="every Monday at 9 AM",
            is_recurring=True,
        )
        assert result.status == "success"
        reminder_data = result.data["reminder"]
        assert reminder_data["is_recurring"] is True
        assert reminder_data["title"] == "Send the weekly report"

        # Verify weekday is Monday (0)
        dt = datetime.fromisoformat(reminder_data["remind_at"])
        local_dt = get_time_service().from_utc(dt)
        assert local_dt.weekday() == 0  # Monday
        assert local_dt.hour == 9
        assert local_dt.minute == 0

        # Verify scheduler_jobs recorded is_recurring = 1
        async with db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT * FROM scheduler_jobs WHERE entity_id = ?;",
                (reminder_data["id"],),
            )
            job = await cursor.fetchone()
            assert job is not None
            assert job["is_recurring"] == 1
            assert job["status"] == "active"
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_reminder_crud_lifecycle(tmp_path: Path):
    """Test full CRUD operations: create, read, update, list, delete."""
    db = await setup_reminder_db(tmp_path)
    try:
        # 1. Create
        rem = await create_reminder(title="Pay electricity bill", remind_at="tomorrow at 10 AM", db=db)
        assert rem.title == "Pay electricity bill"

        # 2. Read
        read_rem = await get_reminder(reminder_id=rem.id, db=db)
        assert read_rem is not None
        assert read_rem.id == rem.id

        # 3. Update title and mark done
        updated = await update_reminder(
            reminder_id=rem.id,
            title="Pay utility bill",
            is_done=True,
            db=db,
        )
        assert updated.title == "Pay utility bill"
        assert updated.is_done is True

        # Scheduler job status should now be completed
        async with db.transaction() as conn:
            cursor = await conn.execute("SELECT status FROM scheduler_jobs WHERE entity_id = ?;", (rem.id,))
            row = await cursor.fetchone()
            assert row["status"] == "completed"

        # 4. List reminders
        list_tool = ListRemindersTool(db=db)
        list_res = await list_tool.execute(upcoming_only=False)
        assert list_res.status == "success"
        assert list_res.data["count"] == 1
        assert list_res.data["reminders"][0]["title"] == "Pay utility bill"

        # 5. Delete
        await delete_reminder(reminder_id=rem.id, db=db)
        assert await get_reminder(reminder_id=rem.id, db=db) is None
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_reminder_permission_tiers():
    """Verify tool permission tiers conform to Poiesis security policy."""
    assert GetReminderTool().permission_tier == PermissionTier.LOW
    assert ListRemindersTool().permission_tier == PermissionTier.LOW
    assert CreateReminderTool().permission_tier == PermissionTier.MEDIUM
    assert UpdateReminderTool().permission_tier == PermissionTier.MEDIUM
    assert DeleteReminderTool().permission_tier == PermissionTier.HIGH


@pytest.mark.asyncio
async def test_reminder_error_handling(tmp_path: Path):
    """Test error handling when parameters are invalid or reminder is not found."""
    db = await setup_reminder_db(tmp_path)
    try:
        # Empty title
        with pytest.raises(InvalidReminderError):
            await create_reminder(title="", remind_at="8 PM", db=db)

        # Deleting non-existent reminder
        with pytest.raises(ReminderNotFoundError):
            await delete_reminder(reminder_id="non-existent-id", db=db)

        # Updating non-existent reminder
        with pytest.raises(ReminderNotFoundError):
            await update_reminder(reminder_id="non-existent-id", title="Test", db=db)
    finally:
        await db.disconnect()


class MockLLM(BaseLLMClient):
    """Mock LLM simulating tool calling for OrganizerAgent."""

    def __init__(self, responses):
        self.responses = list(responses)

    async def generate(self, messages, tools=None, context=None):
        return self.responses.pop(0)

    async def stream(self, messages, context=None):
        yield "mock"

    async def generate_structured(self, messages, schema, context=None):
        return schema()


@pytest.mark.asyncio
async def test_organizer_agent_reminder_execution(tmp_path: Path):
    """Test OrganizerAgent successfully calls create_reminder via ToolRegistry."""
    db = await setup_reminder_db(tmp_path)
    try:
        registry = ToolRegistry()
        register_reminder_tools(registry, db=db)

        mock_responses = [
            # First response calls create_reminder
            LLMResponse(
                content="",
                tool_calls=[
                    ToolCall(
                        id="call_1",
                        name="create_reminder",
                        arguments={"title": "Take my medicine", "remind_at": "8 PM"},
                    )
                ],
            ),
            # Second response summarizes to the user
            LLMResponse(
                content="I've set a reminder to take your medicine at 8:00 PM tonight.",
                tool_calls=[],
            ),
        ]

        llm = MockLLM(mock_responses)
        organizer = OrganizerAgent(llm=llm, tool_registry=registry)

        result = await organizer.run(
            Message(role=Role.USER, content="Remind me to take my medicine at 8 PM")
        )

        assert "medicine" in result.content.lower()
        # Verify reminder was saved in DB
        reminders = await list_reminders(db=db)
        assert len(reminders) == 1
        assert reminders[0].title == "Take my medicine"
        assert get_time_service().from_utc(reminders[0].remind_at).hour == 20
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_create_reminder_relative_duration_in_3_minutes(tmp_path: Path):
    """
    Verify relative duration parsing e.g. 'in 3 min' or 'in 3 minutes'.
    Ensures reminder is set 3 minutes in the future, NOT tomorrow at 3:00 AM.
    """
    db = await setup_reminder_db(tmp_path)
    try:
        tool = CreateReminderTool(db=db)
        now_before = datetime.now(timezone.utc)
        result = await tool.execute(
            title="Call Rahul",
            remind_at="in 3 minutes",
        )
        assert result.status == "success"
        reminder_data = result.data["reminder"]
        remind_at = datetime.fromisoformat(reminder_data["remind_at"])

        # Must be ~3 minutes in future (between 2.5 and 3.5 minutes from now)
        diff = (remind_at - now_before).total_seconds()
        assert 170 <= diff <= 190
        assert "Call Rahul" in result.data["message"]
    finally:
        await db.disconnect()

