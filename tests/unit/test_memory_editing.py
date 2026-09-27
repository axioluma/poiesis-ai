"""
Unit tests for TASK-025: Memory editing UI (via voice/text).
Verifies:
1. User can list memories by category via natural language
2. User can delete a memory by describing it
3. Deleting a memory removes it from both SQLite and ChromaDB
4. User can update a memory by describing it
5. Seamless integration through PoiesisApp process_text and stream_voice_turn
"""
from pathlib import Path
import pytest

from poiesis.app import PoiesisApp
from poiesis.config import Settings
from poiesis.core.context import ExecutionContext
from poiesis.core.message import Message, Role
from poiesis.database.connection import Database
from poiesis.database.migrations import run_migrations
from poiesis.memory.editing import MemoryCommandHandler
from poiesis.memory.service import MemoryService
from poiesis.memory.vector.chroma import ChromaVectorStore


async def setup_memory_editing_env(tmp_path: Path):
    """Setup isolated SQLite and ChromaDB environment for memory editing tests."""
    db_file = tmp_path / "mem_edit_test.db"
    run_migrations(db_file)
    db = Database(db_file)
    await db.connect()

    chroma_dir = tmp_path / "chroma_edit"
    vector_store = ChromaVectorStore(persist_directory=chroma_dir)
    service = MemoryService(db=db, vector_store=vector_store)
    handler = MemoryCommandHandler(memory_service=service)

    return db, vector_store, service, handler


@pytest.mark.asyncio
async def test_list_memories_by_category(tmp_path: Path):
    """
    Acceptance criterion:
    - User can list memories by category via voice/text
    """
    db, vector_store, service, handler = await setup_memory_editing_env(tmp_path)
    try:
        # 1. Empty state
        empty_res = await handler.handle_command("What do you remember about me?")
        assert "don't have any memories stored" in empty_res.lower()

        # 2. Store memories in different categories
        await service.store("User prefers oat milk in lattes.", category="preference")
        await service.store("User prefers dark mode editor.", category="preference")
        await service.store("User works 9 to 6 at Global Robotics.", category="fact")
        await service.store("Project Apollo deadline is December 15th.", category="project")

        # 3. List all memories
        all_res = await handler.handle_command("What do you remember about me?")
        assert "Here is what I remember about you:" in all_res
        assert "oat milk in lattes" in all_res
        assert "dark mode editor" in all_res
        assert "Global Robotics" in all_res
        assert "Project Apollo" in all_res

        # 4. List specific category: preferences
        pref_res = await handler.handle_command("What are my preferences?")
        assert "Here are your preference memories:" in pref_res
        assert "oat milk in lattes" in pref_res
        assert "dark mode editor" in pref_res
        # Non-preference categories should NOT be listed
        assert "Global Robotics" not in pref_res
        assert "Project Apollo" not in pref_res

        # 5. List specific category: projects
        proj_res = await handler.handle_command("What are my projects?")
        assert "Project Apollo deadline is December 15th." in proj_res
        assert "oat milk" not in proj_res
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_delete_memory_by_description_removes_from_sqlite_and_chroma(tmp_path: Path):
    """
    Acceptance criteria:
    - User can delete a memory by describing it
    - Deleting a memory removes it from both SQLite and ChromaDB
    """
    db, vector_store, service, handler = await setup_memory_editing_env(tmp_path)
    try:
        # Store memories
        m1 = await service.store("User prefers dark mode editor.", category="preference")
        m2 = await service.store("User works 9 to 6 at Global Robotics.", category="fact")

        # Confirm stored and searchable in ChromaDB
        search_res = await service.search("dark mode", limit=1)
        assert len(search_res) > 0
        assert search_res[0].id == m1.id

        # Natural language command to delete
        del_response = await handler.handle_command("Forget that I prefer dark mode")
        assert "forgotten that: User prefers dark mode editor." in del_response

        # 1. Verify removed from SQLite
        row = await db.fetch_one("SELECT * FROM memories WHERE id = ?", (m1.id,))
        assert row is None

        # 2. Verify removed from ChromaDB
        search_after = await service.search("dark mode", limit=1)
        # Should not find the deleted memory
        assert all(m.id != m1.id for m in search_after)

        # 3. Other memories remain intact
        row2 = await db.fetch_one("SELECT * FROM memories WHERE id = ?", (m2.id,))
        assert row2 is not None
        assert "Global Robotics" in row2["content"]
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_update_memory_by_description(tmp_path: Path):
    """
    Verify user can update an existing memory via natural language command.
    """
    db, vector_store, service, handler = await setup_memory_editing_env(tmp_path)
    try:
        # Store original memory
        orig = await service.store("User works from 8 to 4 at Global Robotics.", category="fact")

        # Natural language update command
        update_response = await handler.handle_command("Update my work schedule to 9 to 6")
        assert "updated that memory to:" in update_response
        assert "9 to 6" in update_response

        # 1. Verify updated in SQLite
        row = await db.fetch_one("SELECT * FROM memories WHERE id = ?", (orig.id,))
        assert row is not None
        assert "9 to 6" in row["content"]

        # 2. Verify updated in ChromaDB semantic search
        search_res = await service.search("What hours does the user work?", limit=1)
        assert len(search_res) > 0
        assert "9 to 6" in search_res[0].content
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_app_memory_management_integration(tmp_path: Path):
    """
    Verify that memory management commands flow directly through PoiesisApp
    without requiring external tool delegation.
    """
    custom_settings = Settings(
        SQLITE_PATH=tmp_path / "app_mem_test.db",
        CHROMA_PATH=tmp_path / "app_chroma_test",
        _env_file=None,
    )
    app = PoiesisApp(app_settings=custom_settings)
    await app.start(enable_voice=False)

    try:
        # Pre-seed a memory
        await app.memory.store("User loves espresso in the morning.", category="preference")

        # 1. Query memories through app.process_text
        res1 = await app.process_text("What do you remember about me?")
        assert res1.agent_name == "manager"
        assert "espresso in the morning" in res1.content

        # 2. Delete memory through app.process_text
        res2 = await app.process_text("Forget that I love espresso in the morning")
        assert res2.agent_name == "manager"
        assert "forgotten that" in res2.content

        # 3. Query again to verify deleted
        res3 = await app.process_text("What are my preferences?")
        assert "don't have any preference memories" in res3.content.lower()

        # 4. Stream voice turn command interception
        await app.memory.store("User works remotely from Seattle.", category="fact")
        voice_tokens = []
        ctx = ExecutionContext()
        async for token in app.stream_voice_turn("What do you remember about me?", context=ctx):
            voice_tokens.append(token)

        full_voice_response = "".join(voice_tokens)
        assert "remotely from Seattle" in full_voice_response
    finally:
        await app.shutdown()


@pytest.mark.asyncio
async def test_conversational_memory_queries_and_prefixes(tmp_path: Path):
    """
    Verify conversational prefixes and user query variations:
    - "tell me about my self"
    - "update my preference to dark mode."
    - "ok now tell me what is my preference"
    """
    db, vector_store, service, handler = await setup_memory_editing_env(tmp_path)
    try:
        # 1. "tell me about my self" when empty
        res1 = await handler.handle_command("tell me about my self")
        assert "don't have any memories stored" in res1.lower()

        # 2. "update my preference to dark mode."
        assert handler.is_memory_command("update my preference to dark mode.")
        res2 = await handler.handle_command("update my preference to dark mode.")
        assert "User preference is dark mode." in res2

        # Verify stored as category "preference"
        mems = await service.list_by_category("preference")
        assert len(mems) == 1
        assert "dark mode" in mems[0].content

        # 3. "ok now tell me what is my preference"
        assert handler.is_memory_command("ok now tell me what is my preference")
        res3 = await handler.handle_command("ok now tell me what is my preference")
        assert "Here are your preference memories:" in res3
        assert "User preference is dark mode." in res3

        # 4. "tell me about my self" now returns the saved memory
        assert handler.is_memory_command("tell me about my self")
        res4 = await handler.handle_command("tell me about my self")
        assert "Here is what I remember about you:" in res4
        assert "User preference is dark mode." in res4
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_conversational_formatting_for_user_preferences(tmp_path: Path):
    """
    Verify that user preferences are formatted conversationally:
    - No bullet points ('- ')
    - Natural second-person grammar (you don't like..., your favorite..., you prefer...)
    """
    db, vector_store, service, handler = await setup_memory_editing_env(tmp_path)
    try:
        await service.store("i dont like yellow color", category="preference")
        await service.store("my favorite programming language is pyhon", category="preference")
        await service.store("I prefer dark mode", category="preference")

        resp = await handler.handle_command("what are my preferences")
        # Ensure no robotic bullet points
        assert "- " not in resp
        # Ensure natural conversational phrasing
        assert "you don't like yellow color" in resp
        assert "your favorite programming language is pyhon" in resp
        assert "you prefer dark mode" in resp
        assert resp.endswith(".")
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_remove_and_add_memory_natural_phrasing(tmp_path: Path):
    """
    Verify:
    1. 'I need you to add that i like ice cream' saves memory in database and acknowledges specifically.
    2. 'remove that i like dark mode' deletes memory from database and acknowledges specifically.
    """
    db, vector_store, service, handler = await setup_memory_editing_env(tmp_path)
    try:
        # 1. Add via conversational phrasing
        cmd_add = "I need you to add that i like ice cream"
        assert handler.is_memory_command(cmd_add)
        res_add = await handler.handle_command(cmd_add)
        assert "I'll remember that you like ice cream." == res_add

        # Verify actually persisted in DB and Chroma
        mems = await service.list_by_category("preference")
        assert any("ice cream" in m.content for m in mems)

        # 2. Pre-seed dark mode preference
        await service.store("i like dark mode", category="preference")

        # 3. Remove via conversational phrasing
        cmd_remove = "remove that i like dark mode"
        assert handler.is_memory_command(cmd_remove)
        res_remove = await handler.handle_command(cmd_remove)
        assert "I've forgotten that: you like dark mode." == res_remove

        # Verify actually deleted from DB and Chroma
        mems_after = await service.list_by_category("preference")
        assert not any("dark mode" in m.content for m in mems_after)
    finally:
        await db.disconnect()



