"""
Tests for LLMRouter (Task 5.5).
"""

from unittest.mock import AsyncMock, MagicMock
import pytest
from pydantic import BaseModel

from poiesis.core.message import Message, Role, ToolCall
from poiesis.llm.base import BaseLLMProvider, LLMProviderResponse, LLMTokenChunk
from poiesis.llm.config import LLMConfig, LLMTierConfig
from poiesis.llm.router import LLMRouter


class DummyOutput(BaseModel):
    summary: str


@pytest.fixture
def mock_local():
    local = AsyncMock(spec=BaseLLMProvider)
    local.health_check = AsyncMock(return_value=True)
    local.complete = AsyncMock(
        return_value=LLMProviderResponse(
            content="Response from local Ollama",
            model="qwen3:4b",
            provider="local",
        )
    )

    async def _stream(*args, **kwargs):
        yield LLMTokenChunk(text="Local", is_first_token=True, ttft_ms=120.0)
        yield LLMTokenChunk(text=" chunk")

    local.stream = _stream
    return local


@pytest.fixture
def mock_byok():
    byok = AsyncMock(spec=BaseLLMProvider)
    byok.health_check = AsyncMock(return_value=True)
    byok.complete = AsyncMock(
        return_value=LLMProviderResponse(
            content="Response from BYOK Cloudflare",
            model="gpt-4o-mini",
            provider="byok",
        )
    )

    async def _stream(*args, **kwargs):
        yield LLMTokenChunk(text="BYOK", is_first_token=True, ttft_ms=250.0)

    byok.stream = _stream
    return byok


@pytest.mark.asyncio
async def test_llm_router_routes_to_local_when_healthy(mock_local, mock_byok):
    config = LLMConfig(mode="local")
    router = LLMRouter(config=config, local=mock_local, byok=mock_byok)

    provider = await router.get_provider()
    assert provider == mock_local

    resp = await router.generate([Message(role=Role.USER, content="Hello")])
    assert resp.content == "Response from local Ollama"
    assert resp.model == "qwen3:4b"


@pytest.mark.asyncio
async def test_llm_router_falls_back_to_byok_when_local_unhealthy(mock_local, mock_byok):
    # Simulate Ollama offline / OOM
    mock_local.health_check = AsyncMock(return_value=False)

    config = LLMConfig(
        mode="local",
        byok=LLMTierConfig(model="gpt-4o-mini"),
    )
    router = LLMRouter(config=config, local=mock_local, byok=mock_byok)

    provider = await router.get_provider()
    assert provider == mock_byok

    resp = await router.generate([Message(role=Role.USER, content="Hello")])
    assert resp.content == "Response from BYOK Cloudflare"
    assert resp.model == "gpt-4o-mini"


@pytest.mark.asyncio
async def test_llm_router_stream(mock_local, mock_byok):
    config = LLMConfig(mode="local")
    router = LLMRouter(config=config, local=mock_local, byok=mock_byok)

    chunks = []
    async for chunk in router.stream([Message(role=Role.USER, content="Hello")]):
        chunks.append(chunk)

    assert "".join(chunks) == "Local chunk"


@pytest.mark.asyncio
async def test_llm_router_generate_structured(mock_local, mock_byok):
    mock_local.complete = AsyncMock(
        return_value=LLMProviderResponse(
            content='{"summary": "Everything is running smoothly."}',
            model="qwen3:4b",
        )
    )
    config = LLMConfig(mode="local")
    router = LLMRouter(config=config, local=mock_local, byok=mock_byok)

    result = await router.generate_structured(
        [Message(role=Role.USER, content="Summarize status")],
        schema=DummyOutput,
    )
    assert isinstance(result, DummyOutput)
    assert result.summary == "Everything is running smoothly."
