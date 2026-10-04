"""
Integration tests for LLM Provider (TASK-050).
Verifies LocalLLMClient against a mock HTTP server / transport returning canned responses:
1. Standard chat completions with token usage telemetry.
2. Function / tool calling parsing with arguments.
3. Real-time streaming chunks via Server-Sent Events (SSE).
4. Structured Pydantic generation against strict JSON schemas.
5. Error response and upstream server timeout handling.
"""
import json
from typing import Any, Dict, List
import httpx
import pytest
from pydantic import BaseModel, Field

from poiesis.core.context import ExecutionContext
from poiesis.core.exceptions import LLMError
from poiesis.core.message import Message, Role, ToolCall
from poiesis.core.tool_registry import ToolSchema
from poiesis.llm.models import LLMResponse
from poiesis.llm.providers.local import LocalLLMClient


class UserProfileExtraction(BaseModel):
    name: str = Field(description="The user's preferred name")
    role: str = Field(description="The user's professional role")
    focus_areas: List[str] = Field(description="List of primary project focus areas")


@pytest.mark.asyncio
async def test_mock_llm_server_canned_completion():
    """
    Criterion: Test against a mock LLM server that returns canned responses.
    """
    def mock_server_handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert "/chat/completions" in str(request.url)
        body = json.loads(request.content)
        assert len(body["messages"]) > 0

        canned_payload = {
            "id": "chatcmpl-mock-123",
            "object": "chat.completion",
            "model": "llama3.1:8b",
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": "This is a canned response from the mock LLM server.",
                    },
                    "finish_reason": "stop",
                }
            ],
            "usage": {
                "prompt_tokens": 24,
                "completion_tokens": 11,
                "total_tokens": 35,
            },
        }
        return httpx.Response(200, json=canned_payload)

    transport = httpx.MockTransport(mock_server_handler)
    client = LocalLLMClient(
        base_url="http://mock-llm-server:11434/v1",
        model="llama3.1:8b",
        transport=transport,
    )

    messages = [Message(role=Role.USER, content="Hello mock LLM")]
    resp = await client.generate(messages)

    assert resp.content == "This is a canned response from the mock LLM server."
    assert resp.model == "llama3.1:8b"
    assert resp.usage.total_tokens == 35


@pytest.mark.asyncio
async def test_mock_llm_server_tool_calling():
    """
    Verify mock LLM server function/tool calling payload is correctly parsed into ToolCalls.
    """
    def mock_tool_call_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert "tools" in body
        assert body["tools"][0]["function"]["name"] == "create_task"

        canned_payload = {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "I am scheduling this for you.",
                        "tool_calls": [
                            {
                                "id": "call_task_456",
                                "type": "function",
                                "function": {
                                    "name": "create_task",
                                    "arguments": json.dumps({
                                        "title": "Complete integration test suite",
                                        "priority": "high",
                                    }),
                                },
                            }
                        ],
                    },
                    "finish_reason": "tool_calls",
                }
            ],
            "usage": {"prompt_tokens": 40, "completion_tokens": 20, "total_tokens": 60},
        }
        return httpx.Response(200, json=canned_payload)

    transport = httpx.MockTransport(mock_tool_call_handler)
    client = LocalLLMClient(base_url="http://mock-llm:11434/v1", transport=transport)

    tool = ToolSchema(
        name="create_task",
        description="Create a task",
        parameters={
            "type": "object",
            "properties": {"title": {"type": "string"}},
            "required": ["title"],
        },
    )

    resp = await client.generate(
        [Message(role=Role.USER, content="Add task to complete integration tests")],
        tools=[tool],
    )

    assert len(resp.tool_calls) == 1
    tc = resp.tool_calls[0]
    assert tc.id == "call_task_456"
    assert tc.name == "create_task"
    assert tc.arguments["title"] == "Complete integration test suite"
    assert tc.arguments["priority"] == "high"


@pytest.mark.asyncio
async def test_mock_llm_server_streaming_sse():
    """
    Verify streaming generation consumes Server-Sent Events (SSE) and yields tokens.
    """
    def mock_streaming_handler(request: httpx.Request) -> httpx.Response:
        chunks = ["The ", "integration ", "tests ", "are ", "passing ", "seamlessly."]
        sse_lines = []
        for word in chunks:
            data = {"choices": [{"delta": {"content": word}}]}
            sse_lines.append(f"data: {json.dumps(data)}\n\n")
        sse_lines.append("data: [DONE]\n\n")
        body_bytes = "".join(sse_lines).encode("utf-8")

        return httpx.Response(
            200,
            headers={"Content-Type": "text/event-stream"},
            content=body_bytes,
        )

    transport = httpx.MockTransport(mock_streaming_handler)
    client = LocalLLMClient(base_url="http://mock-llm:11434/v1", transport=transport)

    collected_words = []
    async for token in client.stream([Message(role=Role.USER, content="Stream test")]):
        collected_words.append(token)

    assert "".join(collected_words) == "The integration tests are passing seamlessly."


@pytest.mark.asyncio
async def test_mock_llm_server_structured_generation():
    """
    Verify structured output generation deserializes into typed Pydantic models.
    """
    def mock_structured_handler(request: httpx.Request) -> httpx.Response:
        canned_profile = {
            "name": "Avinash",
            "role": "Lead Architect",
            "focus_areas": ["Voice AI", "Local-first LLMs", "Autonomous Agents"],
        }
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(canned_profile),
                        }
                    }
                ]
            },
        )

    transport = httpx.MockTransport(mock_structured_handler)
    client = LocalLLMClient(base_url="http://mock-llm:11434/v1", transport=transport)

    profile = await client.generate_structured(
        [Message(role=Role.USER, content="Extract user profile info")],
        schema=UserProfileExtraction,
    )

    assert isinstance(profile, UserProfileExtraction)
    assert profile.name == "Avinash"
    assert profile.role == "Lead Architect"
    assert "Voice AI" in profile.focus_areas


@pytest.mark.asyncio
async def test_mock_llm_server_error_handling():
    """
    Verify upstream server HTTP errors raise LLMError cleanly.
    """
    def mock_error_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "Internal server overload"})

    transport = httpx.MockTransport(mock_error_handler)
    client = LocalLLMClient(base_url="http://mock-llm:11434/v1", transport=transport)

    with pytest.raises(LLMError, match="500|server overload|Server Error"):
        await client.generate([Message(role=Role.USER, content="Test error")])
