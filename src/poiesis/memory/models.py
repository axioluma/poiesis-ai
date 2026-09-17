"""
Data models for the Poiesis Memory Layer (TASK-021 & PRD Section 18-20).
"""
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, Optional
from uuid import uuid4
from pydantic import BaseModel, Field


class MemoryCategory(str, Enum):
    PREFERENCE = "preference"
    FACT = "fact"
    PROJECT = "project"
    PERSON = "person"
    EVENT = "event"
    KNOWLEDGE = "knowledge"


class Memory(BaseModel):
    """
    Representation of an atomic or chunked memory record in Poiesis.
    Stored permanently in SQLite and indexed vectorially in ChromaDB.
    """
    id: str = Field(default_factory=lambda: str(uuid4()))
    category: str = "fact"
    content: str
    chroma_id: Optional[str] = None
    index_status: str = "pending"  # pending, indexed, failed
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    similarity_score: Optional[float] = None

    @classmethod
    def from_sqlite_row(cls, row: Dict[str, Any], metadata: Optional[Dict[str, Any]] = None) -> "Memory":
        """Reconstruct a Memory instance from an aiosqlite row dict."""
        created = row.get("created_at")
        if isinstance(created, str):
            created = datetime.fromisoformat(created)
        elif not isinstance(created, datetime):
            created = datetime.now(timezone.utc)

        updated = row.get("updated_at")
        if isinstance(updated, str):
            updated = datetime.fromisoformat(updated)
        elif not isinstance(updated, datetime):
            updated = datetime.now(timezone.utc)

        return cls(
            id=row["id"],
            category=row.get("category", "fact"),
            content=row["content"],
            chroma_id=row.get("chroma_id"),
            index_status=row.get("index_status", "pending"),
            metadata=metadata or {},
            created_at=created,
            updated_at=updated,
        )

    def to_sqlite_record(self) -> Dict[str, Any]:
        """Serialize into parameters for SQLite insertion/update."""
        return {
            "id": self.id,
            "category": str(self.category),
            "content": self.content,
            "chroma_id": self.chroma_id,
            "index_status": self.index_status,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }
