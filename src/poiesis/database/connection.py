"""
Asynchronous SQLite connection and session manager using aiosqlite.
Enforces WAL mode, foreign keys, and safe transaction management.
"""
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List, Optional
import aiosqlite
from poiesis.observability.logging import get_logger

logger = get_logger("database.connection")


class Database:
    """Manages an async SQLite database connection with WAL mode and transactions."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._connection: Optional[aiosqlite.Connection] = None

    async def connect(self) -> None:
        """Establish the database connection and configure required PRAGMAs."""
        if self._connection is not None:
            return

        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = await aiosqlite.connect(str(self.db_path))
        self._connection.row_factory = aiosqlite.Row

        # Enforce foreign keys, WAL mode, and fast normal disk synchronization
        await self._connection.execute("PRAGMA foreign_keys = ON;")
        await self._connection.execute("PRAGMA journal_mode = WAL;")
        await self._connection.execute("PRAGMA synchronous = NORMAL;")
        await self._connection.commit()

        logger.info("Database connected successfully", path=str(self.db_path))

    async def disconnect(self) -> None:
        """Close the active database connection."""
        if self._connection is not None:
            await self._connection.close()
            self._connection = None
            logger.info("Database disconnected")

    @property
    def connection(self) -> aiosqlite.Connection:
        """Get the active aiosqlite connection or raise error if disconnected."""
        if self._connection is None:
            raise RuntimeError("Database is not connected. Call connect() first.")
        return self._connection

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[aiosqlite.Connection]:
        """
        Async context manager providing atomic transaction execution.
        Rolls back automatically on exception; commits on clean exit.
        """
        conn = self.connection
        try:
            yield conn
            await conn.commit()
        except Exception as exc:
            await conn.rollback()
            logger.error("Transaction rolled back due to error", error=str(exc))
            raise

    async def execute(self, query: str, parameters: Optional[tuple] = None) -> aiosqlite.Cursor:
        """Execute a query statement and commit immediately."""
        cursor = await self.connection.execute(query, parameters or ())
        await self.connection.commit()
        return cursor

    async def execute_many(self, query: str, parameters_list: List[tuple]) -> aiosqlite.Cursor:
        """Execute multiple query statements in bulk."""
        cursor = await self.connection.executemany(query, parameters_list)
        await self.connection.commit()
        return cursor

    async def fetch_one(self, query: str, parameters: Optional[tuple] = None) -> Optional[Dict[str, Any]]:
        """Execute a query and fetch a single record as a dictionary."""
        async with self.connection.execute(query, parameters or ()) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row is not None else None

    async def fetch_all(self, query: str, parameters: Optional[tuple] = None) -> List[Dict[str, Any]]:
        """Execute a query and fetch all records as a list of dictionaries."""
        async with self.connection.execute(query, parameters or ()) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]
