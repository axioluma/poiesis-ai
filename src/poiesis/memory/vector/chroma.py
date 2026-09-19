"""
ChromaDB persistent vector store implementation (TASK-022 & PRD Section 18).
Runs 100% locally with ONNX embeddings without external network calls.
Manages persistent category collections and automatic 200-token chunking.
"""
import asyncio
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import chromadb
from poiesis.config import settings
from poiesis.memory.vector.base import BaseVectorStore
from poiesis.memory.vector.embeddings import EmbeddingProvider, TextChunker
from poiesis.observability.logging import get_logger

logger = get_logger("memory.vector.chroma")

STANDARD_CATEGORIES = {
    "preference": "preferences",
    "preferences": "preferences",
    "fact": "facts",
    "facts": "facts",
    "project": "projects",
    "projects": "projects",
    "person": "people",
    "people": "people",
    "event": "events",
    "events": "events",
    "knowledge": "knowledge",
}


class ChromaVectorStore(BaseVectorStore):
    """
    Persistent ChromaDB vector store for semantic memory retrieval.
    Features:
    - Dedicated collections for each memory category
    - Automatic chunking of knowledge/notes exceeding 200 tokens (30 tokens overlap)
    - 100% local ONNX embedding generation
    - Non-blocking I/O using asyncio.to_thread
    """

    def __init__(
        self,
        persist_directory: Optional[Path] = None,
        embedding_provider: Optional[EmbeddingProvider] = None,
        chunker: Optional[TextChunker] = None,
        collection_name: str = "poiesis_memories",
    ) -> None:
        self.persist_directory = persist_directory or settings.CHROMA_PATH
        self.persist_directory.mkdir(parents=True, exist_ok=True)
        self.default_collection_name = collection_name

        self.embedding_provider = embedding_provider or EmbeddingProvider()
        self.chunker = chunker or TextChunker()

        self.client = chromadb.PersistentClient(path=str(self.persist_directory))
        self._collections: Dict[str, chromadb.Collection] = {}

        # Initialize default collection and category collections
        self._get_or_create_collection(self.default_collection_name)
        for cat_name in set(STANDARD_CATEGORIES.values()):
            self._get_or_create_collection(f"poiesis_{cat_name}")

        logger.info(
            "ChromaVectorStore initialized with category collections",
            path=str(self.persist_directory),
            collections=list(self._collections.keys()),
        )

    def _get_or_create_collection(self, name: str) -> chromadb.Collection:
        if name not in self._collections:
            try:
                self._collections[name] = self.client.get_or_create_collection(
                    name=name,
                    embedding_function=self.embedding_provider.embedding_function,
                )
            except ValueError as exc:
                if "already exists in the collection configuration" in str(exc):
                    self._collections[name] = self.client.get_collection(name=name)
                else:
                    raise
        return self._collections[name]

    def _resolve_collection_name(self, category: Optional[str]) -> str:
        if not category:
            return self.default_collection_name
        cat_key = category.strip().lower()
        cat_group = STANDARD_CATEGORIES.get(cat_key, cat_key)
        return f"poiesis_{cat_group}"

    def _sanitize_metadata(self, metadata: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        clean: Dict[str, Any] = {}
        if not metadata:
            return clean
        for k, v in metadata.items():
            if isinstance(v, (bool, int, float, str)):
                clean[k] = v
            else:
                clean[k] = str(v)
        return clean

    def _add_sync(self, id: str, text: str, metadata: Optional[Dict[str, Any]] = None) -> None:
        clean_meta = self._sanitize_metadata(metadata)
        category = clean_meta.get("category", "knowledge")
        cat_collection = self._get_or_create_collection(self._resolve_collection_name(category))
        default_collection = self._get_or_create_collection(self.default_collection_name)

        # Apply TextChunker (atomic categories kept whole, long knowledge chunked at 200 tokens)
        chunks = self.chunker.chunk(
            text=text,
            category=str(category),
            metadata=clean_meta,
            parent_id=id,
        )

        chunk_ids: List[str] = []
        chunk_docs: List[str] = []
        chunk_metas: List[Dict[str, Any]] = []

        for c_id, c_text, c_meta in chunks:
            chunk_ids.append(c_id)
            chunk_docs.append(c_text)
            chunk_metas.append(self._sanitize_metadata(c_meta))

        # Store in both category-specific collection and main collection
        cat_collection.upsert(ids=chunk_ids, documents=chunk_docs, metadatas=chunk_metas)
        if cat_collection.name != default_collection.name:
            default_collection.upsert(ids=chunk_ids, documents=chunk_docs, metadatas=chunk_metas)

    async def add(self, id: str, text: str, metadata: Optional[Dict[str, Any]] = None) -> None:
        """Add or update an embedded text record with automatic chunking."""
        await asyncio.to_thread(self._add_sync, id, text, metadata)

    def _query_collection_sync(
        self,
        collection: chromadb.Collection,
        query: str,
        limit: int,
    ) -> List[Tuple[str, str, Dict[str, Any], float]]:
        total_docs = collection.count()
        if total_docs == 0:
            return []

        n_results = min(limit, total_docs)
        results = collection.query(
            query_texts=[query],
            n_results=n_results,
            include=["documents", "metadatas", "distances"],
        )

        matches: List[Tuple[str, str, Dict[str, Any], float]] = []
        ids = results.get("ids", [[]])[0]
        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0] if results.get("distances") else []

        for i, doc_id in enumerate(ids):
            text = docs[i] if i < len(docs) else ""
            meta = metas[i] if i < len(metas) and metas[i] else {}
            dist = distances[i] if i < len(distances) else 1.0
            similarity = max(0.0, min(1.0, 1.0 / (1.0 + max(0.0, float(dist)))))
            matches.append((doc_id, text, meta, similarity))

        return matches

    def _search_sync(
        self,
        query: str,
        category: Optional[str] = None,
        limit: int = 3,
    ) -> List[Tuple[str, str, Dict[str, Any], float]]:
        if category:
            # Query specific category collection
            col_name = self._resolve_collection_name(category)
            collection = self._get_or_create_collection(col_name)
            all_matches = self._query_collection_sync(collection, query, limit * 2)
        else:
            # Query default / cross-category collection
            default_collection = self._get_or_create_collection(self.default_collection_name)
            all_matches = self._query_collection_sync(default_collection, query, limit * 2)

        # Sort by similarity descending
        all_matches.sort(key=lambda x: x[3], reverse=True)

        # Deduplicate chunks from the same parent_id to return distinct memories
        deduped: List[Tuple[str, str, Dict[str, Any], float]] = []
        seen_parents: Set[str] = set()

        for doc_id, text, meta, sim in all_matches:
            parent_id = meta.get("parent_id", doc_id)
            if parent_id not in seen_parents:
                seen_parents.add(parent_id)
                deduped.append((parent_id, text, meta, sim))
            if len(deduped) >= limit:
                break

        return deduped

    async def search(
        self,
        query: str,
        category: Optional[str] = None,
        limit: int = 3,
    ) -> List[Tuple[str, str, Dict[str, Any], float]]:
        """Search nearest semantic matches with chunk deduplication."""
        return await asyncio.to_thread(self._search_sync, query, category, limit)

    def _delete_sync(self, id: str) -> None:
        # Delete from all collections matching id or parent_id == id
        for col in self._collections.values():
            try:
                # 1. Delete exact id match
                col.delete(ids=[id])
            except Exception:
                pass

            try:
                # 2. Delete any chunks matching parent_id == id
                col.delete(where={"parent_id": id})
            except Exception:
                pass

    async def delete(self, id: str) -> None:
        """Delete an embedding and all its chunks by ID."""
        await asyncio.to_thread(self._delete_sync, id)

    def _count_sync(self, category: Optional[str] = None) -> int:
        if category:
            col_name = self._resolve_collection_name(category)
            return self._get_or_create_collection(col_name).count()
        return self._get_or_create_collection(self.default_collection_name).count()

    async def count(self, category: Optional[str] = None) -> int:
        """Return the number of stored embedding records."""
        return await asyncio.to_thread(self._count_sync, category)

    def _reset_sync(self) -> None:
        for name in list(self._collections.keys()):
            try:
                self.client.delete_collection(name)
            except Exception:
                pass
        self._collections.clear()
        self._get_or_create_collection(self.default_collection_name)

    async def reset(self) -> None:
        """Clear all collections (primarily used in testing)."""
        await asyncio.to_thread(self._reset_sync)
