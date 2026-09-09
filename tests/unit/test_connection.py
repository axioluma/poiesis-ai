"""
Unit tests for async Database connection, pragmas, and transactions.
"""
import pytest
from poiesis.database.connection import Database
from poiesis.database.migrations import run_migrations


@pytest.mark.asyncio
async def test_database_connection_and_pragmas(tmp_path):
    """Verify database connects and enforces WAL mode and foreign keys."""
    db_file = tmp_path / "test.db"
    db = Database(db_file)
    await db.connect()

    fk_row = await db.fetch_one("PRAGMA foreign_keys;")
    wal_row = await db.fetch_one("PRAGMA journal_mode;")

    assert fk_row is not None
    assert fk_row["foreign_keys"] == 1
    assert wal_row is not None
    assert wal_row["journal_mode"].lower() == "wal"

    await db.disconnect()
    assert db._connection is None


@pytest.mark.asyncio
async def test_fetch_one_and_fetch_all(tmp_path):
    """Verify query execution and dictionary-based fetching."""
    db_file = tmp_path / "test.db"
    run_migrations(db_file)

    db = Database(db_file)
    await db.connect()

    # Query pre-seeded user_config
    row = await db.fetch_one("SELECT * FROM user_config WHERE key = ?;", ("timezone",))
    assert row is not None
    assert row["key"] == "timezone"
    assert row["value"] == "Asia/Kolkata"

    # Fetch all skins
    skins = await db.fetch_all("SELECT * FROM skins ORDER BY id;")
    assert len(skins) == 2
    assert skins[0]["id"] == "kairo"
    assert skins[1]["id"] == "kooki"

    await db.disconnect()


@pytest.mark.asyncio
async def test_transaction_commit(tmp_path):
    """Verify successful transaction commits records."""
    db_file = tmp_path / "test.db"
    run_migrations(db_file)

    db = Database(db_file)
    await db.connect()

    async with db.transaction() as conn:
        await conn.execute(
            """
            INSERT INTO tasks (id, title, status, priority, created_at, updated_at)
            VALUES (?, ?, ?, ?, datetime('now'), datetime('now'));
            """,
            ("t-1", "Test Task", "todo", "medium"),
        )

    task = await db.fetch_one("SELECT * FROM tasks WHERE id = ?;", ("t-1",))
    assert task is not None
    assert task["title"] == "Test Task"

    await db.disconnect()


@pytest.mark.asyncio
async def test_transaction_rollback_on_error(tmp_path):
    """Verify failed transaction rolls back cleanly."""
    db_file = tmp_path / "test.db"
    run_migrations(db_file)

    db = Database(db_file)
    await db.connect()

    with pytest.raises(ValueError):
        async with db.transaction() as conn:
            await conn.execute(
                """
                INSERT INTO tasks (id, title, status, priority, created_at, updated_at)
                VALUES (?, ?, ?, ?, datetime('now'), datetime('now'));
                """,
                ("t-fail", "Should Roll Back", "todo", "high"),
            )
            # Deliberately raise error before exiting transaction
            raise ValueError("Simulated operational failure!")

    # Verify task was NOT committed
    task = await db.fetch_one("SELECT * FROM tasks WHERE id = ?;", ("t-fail",))
    assert task is None

    await db.disconnect()
