"""
Database module for Poiesis SQLite persistence and migrations.
"""
from poiesis.database.connection import Database
from poiesis.database.migrations import run_migrations
from poiesis.database.models import (
    CalendarEventModel,
    ConversationModel,
    EmailDraftModel,
    EmailDraftStatus,
    IndexStatus,
    JobStatus,
    JobType,
    MemoryCategory,
    MemoryModel,
    Priority,
    ReminderModel,
    RoutineModel,
    SchedulerJobModel,
    SkinModel,
    TaskModel,
    TaskStatus,
    UserConfigModel,
)

__all__ = [
    "Database",
    "run_migrations",
    "TaskStatus",
    "Priority",
    "MemoryCategory",
    "IndexStatus",
    "JobType",
    "JobStatus",
    "EmailDraftStatus",
    "TaskModel",
    "RoutineModel",
    "CalendarEventModel",
    "ReminderModel",
    "ConversationModel",
    "MemoryModel",
    "SchedulerJobModel",
    "UserConfigModel",
    "SkinModel",
    "EmailDraftModel",
]

