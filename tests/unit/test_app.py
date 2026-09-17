"""
Unit tests for PoiesisApp composition root and runtime lifecycle.
Verifies deterministic startup, dependency injection, and clean shutdown.
"""
from typing import AsyncIterator, List, Optional
import pytest
from poiesis.app import PoiesisApp
from poiesis.config import Settings
from poiesis.core.context import ExecutionContext
from poiesis.core.message import Message, ToolCall
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.models import LLMResponse


class MockLLM(BaseLLMClient):
    """Mock LLM client for runtime testing."""

    async def generate(self, messages, tools=None, context=None) -> LLMResponse:
        return LLMResponse(content="App test response", model="mock-model")

    async def stream(self, messages, context=None) -> AsyncIterator[str]:
        for word in ["App ", "stream ", "response"]:
            yield word

    async def generate_structured(self, messages, schema, context=None):
        return schema()


@pytest.mark.asyncio
async def test_app_start_and_shutdown_lifecycle(tmp_path):
    """Verify PoiesisApp boots database, registers singletons, and shuts down cleanly."""
    custom_settings = Settings(
        SQLITE_PATH=tmp_path / "app_test.db",
        _env_file=None,
    )
    app = PoiesisApp(app_settings=custom_settings)

    # Boot with voice disabled for unit testing
    await app.start(enable_voice=False)

    assert app.is_running is True
    assert app.db._connection is not None
    assert app.llm is not None
    assert app.tts is not None
    assert app.event_bus is not None
    assert app.tool_registry is not None
    assert app.agent_registry is not None
    assert app.memory is not None

    # Verify process_text handles both str and Message inputs cleanly
    app.llm = MockLLM()
    response_str = await app.process_text("Hello Poiesis")
    assert response_str.content == "App test response"

    from poiesis.core.message import Role
    response_msg = await app.process_text(Message(role=Role.USER, content="Hello via Message"))
    assert response_msg.content == "App test response"

    # Shutdown
    await app.shutdown()
    assert app.is_running is False
    assert app.db._connection is None


@pytest.mark.asyncio
async def test_app_confirmation_intercept(tmp_path):
    """Verify app intercepts text/voice input when confirmation is pending."""
    import asyncio
    custom_settings = Settings(
        SQLITE_PATH=tmp_path / "conf_app_test.db",
        _env_file=None,
    )
    app = PoiesisApp(app_settings=custom_settings)
    await app.start(enable_voice=False)
    app.llm = MockLLM()

    ctx = ExecutionContext()
    # Trigger a pending confirmation
    conf_task = asyncio.create_task(
        app.confirmation_manager.request_confirmation(
            action="bulk_delete",
            details={},
            context=ctx,
        )
    )
    await asyncio.sleep(0.01)
    assert app.confirmation_manager.is_waiting()

    # Affirmative text input
    resp = await app.process_text("yes, proceed")
    assert resp.agent_name == "confirmation"
    assert "Confirmed" in resp.content

    conf_res = await conf_task
    assert conf_res.confirmed is True

    await app.shutdown()

