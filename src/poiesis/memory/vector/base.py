"""
Abstract base class definition for vector stores in the Memory Layer.
"""
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple


class BaseVectorStore(ABC):
    """Abstract interface for local or remote vector databases."""

    @abstractmethod
    async def add(self, id: str, text: str, metadata: Optional[Dict[str, Any]] = None) -> None:
        """Add or update an embedded text record."""
        pass

    @abstractmethod
    async def search(
        self,
        query: str,
        category: Optional[str] = None,
        limit: int = 3,
    ) -> List[Tuple[str, str, Dict[str, Any], float]]:
        """
        Search for nearest semantic matches.
        Returns a list of tuples: (id, document_text, metadata, similarity_score).
        Similarity score should be normalized between 0.0 and 1.0.
        """
        pass

    @abstractmethod
    async def delete(self, id: str) -> None:
        """Delete an embedding by record ID."""
        pass

    @abstractmethod
    async def count(self, category: Optional[str] = None) -> int:
        """Return the number of stored embedding records."""
        pass

