"""
Unit tests for LocalLLMClient provider implementation.
Uses httpx MockTransport to simulate Ollama/OpenAI-compatible server responses, streaming, and connection errors.
"""
import json
import pytest
import httpx
from pydantic import BaseModel
from poiesis.core.context import ExecutionContext
from poiesis.core.exceptions import LLMError
from poiesis.core.message import Message, Role
from poiesis.core.tool_registry import ToolSchema
from poiesis.llm.providers.local import LocalLLMClient


@pytest.mark.asyncio
async def test_local_generate_success():
    """Verify normal completion from local Ollama/OpenAI server."""
    def mock_handler(request: httpx.Request) -> httpx.Response:
        assert b"messages" in request.content
        return httpx.Response(
            200,
            json={
                "model": "llama3.1:8b",
                "choices": [
                    {
                        "message": {"role": "assistant", "content": "Hello from local model!"},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 15, "completion_tokens": 6, "total_tokens": 21},
            },
        )

    transport = httpx.MockTransport(mock_handler)
    client = LocalLLMClient(base_url="http://localhost:11434/v1", model="llama3.1:8b", transport=transport)

    res = await client.generate([Message(role=Role.USER, content="Hello")])
    assert res.content == "Hello from local model!"
    assert res.model == "llama3.1:8b"
    assert res.usage.total_tokens == 21
    assert len(res.tool_calls) == 0


@pytest.mark.asyncio
async def test_local_tool_calling_parsing():
    """Verify tool call responses from local model are parsed correctly."""
    def mock_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "tool_calls": [
                                {
                                    "id": "call_local_01",
                                    "type": "function",
                                    "function": {
                                        "name": "create_task",
                                        "arguments": json.dumps({"title": "Buy eggs"}),
                                    },
                                }
                            ],
                        },
                        "finish_reason": "tool_calls",
                    }
                ]
            },
        )

    transport = httpx.MockTransport(mock_handler)
    client = LocalLLMClient(transport=transport)

    tools = [ToolSchema(name="create_task", description="Create task")]
    res = await client.generate([Message(role=Role.USER, content="Remind me to buy eggs")], tools=tools)

    assert len(res.tool_calls) == 1
    assert res.tool_calls[0].name == "create_task"
    assert res.tool_calls[0].arguments["title"] == "Buy eggs"
    assert res.finish_reason == "tool_calls"


@pytest.mark.asyncio
async def test_local_connection_refused_error():
    """Verify that if the local server is offline, a clear, friendly LLMError is raised."""
    def mock_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused")

    transport = httpx.MockTransport(mock_handler)
    client = LocalLLMClient(base_url="http://localhost:11434", transport=transport)

    with pytest.raises(LLMError, match="Local LLM server is not reachable"):
        await client.generate([Message(role=Role.USER, content="Test")])


@pytest.mark.asyncio
async def test_local_generate_structured():
    """Verify structured output with Pydantic schema validation."""
    class PersonExtract(BaseModel):
        name: str
        age: int

    def mock_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps({"name": "Avinash", "age": 25})
                        }
                    }
                ]
            },
        )

    transport = httpx.MockTransport(mock_handler)
    client = LocalLLMClient(transport=transport)

    person = await client.generate_structured(
        [Message(role=Role.USER, content="Extract: Avinash is 25 years old.")],
        schema=PersonExtract,
    )
    assert person.name == "Avinash"
    assert person.age == 25
