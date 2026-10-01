"""
Scheduler package for Poiesis (Phase 9 — TASK-037, TASK-037A, TASK-038).
"""
from poiesis.scheduler.jobs import (
    JobExecutionResult,
    format_deadline_notification,
    format_meeting_notification,
    format_reminder_notification,
    format_routine_notification,
)
from poiesis.scheduler.scheduler import PoiesisScheduler, get_scheduler, set_scheduler

__all__ = [
    "PoiesisScheduler",
    "get_scheduler",
    "set_scheduler",
    "JobExecutionResult",
    "format_reminder_notification",
    "format_routine_notification",
    "format_deadline_notification",
    "format_meeting_notification",
]
