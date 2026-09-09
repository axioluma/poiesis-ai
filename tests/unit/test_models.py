"""
Unit tests for database Pydantic models, validation, and round-trip SQLite integration.
"""
from datetime import datetime, timezone
import pytest
from pydantic import ValidationError
from poiesis.database.connection import Database
from poiesis.database.migrations import run_migrations
from poiesis.database.models import (
    CalendarEventModel,
    EmailDraftModel,
    EmailDraftStatus,
    IndexStatus,
    JobType,
    MemoryCategory,
    MemoryModel,
    Priority,
    ReminderModel,
    RoutineModel,
    SchedulerJobModel,
    TaskModel,
    TaskStatus,
)


def test_models_instantiation_defaults():
    """Verify models instantiate with expected defaults."""
    task = TaskModel(title="Clean Room")
    assert task.status == TaskStatus.TODO
    assert task.priority == Priority.MEDIUM
    assert task.id is not None
    assert task.created_at is not None

    routine = RoutineModel(title="Morning Run", recurrence_rule="FREQ=DAILY;BYHOUR=6")
    assert routine.is_active is True

    draft = EmailDraftModel(to_addresses="prof@college.edu", subject="Extension", body="Hello")
    assert draft.status == EmailDraftStatus.DRAFT


def test_enum_validation():
    """Verify invalid enum strings raise ValidationError."""
    with pytest.raises(ValidationError):
        TaskModel(title="Bad Task", status="not_a_valid_status")

    with pytest.raises(ValidationError):
        MemoryModel(content="Test", category="unknown_category")


@pytest.mark.asyncio
async def test_models_roundtrip_with_sqlite(tmp_path):
    """Verify insert -> fetch -> from_row -> to_record maintains data integrity."""
    db_file = tmp_path / "test.db"
    run_migrations(db_file)

    db = Database(db_file)
    await db.connect()

    # 1. Test TaskModel roundtrip
    task = TaskModel(
        title="Deploy to Staging",
        description="Verify all green",
        status=TaskStatus.IN_PROGRESS,
        priority=Priority.CRITICAL,
        due_at=datetime(2026, 9, 10, 18, 0, tzinfo=timezone.utc),
    )
    rec = task.to_record()
    await db.execute(
        """
        INSERT INTO tasks (id, title, description, status, priority, due_at, completed_at, created_at, updated_at)
        VALUES (:id, :title, :description, :status, :priority, :due_at, :completed_at, :created_at, :updated_at);
        """,
        rec,
    )

    row = await db.fetch_one("SELECT * FROM tasks WHERE id = ?;", (task.id,))
    assert row is not None
    restored_task = TaskModel.from_row(row)

    assert restored_task.id == task.id
    assert restored_task.title == "Deploy to Staging"
    assert restored_task.status == TaskStatus.IN_PROGRESS
    assert restored_task.priority == Priority.CRITICAL
    assert restored_task.due_at == task.due_at

    # 2. Test MemoryModel roundtrip
    mem = MemoryModel(
        category=MemoryCategory.PREFERENCE,
        content="Prefers working at 9 AM",
        index_status=IndexStatus.INDEXED,
    )
    await db.execute(
        """
        INSERT INTO memories (id, category, content, chroma_id, index_status, created_at, updated_at)
        VALUES (:id, :category, :content, :chroma_id, :index_status, :created_at, :updated_at);
        """,
        mem.to_record(),
    )

    mem_row = await db.fetch_one("SELECT * FROM memories WHERE id = ?;", (mem.id,))
    restored_mem = MemoryModel.from_row(mem_row)
    assert restored_mem.category == MemoryCategory.PREFERENCE
    assert restored_mem.index_status == IndexStatus.INDEXED

    await db.disconnect()
