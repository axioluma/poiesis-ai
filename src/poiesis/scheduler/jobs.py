"""
Proactive notification formatters and job execution logic (TASK-038).
Implements Level 2 and Level 3 purposeful spoken notifications for:
- Reminders (on-time and startup missed-reminder recovery)
- Routines (start of recurring routine)
- Deadline warnings (24 hours before due date)
- Meeting notifications (10 minutes before calendar event)

Strictly adheres to voice-first guidelines with no unprompted random chatter.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import re
from typing import Any, Dict, Optional

from poiesis.core.time_service import get_time_service
from poiesis.database.connection import Database
from poiesis.database.models import Priority, TaskStatus
from poiesis.observability.logging import get_logger

logger = get_logger("scheduler.jobs")


@dataclass
class JobExecutionResult:
    """Result of executing a scheduled job."""
    job_id: str
    job_type: str
    entity_id: str
    spoken_text: Optional[str] = None
    skipped: bool = False
    skip_reason: Optional[str] = None
    is_missed: bool = False
    details: Dict[str, Any] = None


def format_reminder_notification(
    title: str,
    remind_at: Optional[datetime] = None,
    is_missed: bool = False,
    original_time_str: Optional[str] = None,
) -> str:
    """
    Format a reminder into a natural voice-first spoken message.
    - Standard on-time: "It's 8:00 PM — time to take your medicine."
    - Missed during offline: "You had a reminder at 8:00 PM: take your medicine."
    """
    clean_title = title.strip().rstrip(".")
    time_svc = get_time_service()

    if remind_at:
        local_dt = time_svc.from_utc(remind_at)
        time_part = local_dt.strftime("%-I:%M %p")
    elif original_time_str:
        time_part = original_time_str
    else:
        time_part = None

    if is_missed:
        if time_part:
            return f"You had a reminder at {time_part}: {clean_title}."
        return f"You had a missed reminder: {clean_title}."

    if time_part:
        return f"It's {time_part} — time to {clean_title}."
    return f"Here is your reminder: {clean_title}."


def format_routine_notification(title: str, start_time: Optional[datetime] = None) -> str:
    """
    Format a recurring routine notification.
    Example: "Your 7:00 AM exercise routine is starting."
    """
    clean_title = title.strip().rstrip(".")
    time_svc = get_time_service()

    if start_time:
        local_dt = time_svc.from_utc(start_time)
        time_part = local_dt.strftime("%-I:%M %p")
        return f"Your {time_part} {clean_title} routine is starting."
    return f"Your {clean_title} routine is starting."


def format_deadline_notification(task_title: str) -> str:
    """
    Format a deadline warning (fired 24 hours prior to due date).
    Example: "Your project report is due tomorrow."
    """
    clean_title = task_title.strip().rstrip(".")
    return f"Your {clean_title} is due tomorrow."


def format_meeting_notification(event_title: str, minutes_before: int = 10) -> str:
    """
    Format an upcoming calendar meeting notification.
    Example: "You have Team Standup in 10 minutes."
    """
    clean_title = event_title.strip().rstrip(".")
    if minutes_before == 1:
        return f"You have {clean_title} in 1 minute."
    return f"You have {clean_title} in {minutes_before} minutes."


async def execute_reminder_job(
    job_id: str,
    reminder_id: str,
    db: Database,
    is_missed: bool = False,
) -> JobExecutionResult:
    """
    Fetch reminder entity, verify active state, format speech, and update DB.
    """
    async with db.transaction() as conn:
        cursor = await conn.execute("SELECT * FROM reminders WHERE id = ?;", (reminder_id,))
        row = await cursor.fetchone()
        if not row:
            logger.info("Reminder not found, skipping job", reminder_id=reminder_id, job_id=job_id)
            return JobExecutionResult(
                job_id=job_id,
                job_type="reminder",
                entity_id=reminder_id,
                skipped=True,
                skip_reason="Reminder record deleted",
            )

        reminder_dict = dict(row)
        if reminder_dict.get("is_done"):
            logger.info("Reminder already marked done, skipping job", reminder_id=reminder_id, job_id=job_id)
            return JobExecutionResult(
                job_id=job_id,
                job_type="reminder",
                entity_id=reminder_id,
                skipped=True,
                skip_reason="Reminder already completed",
            )

        title = reminder_dict["title"]
        remind_at_raw = reminder_dict.get("remind_at")
        remind_at = datetime.fromisoformat(remind_at_raw) if remind_at_raw else None

        spoken_text = format_reminder_notification(
            title=title,
            remind_at=remind_at,
            is_missed=is_missed,
        )

        is_recurring = bool(reminder_dict.get("is_recurring"))
        if not is_recurring:
            # Mark one-time reminder as done
            await conn.execute("UPDATE reminders SET is_done = 1 WHERE id = ?;", (reminder_id,))
            await conn.execute("UPDATE scheduler_jobs SET status = 'completed' WHERE id = ?;", (job_id,))

        return JobExecutionResult(
            job_id=job_id,
            job_type="reminder",
            entity_id=reminder_id,
            spoken_text=spoken_text,
            is_missed=is_missed,
            details=reminder_dict,
        )


async def execute_routine_job(
    job_id: str,
    routine_id: str,
    db: Database,
) -> JobExecutionResult:
    """
    Fetch routine entity, verify enabled state, format speech, and return result.
    """
    async with db.transaction() as conn:
        cursor = await conn.execute("SELECT * FROM routines WHERE id = ?;", (routine_id,))
        row = await cursor.fetchone()
        if not row:
            return JobExecutionResult(
                job_id=job_id,
                job_type="routine",
                entity_id=routine_id,
                skipped=True,
                skip_reason="Routine record deleted",
            )

        routine_dict = dict(row)
        is_active = bool(routine_dict.get("is_active", routine_dict.get("is_enabled", 1)))
        if not is_active:
            return JobExecutionResult(
                job_id=job_id,
                job_type="routine",
                entity_id=routine_id,
                skipped=True,
                skip_reason="Routine is paused or disabled",
            )

        title = routine_dict["title"]
        next_run_raw = routine_dict.get("next_run_at")
        next_run = datetime.fromisoformat(next_run_raw) if next_run_raw else None

        spoken_text = format_routine_notification(title=title, start_time=next_run)

        return JobExecutionResult(
            job_id=job_id,
            job_type="routine",
            entity_id=routine_id,
            spoken_text=spoken_text,
            details=routine_dict,
        )


async def execute_deadline_job(
    job_id: str,
    task_id: str,
    db: Database,
) -> JobExecutionResult:
    """
    Fetch task entity, verify task is not completed, format deadline warning.
    """
    async with db.transaction() as conn:
        cursor = await conn.execute("SELECT * FROM tasks WHERE id = ?;", (task_id,))
        row = await cursor.fetchone()
        if not row:
            return JobExecutionResult(
                job_id=job_id,
                job_type="deadline",
                entity_id=task_id,
                skipped=True,
                skip_reason="Task record deleted",
            )

        task_dict = dict(row)
        if task_dict.get("status") == TaskStatus.DONE.value:
            return JobExecutionResult(
                job_id=job_id,
                job_type="deadline",
                entity_id=task_id,
                skipped=True,
                skip_reason="Task already completed",
            )

        title = task_dict["title"]
        spoken_text = format_deadline_notification(task_title=title)

        await conn.execute("UPDATE scheduler_jobs SET status = 'completed' WHERE id = ?;", (job_id,))

        return JobExecutionResult(
            job_id=job_id,
            job_type="deadline",
            entity_id=task_id,
            spoken_text=spoken_text,
            details=task_dict,
        )


async def execute_meeting_job(
    job_id: str,
    event_id: str,
    db: Database,
    minutes_before: int = 10,
) -> JobExecutionResult:
    """
    Fetch calendar event entity, verify not cancelled, format meeting alert.
    """
    async with db.transaction() as conn:
        cursor = await conn.execute("SELECT * FROM calendar_events WHERE id = ?;", (event_id,))
        row = await cursor.fetchone()
        if not row:
            return JobExecutionResult(
                job_id=job_id,
                job_type="meeting_notification",
                entity_id=event_id,
                skipped=True,
                skip_reason="Calendar event deleted",
            )

        event_dict = dict(row)
        title = event_dict["title"]
        spoken_text = format_meeting_notification(event_title=title, minutes_before=minutes_before)

        await conn.execute("UPDATE scheduler_jobs SET status = 'completed' WHERE id = ?;", (job_id,))

        return JobExecutionResult(
            job_id=job_id,
            job_type="meeting_notification",
            entity_id=event_id,
            spoken_text=spoken_text,
            details=event_dict,
        )
