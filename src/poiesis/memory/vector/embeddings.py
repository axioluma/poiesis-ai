"""
Local Embedding Provider and Semantic Text Chunker (TASK-022 & PRD Section 18-19).
Guarantees 100% local, private embeddings without external API calls,
and splits freeform notes into 200-token chunks with 30-token overlap.
"""
from typing import Any, Dict, List, Optional, Set, Tuple
from uuid import uuid4

import chromadb.utils.embedding_functions as ef
from poiesis.memory.budget import estimate_tokens
from poiesis.observability.logging import get_logger

logger = get_logger("memory.vector.embeddings")

DEFAULT_CHUNK_SIZE_TOKENS = 200
DEFAULT_CHUNK_OVERLAP_TOKENS = 30
ATOMIC_CATEGORIES: Set[str] = {"preference", "fact", "person"}


class EmbeddingProvider:
    """
    Local embedding provider wrapping the all-MiniLM-L6-v2 ONNX model.
    Generates 384-dimensional dense vectors locally in < 15 ms.
    """

    def __init__(self, fn: Optional[Any] = None) -> None:
        self._fn = fn or ef.DefaultEmbeddingFunction()

    @property
    def embedding_function(self) -> Any:
        """Return the underlying Chroma-compatible embedding function."""
        return self._fn

    def embed_text(self, text: str) -> List[float]:
        """Embed a single string query or passage."""
        embeddings = self._fn([text])
        return [float(x) for x in embeddings[0]]

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """Embed a batch of document texts."""
        if not texts:
            return []
        embeddings = self._fn(texts)
        return [[float(x) for x in emb] for emb in embeddings]


class TextChunker:
    """
    Slices text into optimal token windows for local embedding models:
    - Atomic Facts/Preferences: stored whole (< 50 tokens) without chunking.
    - Freeform Notes / Knowledge: chunk size = 200 tokens with 30 tokens overlap.
    """

    def __init__(
        self,
        chunk_size: int = DEFAULT_CHUNK_SIZE_TOKENS,
        chunk_overlap: int = DEFAULT_CHUNK_OVERLAP_TOKENS,
        atomic_categories: Optional[Set[str]] = None,
    ) -> None:
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.atomic_categories = atomic_categories or ATOMIC_CATEGORIES

    def chunk(
        self,
        text: str,
        category: str = "knowledge",
        metadata: Optional[Dict[str, Any]] = None,
        parent_id: Optional[str] = None,
    ) -> List[Tuple[str, str, Dict[str, Any]]]:
        """
        Chunk a text passage according to category and token constraints.
        Returns a list of tuples: (chunk_id, chunk_text, chunk_metadata).
        """
        clean_text = text.strip()
        doc_id = parent_id or str(uuid4())
        base_meta = dict(metadata or {})
        base_meta["category"] = category

        token_count = estimate_tokens(clean_text)

        # Atomic categories or texts within the 200-token ceiling are preserved intact
        if category.lower() in self.atomic_categories or token_count <= self.chunk_size:
            chunk_meta = {
                **base_meta,
                "parent_id": doc_id,
                "chunk_index": 0,
                "total_chunks": 1,
                "is_chunked": False,
                "token_count": token_count,
            }
            return [(doc_id, clean_text, chunk_meta)]

        # Freeform notes/knowledge exceeding chunk_size: slice with sliding window
        words = clean_text.split()
        chunks: List[str] = []
        start_idx = 0
        step_budget = max(1, self.chunk_size - self.chunk_overlap)

        while start_idx < len(words):
            # Find end word index that fits within self.chunk_size
            end_idx = start_idx
            while end_idx < len(words):
                candidate = " ".join(words[start_idx : end_idx + 1])
                if estimate_tokens(candidate) > self.chunk_size:
                    break
                end_idx += 1

            # Ensure at least one word is consumed to prevent infinite loops
            if end_idx == start_idx:
                end_idx = start_idx + 1

            chunk_text = " ".join(words[start_idx:end_idx])
            chunks.append(chunk_text)

            if end_idx >= len(words):
                break

            # Step forward by (chunk_size - chunk_overlap)
            # Find the new start_idx by stepping forward words until ~step_budget tokens are passed
            next_start = start_idx + 1
            while next_start < end_idx:
                stepped_text = " ".join(words[start_idx:next_start])
                if estimate_tokens(stepped_text) >= step_budget:
                    break
                next_start += 1

            start_idx = next_start

        # Assemble chunk metadata
        total_chunks = len(chunks)
        result: List[Tuple[str, str, Dict[str, Any]]] = []

        for idx, c_text in enumerate(chunks):
            c_id = f"{doc_id}_chunk_{idx}"
            c_meta = {
                **base_meta,
                "parent_id": doc_id,
                "chunk_index": idx,
                "total_chunks": total_chunks,
                "is_chunked": True,
                "token_count": estimate_tokens(c_text),
            }
            result.append((c_id, c_text, c_meta))

        logger.debug(
            "Text chunked into windows",
            parent_id=doc_id,
            category=category,
            total_chunks=total_chunks,
            original_tokens=token_count,
        )
        return result
