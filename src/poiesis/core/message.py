"""
Core message and response data structures.
"""
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class Role(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"


class ToolCall(BaseModel):
    """Represents a structured tool invocation requested by an LLM or Agent."""
    id: str
    name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)


class Message(BaseModel):
    """Standard message passed across agents, LLMs, and memory stores."""
    role: Role
    content: str
    tool_calls: Optional[List[ToolCall]] = None
    tool_call_id: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class Response(BaseModel):
    """Structured response returned by an agent after processing a turn."""
    content: str
    tool_calls: List[ToolCall] = Field(default_factory=list)
    agent_name: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
