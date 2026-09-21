"""
Unit tests for TASK-023: Conversation storage & Sliding Window.
Verifies:
1. Every conversation turn is persisted to SQLite (user + assistant + tool calls)
2. get_recent_turns() respects the 800-token sliding window cap regardless of history size
3. Memory extraction extracts durable facts and ignores ephemeral chatter
4. Extracted memories are persisted into MemoryService and searchable
"""
from pathlib import Path
from typing import List, Optional
from unittest.mock import AsyncMock
import pytest

from poiesis.core.context import ExecutionContext
from poiesis.core.message import Message, Role, ToolCall
from poiesis.database.connection import Database
from poiesis.database.migrations import run_migrations
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.models import LLMResponse
from poiesis.memory.budget import estimate_tokens
from poiesis.memory.conversation.extractor import (
    ExtractedMemoryItem,
    MemoryExtractionResult,
    MemoryExtractor,
)
from poiesis.memory.conversation.store import ConversationStore
from poiesis.memory.service import MemoryService
from poiesis.memory.vector.chroma import ChromaVectorStore


async def setup_conversation_env(tmp_path: Path):
    """Setup isolated SQLite and ChromaDB environment."""
    db_file = tmp_path / "conv_test.db"
    run_migrations(db_file)
    db = Database(db_file)
    await db.connect()

    chroma_dir = tmp_path / "chroma_conv"
    vector_store = ChromaVectorStore(persist_directory=chroma_dir)
    memory_service = MemoryService(db=db, vector_store=vector_store)
    conv_store = ConversationStore(db=db)

    return db, conv_store, memory_service, vector_store


class MockLLMExtractorClient(BaseLLMClient):
    """Mock LLM client specifically simulating structured extraction for tests."""

    def __init__(self, extraction_result: MemoryExtractionResult):
        self.extraction_result = extraction_result

    async def generate(self, messages, tools=None, context=None):
        return LLMResponse(
            content=self.extraction_result.model_dump_json(),
            agent_name="mock_llm",
        )

    async def stream(self, messages, context=None):
        yield self.extraction_result.model_dump_json()

    async def generate_structured(self, messages, schema, context=None):
        return self.extraction_result


@pytest.mark.asyncio
async def test_conversation_turns_persisted_to_sqlite(tmp_path: Path):
    """
    Acceptance criterion:
    - Every conversation turn is persisted to SQLite
    - Handles user, assistant, and tool calls with arguments
    """
    db, conv_store, _, _ = await setup_conversation_env(tmp_path)
    try:
        session_id = "session-audit-1"

        # 1. User turn
        u1 = Message(role=Role.USER, content="Schedule a team sync tomorrow.")
        t1_id = await conv_store.save_turn(u1, session_id=session_id)
        assert t1_id is not None

        # 2. Assistant turn with tool calls
        tc = ToolCall(id="tc-1", name="create_event", arguments={"title": "Team Sync", "time": "10:00 AM"})
        a1 = Message(role=Role.ASSISTANT, content="Scheduling your sync.", tool_calls=[tc])
        t2_id = await conv_store.save_turn(a1, session_id=session_id)
        assert t2_id is not None

        # Verify records in SQLite table
        total_count = await conv_store.count(session_id=session_id)
        assert total_count == 2

        turns = await conv_store.get_all_turns(session_id=session_id)
        assert len(turns) == 2
        assert turns[0].role == Role.USER
        assert turns[0].content == "Schedule a team sync tomorrow."
        assert turns[1].role == Role.ASSISTANT
        assert turns[1].tool_calls is not None
        assert len(turns[1].tool_calls) == 1
        assert turns[1].tool_calls[0].name == "create_event"
        assert turns[1].tool_calls[0].arguments["title"] == "Team Sync"
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_get_recent_turns_respects_800_token_cap(tmp_path: Path):
    """
    Acceptance criterion:
    - get_recent_turns() respects the 800-token cap regardless of how long the conversation runs
    - Older turns remain in SQLite but are excluded from active context window
    """
    db, conv_store, _, _ = await setup_conversation_env(tmp_path)
    try:
        session_id = "session-long-history"

        # Generate 40 turns of 60 tokens each (~2,400 total tokens)
        sample_sentence = "This is a detailed conversation turn explaining progress on system architecture and design."
        messages = []
        for i in range(40):
            role = Role.USER if i % 2 == 0 else Role.ASSISTANT
            messages.append(
                Message(
                    role=role,
                    content=f"Turn {i:02d}: {sample_sentence} Repeated info: {sample_sentence}",
                )
            )

        await conv_store.save_turns(messages, session_id=session_id)

        # Confirm all 40 turns are safely persisted in SQLite
        total_in_db = await conv_store.count(session_id=session_id)
        assert total_in_db == 40

        # Retrieve recent turns with standard 800-token limit
        recent_turns = await conv_store.get_recent_turns(max_tokens=800, session_id=session_id)

        # Must strictly stay within 800 tokens
        total_recent_tokens = sum(estimate_tokens(m.content) for m in recent_turns)
        assert total_recent_tokens <= 800

        # Window must contain the newest turns (not the oldest)
        assert len(recent_turns) < 40
        assert "Turn 39" in recent_turns[-1].content
        assert "Turn 00" not in recent_turns[0].content

        # Chronological order must be preserved
        assert recent_turns[-1].metadata["created_at"] >= recent_turns[0].metadata["created_at"]
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_memory_extraction_extracts_durable_and_ignores_ephemeral(tmp_path: Path):
    """
    Acceptance criterion:
    - Memory extraction extracts durable facts and ignores ephemeral chatter
    - Stored memories are searchable in MemoryService
    """
    db, conv_store, memory_service, _ = await setup_conversation_env(tmp_path)
    try:
        # Mock LLM response containing a mix of durable facts and an ephemeral attempt
        mock_result = MemoryExtractionResult(
            memories=[
                ExtractedMemoryItem(category="preference", content="User prefers oat milk in coffee"),
                ExtractedMemoryItem(category="fact", content="User works 9 to 6 at Global Robotics"),
                ExtractedMemoryItem(category="project", content="Project Apollo deadline is December 15th"),
                # Ephemeral chatter that should be blocked by the filtering policy
                ExtractedMemoryItem(category="fact", content="User is tired today"),
            ]
        )
        mock_llm = MockLLMExtractorClient(mock_result)
        extractor = MemoryExtractor(llm=mock_llm, memory_service=memory_service)

        # Conversation turns with durable facts and ephemeral chatter
        conversation_turns = [
            Message(role=Role.USER, content="Hello! Thanks for your help earlier."),
            Message(role=Role.ASSISTANT, content="You're welcome! How can I assist you?"),
            Message(role=Role.USER, content="I'm so tired today. What time is it?"),
            Message(role=Role.ASSISTANT, content="It's 2:30 PM."),
            Message(
                role=Role.USER,
                content="Remember that I prefer oat milk in coffee, I work 9 to 6 at Global Robotics, and our Project Apollo deadline is Dec 15th.",
            ),
        ]

        stored = await extractor.extract_and_store(conversation_turns)

        # Filter should have dropped "User is tired today"
        assert len(stored) == 3
        stored_contents = [m.content for m in stored]
        assert "User prefers oat milk in coffee" in stored_contents
        assert "User works 9 to 6 at Global Robotics" in stored_contents
        assert "Project Apollo deadline is December 15th" in stored_contents
        assert "User is tired today" not in stored_contents

        # Verify semantic retrieval from vector store
        res = await memory_service.search("What milk does the user like in coffee?", limit=1)
        assert len(res) > 0
        assert "oat milk" in res[0].content

        work_res = await memory_service.search("Where does the user work?", limit=1)
        assert len(work_res) > 0
        assert "Global Robotics" in work_res[0].content
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_memory_extraction_pure_ephemeral_produces_no_memories(tmp_path: Path):
    """
    Acceptance criterion:
    - Pure conversational chatter produces 0 stored memories
    """
    db, conv_store, memory_service, _ = await setup_conversation_env(tmp_path)
    try:
        # LLM correctly determines no durable memories exist
        empty_result = MemoryExtractionResult(memories=[])
        mock_llm = MockLLMExtractorClient(empty_result)
        extractor = MemoryExtractor(llm=mock_llm, memory_service=memory_service)

        turns = [
            Message(role=Role.USER, content="Good morning!"),
            Message(role=Role.ASSISTANT, content="Good morning! How are you doing?"),
            Message(role=Role.USER, content="I'm feeling a bit sleepy. Thanks anyway!"),
            Message(role=Role.ASSISTANT, content="Hope you get some rest!"),
        ]

        stored = await extractor.extract_and_store(turns)
        assert len(stored) == 0

        # Verify nothing stored in memories SQLite table
        row = await db.fetch_one("SELECT COUNT(*) as cnt FROM memories")
        assert row["cnt"] == 0
    finally:
        await db.disconnect()
