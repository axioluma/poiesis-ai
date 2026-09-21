"""
Conversation Storage and Token-Budgeted Sliding Window (TASK-023 & PRD Section 19).
Persists every message turn to SQLite for full historical audit and provides an 800-token
sliding window for active prompt assembly. Does NOT embed raw conversation turns into ChromaDB.
"""
from datetime import datetime, timezone
import json
from typing import Any, Dict, List, Optional
from uuid import uuid4

from poiesis.core.message import Message, Role, ToolCall
from poiesis.database.connection import Database
from poiesis.memory.budget import MAX_RECENT_TURNS_TOKENS, fit_conversation_turns_to_budget
from poiesis.observability.logging import get_logger

logger = get_logger("memory.conversation.store")


class ConversationStore:
    """
    Manages session-scoped conversation history in SQLite.
    Provides token-budgeted sliding window retrieval (default 800 tokens)
    to prevent conversational history from blowing prompt budgets.
    """

    def __init__(
        self,
        db: Database,
        session_id: Optional[str] = None,
    ) -> None:
        self.db = db
        self.session_id: str = session_id or str(uuid4())

    def set_session_id(self, session_id: str) -> None:
        """Switch or set the active session ID."""
        self.session_id = session_id

    async def save_turn(
        self,
        message: Message,
        session_id: Optional[str] = None,
    ) -> str:
        """
        Persist a single conversation turn (user, assistant, tool) to SQLite.
        Returns the unique ID of the inserted conversation turn.
        """
        turn_id = str(uuid4())
        sid = session_id or self.session_id
        now = datetime.now(timezone.utc).isoformat()

        role_str = message.role.value if isinstance(message.role, Role) else str(message.role)

        tool_calls_json: Optional[str] = None
        if message.tool_calls:
            tool_calls_json = json.dumps([tc.model_dump() for tc in message.tool_calls])

        query = """
            INSERT INTO conversations (id, session_id, role, content, tool_calls, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """
        await self.db.execute(
            query,
            (turn_id, sid, role_str, message.content or "", tool_calls_json, now),
        )

        logger.debug(
            "Persisted conversation turn",
            turn_id=turn_id,
            session_id=sid,
            role=role_str,
            content_len=len(message.content or ""),
        )
        return turn_id

    async def save_turns(
        self,
        messages: List[Message],
        session_id: Optional[str] = None,
    ) -> List[str]:
        """Batch persist multiple conversation turns to SQLite."""
        ids: List[str] = []
        for msg in messages:
            turn_id = await self.save_turn(msg, session_id=session_id)
            ids.append(turn_id)
        return ids

    def _row_to_message(self, row: Dict[str, Any]) -> Message:
        """Convert an aiosqlite row dict into a core Message instance."""
        role_raw = row.get("role", "user")
        try:
            role = Role(role_raw)
        except ValueError:
            role = Role.USER

        tool_calls: Optional[List[ToolCall]] = None
        tool_calls_raw = row.get("tool_calls")
        if tool_calls_raw:
            try:
                tc_data = json.loads(tool_calls_raw)
                if isinstance(tc_data, list):
                    tool_calls = [ToolCall(**tc) for tc in tc_data]
            except Exception as exc:
                logger.warning("Failed to deserialize tool_calls from conversation row", error=str(exc))

        metadata = {
            "id": row["id"],
            "session_id": row["session_id"],
            "created_at": row["created_at"],
        }

        return Message(
            role=role,
            content=row.get("content", ""),
            tool_calls=tool_calls,
            metadata=metadata,
        )

    async def get_recent_turns(
        self,
        max_tokens: int = MAX_RECENT_TURNS_TOKENS,
        session_id: Optional[str] = None,
        limit: int = 50,
    ) -> List[Message]:
        """
        Retrieve recent conversation turns respecting the token-budgeted sliding window.
        Returns messages in chronological order (oldest to newest).
        """
        sid = session_id or self.session_id
        query = """
            SELECT id, session_id, role, content, tool_calls, created_at
            FROM conversations
            WHERE session_id = ?
            ORDER BY created_at DESC
            LIMIT ?
        """
        rows = await self.db.fetch_all(query, (sid, limit))
        if not rows:
            return []

        # Convert rows to messages and restore chronological order
        messages = [self._row_to_message(row) for row in reversed(rows)]

        # Apply strict sliding window token budgeting
        return fit_conversation_turns_to_budget(messages, max_tokens=max_tokens)

    async def get_all_turns(
        self,
        session_id: Optional[str] = None,
    ) -> List[Message]:
        """Retrieve all stored conversation turns for a session in chronological order."""
        sid = session_id or self.session_id
        query = """
            SELECT id, session_id, role, content, tool_calls, created_at
            FROM conversations
            WHERE session_id = ?
            ORDER BY created_at ASC
        """
        rows = await self.db.fetch_all(query, (sid,))
        return [self._row_to_message(row) for row in rows]

    async def count(self, session_id: Optional[str] = None) -> int:
        """Count total turns stored for a session (or across all sessions if session_id is empty)."""
        if session_id:
            row = await self.db.fetch_one(
                "SELECT COUNT(*) as count FROM conversations WHERE session_id = ?",
                (session_id,),
            )
        else:
            row = await self.db.fetch_one("SELECT COUNT(*) as count FROM conversations")
        return row["count"] if row else 0

    async def clear_session(self, session_id: Optional[str] = None) -> int:
        """Delete all turns for a specific session."""
        sid = session_id or self.session_id
        cursor = await self.db.execute("DELETE FROM conversations WHERE session_id = ?", (sid,))
        return cursor.rowcount if cursor else 0
