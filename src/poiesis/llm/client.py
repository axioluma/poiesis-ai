"""
Abstract base class definition for all LLM providers (Cloudflare, Ollama, OpenAI, etc.).
"""
from abc import ABC, abstractmethod
from typing import AsyncIterator, List, Optional, Type, TypeVar
from pydantic import BaseModel
from poiesis.core.context import ExecutionContext
from poiesis.core.message import Message
from poiesis.core.tool_registry import ToolSchema
from poiesis.llm.models import LLMResponse

T = TypeVar("T", bound=BaseModel)


class BaseLLMClient(ABC):
    """Abstract interface that all LLM provider backends must implement."""

    @abstractmethod
    async def generate(
        self,
        messages: List[Message],
        tools: Optional[List[ToolSchema]] = None,
        context: Optional[ExecutionContext] = None,
    ) -> LLMResponse:
        """
        Generate a complete one-shot response from the LLM, optionally with tools.
        """
        pass

    @abstractmethod
    async def stream(
        self,
        messages: List[Message],
        context: Optional[ExecutionContext] = None,
    ) -> AsyncIterator[str]:
        """
        Stream partial response text chunks asynchronously as they arrive.
        Must respect cancellation tokens if provided in context.
        """
        pass

    @abstractmethod
    async def generate_structured(
        self,
        messages: List[Message],
        schema: Type[T],
        context: Optional[ExecutionContext] = None,
    ) -> T:
        """
        Generate structured output guaranteed to conform to the given Pydantic schema.
        """
        pass

    async def warmup(
        self,
        system_prompt: Optional[str] = None,
        tools: Optional[List[ToolSchema]] = None,
    ) -> None:
        """
        Optional warmup hook to pre-ingest system prompts and tools into KV cache.
        Default implementation is a no-op.
        """
        pass
