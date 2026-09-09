"""
Unit tests for database migrations and schema creation.
"""
import sqlite3
from poiesis.database.migrations import run_migrations


def test_migrations_create_all_tables(tmp_path):
    """Verify that migrations create all 10 required tables and schema_migrations."""
    test_db = tmp_path / "test_poiesis.db"
    applied = run_migrations(test_db)

    assert "001_initial_schema.sql" in applied

    # Verify tables exist in SQLite
    conn = sqlite3.connect(str(test_db))
    cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = {row[0] for row in cursor.fetchall()}
    conn.close()

    expected_tables = {
        "schema_migrations",
        "tasks",
        "routines",
        "calendar_events",
        "reminders",
        "conversations",
        "memories",
        "scheduler_jobs",
        "user_config",
        "skins",
        "email_drafts",
    }
    assert expected_tables.issubset(tables)


def test_migrations_are_idempotent(tmp_path):
    """Verify running migrations a second time applies nothing and does not corrupt data."""
    test_db = tmp_path / "test_poiesis.db"
    first_run = run_migrations(test_db)
    assert len(first_run) > 0

    second_run = run_migrations(test_db)
    assert second_run == []  # No new migrations applied


def test_initial_seeds_exist(tmp_path):
    """Verify initial user_config and skins seeds are inserted."""
    test_db = tmp_path / "test_poiesis.db"
    run_migrations(test_db)

    conn = sqlite3.connect(str(test_db))
    # Verify timezone configuration
    tz_cursor = conn.execute("SELECT value FROM user_config WHERE key='timezone';")
    tz_row = tz_cursor.fetchone()
    assert tz_row is not None
    assert tz_row[0] == "Asia/Kolkata"

    # Verify default skins (kairo and kooki)
    skins_cursor = conn.execute("SELECT id, name FROM skins ORDER BY id;")
    skins = skins_cursor.fetchall()
    conn.close()

    skin_ids = [s[0] for s in skins]
    assert "kairo" in skin_ids
    assert "kooki" in skin_ids
