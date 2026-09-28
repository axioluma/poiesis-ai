"""
Unit tests for TextREPL interface.
Verifies message processing, debug mode tracing, and response output formatting.
"""
import asyncio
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
        ctx.record_tokens(prompt=120, completion=30)
        tc = ToolCall(id="c1", name="get_calendar_events", arguments={"day": "today"})
        return Response(content="Calendar loaded.", agent_name="kooki", tool_calls=[tc])

    repl = TextREPL(handler=mock_handler, debug=True)
    resp = await repl.process_turn("Check calendar")

    captured = capsys.readouterr().out
    assert "[DEBUG] Request ID:" in captured
    assert "[DEBUG] Tool Invocation: get_calendar_events" in captured
    assert "[DEBUG] Time Taken:" in captured
    assert "[DEBUG] Tokens: 150 total (Prompt: 120, Completion: 30)" in captured
    assert "Kooki > Calendar loaded." in captured
    assert resp.metadata["total_tokens"] == 150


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


@pytest.mark.asyncio
async def test_repl_interactive_confirmation(monkeypatch):
    """Verify TextREPL prompts user on ConfirmationRequired and resolves verdict."""
    from poiesis.core.event_bus import EventBus
    from poiesis.core.events import ConfirmationRequired
    from poiesis.policy.confirmation_manager import ConfirmationManager

    event_bus = EventBus()
    confirmation_manager = ConfirmationManager(event_bus=event_bus)

    repl = TextREPL(
        handler=None,
        event_bus=event_bus,
        confirmation_manager=confirmation_manager,
    )

    # Simulate user entering 'y' to confirm
    monkeypatch.setattr("builtins.input", lambda prompt="": "y")

    # Simulate requesting confirmation
    ctx = ExecutionContext()
    event_bus.subscribe(ConfirmationRequired, repl._on_confirmation_required)

    conf_task = asyncio.create_task(
        confirmation_manager.request_confirmation(
            action="delete_task",
            details={"title": "Buy groceries"},
            context=ctx,
            prompt="Are you sure you want to delete task 'Buy groceries'?",
            timeout_s=2.0,
        )
    )

    res = await conf_task
    assert res.confirmed is True
    assert "Confirmed" in res.response_text


@pytest.mark.asyncio
async def test_repl_interactive_confirmation_rejected(monkeypatch):
    """Verify TextREPL handles rejection when user types 'n'."""
    from poiesis.core.event_bus import EventBus
    from poiesis.core.events import ConfirmationRequired
    from poiesis.policy.confirmation_manager import ConfirmationManager

    event_bus = EventBus()
    confirmation_manager = ConfirmationManager(event_bus=event_bus)

    repl = TextREPL(
        handler=None,
        event_bus=event_bus,
        confirmation_manager=confirmation_manager,
    )

    # Simulate user entering 'n' to reject
    monkeypatch.setattr("builtins.input", lambda prompt="": "n")

    ctx = ExecutionContext()
    event_bus.subscribe(ConfirmationRequired, repl._on_confirmation_required)

    conf_task = asyncio.create_task(
        confirmation_manager.request_confirmation(
            action="delete_task",
            details={"title": "Buy groceries"},
            context=ctx,
            prompt="Are you sure you want to delete task 'Buy groceries'?",
            timeout_s=2.0,
        )
    )

    res = await conf_task
    assert res.confirmed is False
