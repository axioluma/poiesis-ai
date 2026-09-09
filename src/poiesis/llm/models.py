"""
Data models and response contracts for the LLM abstraction layer.
"""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from poiesis.core.message import ToolCall


class TokenUsage(BaseModel):
    """Token consumption metrics for tracking and observability."""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class LLMResponse(BaseModel):
    """Unified response returned by all LLM provider backends."""
    content: Optional[str] = None
    tool_calls: List[ToolCall] = Field(default_factory=list)
    usage: TokenUsage = Field(default_factory=TokenUsage)
    model: str = ""
    finish_reason: Optional[str] = None
