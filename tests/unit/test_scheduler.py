"""
Unit tests for Poiesis Scheduler (TASK-037, TASK-037A, TASK-038).
Verifies:
1. APScheduler setup and lifecycle (start, stop).
2. Schedule reminder, routine, deadline check, meeting notification.
3. EventBus emission of SchedulerTriggered with spoken text payload.
4. One-time reminder auto-completion and recurring routine recalculation.
5. Job cancellation and rescheduling.
6. Startup recovery and missed job handling across offline gaps (2-hour staleness threshold).
7. Configurable staleness threshold in user_config.
8. Level 2 and 3 notification speech formatting.
"""
import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional
import pytest

from poiesis.core.event_bus import EventBus
from poiesis.core.events import SchedulerTriggered
from poiesis.core.time_service import TimeService
from poiesis.database.connection import Database
from poiesis.database.migrations import run_migrations
from poiesis.scheduler.jobs import (
    format_deadline_notification,
    format_meeting_notification,
    format_reminder_notification,
    format_routine_notification,
)
from poiesis.scheduler.scheduler import PoiesisScheduler


async def setup_test_db(tmp_path: Path) -> Database:
    """Helper to initialize a test SQLite database with migrations."""
    db_path = tmp_path / "scheduler_test.db"
    run_migrations(db_path)
    db = Database(db_path)
    await db.connect()
    return db


@pytest.mark.asyncio
async def test_scheduler_lifecycle(tmp_path: Path):
    """Verify scheduler starts and stops cleanly."""
    db = await setup_test_db(tmp_path)
    event_bus = EventBus()
    scheduler = PoiesisScheduler(db=db, event_bus=event_bus)

    assert not scheduler.is_running
    await scheduler.start()
    assert scheduler.is_running
    assert scheduler.scheduler is not None
    assert scheduler.scheduler.running

    await scheduler.stop()
    assert not scheduler.is_running
    assert scheduler.scheduler is None
    await db.disconnect()


@pytest.mark.asyncio
async def test_schedule_reminder_and_fires_event(tmp_path: Path):
    """
    Acceptance Criterion (TASK-037):
    - A reminder set for the near future fires, emits SchedulerTriggered, and marks reminder done.
    """
    db = await setup_test_db(tmp_path)
    event_bus = EventBus()
    time_svc = TimeService(timezone_str="UTC", db=db)

    received_events: List[SchedulerTriggered] = []
    spoken_messages: List[str] = []

    async def on_trigger(event: SchedulerTriggered):
        received_events.append(event)

    async def on_spoken(text: str):
        spoken_messages.append(text)

    event_bus.subscribe(SchedulerTriggered, on_trigger)

    scheduler = PoiesisScheduler(
        db=db,
        event_bus=event_bus,
        time_service=time_svc,
        notification_handler=on_spoken,
    )
    await scheduler.start()

    try:
        # Create reminder row in DB
        reminder_id = "rem-101"
        now_utc = time_svc.now()
        remind_at = now_utc + timedelta(seconds=1)

        async with db.transaction() as conn:
            await conn.execute(
                """
                INSERT INTO reminders (id, title, remind_at, is_recurring, is_done, created_at)
                VALUES (?, 'Take vitamins', ?, 0, 0, ?);
                """,
                (reminder_id, remind_at.isoformat(), now_utc.isoformat()),
            )

        job_id = await scheduler.schedule_reminder(
            reminder_id=reminder_id,
            remind_at=remind_at,
        )

        assert job_id is not None
        job_model = await scheduler.get_job(job_id)
        assert job_model is not None
        assert job_model.status.value == "active"

        # Wait for job to trigger (approx 1.2s)
        await asyncio.sleep(1.5)

        assert len(received_events) == 1
        assert received_events[0].job_type == "reminder"
        assert received_events[0].payload["entity_id"] == reminder_id
        assert "Take vitamins" in received_events[0].payload["spoken_text"]
        assert len(spoken_messages) == 1
        assert "Take vitamins" in spoken_messages[0]

        # Verify DB status updated to completed
        updated_job = await scheduler.get_job(job_id)
        assert updated_job.status.value == "completed"

        async with db.transaction() as conn:
            cur = await conn.execute("SELECT is_done FROM reminders WHERE id = ?;", (reminder_id,))
            row = await cur.fetchone()
            assert row[0] == 1  # Marked done

    finally:
        await scheduler.stop()
        await db.disconnect()


@pytest.mark.asyncio
async def test_cancel_job(tmp_path: Path):
    """
    Acceptance Criterion (TASK-037):
    - Cancelling a reminder removes the job and prevents it from firing.
    """
    db = await setup_test_db(tmp_path)
    event_bus = EventBus()
    scheduler = PoiesisScheduler(db=db, event_bus=event_bus)
    await scheduler.start()

    try:
        reminder_id = "rem-cancel-1"
        remind_at = datetime.now(timezone.utc) + timedelta(seconds=1)

        async with db.transaction() as conn:
            await conn.execute(
                """
                INSERT INTO reminders (id, title, remind_at, is_recurring, is_done, created_at)
                VALUES (?, 'Cancelled meeting', ?, 0, 0, datetime('now'));
                """,
                (reminder_id, remind_at.isoformat()),
            )

        job_id = await scheduler.schedule_reminder(reminder_id=reminder_id, remind_at=remind_at)

        # Cancel job
        cancelled = await scheduler.cancel_job(job_id)
        assert cancelled is True

        job_model = await scheduler.get_job(job_id)
        assert job_model.status.value == "cancelled"

        # Wait past trigger time
        await asyncio.sleep(1.2)

        # Reminder in DB should NOT be marked done
        async with db.transaction() as conn:
            cur = await conn.execute("SELECT is_done FROM reminders WHERE id = ?;", (reminder_id,))
            row = await cur.fetchone()
            assert row[0] == 0
    finally:
        await scheduler.stop()
        await db.disconnect()


@pytest.mark.asyncio
async def test_reschedule_job(tmp_path: Path):
    """Verify rescheduling a job updates trigger timestamp in DB and APScheduler."""
    db = await setup_test_db(tmp_path)
    scheduler = PoiesisScheduler(db=db)
    await scheduler.start()

    try:
        reminder_id = "rem-resched"
        t1 = datetime.now(timezone.utc) + timedelta(minutes=10)
        t2 = datetime.now(timezone.utc) + timedelta(minutes=30)

        async with db.transaction() as conn:
            await conn.execute(
                """
                INSERT INTO reminders (id, title, remind_at, is_recurring, is_done, created_at)
                VALUES (?, 'Doctor appointment', ?, 0, 0, datetime('now'));
                """,
                (reminder_id, t1.isoformat()),
            )

        job_id = await scheduler.schedule_reminder(reminder_id=reminder_id, remind_at=t1)
        resched_ok = await scheduler.reschedule_job(job_id=job_id, new_trigger=t2)
        assert resched_ok is True

        job = await scheduler.get_job(job_id)
        assert job.trigger_at.minute == t2.minute
    finally:
        await scheduler.stop()
        await db.disconnect()


@pytest.mark.asyncio
async def test_startup_recovery_future_jobs_restored(tmp_path: Path):
    """
    Acceptance Criterion (TASK-037):
    - After app restart, all previously scheduled future jobs are restored from SQLite.
    """
    db = await setup_test_db(tmp_path)

    # 1. Pre-seed future jobs in SQLite directly (simulating prior app session)
    future_time = datetime.now(timezone.utc) + timedelta(hours=3)
    async with db.transaction() as conn:
        await conn.execute(
            """
            INSERT INTO scheduler_jobs (id, job_type, entity_id, trigger_at, is_recurring, status)
            VALUES ('job-future-1', 'reminder', 'rem-f1', ?, 0, 'active');
            """,
            (future_time.isoformat(),),
        )
        await conn.execute(
            """
            INSERT INTO scheduler_jobs (id, job_type, entity_id, trigger_at, is_recurring, status)
            VALUES ('job-future-2', 'routine', 'rout-f1', ?, 1, 'active');
            """,
            (future_time.isoformat(),),
        )

    # 2. Start scheduler — should recover jobs
    scheduler = PoiesisScheduler(db=db)
    await scheduler.start()

    try:
        # Check APScheduler has both jobs loaded
        apsched_jobs = scheduler.scheduler.get_jobs()
        apsched_ids = {j.id for j in apsched_jobs}
        assert "job-future-1" in apsched_ids
        assert "job-future-2" in apsched_ids
    finally:
        await scheduler.stop()
        await db.disconnect()


@pytest.mark.asyncio
async def test_startup_recovery_missed_reminder_under_2_hours(tmp_path: Path):
    """
    Acceptance Criterion (TASK-037A):
    - Closing the app during a reminder and reopening it within 2 hours →
      reminder fires on startup with "You had a reminder" phrasing.
    """
    db = await setup_test_db(tmp_path)
    event_bus = EventBus()
    received_events: List[SchedulerTriggered] = []
    event_bus.subscribe(SchedulerTriggered, lambda ev: received_events.append(ev))

    # Reminder was scheduled 45 minutes ago (offline gap < 2 hours)
    past_time = datetime.now(timezone.utc) - timedelta(minutes=45)
    reminder_id = "rem-missed-1"

    async with db.transaction() as conn:
        await conn.execute(
            """
            INSERT INTO reminders (id, title, remind_at, is_recurring, is_done, created_at)
            VALUES (?, 'Submit expense report', ?, 0, 0, datetime('now'));
            """,
            (reminder_id, past_time.isoformat()),
        )
        await conn.execute(
            """
            INSERT INTO scheduler_jobs (id, job_type, entity_id, trigger_at, is_recurring, status)
            VALUES ('job-missed-1', 'reminder', ?, ?, 0, 'active');
            """,
            (reminder_id, past_time.isoformat()),
        )

    # Start scheduler to trigger recovery
    scheduler = PoiesisScheduler(db=db, event_bus=event_bus)
    await scheduler.start()

    try:
        assert len(received_events) == 1
        ev = received_events[0]
        assert ev.payload["entity_id"] == reminder_id
        assert ev.payload["is_missed"] is True
        spoken = ev.payload["spoken_text"]
        assert "You had a reminder" in spoken
        assert "Submit expense report" in spoken

        # Check job marked completed
        job = await scheduler.get_job("job-missed-1")
        assert job.status.value == "completed"
    finally:
        await scheduler.stop()
        await db.disconnect()


@pytest.mark.asyncio
async def test_startup_recovery_missed_reminder_over_staleness_threshold_skipped(tmp_path: Path):
    """
    Acceptance Criterion (TASK-037A):
    - A reminder older than the 2-hour staleness threshold is silently skipped on startup.
    """
    db = await setup_test_db(tmp_path)
    event_bus = EventBus()
    received_events: List[SchedulerTriggered] = []
    event_bus.subscribe(SchedulerTriggered, lambda ev: received_events.append(ev))

    # Reminder was scheduled 5 hours ago (> 2 hours)
    old_time = datetime.now(timezone.utc) - timedelta(hours=5)
    reminder_id = "rem-old-1"

    async with db.transaction() as conn:
        await conn.execute(
            """
            INSERT INTO reminders (id, title, remind_at, is_recurring, is_done, created_at)
            VALUES (?, 'Old reminder', ?, 0, 0, datetime('now'));
            """,
            (reminder_id, old_time.isoformat()),
        )
        await conn.execute(
            """
            INSERT INTO scheduler_jobs (id, job_type, entity_id, trigger_at, is_recurring, status)
            VALUES ('job-old-1', 'reminder', ?, ?, 0, 'active');
            """,
            (reminder_id, old_time.isoformat()),
        )

    scheduler = PoiesisScheduler(db=db, event_bus=event_bus)
    await scheduler.start()

    try:
        # Should NOT fire missed notification
        assert len(received_events) == 0

        # Should be marked completed to prevent re-checking
        job = await scheduler.get_job("job-old-1")
        assert job.status.value == "completed"
    finally:
        await scheduler.stop()
        await db.disconnect()


@pytest.mark.asyncio
async def test_startup_recovery_routine_recalculated_not_fired_retroactively(tmp_path: Path):
    """
    Acceptance Criterion (TASK-037A):
    - A recurring routine's next occurrence is recalculated correctly after a restart,
      not fired retroactively.
    """
    db = await setup_test_db(tmp_path)
    event_bus = EventBus()
    received_events: List[SchedulerTriggered] = []
    event_bus.subscribe(SchedulerTriggered, lambda ev: received_events.append(ev))

    # Routine next_run was 3 hours ago
    past_routine_time = datetime.now(timezone.utc) - timedelta(hours=3)
    routine_id = "rout-gym"

    async with db.transaction() as conn:
        await conn.execute(
            """
            INSERT INTO routines (id, title, recurrence_rule, next_run_at, is_active, created_at, updated_at)
            VALUES (?, 'Gym workout', 'FREQ=DAILY;BYHOUR=18;BYMINUTE=0', ?, 1, datetime('now'), datetime('now'));
            """,
            (routine_id, past_routine_time.isoformat()),
        )
        await conn.execute(
            """
            INSERT INTO scheduler_jobs (id, job_type, entity_id, trigger_at, is_recurring, status)
            VALUES ('job-rout-1', 'routine', ?, ?, 1, 'active');
            """,
            (routine_id, past_routine_time.isoformat()),
        )

    scheduler = PoiesisScheduler(db=db, event_bus=event_bus)
    await scheduler.start()

    try:
        # Must NOT fire retroactively
        assert len(received_events) == 0

        # Next run must be in the future
        job = await scheduler.get_job("job-rout-1")
        assert job.trigger_at > datetime.now(timezone.utc)
        assert job.status.value == "active"
    finally:
        await scheduler.stop()
        await db.disconnect()


@pytest.mark.asyncio
async def test_startup_recovery_meeting_notification_policy(tmp_path: Path):
    """
    Acceptance Criterion (TASK-037A):
    - Meeting notification is skipped if meeting started > 5 minutes ago.
    """
    db = await setup_test_db(tmp_path)
    event_bus = EventBus()
    received_events: List[SchedulerTriggered] = []
    event_bus.subscribe(SchedulerTriggered, lambda ev: received_events.append(ev))

    # Meeting started 20 minutes ago
    meeting_past = datetime.now(timezone.utc) - timedelta(minutes=20)
    ev_id = "event-past-1"

    async with db.transaction() as conn:
        await conn.execute(
            """
            INSERT INTO calendar_events (id, title, start_at, end_at, created_at, updated_at)
            VALUES (?, 'Past Standup', ?, datetime('now'), datetime('now'), datetime('now'));
            """,
            (ev_id, meeting_past.isoformat()),
        )
        await conn.execute(
            """
            INSERT INTO scheduler_jobs (id, job_type, entity_id, trigger_at, is_recurring, status)
            VALUES ('job-meet-past', 'meeting_notification', ?, ?, 0, 'active');
            """,
            (ev_id, (meeting_past - timedelta(minutes=10)).isoformat()),
        )

    scheduler = PoiesisScheduler(db=db, event_bus=event_bus)
    await scheduler.start()

    try:
        # Past meeting skipped
        assert len(received_events) == 0
        job = await scheduler.get_job("job-meet-past")
        assert job.status.value == "completed"
    finally:
        await scheduler.stop()
        await db.disconnect()


@pytest.mark.asyncio
async def test_configurable_staleness_threshold(tmp_path: Path):
    """
    Acceptance Criterion (TASK-037A):
    - The staleness threshold is configurable in user_config.
    """
    db = await setup_test_db(tmp_path)
    scheduler = PoiesisScheduler(db=db)

    default_thresh = await scheduler.get_staleness_threshold_hours()
    assert default_thresh == 2.0

    # Configure to 4.5 hours
    await scheduler.set_staleness_threshold_hours(4.5)
    updated_thresh = await scheduler.get_staleness_threshold_hours()
    assert updated_thresh == 4.5

    # Verify persisted in user_config table
    async with db.transaction() as conn:
        cur = await conn.execute("SELECT value FROM user_config WHERE key = 'staleness_threshold_hours';")
        row = await cur.fetchone()
        assert float(row[0]) == 4.5

    await db.disconnect()


def test_notification_speech_formatting():
    """
    Acceptance Criterion (TASK-038):
    - Reminders, routines, deadlines, and meetings produce accurate voice-first speech.
    """
    # 1. On-time reminder
    rem_speech = format_reminder_notification(
        title="take medicine",
        remind_at=datetime(2026, 10, 1, 20, 0, tzinfo=timezone.utc),
    )
    assert "time to take medicine" in rem_speech

    # 2. Missed reminder
    missed_speech = format_reminder_notification(
        title="submit report",
        remind_at=datetime(2026, 10, 1, 8, 0, tzinfo=timezone.utc),
        is_missed=True,
    )
    assert "You had a reminder" in missed_speech
    assert "submit report" in missed_speech

    # 3. Routine notification
    rout_speech = format_routine_notification(
        title="exercise",
        start_time=datetime(2026, 10, 1, 7, 0, tzinfo=timezone.utc),
    )
    assert "exercise routine is starting" in rout_speech

    # 4. Deadline warning
    deadline_speech = format_deadline_notification(task_title="Quarterly Review")
    assert deadline_speech == "Your Quarterly Review is due tomorrow."

    # 5. Meeting notification
    meeting_speech = format_meeting_notification(event_title="Sprint Planning", minutes_before=10)
    assert meeting_speech == "You have Sprint Planning in 10 minutes."


@pytest.mark.asyncio
async def test_task_deadline_warning_fires(tmp_path: Path):
    """
    Acceptance Criterion (TASK-038):
    - Deadline warnings fire 24 hours before due date and speak: "Your [task name] is due tomorrow."
    """
    db = await setup_test_db(tmp_path)
    event_bus = EventBus()
    time_svc = TimeService(timezone_str="UTC", db=db)
    received_events: List[SchedulerTriggered] = []
    event_bus.subscribe(SchedulerTriggered, lambda ev: received_events.append(ev))

    scheduler = PoiesisScheduler(db=db, event_bus=event_bus, time_service=time_svc)
    await scheduler.start()

    try:
        task_id = "task-proj-1"
        due_at = time_svc.now() + timedelta(hours=24, seconds=1)

        async with db.transaction() as conn:
            await conn.execute(
                """
                INSERT INTO tasks (id, title, status, priority, due_at, created_at, updated_at)
                VALUES (?, 'Poiesis Launch Plan', 'todo', 'high', ?, datetime('now'), datetime('now'));
                """,
                (task_id, due_at.isoformat()),
            )

        job_id = await scheduler.schedule_deadline_check(task_id=task_id, due_at=due_at)
        assert job_id is not None

        # Wait for deadline check to trigger (fires immediately if within 24h)
        await asyncio.sleep(1.5)

        assert len(received_events) == 1
        ev = received_events[0]
        assert ev.job_type == "deadline"
        assert ev.payload["entity_id"] == task_id
        assert ev.payload["spoken_text"] == "Your Poiesis Launch Plan is due tomorrow."
    finally:
        await scheduler.stop()
        await db.disconnect()


@pytest.mark.asyncio
async def test_meeting_notification_fires(tmp_path: Path):
    """
    Acceptance Criterion (TASK-038):
    - Meeting notification fires 10 minutes before calendar event: "You have [event name] in 10 minutes."
    """
    db = await setup_test_db(tmp_path)
    event_bus = EventBus()
    time_svc = TimeService(timezone_str="UTC", db=db)
    received_events: List[SchedulerTriggered] = []
    event_bus.subscribe(SchedulerTriggered, lambda ev: received_events.append(ev))

    scheduler = PoiesisScheduler(db=db, event_bus=event_bus, time_service=time_svc)
    await scheduler.start()

    try:
        event_id = "ev-standup-1"
        start_at = time_svc.now() + timedelta(minutes=10, seconds=1)

        async with db.transaction() as conn:
            await conn.execute(
                """
                INSERT INTO calendar_events (id, title, start_at, end_at, created_at, updated_at)
                VALUES (?, 'Quarterly Roadmap', ?, datetime('now'), datetime('now'), datetime('now'));
                """,
                (event_id, start_at.isoformat()),
            )

        job_id = await scheduler.schedule_meeting_notification(
            event_id=event_id,
            start_at=start_at,
            minutes_before=10,
        )
        assert job_id is not None

        await asyncio.sleep(1.5)

        assert len(received_events) == 1
        ev = received_events[0]
        assert ev.job_type == "meeting_notification"
        assert ev.payload["entity_id"] == event_id
        assert ev.payload["spoken_text"] == "You have Quarterly Roadmap in 10 minutes."
    finally:
        await scheduler.stop()
        await db.disconnect()


@pytest.mark.asyncio
async def test_voice_pipeline_queues_notification_while_user_speaking():
    """
    Acceptance Criterion (TASK-038):
    - If the user is currently speaking, the notification is queued until they finish.
    """
    from poiesis.voice.pipeline import VoicePipeline
    from poiesis.voice.tts.base import BaseTTSProvider
    from unittest.mock import AsyncMock, MagicMock

    mock_capture = MagicMock()
    mock_vad = MagicMock()
    # Initially user is speaking
    mock_vad.is_speaking = True

    mock_stt = MagicMock()
    mock_playback = MagicMock()
    mock_playback.is_playing_audio = False

    class MockTTS(BaseTTSProvider):
        def __init__(self):
            self.spoken_texts = []

        async def synthesize(self, text, voice_id=None, context=None, **kwargs):
            return b"mock_audio"

        async def stream_synthesize(self, text, voice_id=None, context=None, **kwargs):
            self.spoken_texts.append(text)
            yield b"mock_chunk"

    mock_tts = MockTTS()
    event_bus = EventBus()

    pipeline = VoicePipeline(
        capture=mock_capture,
        vad=mock_vad,
        stt=mock_stt,
        playback=mock_playback,
        tts=mock_tts,
        event_bus=event_bus,
    )
    pipeline._is_running = True

    # Background task to clear is_speaking after 200ms
    async def stop_speaking_after_delay():
        await asyncio.sleep(0.3)
        mock_vad.is_speaking = False

    asyncio.create_task(stop_speaking_after_delay())

    # speak_notification should pause while is_speaking=True, then speak once is_speaking=False
    t0 = asyncio.get_event_loop().time()
    await pipeline.speak_notification("Your exercise routine is starting.")
    t1 = asyncio.get_event_loop().time()

    # Verified it waited for user speech to end (at least 0.25s)
    assert (t1 - t0) >= 0.25
    assert len(mock_tts.spoken_texts) == 1
    assert mock_tts.spoken_texts[0] == "Your exercise routine is starting."

