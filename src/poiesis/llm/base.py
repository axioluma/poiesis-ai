"""
Universal Base LLM Provider and Normalized Contracts (Phase 5).

Defines the normalized interfaces, response containers, streaming chunks,
and abstract methods implemented by all local (Ollama) and cloud (Cloudflare,
OpenAI, Groq, Anthropic) provider backends.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, AsyncIterator, Dict, List, Optional
from pydantic import BaseModel, Field

from poiesis.core.message import ToolCall


class LLMTokenChunk(BaseModel):
    """
    Streaming token chunk emitted during token-by-token generation.
    Tracks Time-to-First-Token (TTFT) latency for profiling voice responsiveness.
    """

    text: str = ""
    is_first_token: bool = False
    finish_reason: Optional[str] = None
    ttft_ms: Optional[float] = None


class LLMProviderResponse(BaseModel):
    """
    Normalized response returned by all BaseLLMProvider backends.
    """

    content: str = ""
    tool_calls: List[ToolCall] = Field(default_factory=list)
    ttft_ms: float = 0.0
    total_latency_ms: float = 0.0
    model: str = ""
    provider: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0


class BaseLLMProvider(ABC):
    """
    Universal LLM provider interface.
    Normalized against the industry-standard OpenAI wire protocol.
    """

    name: str = "base"

    @abstractmethod
    async def complete(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
    ) -> LLMProviderResponse:
        """
        Non-streaming completion with normalized tool calling support.
        """
        ...

    @abstractmethod
    async def stream(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
    ) -> AsyncIterator[LLMTokenChunk]:
        """
        Streaming token-by-token generation emitting TTFT timing on the first chunk.
        """
        ...

    @abstractmethod
    async def health_check(self) -> bool:
        """
        Verify endpoint connectivity, daemon liveness, or API key validity.
        """
        ...

    @property
    @abstractmethod
    def avg_ttft_ms(self) -> float:
        """
        Moving average TTFT in milliseconds across recent requests.
        """
        ...
