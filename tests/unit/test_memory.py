"""
Unit tests for MemoryService and Prompt Context Assembly (TASK-021 & PRD Section 18-20).
Verifies:
- Store and search across SQLite (source of truth) and ChromaDB (semantic search)
- Semantic relevance and category filtering
- Degraded mode operation when ChromaDB is unavailable
- Memory update and deletion synchronization
- get_relevant_context token capping (max 300 tokens)
- assemble_prompt strict token budgeting (max 2,500 tokens)
"""
from pathlib import Path
import pytest
from poiesis.core.message import Message, Role
from poiesis.database.connection import Database
from poiesis.database.migrations import run_migrations
from poiesis.memory.budget import (
    MAX_MEMORY_CONTEXT_TOKENS,
    MAX_RECENT_TURNS_TOKENS,
    MAX_SYSTEM_SKIN_TOKENS,
    MAX_TOTAL_PROMPT_TOKENS,
    estimate_tokens,
)
from poiesis.memory.models import Memory
from poiesis.memory.service import MemoryService
from poiesis.memory.vector.chroma import ChromaVectorStore


async def setup_test_service(tmp_path: Path):
    db_file = tmp_path / "test_memory.db"
    run_migrations(db_file)
    db = Database(db_file)
    await db.connect()
    chroma_dir = tmp_path / "test_chroma"
    chroma_store = ChromaVectorStore(persist_directory=chroma_dir, collection_name="unit_test_memories")
    service = MemoryService(db=db, vector_store=chroma_store)
    return service, db


@pytest.mark.asyncio
async def test_memory_store_and_semantic_search(tmp_path: Path):
    """
    Acceptance criteria:
    - store() writes to both SQLite and ChromaDB
    - search() returns semantically relevant results for a natural language query
    """
    memory_service, memory_db = await setup_test_service(tmp_path)
    try:
        # 1. Store distinct memories
        m1 = await memory_service.store("The user prefers green tea over coffee in the morning.", category="preference")
        m2 = await memory_service.store("Project Apollo deadline is December 15th.", category="project")
        m3 = await memory_service.store("User lives in Seattle, Washington.", category="fact")

        assert m1.index_status == "indexed"
        assert m1.chroma_id is not None

        # Verify written to SQLite
        row = await memory_db.fetch_one("SELECT * FROM memories WHERE id = ?", (m1.id,))
        assert row is not None
        assert row["content"] == "The user prefers green tea over coffee in the morning."
        assert row["index_status"] == "indexed"

        # 2. Semantic query matching preference
        results = await memory_service.search("What hot beverage does the user like to drink?", limit=1)
        assert len(results) > 0
        assert "tea" in results[0].content.lower()
        assert results[0].category == "preference"

        # 3. Semantic query matching location
        loc_results = await memory_service.search("Where is the user located?", limit=1)
        assert len(loc_results) > 0
        assert "seattle" in loc_results[0].content.lower()
    finally:
        await memory_db.disconnect()


@pytest.mark.asyncio
async def test_memory_update_and_delete_synchronization(tmp_path: Path):
    """
    Acceptance criteria:
    - update() updates in both SQLite and ChromaDB
    - delete() removes from both SQLite and ChromaDB
    """
    memory_service, memory_db = await setup_test_service(tmp_path)
    try:
        mem = await memory_service.store("User works at Acme Corp.", category="fact")

        # Update memory
        updated = await memory_service.update(mem.id, "User works at Global Robotics as a Lead Engineer.")
        assert updated.content == "User works at Global Robotics as a Lead Engineer."

        # Verify SQLite update
        row = await memory_db.fetch_one("SELECT * FROM memories WHERE id = ?", (mem.id,))
        assert row is not None
        assert "Global Robotics" in row["content"]

        # Search for updated content
        search_res = await memory_service.search("Where does the user work?", limit=1)
        assert len(search_res) > 0
        assert "Global Robotics" in search_res[0].content

        # Delete memory
        await memory_service.delete(mem.id)

        # Verify removed from SQLite
        del_row = await memory_db.fetch_one("SELECT * FROM memories WHERE id = ?", (mem.id,))
        assert del_row is None

        # Verify search no longer returns it
        empty_res = await memory_service.search("Global Robotics", limit=1)
        assert len(empty_res) == 0
    finally:
        await memory_db.disconnect()


@pytest.mark.asyncio
async def test_memory_degraded_mode_without_chromadb(tmp_path: Path):
    """
    Acceptance criterion:
    - If ChromaDB is unavailable, reads still work from SQLite (degraded mode)
    """
    db_file = tmp_path / "degraded.db"
    run_migrations(db_file)
    memory_db = Database(db_file)
    await memory_db.connect()
    try:
        service = MemoryService(db=memory_db, vector_store=None)

        mem = await service.store("User loves reading sci-fi novels by Arthur C. Clarke.", category="preference")
        assert mem.id is not None

        # Verify stored in SQLite
        row = await memory_db.fetch_one("SELECT * FROM memories WHERE id = ?", (mem.id,))
        assert row is not None

        # Search falls back to SQLite keyword matching
        matches = await service.search("sci-fi novels", limit=2)
        assert len(matches) > 0
        assert "Arthur C. Clarke" in matches[0].content
    finally:
        await memory_db.disconnect()


@pytest.mark.asyncio
async def test_get_relevant_context_caps_at_300_tokens(tmp_path: Path):
    """
    Acceptance criterion:
    - get_relevant_context() caps injected memory text at 300 tokens (top-3 results max)
    """
    memory_service, memory_db = await setup_test_service(tmp_path)
    try:
        await memory_service.store("User loves dark roast coffee.", category="preference")
        await memory_service.store("User's laptop model is ThinkPad X1 Carbon.", category="fact")
        # Extremely long memory item
        long_text = "Detailed documentation notes: " + ("lorem ipsum dolor sit amet " * 80)
        await memory_service.store(long_text, category="knowledge")

        context = await memory_service.get_relevant_context("What laptop and coffee does the user use?")
        assert "Relevant Context:" in context
        token_count = estimate_tokens(context)
        assert token_count <= MAX_MEMORY_CONTEXT_TOKENS, f"Context exceeded 300 tokens: {token_count}"
    finally:
        await memory_db.disconnect()


def test_assemble_prompt_strict_token_budgeting():
    """
    Acceptance criterion:
    - assemble_prompt() enforces the ~2,500 total prompt token budget
    - System + Skin Prompt: max 400 tokens
    - Retrieved Memory Context: max 300 tokens
    - Recent Conversation Turns: max 800 tokens
    - Current User Utterance: max 150 tokens
    """
    service = MemoryService(db=None, vector_store=None)

    # 1. Very long system prompt (should be truncated to 400 tokens)
    long_system = "You are Poiesis. " + ("system instructions and behavioral safety rules " * 50)

    # 2. Memory context (should be capped to 300 tokens)
    long_memory_context = "Relevant Context:\n" + ("- User prefers dark mode. " * 40)

    # 3. 25 historical turns (totaling ~2,000 tokens, should be sliding-window pruned to 800 tokens)
    recent_turns = [
        Message(role=Role.USER if i % 2 == 0 else Role.ASSISTANT, content=f"Turn {i}: " + ("conversation filler content " * 15))
        for i in range(25)
    ]

    # 4. User utterance
    user_msg = "Please schedule a meeting with Alice for tomorrow at 2 PM."

    assembled = service.assemble_prompt(
        system_prompt=long_system,
        recent_turns=recent_turns,
        memory_context=long_memory_context,
        user_message=user_msg,
    )

    assert len(assembled) > 2
    assert assembled[0].role == Role.SYSTEM
    assert assembled[-1].role == Role.USER
    assert assembled[-1].content == user_msg

    # Verify total token estimate across all assembled messages
    total_tokens = sum(estimate_tokens(m.content) for m in assembled)
    print(f"\nTotal Assembled Prompt Tokens: {total_tokens}")
    assert total_tokens <= MAX_TOTAL_PROMPT_TOKENS, f"Total prompt exceeded 2500 tokens budget: {total_tokens}"

    # Verify individual limits
    system_tokens = estimate_tokens(assembled[0].content)
    # System (400) + Memory (300) = 700 tokens max
    assert system_tokens <= (MAX_SYSTEM_SKIN_TOKENS + MAX_MEMORY_CONTEXT_TOKENS)
