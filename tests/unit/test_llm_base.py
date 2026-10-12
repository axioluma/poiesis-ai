"""
Tests for Universal BaseLLMProvider, LLMTokenChunk, and LLMProviderResponse.
"""

from typing import Any, AsyncIterator, Dict, List, Optional
import pytest

from poiesis.core.message import ToolCall
from poiesis.llm.base import BaseLLMProvider, LLMProviderResponse, LLMTokenChunk


class MockLLMProvider(BaseLLMProvider):
    """Test implementation of BaseLLMProvider."""

    name: str = "mock_provider"

    def __init__(self):
        self._latencies: List[float] = [120.0, 140.0, 160.0]

    async def complete(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
    ) -> LLMProviderResponse:
        tool_calls = []
        if tools:
            tool_calls.append(
                ToolCall(id="call_123", name="get_calendar", arguments={"date": "today"})
            )
        return LLMProviderResponse(
            content="Mock complete response",
            tool_calls=tool_calls,
            ttft_ms=125.0,
            total_latency_ms=250.0,
            model="mock-model",
            provider=self.name,
            prompt_tokens=25,
            completion_tokens=10,
        )

    async def stream(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
    ) -> AsyncIterator[LLMTokenChunk]:
        yield LLMTokenChunk(text="Hello", is_first_token=True, ttft_ms=130.0)
        yield LLMTokenChunk(text=" world", is_first_token=False)
        yield LLMTokenChunk(text="!", is_first_token=False, finish_reason="stop")

    async def health_check(self) -> bool:
        return True

    @property
    def avg_ttft_ms(self) -> float:
        return sum(self._latencies) / len(self._latencies) if self._latencies else 0.0


def test_token_chunk_instantiation():
    chunk = LLMTokenChunk(text="Hi", is_first_token=True, ttft_ms=145.2)
    assert chunk.text == "Hi"
    assert chunk.is_first_token is True
    assert chunk.ttft_ms == 145.2
    assert chunk.finish_reason is None


def test_provider_response_instantiation():
    tc = ToolCall(id="tc_1", name="search_email", arguments={"query": "test"})
    resp = LLMProviderResponse(
        content="I searched your email.",
        tool_calls=[tc],
        ttft_ms=110.0,
        total_latency_ms=300.0,
        model="qwen2.5:3b",
        provider="openai_compat",
        prompt_tokens=40,
        completion_tokens=15,
    )
    assert resp.content == "I searched your email."
    assert len(resp.tool_calls) == 1
    assert resp.tool_calls[0].name == "search_email"
    assert resp.model == "qwen2.5:3b"
    assert resp.ttft_ms == 110.0


@pytest.mark.asyncio
async def test_mock_provider_complete_and_stream():
    provider = MockLLMProvider()

    # Health check
    assert await provider.health_check() is True
    assert provider.avg_ttft_ms == 140.0

    # Complete
    resp = await provider.complete([{"role": "user", "content": "hello"}], tools=[{"name": "test"}])
    assert resp.content == "Mock complete response"
    assert len(resp.tool_calls) == 1
    assert resp.tool_calls[0].name == "get_calendar"

    # Stream
    tokens = []
    first_chunk = None
    async for chunk in provider.stream([{"role": "user", "content": "hi"}]):
        tokens.append(chunk.text)
        if chunk.is_first_token:
            first_chunk = chunk

    assert "".join(tokens) == "Hello world!"
    assert first_chunk is not None
    assert first_chunk.ttft_ms == 130.0
