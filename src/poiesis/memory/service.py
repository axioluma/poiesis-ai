"""
Memory Service and Prompt Context Assembly (TASK-021 & PRD Section 18-20).
Coordinates persistence between SQLite (source of truth) and ChromaDB (semantic search),
and enforces strict prompt token budgeting (< 2,500 total tokens) to protect < 800 ms TTFA.
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

from poiesis.core.message import Message, Role
from poiesis.database.connection import Database
from poiesis.memory.budget import (
    MAX_MEMORY_CONTEXT_TOKENS,
    MAX_RECENT_TURNS_TOKENS,
    MAX_SYSTEM_SKIN_TOKENS,
    MAX_USER_UTTERANCE_TOKENS,
    fit_conversation_turns_to_budget,
    truncate_to_tokens,
)
from poiesis.memory.models import Memory
from poiesis.memory.vector.base import BaseVectorStore
from poiesis.observability.logging import get_logger

logger = get_logger("memory.service")


class MemoryService:
    """
    Central memory management service accessed by Poiesis agents.
    Provides semantic search, persistence synchronization, graceful degradation,
    and prompt token budgeting.
    """

    def __init__(
        self,
        db: Database,
        vector_store: Optional[BaseVectorStore] = None,
        sync: Optional[Any] = None,
    ) -> None:
        self.db = db
        self.vector_store = vector_store
        if sync is not None:
            self.sync = sync
        elif vector_store is not None:
            from poiesis.memory.sync import MemoryIndexSync

            self.sync = MemoryIndexSync(db=self.db, vector_store=self.vector_store)
        else:
            self.sync = None

    async def start(self) -> None:
        """Start background services including memory index sync."""
        if self.sync:
            await self.sync.start()

    async def stop(self) -> None:
        """Stop background services including memory index sync."""
        if self.sync:
            await self.sync.stop()

    async def store(
        self,
        content: str,
        category: str = "fact",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Memory:
        """
        Store a new memory item.
        Persists into SQLite (source of truth) and indexes into ChromaDB.
        Degrades gracefully if vector store is unavailable.
        """
        memory_id = str(uuid4())
        now = datetime.now(timezone.utc)
        meta = metadata or {}

        memory = Memory(
            id=memory_id,
            category=category,
            content=content,
            metadata=meta,
            created_at=now,
            updated_at=now,
        )

        # 1. Insert into SQLite (source of truth)
        query = """
            INSERT INTO memories (id, category, content, chroma_id, index_status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """
        await self.db.execute(
            query,
            (
                memory.id,
                memory.category,
                memory.content,
                None,
                "pending",
                memory.created_at.isoformat(),
                memory.updated_at.isoformat(),
            ),
        )

        # 2. Vector indexing in ChromaDB
        if self.vector_store:
            try:
                chroma_meta = {"category": category, **meta}
                await self.vector_store.add(
                    id=memory.id,
                    text=memory.content,
                    metadata=chroma_meta,
                )
                memory.chroma_id = memory.id
                memory.index_status = "indexed"

                await self.db.execute(
                    "UPDATE memories SET chroma_id = ?, index_status = ? WHERE id = ?",
                    (memory.id, "indexed", memory.id),
                )
                logger.info("Memory stored and indexed successfully", memory_id=memory.id, category=category)
            except Exception as exc:
                memory.index_status = "pending"
                await self.db.execute(
                    "UPDATE memories SET index_status = ? WHERE id = ?",
                    ("pending", memory.id),
                )
                logger.warning(
                    "ChromaDB indexing failed, saved in SQLite degraded mode (index_status='pending')",
                    memory_id=memory.id,
                    error=str(exc),
                )
        else:
            logger.info("Memory stored in SQLite only (no vector store configured)", memory_id=memory.id)

        return memory

    async def search(
        self,
        query: str,
        categories: Optional[List[str]] = None,
        limit: int = 3,
    ) -> List[Memory]:
        """
        Semantic search across memories.
        Attempts ChromaDB semantic vector search first.
        Falls back to SQLite pattern matching if ChromaDB is unavailable (degraded mode).
        """
        # 1. Try vector store search
        if self.vector_store:
            try:
                single_category = categories[0] if categories and len(categories) == 1 else None
                matches = await self.vector_store.search(
                    query=query,
                    category=single_category,
                    limit=limit,
                )

                if matches:
                    results: List[Memory] = []
                    for doc_id, text, meta, similarity in matches:
                        # Retrieve full record from SQLite
                        row = await self.db.fetch_one("SELECT * FROM memories WHERE id = ?", (doc_id,))
                        if row:
                            mem = Memory.from_sqlite_row(row, metadata=meta)
                            mem.similarity_score = similarity
                            results.append(mem)
                        else:
                            results.append(
                                Memory(
                                    id=doc_id,
                                    content=text,
                                    category=meta.get("category", "fact"),
                                    metadata=meta,
                                    similarity_score=similarity,
                                )
                            )
                    return results
            except Exception as exc:
                logger.warning(
                    "Vector store search failed, falling back to SQLite degraded mode",
                    error=str(exc),
                )

        # 2. Degraded mode fallback: SQLite keyword matching
        words = [w.strip() for w in query.split() if len(w.strip()) > 2]
        if words:
            clauses = ["content LIKE ?" for _ in words]
            params = [f"%{w}%" for w in words]
            where_sql = " OR ".join(clauses)
            if categories:
                cat_placeholders = ",".join(["?" for _ in categories])
                where_sql = f"({where_sql}) AND category IN ({cat_placeholders})"
                params.extend(categories)

            sql = f"SELECT * FROM memories WHERE {where_sql} ORDER BY updated_at DESC LIMIT ?"
            params.append(limit)
            rows = await self.db.fetch_all(sql, tuple(params))
        else:
            if categories:
                cat_placeholders = ",".join(["?" for _ in categories])
                sql = f"SELECT * FROM memories WHERE category IN ({cat_placeholders}) ORDER BY updated_at DESC LIMIT ?"
                rows = await self.db.fetch_all(sql, (*categories, limit))
            else:
                sql = "SELECT * FROM memories ORDER BY updated_at DESC LIMIT ?"
                rows = await self.db.fetch_all(sql, (limit,))

        return [Memory.from_sqlite_row(row) for row in rows]

    async def update(
        self,
        memory_id: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Memory:
        """Update an existing memory in SQLite and ChromaDB."""
        row = await self.db.fetch_one("SELECT * FROM memories WHERE id = ?", (memory_id,))
        if not row:
            raise KeyError(f"Memory with ID '{memory_id}' not found.")

        now = datetime.now(timezone.utc)
        await self.db.execute(
            "UPDATE memories SET content = ?, updated_at = ? WHERE id = ?",
            (content, now.isoformat(), memory_id),
        )

        memory = Memory.from_sqlite_row(row, metadata=metadata)
        memory.content = content
        memory.updated_at = now

        if self.vector_store:
            try:
                chroma_meta = {"category": memory.category, **(metadata or {})}
                await self.vector_store.add(id=memory_id, text=content, metadata=chroma_meta)
            except Exception as exc:
                logger.warning("Failed to update memory in vector store", error=str(exc))

        return memory

    async def delete(self, memory_id: str) -> None:
        """Delete a memory record from SQLite and ChromaDB."""
        await self.db.execute("DELETE FROM memories WHERE id = ?", (memory_id,))

        if self.vector_store:
            try:
                await self.vector_store.delete(memory_id)
            except Exception as exc:
                logger.warning("Failed to delete memory from vector store", error=str(exc))

    async def delete_memory(self, memory_id: str) -> bool:
        """Delete a memory record by ID, returning True if existed, False if not found."""
        row = await self.db.fetch_one("SELECT id FROM memories WHERE id = ?", (memory_id,))
        if not row:
            return False
        await self.delete(memory_id)
        return True

    async def list_by_category(self, category: Optional[str] = None, limit: int = 50) -> List[Memory]:
        """List stored memories, optionally filtered by category."""
        from poiesis.memory.models import MemoryCategory

        if category:
            cat_clean = category.strip().lower()
            if cat_clean.endswith("s") and cat_clean[:-1] in [c.value for c in MemoryCategory]:
                cat_clean = cat_clean[:-1]
            rows = await self.db.fetch_all(
                "SELECT * FROM memories WHERE category = ? ORDER BY created_at DESC LIMIT ?",
                (cat_clean, limit),
            )
        else:
            rows = await self.db.fetch_all(
                "SELECT * FROM memories ORDER BY category ASC, created_at DESC LIMIT ?",
                (limit,),
            )
        return [Memory.from_sqlite_row(row) for row in rows]

    async def get_all_memories(self, category: Optional[Any] = None, limit: int = 50) -> List[Memory]:
        """Retrieve stored memories (alias for list_by_category for API compatibility)."""
        cat_str = category.value if hasattr(category, "value") else str(category) if category else None
        return await self.list_by_category(category=cat_str, limit=limit)

    async def delete_by_description(self, description: str, similarity_threshold: float = 0.3) -> Optional[Memory]:
        """
        Find and delete a memory based on natural language description.
        Removes the record from both SQLite and ChromaDB.
        Returns the deleted Memory if found, else None.
        """
        candidates = await self.search(description, limit=3)
        if not candidates:
            return None

        target = candidates[0]
        await self.delete(target.id)
        logger.info("Deleted memory by description", memory_id=target.id, query=description)
        return target

    async def update_by_description(
        self,
        description: str,
        new_content: str,
        similarity_threshold: float = 0.3,
    ) -> Optional[Memory]:
        """
        Find and update a memory based on natural language description.
        Updates the record in both SQLite and ChromaDB.
        Returns the updated Memory if found, else None.
        """
        candidates = await self.search(description, limit=3)
        if not candidates:
            return None

        target = candidates[0]
        updated = await self.update(target.id, new_content)
        logger.info("Updated memory by description", memory_id=target.id, new_content=new_content)
        return updated

    async def get_relevant_context(
        self,
        message: str,
        similarity_threshold: float = 0.35,
        max_tokens: int = MAX_MEMORY_CONTEXT_TOKENS,
    ) -> str:
        """
        Retrieve formatted context for prompt injection.
        Enforces:
        - Top 2-3 items max
        - Filter by similarity score > threshold (when available)
        - Cap injected context at max_tokens (default 300 tokens)
        """
        memories = await self.search(message, limit=3)
        if not memories:
            return ""

        context_lines: List[str] = []
        for mem in memories:
            # If similarity score is present, filter by threshold
            if mem.similarity_score is not None and mem.similarity_score < similarity_threshold:
                continue
            content = mem.content.strip().rstrip(".,!?")
            if content.lower().startswith("user "):
                content = content[5:].strip()
            from poiesis.memory.editing import convert_to_second_person
            converted = convert_to_second_person(content)
            if not converted.lower().startswith("your ") and not converted.lower().startswith("you "):
                converted = f"your {converted}"
            context_lines.append(f"- [{mem.category}] {converted}")

        if not context_lines:
            return ""

        formatted_block = "Relevant Context:\n" + "\n".join(context_lines)
        return truncate_to_tokens(formatted_block, max_tokens)

    def assemble_prompt(
        self,
        system_prompt: str,
        tools_schema: Optional[List[Any]] = None,
        recent_turns: Optional[List[Message]] = None,
        memory_context: Optional[str] = None,
        user_message: Optional[str] = None,
    ) -> List[Message]:
        """
        Assemble the complete LLM prompt while strictly enforcing token budgets:
        - System + Skin Prompt: max 400 tokens
        - Retrieved Memory Context: max 300 tokens
        - Recent Conversation Turns: max 800 tokens (sliding window)
        - Current User Utterance: max 150 tokens
        - Total prompt kept under ~2,500 tokens
        """
        # 1. Truncate system prompt to max 400 tokens
        clean_system = truncate_to_tokens(system_prompt, MAX_SYSTEM_SKIN_TOKENS)

        # 2. Append memory context if present (max 300 tokens)
        if memory_context and memory_context.strip():
            clean_context = truncate_to_tokens(memory_context.strip(), MAX_MEMORY_CONTEXT_TOKENS)
            system_content = f"{clean_system}\n\n{clean_context}"
        else:
            system_content = clean_system

        assembled: List[Message] = [Message(role=Role.SYSTEM, content=system_content)]

        # 3. Fit recent conversation turns to 800 tokens sliding window
        if recent_turns:
            fitted_turns = fit_conversation_turns_to_budget(
                recent_turns,
                max_tokens=MAX_RECENT_TURNS_TOKENS,
            )
            assembled.extend(fitted_turns)

        # 4. Truncate user utterance if necessary (max 150 tokens)
        if user_message:
            clean_user = truncate_to_tokens(user_message, MAX_USER_UTTERANCE_TOKENS)
            assembled.append(Message(role=Role.USER, content=clean_user))

        return assembled
