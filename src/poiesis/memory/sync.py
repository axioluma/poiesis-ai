"""
Memory Index Synchronization & Recovery (TASK-022A & PRD Section 18).
Maintains eventual consistency between SQLite (source of truth) and ChromaDB (search index),
handles automatic background retry for pending items, and supports full disaster recovery rebuild.
"""
import asyncio
from datetime import datetime, timezone
from typing import Dict, Optional

from poiesis.database.connection import Database
from poiesis.memory.vector.base import BaseVectorStore
from poiesis.observability.logging import get_logger

logger = get_logger("memory.sync")


class MemoryIndexSync:
    """
    Synchronizes memories from SQLite to ChromaDB and handles index recovery.
    SQLite is the persistent source of truth; ChromaDB is the ephemeral search index.
    """

    def __init__(
        self,
        db: Database,
        vector_store: Optional[BaseVectorStore] = None,
        retry_interval_seconds: float = 60.0,
        max_retries: int = 5,
    ) -> None:
        self.db = db
        self.vector_store = vector_store
        self.retry_interval_seconds = retry_interval_seconds
        self.max_retries = max_retries
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._retry_counts: Dict[str, int] = {}

    async def start(self) -> None:
        """Start the background retry synchronization task."""
        if self._running or not self.vector_store:
            return
        self._running = True
        self._task = asyncio.create_task(self._run_loop())
        logger.info(
            "MemoryIndexSync background worker started",
            retry_interval_seconds=self.retry_interval_seconds,
        )

    async def stop(self) -> None:
        """Stop the background retry synchronization task gracefully."""
        if not self._running:
            return
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("MemoryIndexSync background worker stopped")

    async def _run_loop(self) -> None:
        """Periodic background loop checking for pending memory indexes."""
        while self._running:
            try:
                await asyncio.sleep(self.retry_interval_seconds)
                if not self._running:
                    break
                await self.sync_pending_records()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("Error in MemoryIndexSync loop", error=str(exc))

    async def sync_pending_records(self, limit: int = 50) -> int:
        """
        Scan SQLite for records where index_status = 'pending' and attempt
        to index them into ChromaDB.
        Returns the count of successfully synchronized records.
        """
        if not self.vector_store:
            return 0

        rows = await self.db.fetch_all(
            "SELECT id, category, content FROM memories WHERE index_status = 'pending' ORDER BY created_at ASC LIMIT ?",
            (limit,),
        )
        if not rows:
            return 0

        synced_count = 0
        now = datetime.now(timezone.utc).isoformat()

        for row in rows:
            memory_id = row["id"]
            category = row["category"]
            content = row["content"]

            try:
                metadata = {"category": category}
                await self.vector_store.add(id=memory_id, text=content, metadata=metadata)

                # Mark indexed in SQLite
                await self.db.execute(
                    "UPDATE memories SET index_status = 'indexed', chroma_id = ?, updated_at = ? WHERE id = ?",
                    (memory_id, now, memory_id),
                )
                if memory_id in self._retry_counts:
                    del self._retry_counts[memory_id]
                synced_count += 1
                logger.info(
                    "Successfully synchronized pending memory to vector store",
                    memory_id=memory_id,
                    category=category,
                )
            except Exception as exc:
                attempts = self._retry_counts.get(memory_id, 0) + 1
                self._retry_counts[memory_id] = attempts
                if attempts >= self.max_retries:
                    await self.db.execute(
                        "UPDATE memories SET index_status = 'failed', updated_at = ? WHERE id = ?",
                        (now, memory_id),
                    )
                    logger.error(
                        "Memory indexing permanently failed after max retries",
                        memory_id=memory_id,
                        attempts=attempts,
                        error=str(exc),
                    )
                else:
                    logger.warning(
                        "Retry memory indexing failed",
                        memory_id=memory_id,
                        attempt=attempts,
                        max_retries=self.max_retries,
                        error=str(exc),
                    )

        return synced_count

    async def rebuild_index(self, reset: bool = True) -> int:
        """
        Disaster recovery: reads all memory records from SQLite and re-indexes
        all of them from scratch into ChromaDB.
        Returns the number of successfully re-indexed memories.
        """
        if not self.vector_store:
            raise RuntimeError("Cannot rebuild memory index: no vector store configured.")

        logger.info("Starting memory index rebuild from SQLite...")

        # 1. Reset vector store if requested
        if reset and hasattr(self.vector_store, "reset"):
            await self.vector_store.reset()

        # 2. Fetch all memories from SQLite
        rows = await self.db.fetch_all("SELECT id, category, content FROM memories ORDER BY created_at ASC")
        if not rows:
            logger.info("No memories found in SQLite to rebuild.")
            return 0

        indexed_count = 0
        now = datetime.now(timezone.utc).isoformat()

        # 3. Re-index each memory
        for row in rows:
            memory_id = row["id"]
            category = row["category"]
            content = row["content"]

            metadata = {"category": category}
            await self.vector_store.add(id=memory_id, text=content, metadata=metadata)
            await self.db.execute(
                "UPDATE memories SET index_status = 'indexed', chroma_id = ?, updated_at = ? WHERE id = ?",
                (memory_id, now, memory_id),
            )
            indexed_count += 1

        logger.info(
            "Memory index rebuild completed successfully",
            total_records=len(rows),
            indexed=indexed_count,
        )
        return indexed_count
