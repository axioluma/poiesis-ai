"""
Common models, exceptions, and utilities for Poiesis email tools (TASK-035).
"""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Optional, Union
from pydantic import BaseModel, Field

from poiesis.config import settings
from poiesis.database.connection import Database
from poiesis.database.models import EmailDraftModel, EmailDraftStatus


class ToolError(Exception):
    """Base exception for email tool errors."""
    pass


class EmailOfflineError(ToolError):
    """Raised when email servers (IMAP/SMTP) are unreachable or unconfigured."""
    pass


class EmailNotFoundError(ToolError):
    """Raised when an email message with the given ID cannot be found."""
    pass


class DraftNotFoundError(ToolError):
    """Raised when an email draft cannot be found."""
    pass


class InvalidEmailError(ToolError):
    """Raised when email input parameters are invalid."""
    pass


class EmailSummary(BaseModel):
    """Compact summary of an email for listings, searches, and daily briefings."""
    id: str
    sender: str
    to: List[str] = Field(default_factory=list)
    subject: str
    snippet: str
    date: datetime

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "sender": self.sender,
            "to": self.to,
            "subject": self.subject,
            "snippet": self.snippet,
            "date": self.date.isoformat(),
        }


class EmailMessage(BaseModel):
    """Complete email message representation."""
    id: str
    sender: str
    to: List[str]
    cc: Optional[List[str]] = None
    subject: str
    body: str
    date: datetime

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "sender": self.sender,
            "to": self.to,
            "cc": self.cc,
            "subject": self.subject,
            "body": self.body,
            "date": self.date.isoformat(),
        }


class DraftEmail(BaseModel):
    """Representation of an unsent or queued draft."""
    id: str
    to_addresses: str
    cc_addresses: Optional[str] = None
    bcc_addresses: Optional[str] = None
    subject: str
    body: str
    status: str = "draft"
    created_at: datetime
    updated_at: datetime

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "to_addresses": self.to_addresses,
            "cc_addresses": self.cc_addresses,
            "bcc_addresses": self.bcc_addresses,
            "subject": self.subject,
            "body": self.body,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


async def get_db(db: Optional[Database] = None) -> Database:
    """Resolve active database connection or connect to default SQLite path."""
    if db is not None:
        if db._connection is None:
            await db.connect()
        return db
    default_db = Database(settings.SQLITE_PATH)
    await default_db.connect()
    return default_db


def parse_rfc822_date(date_str: Optional[str]) -> datetime:
    """Parse RFC 822/2822 email date header into timezone-aware datetime."""
    if not date_str:
        return datetime.now(timezone.utc)
    try:
        dt = parsedate_to_datetime(date_str)
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return datetime.now(timezone.utc)
