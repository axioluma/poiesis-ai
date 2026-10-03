"""
Unit tests for Poiesis FastAPI Backend (TASK-040, TASK-040A).
Verifies /status, /message, /events (SSE), /confirmation, and /health endpoints.
"""
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
import pytest
from fastapi.testclient import TestClient

from poiesis.config import Settings
from poiesis.core.context import ExecutionContext
from poiesis.core.events import AgentChanged, SkinChanged, TranscriptFinal
from poiesis.core.message import Message, Response
from poiesis.interfaces.api.server import create_api_app


@pytest.fixture
def mock_app_instance():
    """Mock PoiesisApp instance for API testing."""
    app = MagicMock()
    app.is_running = True
    app.start = AsyncMock()
    app.shutdown = AsyncMock()
    app.settings = Settings(
        ACTIVE_MANAGER_SKIN="kairo",
        ACTIVE_ORGANIZER_SKIN="kooki",
        PRIVACY_MODE="balanced",
    )

    # Manager mock
    app.manager = MagicMock()
    app.manager.current_mode = "manager"

    # Skin manager mock
    skin = MagicMock()
    skin.id = "kairo"
    skin.name = "Kairo"
    app.skin_manager = MagicMock()
    app.skin_manager.get_active_skin.return_value = skin

    # Event bus mock
    from poiesis.core.event_bus import EventBus
    app.event_bus = EventBus()

    # Confirmation manager mock
    app.confirmation_manager = MagicMock()
    app.confirmation_manager.is_waiting.return_value = False
    app.voice_pipeline = None

    # Process text mock
    async def mock_process_text(input_data, context=None):
        return Response(content="I can help with that.", agent_name="kairo")

    app.process_text = AsyncMock(side_effect=mock_process_text)

    # Memory mock
    memory = MagicMock()
    async def mock_get_all_memories(category=None, limit=20):
        mem = MagicMock()
        mem.id = "mem-1"
        mem.content = "Likes dark mode"
        mem.category = MagicMock(value="preference")
        mem.created_at = None
        return [mem]

    memory.get_all_memories = AsyncMock(side_effect=mock_get_all_memories)
    memory.delete_memory = AsyncMock(return_value=True)
    app.memory = memory

    return app


def test_health_check(mock_app_instance):
    """Verify /health endpoint returns 200 ok."""
    fastapi_app = create_api_app(app_instance=mock_app_instance)
    with TestClient(fastapi_app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"


def test_get_status(mock_app_instance):
    """Verify /status endpoint returns agent identity and voice state."""
    fastapi_app = create_api_app(app_instance=mock_app_instance)
    with TestClient(fastapi_app) as client:
        resp = client.get("/status")
        assert resp.status_code == 200
        data = resp.json()
        assert data["agent"] == "manager"
        assert data["skin"] == "kairo"
        assert data["skin_name"] == "Kairo"
        assert data["privacy_mode"] == "balanced"
        assert data["voice_state"] == "idle"


def test_send_message(mock_app_instance):
    """Verify /message endpoint routes text query to PoiesisApp and returns response."""
    fastapi_app = create_api_app(app_instance=mock_app_instance)
    with TestClient(fastapi_app) as client:
        resp = client.post("/message", json={"text": "Hello"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["response"] == "I can help with that."
        assert data["agent"] == "kairo"
        assert "session_id" in data


def test_submit_confirmation(mock_app_instance):
    """Verify /confirmation endpoint passes verdict to confirmation manager."""
    mock_app_instance.confirmation_manager.is_waiting.return_value = True
    fastapi_app = create_api_app(app_instance=mock_app_instance)
    with TestClient(fastapi_app) as client:
        resp = client.post("/confirmation", json={"confirmed": True})
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
        mock_app_instance.confirmation_manager.handle_input.assert_called_with("yes")


def test_memory_endpoints(mock_app_instance):
    """Verify /memory GET and DELETE endpoints."""
    fastapi_app = create_api_app(app_instance=mock_app_instance)
    with TestClient(fastapi_app) as client:
        # GET /memory
        resp_get = client.get("/memory")
        assert resp_get.status_code == 200
        data = resp_get.json()
        assert data["count"] == 1
        assert data["memories"][0]["content"] == "Likes dark mode"

        # DELETE /memory/{id}
        resp_del = client.delete("/memory/mem-1")
        assert resp_del.status_code == 200
        assert resp_del.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_events_sse_bridge(mock_app_instance):
    """Verify EventSSEBridge receives EventBus events and streams SSE packets."""
    fastapi_app = create_api_app(app_instance=mock_app_instance)
    bridge = fastapi_app.state.sse_bridge
    stream = bridge.subscribe()

    # First message is connection confirmation
    first_msg = await anext(stream)
    assert "event: connected" in first_msg

    # Publish an AgentChanged event to EventBus
    await mock_app_instance.event_bus.publish(
        AgentChanged(from_agent="manager", to_agent="organizer", skin_id="kooki")
    )

    # Next message from stream should be agent_changed
    event_msg = await anext(stream)
    assert "event: agent_changed" in event_msg
    assert '"to_agent": "organizer"' in event_msg
    assert '"skin_id": "kooki"' in event_msg


def test_privacy_mode_endpoint(mock_app_instance):
    """Verify POST /privacy updates settings and immediately reflects in /status (TASK-046)."""
    fastapi_app = create_api_app(app_instance=mock_app_instance)
    with TestClient(fastapi_app) as client:
        # Initial status should be balanced
        resp = client.get("/status")
        assert resp.status_code == 200
        assert resp.json()["privacy_mode"] == "balanced"

        # Switch to privacy mode
        resp_post = client.post("/privacy", json={"mode": "privacy"})
        assert resp_post.status_code == 200
        data = resp_post.json()
        assert data["status"] == "ok"
        assert data["privacy_mode"] == "privacy"
        assert "local models" in data["message"].lower()

        # Subsequent GET /status must immediately reflect privacy mode
        resp_after = client.get("/status")
        assert resp_after.status_code == 200
        assert resp_after.json()["privacy_mode"] == "privacy"

        # Switch to intelligence mode
        resp_intel = client.post("/privacy", json={"mode": "intelligence"})
        assert resp_intel.status_code == 200
        assert resp_intel.json()["privacy_mode"] == "intelligence"
        assert client.get("/status").json()["privacy_mode"] == "intelligence"

        # Invalid mode rejected with 400
        resp_invalid = client.post("/privacy", json={"mode": "unknown_mode"})
        assert resp_invalid.status_code == 400
