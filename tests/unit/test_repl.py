"""
Unit tests for TextREPL interface.
Verifies message processing, debug mode tracing, and response output formatting.
"""
import pytest
from poiesis.core.context import ExecutionContext
from poiesis.core.message import Message, Response, ToolCall
from poiesis.interfaces.repl import TextREPL


@pytest.mark.asyncio
async def test_repl_process_turn_standard():
    """Verify single turn processing with registered mock handler."""
    async def mock_handler(msg: Message, ctx: ExecutionContext) -> Response:
        assert msg.content == "List my meetings"
        assert ctx.request_id is not None
        return Response(content="You have 2 meetings today.", agent_name="kooki")

    repl = TextREPL(handler=mock_handler, debug=False)
    resp = await repl.process_turn("List my meetings")

    assert resp is not None
    assert resp.content == "You have 2 meetings today."
    assert resp.agent_name == "kooki"


@pytest.mark.asyncio
async def test_repl_process_turn_with_debug(capsys):
    """Verify debug mode prints request ID and tool calls."""
    async def mock_handler(msg: Message, ctx: ExecutionContext) -> Response:
        tc = ToolCall(id="c1", name="get_calendar_events", arguments={"day": "today"})
        return Response(content="Calendar loaded.", agent_name="kooki", tool_calls=[tc])

    repl = TextREPL(handler=mock_handler, debug=True)
    await repl.process_turn("Check calendar")

    captured = capsys.readouterr().out
    assert "[DEBUG] Request ID:" in captured
    assert "[DEBUG] Tool Invocation: get_calendar_events" in captured
    assert "Kooki > Calendar loaded." in captured


@pytest.mark.asyncio
async def test_repl_session_id_persists_across_turns():
    """Verify that session_id remains constant across multiple turns while request_id is fresh."""
    captured_sessions = []
    captured_requests = []

    async def mock_handler(msg: Message, ctx: ExecutionContext) -> Response:
        captured_sessions.append(ctx.session_id)
        captured_requests.append(ctx.request_id)
        return Response(content="Turn processed", agent_name="manager")

    repl = TextREPL(handler=mock_handler, debug=False)
    await repl.process_turn("Turn 1")
    await repl.process_turn("Turn 2")
    await repl.process_turn("Turn 3")

    assert len(captured_sessions) == 3
    # Same session across all turns
    assert captured_sessions[0] == captured_sessions[1] == captured_sessions[2]
    # Fresh request_id per turn
    assert len(set(captured_requests)) == 3
