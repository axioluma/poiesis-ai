"""
Base classes for internal event pub/sub.
"""
from datetime import datetime, timezone
from uuid import uuid4
from pydantic import BaseModel, Field


class Event(BaseModel):
    """Base event published to the internal event bus."""
    event_id: str = Field(default_factory=lambda: str(uuid4()))
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
