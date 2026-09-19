"""
Recovery script to rebuild the ChromaDB memory index from SQLite source of truth (TASK-022A).

Usage:
    python scripts/rebuild_memory_index.py
"""
import asyncio
from pathlib import Path
import sys
import time

# Add src directory to path if running directly as script
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from poiesis.config import settings
from poiesis.database.connection import Database
from poiesis.database.migrations import run_migrations
from poiesis.memory.sync import MemoryIndexSync
from poiesis.memory.vector.chroma import ChromaVectorStore


async def run_rebuild() -> None:
    print("Rebuilding memory index from SQLite...")
    start_time = time.perf_counter()

    # Ensure schema migrations are up to date
    run_migrations(settings.SQLITE_PATH)

    db = Database(settings.SQLITE_PATH)
    await db.connect()

    try:
        vector_store = ChromaVectorStore(persist_directory=settings.CHROMA_PATH)
        sync = MemoryIndexSync(db=db, vector_store=vector_store)
        indexed_count = await sync.rebuild_index(reset=True)
        elapsed = time.perf_counter() - start_time
        print(f"Indexed {indexed_count} memories in {elapsed:.1f}s")
        print("Done.")
    finally:
        await db.disconnect()


def main() -> None:
    asyncio.run(run_rebuild())


if __name__ == "__main__":
    main()
