"""
Unit tests for Poiesis core interfaces, abstractions, and validation.
"""
import pytest
from poiesis.core.agent import BaseAgent
from poiesis.core.tool import BaseTool, ToolResult, PermissionTier, UndoAction
from poiesis.core.message import Message, Role, ToolCall, Response
from poiesis.core.events import Event
from poiesis.core.exceptions import PoiesisError, ToolError


def test_message_and_response_validation():
    """Verify Message and Response Pydantic models validate correctly."""
    msg = Message(role=Role.USER, content="Schedule meeting tomorrow")
    assert msg.role == Role.USER
    assert msg.content == "Schedule meeting tomorrow"

    resp = Response(content="Meeting scheduled", agent_name="kooki")
    assert resp.agent_name == "kooki"
    assert resp.tool_calls == []


def test_tool_result_undo_action_optional():
    """Verify ToolResult supports optional undo_action without error."""
    # Without undo_action
    res1 = ToolResult(status="success", data={"task_id": "123"})
    assert res1.undo_action is None

    # With undo_action
    undo = UndoAction(action_type="delete_task", target_id="123")
    res2 = ToolResult(status="success", data={"task_id": "123"}, undo_action=undo)
    assert res2.undo_action is not None
    assert res2.undo_action.action_type == "delete_task"


def test_base_tool_abstract_enforcement():
    """Verify subclassing BaseTool without execute() raises TypeError."""
    class IncompleteTool(BaseTool):
        name = "incomplete"
        description = "missing execute"
        agent_type = "organizer"

    with pytest.raises(TypeError):
        IncompleteTool()


def test_base_agent_abstract_enforcement():
    """Verify subclassing BaseAgent without run() raises TypeError."""
    class IncompleteAgent(BaseAgent):
        name = "incomplete_agent"
        agent_type = "manager"

    with pytest.raises(TypeError):
        IncompleteAgent()


@pytest.mark.asyncio
async def test_concrete_tool_execution():
    """Verify a valid concrete tool can be instantiated and executed."""
    class DummyTool(BaseTool):
        name = "dummy"
        description = "Test tool"
        agent_type = "manager"
        permission_tier = PermissionTier.LOW

        async def execute(self, **kwargs):
            return ToolResult(status="success", data={"echo": kwargs.get("val")})

    tool = DummyTool()
    result = await tool.execute(val=42)
    assert result.status == "success"
    assert result.data == {"echo": 42}


def test_event_timestamp_generated():
    """Verify events automatically generate UTC timestamp and UUID."""
    event = Event()
    assert event.event_id is not None
    assert event.timestamp is not None
