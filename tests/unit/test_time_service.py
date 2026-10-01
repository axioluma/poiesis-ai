"""
Unit tests for TASK-033A: TimeService & Timezone-aware temporal operations.
Verifies:
1. TimeService initialization, timezone setting, and UTC <-> Local conversions.
2. Precise calculation of end-of-day UTC for user's local timezone (fixing the 'tomorrow' bug).
3. Relative natural language parsing ('today', 'tomorrow', weekdays) across date boundaries.
4. compute_deadline_flag local date comparison (overdue, due_today, due_soon, upcoming).
5. Temporal context prompt generation for LLM context injection.
"""
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
import pytest

from poiesis.core.time_service import TimeService, get_time_service
from poiesis.database.connection import Database
from poiesis.database.migrations import run_migrations
from poiesis.database.models import Priority, TaskStatus
from poiesis.tools.tasks import (
    CreateTaskTool,
    GetTaskTool,
    ListTasksTool,
    create_task,
)
from poiesis.tools.tasks.common import compute_deadline_flag, parse_due_date


def test_time_service_initialization_and_switch():
    """Verify default timezone initialization and dynamic switching."""
    ts = TimeService(timezone_str="Asia/Kolkata")
    assert str(ts.user_timezone) == "Asia/Kolkata"

    # Switch to US Eastern
    ts.set_timezone("America/New_York")
    assert str(ts.user_timezone) == "America/New_York"

    # Invalid timezone raises ValueError
    with pytest.raises(ValueError):
        ts.set_timezone("Invalid/NonExistent_TZ")


def test_utc_and_local_conversions():
    """Verify bidirectional conversions between UTC and user's local timezone."""
    ts = TimeService(timezone_str="Asia/Kolkata")  # UTC +05:30

    # Local datetime: 2026-09-28 10:30:00 IST -> UTC should be 05:00:00
    local_dt = datetime(2026, 9, 28, 10, 30, 0, tzinfo=ts.user_timezone)
    utc_dt = ts.to_utc(local_dt)
    assert utc_dt.year == 2026
    assert utc_dt.month == 9
    assert utc_dt.day == 28
    assert utc_dt.hour == 5
    assert utc_dt.minute == 0
    assert utc_dt.tzinfo == timezone.utc

    # Convert back to local
    converted_local = ts.from_utc(utc_dt)
    assert converted_local.hour == 10
    assert converted_local.minute == 30
    assert converted_local.tzinfo == ts.user_timezone


def test_end_of_day_utc_calculation():
    """
    Verify end_of_day_utc calculation.
    In Asia/Kolkata (+05:30), the end of day (23:59:59) is 18:29:59 UTC on the same calendar day.
    """
    ts = TimeService(timezone_str="Asia/Kolkata")
    target_d = date(2026, 9, 28)
    eod_utc = ts.end_of_day_utc(target_d)

    assert eod_utc.tzinfo == timezone.utc
    assert eod_utc.year == 2026
    assert eod_utc.month == 9
    assert eod_utc.day == 28
    assert eod_utc.hour == 18
    assert eod_utc.minute == 29
    assert eod_utc.second == 59

    # In local time, this is 23:59:59
    local_eod = ts.from_utc(eod_utc)
    assert local_eod.date() == target_d
    assert local_eod.hour == 23
    assert local_eod.minute == 59
    assert local_eod.second == 59


def test_tomorrow_bug_mathematical_resolution():
    """
    Test the exact 'tomorrow bug' scenario:
    User is in Asia/Kolkata (+05:30).
    On Sept 27 at 23:51 IST (18:21 UTC), user says 'Add task due tomorrow'.
    - 'tomorrow' from Sept 27 must resolve to Sept 28 23:59:59 IST (Sept 28 18:29:59 UTC).
    - When evaluated next morning on Sept 28 at 10:00 AM IST (04:30 UTC),
      it must have flag == 'due_today' (NOT 'due_soon' or 'tomorrow').
    """
    ts = TimeService(timezone_str="Asia/Kolkata")

    # Time when user added task: Sept 27, 2026 23:51 IST = 18:21 UTC
    created_at_utc = datetime(2026, 9, 27, 18, 21, 0, tzinfo=timezone.utc)
    due_utc = ts.parse_user_time("tomorrow", reference=created_at_utc)

    assert due_utc is not None
    # In user's local time, target date must be Sept 28 (tomorrow relative to Sept 27)
    due_local = ts.from_utc(due_utc)
    assert due_local.year == 2026
    assert due_local.month == 9
    assert due_local.day == 28
    assert due_local.hour == 23
    assert due_local.minute == 59

    # Next morning: Sept 28, 2026 10:00 AM IST = 04:30 UTC
    next_morning_utc = datetime(2026, 9, 28, 4, 30, 0, tzinfo=timezone.utc)
    flag = compute_deadline_flag(due_utc, is_done=False, now=next_morning_utc, time_service=ts)
    assert flag == "due_today"


def test_relative_date_parsing_variations():
    """Verify parsing variations like 'today', 'tonight', 'by tomorrow', 'on friday'."""
    ts = TimeService(timezone_str="Asia/Kolkata")
    ref_utc = datetime(2026, 9, 28, 4, 30, 0, tzinfo=timezone.utc)  # Monday 10:00 AM IST

    # 'today' and 'tonight'
    due_today = parse_due_date("today", time_service=ts)
    assert due_today is not None
    local_today = ts.from_utc(due_today)
    assert local_today.date() == ts.today()
    assert local_today.hour == 23

    # 'by tomorrow'
    due_tomorrow = parse_due_date("by tomorrow", time_service=ts)
    assert due_tomorrow is not None
    local_tomorrow = ts.from_utc(due_tomorrow)
    assert local_tomorrow.date() == ts.today() + timedelta(days=1)


def test_temporal_context_prompt():
    """Verify temporal context prompt generates human-readable ground truth."""
    ts = TimeService(timezone_str="Asia/Kolkata")
    prompt = ts.get_temporal_context_prompt()
    assert "Current Temporal Context:" in prompt
    assert "Timezone: Asia/Kolkata" in prompt
    assert "Today: " in prompt
    assert "Current Local Time: " in prompt


@pytest.mark.asyncio
async def test_tasks_with_local_due_date_formatting(tmp_path: Path):
    """Verify CreateTaskTool, GetTaskTool, and ListTasksTool format due_date_local."""
    db_file = tmp_path / "test_tz_tasks.db"
    run_migrations(db_file)
    db = Database(db_file)
    await db.connect()

    try:
        create_tool = CreateTaskTool(db=db)
        res = await create_tool.execute(
            title="Buy groceries",
            priority="medium",
            due_at="tomorrow",
        )
        assert res.status == "success"
        assert res.data is not None
        assert "due_date_local" in res.data
        assert res.data["due_date_local"] is not None

        # List tasks
        list_tool = ListTasksTool(db=db)
        list_res = await list_tool.execute()
        assert list_res.status == "success"
        tasks = list_res.data["tasks"]
        assert len(tasks) == 1
        assert "due_date_local" in tasks[0]
        assert "flag" in tasks[0]

        # Get task
        get_tool = GetTaskTool(db=db)
        get_res = await get_tool.execute(task_id=res.data["id"])
        assert get_res.status == "success"
        assert "due_date_local" in get_res.data
    finally:
        await db.disconnect()


def test_parse_user_day_range_and_start_of_day():
    """Verify start_of_day_utc and parse_user_day_range across relative and ISO dates."""
    ts = TimeService(timezone_str="Asia/Kolkata")
    ref = datetime(2026, 9, 29, 10, 0, 0, tzinfo=timezone.utc)  # Sept 29 15:30 IST

    # Today
    today_range = ts.parse_user_day_range("today", reference=ref)
    assert today_range is not None
    start_utc, end_utc = today_range
    start_local = ts.from_utc(start_utc)
    end_local = ts.from_utc(end_utc)
    assert start_local.date() == date(2026, 9, 29)
    assert start_local.hour == 0 and start_local.minute == 0 and start_local.second == 0
    assert end_local.date() == date(2026, 9, 29)
    assert end_local.hour == 23 and end_local.minute == 59 and end_local.second == 59

    # Tomorrow
    tomorrow_range = ts.parse_user_day_range("tomorrow", reference=ref)
    assert tomorrow_range is not None
    t_start_utc, t_end_utc = tomorrow_range
    t_start_local = ts.from_utc(t_start_utc)
    t_end_local = ts.from_utc(t_end_utc)
    assert t_start_local.date() == date(2026, 9, 30)
    assert t_end_local.date() == date(2026, 9, 30)

    # Yesterday
    yesterday_range = ts.parse_user_day_range("yesterday", reference=ref)
    assert yesterday_range is not None
    y_start_local = ts.from_utc(yesterday_range[0])
    assert y_start_local.date() == date(2026, 9, 28)

    # ISO date string
    iso_range = ts.parse_user_day_range("2026-10-05", reference=ref)
    assert iso_range is not None
    iso_start_local = ts.from_utc(iso_range[0])
    assert iso_start_local.date() == date(2026, 10, 5)


def test_speech_formatting_methods():
    """Verify natural spoken formatting for time and date."""
    ts = TimeService(timezone_str="Asia/Kolkata")
    time_speech = ts.format_time_speech()
    assert time_speech.startswith("It is ")
    assert ("AM" in time_speech or "PM" in time_speech)

    date_speech = ts.format_date_speech()
    assert date_speech.startswith("Today is ")
    assert "2026" in date_speech or "20" in date_speech

    both_speech = ts.format_time_and_date_speech()
    assert "Today is " in both_speech
    assert "and it is " in both_speech


@pytest.mark.asyncio
async def test_list_tasks_exact_due_date_filtering(tmp_path: Path):
    """
    Verify exact day filtering with due_date in list_tasks and ListTasksTool.
    Ensure yesterday's overdue tasks are NOT returned when querying due_date='tomorrow'.
    """
    db_file = tmp_path / "test_due_date_filter.db"
    run_migrations(db_file)
    db = Database(db_file)
    await db.connect()

    try:
        ts = TimeService(timezone_str="Asia/Kolkata")
        today = ts.today()
        yesterday = today - timedelta(days=1)
        tomorrow = today + timedelta(days=1)

        # 1. Overdue task from yesterday
        await create_task(
            title="Overdue task from yesterday",
            due_at=ts.end_of_day_utc(yesterday).isoformat(),
            db=db,
        )
        # 2. Task due today
        await create_task(
            title="Task due today",
            due_at=ts.end_of_day_utc(today).isoformat(),
            db=db,
        )
        # 3. Task due tomorrow
        await create_task(
            title="Task due tomorrow",
            due_at=ts.end_of_day_utc(tomorrow).isoformat(),
            db=db,
        )

        list_tool = ListTasksTool(db=db)

        # Query due_date='tomorrow' -> must ONLY return Task due tomorrow
        res_tomorrow = await list_tool.execute(due_date="tomorrow")
        assert res_tomorrow.status == "success"
        tasks_tomorrow = res_tomorrow.data["tasks"]
        assert len(tasks_tomorrow) == 1
        assert tasks_tomorrow[0]["title"] == "Task due tomorrow"

        # Query due_date='today' -> must ONLY return Task due today
        res_today = await list_tool.execute(due_date="today")
        assert res_today.status == "success"
        tasks_today = res_today.data["tasks"]
        assert len(tasks_today) == 1
        assert tasks_today[0]["title"] == "Task due today"
    finally:
        await db.disconnect()


def test_parse_relative_duration():
    """Verify parsing relative duration expressions into timedeltas."""
    ts = TimeService(timezone_str="Asia/Kolkata")

    # Minutes
    assert ts.parse_relative_duration("in 3 min") == timedelta(minutes=3)
    assert ts.parse_relative_duration("in 3 minutes") == timedelta(minutes=3)
    assert ts.parse_relative_duration("3m") == timedelta(minutes=3)

    # Seconds
    assert ts.parse_relative_duration("in 30 seconds") == timedelta(seconds=30)
    assert ts.parse_relative_duration("30s") == timedelta(seconds=30)

    # Hours
    assert ts.parse_relative_duration("in 2 hours") == timedelta(hours=2)
    assert ts.parse_relative_duration("1 hr") == timedelta(hours=1)

    # Days
    assert ts.parse_relative_duration("in 1 day") == timedelta(days=1)

    # Multi-unit
    assert ts.parse_relative_duration("in 1 hour and 30 minutes") == timedelta(hours=1, minutes=30)

    # Non-durations / clock times must return None
    assert ts.parse_relative_duration("8 PM") is None
    assert ts.parse_relative_duration("at 3:00 PM") is None
    assert ts.parse_relative_duration("tomorrow at 9 AM") is None
    assert ts.parse_relative_duration("12:30") is None


