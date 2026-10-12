"""
Tests for OpenAICompatibleProvider.
"""

import json
from unittest.mock import AsyncMock, MagicMock
import httpx
import pytest

from poiesis.llm.providers.openai_compat import OpenAICompatibleProvider


@pytest.mark.asyncio
async def test_openai_compat_health_check_success():
    mock_client = AsyncMock(spec=httpx.AsyncClient)
    mock_resp = MagicMock(status_code=200)
    mock_client.get = AsyncMock(return_value=mock_resp)

    provider = OpenAICompatibleProvider(
        base_url="http://localhost:11434/v1",
        api_key="ollama",
        client=mock_client,
    )
    assert await provider.health_check() is True


@pytest.mark.asyncio
async def test_openai_compat_health_check_failure():
    mock_client = AsyncMock(spec=httpx.AsyncClient)
    mock_client.get = AsyncMock(side_effect=httpx.ConnectError("Connection refused"))

    provider = OpenAICompatibleProvider(
        base_url="http://localhost:11434/v1",
        api_key="ollama",
        client=mock_client,
    )
    assert await provider.health_check() is False


@pytest.mark.asyncio
async def test_openai_compat_complete_with_tools():
    mock_client = AsyncMock(spec=httpx.AsyncClient)
    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {
        "choices": [
            {
                "message": {
                    "content": "Checking your calendar.",
                    "tool_calls": [
                        {
                            "id": "call_abc123",
                            "type": "function",
                            "function": {
                                "name": "get_calendar",
                                "arguments": '{"date": "tomorrow"}',
                            },
                        }
                    ],
                }
            }
        ],
        "usage": {
            "prompt_tokens": 50,
            "completion_tokens": 12,
        },
    }
    mock_client.post = AsyncMock(return_value=mock_resp)

    provider = OpenAICompatibleProvider(
        base_url="http://localhost:11434/v1",
        model="qwen2.5:3b",
        client=mock_client,
    )

    response = await provider.complete(
        messages=[{"role": "user", "content": "What is on my calendar tomorrow?"}],
        tools=[{"type": "function", "function": {"name": "get_calendar"}}],
    )

    assert response.content == "Checking your calendar."
    assert len(response.tool_calls) == 1
    assert response.tool_calls[0].id == "call_abc123"
    assert response.tool_calls[0].name == "get_calendar"
    assert response.tool_calls[0].arguments == {"date": "tomorrow"}
    assert response.prompt_tokens == 50
    assert response.completion_tokens == 12
    assert response.model == "qwen2.5:3b"


@pytest.mark.asyncio
async def test_openai_compat_stream():
    # Mock streaming response
    mock_lines = [
        'data: {"choices": [{"delta": {"content": "Hello"}}]}',
        'data: {"choices": [{"delta": {"content": " from"}}]}',
        'data: {"choices": [{"delta": {"content": " Ollama!"}, "finish_reason": "stop"}]}',
        "data: [DONE]",
    ]

    class FakeStreamResponse:
        def raise_for_status(self):
            pass

        async def aiter_lines(self):
            for l in mock_lines:
                yield l

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            pass

    mock_client = MagicMock(spec=httpx.AsyncClient)
    mock_client.stream.return_value = FakeStreamResponse()

    provider = OpenAICompatibleProvider(
        base_url="http://localhost:11434/v1",
        model="qwen2.5:3b",
        client=mock_client,
    )

    chunks = []
    async for chunk in provider.stream([{"role": "user", "content": "Hi"}]):
        chunks.append(chunk)

    assert len(chunks) == 3
    assert chunks[0].is_first_token is True
    assert chunks[0].ttft_ms is not None
    assert chunks[0].text == "Hello"
    assert chunks[1].text == " from"
    assert chunks[2].text == " Ollama!"
    assert chunks[2].finish_reason == "stop"
    assert provider.avg_ttft_ms > 0
