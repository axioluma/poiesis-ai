"""
ChromaDB persistent vector store implementation (TASK-021, TASK-022 & PRD Section 18).
Runs 100% locally with ONNX embeddings without external network calls.
"""
import asyncio
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import chromadb
from poiesis.config import settings
from poiesis.memory.vector.base import BaseVectorStore
from poiesis.observability.logging import get_logger

logger = get_logger("memory.vector.chroma")


class ChromaVectorStore(BaseVectorStore):
    """
    Persistent ChromaDB vector store for semantic memory retrieval.
    Wraps synchronous Chroma operations in asyncio.to_thread for non-blocking I/O.
    """

    def __init__(
        self,
        persist_directory: Optional[Path] = None,
        collection_name: str = "poiesis_memories",
    ) -> None:
        self.persist_directory = persist_directory or settings.CHROMA_PATH
        self.persist_directory.mkdir(parents=True, exist_ok=True)
        self.collection_name = collection_name

        self.client = chromadb.PersistentClient(path=str(self.persist_directory))
        self.collection = self.client.get_or_create_collection(name=self.collection_name)
        logger.info(
            "ChromaVectorStore initialized",
            path=str(self.persist_directory),
            collection=self.collection_name,
        )

    def _add_sync(self, id: str, text: str, metadata: Optional[Dict[str, Any]] = None) -> None:
        clean_meta = {}
        if metadata:
            for k, v in metadata.items():
                # ChromaDB requires metadata values to be bool, int, float, or str
                if isinstance(v, (bool, int, float, str)):
                    clean_meta[k] = v
                else:
                    clean_meta[k] = str(v)

        self.collection.upsert(
            ids=[id],
            documents=[text],
            metadatas=[clean_meta] if clean_meta else None,
        )

    async def add(self, id: str, text: str, metadata: Optional[Dict[str, Any]] = None) -> None:
        """Add or update an embedded text record asynchronously."""
        await asyncio.to_thread(self._add_sync, id, text, metadata)

    def _search_sync(
        self,
        query: str,
        category: Optional[str] = None,
        limit: int = 3,
    ) -> List[Tuple[str, str, Dict[str, Any], float]]:
        # Count available documents first to avoid querying more than exist
        total_docs = self.collection.count()
        if total_docs == 0:
            return []

        n_results = min(limit, total_docs)
        where_filter = {"category": category} if category else None

        results = self.collection.query(
            query_texts=[query],
            n_results=n_results,
            where=where_filter,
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
            # Normalize distance to similarity score in [0.0, 1.0]
            similarity = max(0.0, min(1.0, 1.0 / (1.0 + max(0.0, float(dist)))))
            matches.append((doc_id, text, meta, similarity))

        return matches

    async def search(
        self,
        query: str,
        category: Optional[str] = None,
        limit: int = 3,
    ) -> List[Tuple[str, str, Dict[str, Any], float]]:
        """Search nearest semantic matches asynchronously."""
        return await asyncio.to_thread(self._search_sync, query, category, limit)

    def _delete_sync(self, id: str) -> None:
        self.collection.delete(ids=[id])

    async def delete(self, id: str) -> None:
        """Delete an embedding by record ID."""
        await asyncio.to_thread(self._delete_sync, id)
