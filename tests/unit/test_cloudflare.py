"""
Unit tests for CloudflareLLMClient provider implementation.
Uses httpx MockTransport to simulate Cloudflare Workers AI responses, streaming, and retries.
"""
import json
import pytest
import httpx
from pydantic import BaseModel
from poiesis.core.message import Message, Role
from poiesis.core.tool_registry import ToolSchema
from poiesis.llm.providers.cloudflare import CloudflareLLMClient


@pytest.mark.asyncio
async def test_cloudflare_generate_success():
    """Verify normal completion generation with parsed content and token usage."""
    def mock_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer mock_token"
        assert b"messages" in request.content
        return httpx.Response(
            200,
            json={
                "success": True,
                "result": {"response": "Hello! How can I assist you today?"},
                "usage": {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20},
            },
        )

    transport = httpx.MockTransport(mock_handler)
    client = CloudflareLLMClient(
        account_id="acc_123",
        api_token="mock_token",
        model="@cf/meta/llama-3.1-8b-instruct",
        transport=transport,
    )

    res = await client.generate([Message(role=Role.USER, content="Hello")])
    assert res.content == "Hello! How can I assist you today?"
    assert res.usage.total_tokens == 20
    assert len(res.tool_calls) == 0


@pytest.mark.asyncio
async def test_cloudflare_tool_calling_parsing():
    """Verify Cloudflare tool calls format is parsed into ToolCall objects."""
    def mock_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "success": True,
                "result": {
                    "tool_calls": [
                        {
                            "id": "call_abc123",
                            "type": "function",
                            "function": {
                                "name": "create_task",
                                "arguments": json.dumps({"title": "Buy milk", "priority": "high"}),
                            },
                        }
                    ]
                },
            },
        )

    transport = httpx.MockTransport(mock_handler)
    client = CloudflareLLMClient(
        account_id="acc_123",
        api_token="mock_token",
        transport=transport,
    )

    tools = [
        ToolSchema(name="create_task", description="Create task")
    ]
    res = await client.generate([Message(role=Role.USER, content="Buy milk")], tools=tools)

    assert len(res.tool_calls) == 1
    assert res.tool_calls[0].name == "create_task"
    assert res.tool_calls[0].arguments["title"] == "Buy milk"
    assert res.finish_reason == "tool_calls"


@pytest.mark.asyncio
async def test_cloudflare_retry_on_failure():
    """Verify that transient 429/500 errors are retried automatically."""
    attempts = 0

    def mock_handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            # Fail first 2 attempts with rate limit
            return httpx.Response(429, json={"error": "Rate limit exceeded"})
        # Succeed on attempt 3
        return httpx.Response(200, json={"result": {"response": "Success after retries"}})

    transport = httpx.MockTransport(mock_handler)
    client = CloudflareLLMClient(
        account_id="acc_123",
        api_token="mock_token",
        max_retries=3,
        transport=transport,
    )

    res = await client.generate([Message(role=Role.USER, content="Retry test")])
    assert attempts == 3
    assert res.content == "Success after retries"


@pytest.mark.asyncio
async def test_cloudflare_generate_structured():
    """Verify structured output parsing into a target Pydantic model."""
    class TaskExtraction(BaseModel):
        title: str
        is_urgent: bool

    def mock_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "result": {
                    "response": json.dumps({"title": "Submit tax report", "is_urgent": True})
                }
            },
        )

    transport = httpx.MockTransport(mock_handler)
    client = CloudflareLLMClient(
        account_id="acc_123",
        api_token="mock_token",
        transport=transport,
    )

    extracted = await client.generate_structured(
        [Message(role=Role.USER, content="Submit tax report right away")],
        schema=TaskExtraction,
    )
    assert extracted.title == "Submit tax report"
    assert extracted.is_urgent is True


@pytest.mark.asyncio
async def test_cloudflare_formats_tool_messages_as_user_observations():
    """Verify Role.TOOL messages are converted to user observations for Cloudflare Workers AI."""
    captured_payload = None

    def mock_handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_payload
        captured_payload = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "result": {"response": "I see your task."}
            },
        )

    transport = httpx.MockTransport(mock_handler)
    client = CloudflareLLMClient(
        account_id="acc_123",
        api_token="mock_token",
        transport=transport,
    )

    from poiesis.core.message import ToolCall
    messages = [
        Message(role=Role.USER, content="What are my tasks?"),
        Message(role=Role.ASSISTANT, content="", tool_calls=[ToolCall(id="c1", name="list_tasks", arguments={})]),
        Message(role=Role.TOOL, content="[{\"title\": \"Buy groceries\"}]", tool_call_id="c1"),
    ]

    res = await client.generate(messages)
    assert res.content == "I see your task."
    assert captured_payload is not None
    msgs = captured_payload["messages"]
    assert len(msgs) == 3
    # Assistant message should have non-empty description
    assert "list_tasks" in msgs[1]["content"]
    # Tool result should be formatted as user observation
    assert msgs[2]["role"] == "user"
    assert "[Tool Result]" in msgs[2]["content"]
    assert "Buy groceries" in msgs[2]["content"]
