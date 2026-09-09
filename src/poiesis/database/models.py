"""
Typed Pydantic models for all SQLite database tables with bidirectional serialization.
"""
from datetime import datetime, timezone
from enum import Enum
import json
from typing import Any, Dict, List, Optional
from uuid import uuid4
from pydantic import BaseModel, Field


# --- Enums ---

class TaskStatus(str, Enum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"


class Priority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class MemoryCategory(str, Enum):
    PREFERENCE = "preference"
    FACT = "fact"
    PROJECT = "project"
    PERSON = "person"
    EVENT = "event"
    KNOWLEDGE = "knowledge"


class IndexStatus(str, Enum):
    PENDING = "pending"
    INDEXED = "indexed"
    FAILED = "failed"


class JobType(str, Enum):
    REMINDER = "reminder"
    ROUTINE = "routine"
    DEADLINE = "deadline"
    MEETING_NOTIFICATION = "meeting_notification"


class JobStatus(str, Enum):
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class EmailDraftStatus(str, Enum):
    DRAFT = "draft"
    SENT = "sent"
    DISCARDED = "discarded"


# --- Helpers ---

def _parse_dt(val: Any) -> Optional[datetime]:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val
    return datetime.fromisoformat(val)


def _format_dt(dt: Optional[datetime]) -> Optional[str]:
    return dt.isoformat() if dt is not None else None


# --- Models ---

class TaskModel(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    title: str
    description: Optional[str] = None
    status: TaskStatus = TaskStatus.TODO
    priority: Priority = Priority.MEDIUM
    due_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> "TaskModel":
        return cls(
            id=row["id"],
            title=row["title"],
            description=row.get("description"),
            status=TaskStatus(row["status"]),
            priority=Priority(row["priority"]),
            due_at=_parse_dt(row.get("due_at")),
            completed_at=_parse_dt(row.get("completed_at")),
            created_at=_parse_dt(row["created_at"]) or datetime.now(timezone.utc),
            updated_at=_parse_dt(row["updated_at"]) or datetime.now(timezone.utc),
        )

    def to_record(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "status": self.status.value,
            "priority": self.priority.value,
            "due_at": _format_dt(self.due_at),
            "completed_at": _format_dt(self.completed_at),
            "created_at": _format_dt(self.created_at),
            "updated_at": _format_dt(self.updated_at),
        }


class RoutineModel(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    title: str
    description: Optional[str] = None
    recurrence_rule: str  # RRULE format
    next_run_at: Optional[datetime] = None
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> "RoutineModel":
        return cls(
            id=row["id"],
            title=row["title"],
            description=row.get("description"),
            recurrence_rule=row["recurrence_rule"],
            next_run_at=_parse_dt(row.get("next_run_at")),
            is_active=bool(row["is_active"]),
            created_at=_parse_dt(row["created_at"]) or datetime.now(timezone.utc),
            updated_at=_parse_dt(row["updated_at"]) or datetime.now(timezone.utc),
        )

    def to_record(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "recurrence_rule": self.recurrence_rule,
            "next_run_at": _format_dt(self.next_run_at),
            "is_active": 1 if self.is_active else 0,
            "created_at": _format_dt(self.created_at),
            "updated_at": _format_dt(self.updated_at),
        }


class CalendarEventModel(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    title: str
    description: Optional[str] = None
    start_at: datetime
    end_at: datetime
    location: Optional[str] = None
    is_all_day: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> "CalendarEventModel":
        return cls(
            id=row["id"],
            title=row["title"],
            description=row.get("description"),
            start_at=_parse_dt(row["start_at"]),
            end_at=_parse_dt(row["end_at"]),
            location=row.get("location"),
            is_all_day=bool(row.get("is_all_day", 0)),
            created_at=_parse_dt(row["created_at"]) or datetime.now(timezone.utc),
            updated_at=_parse_dt(row["updated_at"]) or datetime.now(timezone.utc),
        )

    def to_record(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "start_at": _format_dt(self.start_at),
            "end_at": _format_dt(self.end_at),
            "location": self.location,
            "is_all_day": 1 if self.is_all_day else 0,
            "created_at": _format_dt(self.created_at),
            "updated_at": _format_dt(self.updated_at),
        }


class ReminderModel(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    title: str
    remind_at: datetime
    is_recurring: bool = False
    recurrence_rule: Optional[str] = None
    is_done: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> "ReminderModel":
        return cls(
            id=row["id"],
            title=row["title"],
            remind_at=_parse_dt(row["remind_at"]),
            is_recurring=bool(row.get("is_recurring", 0)),
            recurrence_rule=row.get("recurrence_rule"),
            is_done=bool(row.get("is_done", 0)),
            created_at=_parse_dt(row["created_at"]) or datetime.now(timezone.utc),
        )

    def to_record(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "remind_at": _format_dt(self.remind_at),
            "is_recurring": 1 if self.is_recurring else 0,
            "recurrence_rule": self.recurrence_rule,
            "is_done": 1 if self.is_done else 0,
            "created_at": _format_dt(self.created_at),
        }


class ConversationModel(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    session_id: str
    role: str
    content: str
    tool_calls: Optional[List[Dict[str, Any]]] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> "ConversationModel":
        tc_raw = row.get("tool_calls")
        parsed_tc = json.loads(tc_raw) if tc_raw else None
        return cls(
            id=row["id"],
            session_id=row["session_id"],
            role=row["role"],
            content=row["content"],
            tool_calls=parsed_tc,
            created_at=_parse_dt(row["created_at"]) or datetime.now(timezone.utc),
        )

    def to_record(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "session_id": self.session_id,
            "role": self.role,
            "content": self.content,
            "tool_calls": json.dumps(self.tool_calls) if self.tool_calls else None,
            "created_at": _format_dt(self.created_at),
        }


class MemoryModel(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    category: MemoryCategory
    content: str
    chroma_id: Optional[str] = None
    index_status: IndexStatus = IndexStatus.PENDING
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> "MemoryModel":
        return cls(
            id=row["id"],
            category=MemoryCategory(row["category"]),
            content=row["content"],
            chroma_id=row.get("chroma_id"),
            index_status=IndexStatus(row.get("index_status", "pending")),
            created_at=_parse_dt(row["created_at"]) or datetime.now(timezone.utc),
            updated_at=_parse_dt(row["updated_at"]) or datetime.now(timezone.utc),
        )

    def to_record(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "category": self.category.value,
            "content": self.content,
            "chroma_id": self.chroma_id,
            "index_status": self.index_status.value,
            "created_at": _format_dt(self.created_at),
            "updated_at": _format_dt(self.updated_at),
        }


class SchedulerJobModel(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    job_type: JobType
    entity_id: str
    trigger_at: datetime
    is_recurring: bool = False
    status: JobStatus = JobStatus.ACTIVE

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> "SchedulerJobModel":
        return cls(
            id=row["id"],
            job_type=JobType(row["job_type"]),
            entity_id=row["entity_id"],
            trigger_at=_parse_dt(row["trigger_at"]),
            is_recurring=bool(row.get("is_recurring", 0)),
            status=JobStatus(row.get("status", "active")),
        )

    def to_record(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "job_type": self.job_type.value,
            "entity_id": self.entity_id,
            "trigger_at": _format_dt(self.trigger_at),
            "is_recurring": 1 if self.is_recurring else 0,
            "status": self.status.value,
        }


class UserConfigModel(BaseModel):
    key: str
    value: str
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> "UserConfigModel":
        return cls(
            key=row["key"],
            value=row["value"],
            updated_at=_parse_dt(row["updated_at"]) or datetime.now(timezone.utc),
        )

    def to_record(self) -> Dict[str, Any]:
        return {
            "key": self.key,
            "value": self.value,
            "updated_at": _format_dt(self.updated_at),
        }


class SkinModel(BaseModel):
    id: str
    name: str
    agent_type: str
    voice_id: str
    personality_description: str
    accent_color: str = "#4A9EFF"
    avatar_path: Optional[str] = None
    is_active: bool = True

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> "SkinModel":
        return cls(
            id=row["id"],
            name=row["name"],
            agent_type=row["agent_type"],
            voice_id=row["voice_id"],
            personality_description=row["personality_description"],
            accent_color=row.get("accent_color", "#4A9EFF"),
            avatar_path=row.get("avatar_path"),
            is_active=bool(row.get("is_active", 1)),
        )

    def to_record(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "agent_type": self.agent_type,
            "voice_id": self.voice_id,
            "personality_description": self.personality_description,
            "accent_color": self.accent_color,
            "avatar_path": self.avatar_path,
            "is_active": 1 if self.is_active else 0,
        }


class EmailDraftModel(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid4()))
    to_addresses: str
    cc_addresses: Optional[str] = None
    bcc_addresses: Optional[str] = None
    subject: str
    body: str
    status: EmailDraftStatus = EmailDraftStatus.DRAFT
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> "EmailDraftModel":
        return cls(
            id=row["id"],
            to_addresses=row["to_addresses"],
            cc_addresses=row.get("cc_addresses"),
            bcc_addresses=row.get("bcc_addresses"),
            subject=row["subject"],
            body=row["body"],
            status=EmailDraftStatus(row.get("status", "draft")),
            created_at=_parse_dt(row["created_at"]) or datetime.now(timezone.utc),
            updated_at=_parse_dt(row["updated_at"]) or datetime.now(timezone.utc),
        )

    def to_record(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "to_addresses": self.to_addresses,
            "cc_addresses": self.cc_addresses,
            "bcc_addresses": self.bcc_addresses,
            "subject": self.subject,
            "body": self.body,
            "status": self.status.value,
            "created_at": _format_dt(self.created_at),
            "updated_at": _format_dt(self.updated_at),
        }
