"""
Unit tests for TASK-022A: Memory Index Synchronization + Recovery.
Verifies:
1. ChromaDB failure during store() does not cause store() to fail
2. index_pending records are retried and successfully indexed
3. rebuild_memory_index re-indexes all SQLite memories into ChromaDB
4. After a rebuild, memory semantic search returns the correct result
"""
import asyncio
from pathlib import Path
import sys
from unittest.mock import AsyncMock
import pytest

from poiesis.database.connection import Database
from poiesis.database.migrations import run_migrations
from poiesis.memory.models import Memory
from poiesis.memory.service import MemoryService
from poiesis.memory.sync import MemoryIndexSync
from poiesis.memory.vector.chroma import ChromaVectorStore

PROJECT_ROOT = Path(__file__).parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.rebuild_memory_index import run_rebuild


async def setup_test_sync(tmp_path: Path):
    """Setup isolated SQLite and ChromaDB environment for sync tests."""
    db_file = tmp_path / "sync_test.db"
    run_migrations(db_file)
    db = Database(db_file)
    await db.connect()

    chroma_dir = tmp_path / "chroma_sync"
    vector_store = ChromaVectorStore(persist_directory=chroma_dir)

    return db, vector_store, db_file, chroma_dir


@pytest.mark.asyncio
async def test_store_chromadb_failure_degrades_gracefully(tmp_path: Path):
    """
    Acceptance criterion:
    - A ChromaDB failure during store() does not cause store() to fail
    - The SQLite record is marked as index_status = 'pending'
    """
    db, vector_store, _, _ = await setup_test_sync(tmp_path)
    try:
        # Mock vector store add to raise an exception
        failing_vector_store = ChromaVectorStore(persist_directory=vector_store.persist_directory)
        failing_vector_store.add = AsyncMock(side_effect=RuntimeError("Simulated ChromaDB connection drop"))

        service = MemoryService(db=db, vector_store=failing_vector_store)

        # store() must not throw!
        mem = await service.store("User prefers oat milk in coffee.", category="preference")

        assert mem.content == "User prefers oat milk in coffee."
        assert mem.index_status == "pending"

        # Verify persisted in SQLite with 'pending'
        row = await db.fetch_one("SELECT * FROM memories WHERE id = ?", (mem.id,))
        assert row is not None
        assert row["content"] == "User prefers oat milk in coffee."
        assert row["index_status"] == "pending"
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_sync_pending_records_retries_and_succeeds(tmp_path: Path):
    """
    Acceptance criterion:
    - The index_pending record is retried and updated to 'indexed'
    """
    db, vector_store, _, _ = await setup_test_sync(tmp_path)
    try:
        # Insert a record directly as 'pending' (as if created during ChromaDB outage)
        mem_id = "mem-retry-123"
        await db.execute(
            """
            INSERT INTO memories (id, category, content, chroma_id, index_status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, datetime('now'), datetime('now'))
            """,
            (mem_id, "preference", "User prefers morning meetings after 10 AM.", None, "pending"),
        )

        sync = MemoryIndexSync(db=db, vector_store=vector_store, retry_interval_seconds=0.1)

        # Pre-sync: not indexed yet
        res = await vector_store.search("meeting time", category="preference", limit=1)
        assert len(res) == 0

        # Execute sync
        synced = await sync.sync_pending_records()
        assert synced == 1

        # Verify SQLite record is updated to 'indexed'
        row = await db.fetch_one("SELECT * FROM memories WHERE id = ?", (mem_id,))
        assert row["index_status"] == "indexed"
        assert row["chroma_id"] == mem_id

        # Verify searchable in ChromaDB
        res_after = await vector_store.search("morning meetings", category="preference", limit=1)
        assert len(res_after) > 0
        assert "10 AM" in res_after[0][1]
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_sync_background_loop_recovers_pending(tmp_path: Path):
    """
    Acceptance criterion:
    - Periodic background worker automatically indexes pending items
    """
    db, vector_store, _, _ = await setup_test_sync(tmp_path)
    sync = MemoryIndexSync(db=db, vector_store=vector_store, retry_interval_seconds=0.1)
    await sync.start()

    try:
        # Insert pending memory
        mem_id = "mem-bg-456"
        await db.execute(
            """
            INSERT INTO memories (id, category, content, chroma_id, index_status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, datetime('now'), datetime('now'))
            """,
            (mem_id, "fact", "User birthday is on July 24th.", None, "pending"),
        )

        # Wait for periodic worker to trigger
        row = None
        for _ in range(30):
            await asyncio.sleep(0.1)
            row = await db.fetch_one("SELECT * FROM memories WHERE id = ?", (mem_id,))
            if row and row["index_status"] == "indexed":
                break

        assert row is not None
        assert row["index_status"] == "indexed"
    finally:
        await sync.stop()
        await db.disconnect()


@pytest.mark.asyncio
async def test_rebuild_memory_index_and_semantic_recovery(tmp_path: Path):
    """
    Acceptance criteria:
    - rebuild_memory_index re-indexes all SQLite memories into a fresh ChromaDB
    - After a rebuild, memory.search("morning preference") returns the correct result
    """
    db, vector_store, _, _ = await setup_test_sync(tmp_path)
    try:
        service = MemoryService(db=db, vector_store=vector_store)

        # 1. Store several memories
        m1 = await service.store("User prefers green tea every morning.", category="preference")
        m2 = await service.store("User works on Project Poiesis.", category="project")
        m3 = await service.store("Alice is the lead architect.", category="person")

        # 2. Simulate catastrophic loss / corruption of vector store by resetting it
        await vector_store.reset()

        # Search should now find nothing in vector store
        empty_results = await vector_store.search("morning preference", limit=1)
        assert len(empty_results) == 0

        # 3. Perform index rebuild
        sync = MemoryIndexSync(db=db, vector_store=vector_store)
        rebuilt_count = await sync.rebuild_index(reset=True)
        assert rebuilt_count >= 3

        # 4. Acceptance check: memory.search("morning preference") returns correct result
        results = await service.search("morning preference", limit=1)
        assert len(results) > 0
        assert "green tea" in results[0].content.lower()
        assert results[0].category == "preference"
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_rebuild_script_execution(tmp_path: Path, monkeypatch, capsys):
    """
    Acceptance criterion:
    - python scripts/rebuild_memory_index.py works and logs expected output
    """
    db, vector_store, db_file, chroma_dir = await setup_test_sync(tmp_path)
    try:
        # Insert test data into SQLite
        await db.execute(
            """
            INSERT INTO memories (id, category, content, chroma_id, index_status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, datetime('now'), datetime('now'))
            """,
            ("mem-script-1", "preference", "User prefers dark mode editor.", None, "pending"),
        )

        # Point settings to test paths
        from poiesis.config import settings

        monkeypatch.setattr(settings, "SQLITE_PATH", db_file)
        monkeypatch.setattr(settings, "CHROMA_PATH", chroma_dir)

        await run_rebuild()

        captured = capsys.readouterr()
        assert "Rebuilding memory index from SQLite..." in captured.out
        assert "Indexed 1 memories in" in captured.out
        assert "Done." in captured.out
    finally:
        await db.disconnect()
