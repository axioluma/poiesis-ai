"""
Unit tests for BaseLLMClient interface and LLM response models.
"""
from typing import AsyncIterator, List, Optional, Type
import pytest
from pydantic import BaseModel
from poiesis.core.context import ExecutionContext
from poiesis.core.message import Message, Role, ToolCall
from poiesis.core.tool_registry import ToolSchema
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.models import LLMResponse, TokenUsage


def test_base_llm_client_cannot_be_instantiated():
    """Verify that BaseLLMClient cannot be instantiated directly without abstract methods."""
    with pytest.raises(TypeError):
        BaseLLMClient()


def test_llm_response_validation():
    """Verify LLMResponse structure with tool calls and token usage."""
    tc = ToolCall(id="call-1", name="create_task", arguments={"title": "Test Task"})
    usage = TokenUsage(prompt_tokens=50, completion_tokens=15, total_tokens=65)

    res = LLMResponse(
        content="I will create the task.",
        tool_calls=[tc],
        usage=usage,
        model="test-llm-v1",
        finish_reason="tool_calls",
    )

    assert res.content == "I will create the task."
    assert len(res.tool_calls) == 1
    assert res.tool_calls[0].name == "create_task"
    assert res.tool_calls[0].arguments == {"title": "Test Task"}
    assert res.usage.total_tokens == 65
    assert res.model == "test-llm-v1"


@pytest.mark.asyncio
async def test_concrete_llm_client_execution():
    """Verify that a compliant concrete LLM client can be instantiated and executed."""

    class DummyStructuredOutput(BaseModel):
        summary: str
        score: int

    class MockLLMClient(BaseLLMClient):
        async def generate(
            self,
            messages: List[Message],
            tools: Optional[List[ToolSchema]] = None,
            context: Optional[ExecutionContext] = None,
        ) -> LLMResponse:
            return LLMResponse(
                content="Mocked response",
                model="mock-v1",
                usage=TokenUsage(prompt_tokens=10, completion_tokens=5, total_tokens=15),
            )

        async def stream(
            self,
            messages: List[Message],
            context: Optional[ExecutionContext] = None,
        ) -> AsyncIterator[str]:
            for token in ["Hello", " ", "world!"]:
                yield token

        async def generate_structured(
            self,
            messages: List[Message],
            schema: Type[DummyStructuredOutput],
            context: Optional[ExecutionContext] = None,
        ) -> DummyStructuredOutput:
            return schema(summary="Test summary", score=100)

    client = MockLLMClient()

    # 1. Test generate()
    res = await client.generate([Message(role=Role.USER, content="Hi")])
    assert res.content == "Mocked response"
    assert res.usage.total_tokens == 15

    # 2. Test stream()
    tokens = []
    async for token in client.stream([Message(role=Role.USER, content="Stream hi")]):
        tokens.append(token)
    assert "".join(tokens) == "Hello world!"

    # 3. Test generate_structured()
    structured = await client.generate_structured(
        [Message(role=Role.USER, content="Give me structured summary")],
        schema=DummyStructuredOutput,
    )
    assert structured.summary == "Test summary"
    assert structured.score == 100
