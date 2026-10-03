"""
Unit tests for ConfirmationManager (TASK-019A & PRD Section 16-17).
Verifies confirmation lifecycle, voice/GUI resolution, timeout handling, and concurrency isolation.
"""
import asyncio
import pytest
from poiesis.core.context import ExecutionContext, PermissionState
from poiesis.core.event_bus import EventBus
from poiesis.core.events import ConfirmationReceived, ConfirmationRequired
from poiesis.policy.confirmation_manager import ConfirmationManager, ConfirmationResult


@pytest.fixture
def event_bus() -> EventBus:
    return EventBus()


@pytest.fixture
def manager(event_bus: EventBus) -> ConfirmationManager:
    return ConfirmationManager(event_bus=event_bus, default_timeout_s=5.0)


@pytest.mark.asyncio
async def test_confirmation_required_event_published(manager: ConfirmationManager, event_bus: EventBus):
    """Verify requesting confirmation publishes a ConfirmationRequired event with action details."""
    captured_events: list[ConfirmationRequired] = []

    async def on_required(event: ConfirmationRequired):
        captured_events.append(event)

    event_bus.subscribe(ConfirmationRequired, on_required)

    ctx = ExecutionContext()

    # Launch request_confirmation in background
    task = asyncio.create_task(
        manager.request_confirmation(
            action="delete_task",
            details={"task_ids": ["1", "2", "3"]},
            context=ctx,
            prompt="Delete 3 tasks?",
        )
    )

    # Allow event loop tick
    await asyncio.sleep(0.01)

    assert len(captured_events) == 1
    event = captured_events[0]
    assert event.action == "delete_task"
    assert event.request_id == ctx.request_id
    assert event.prompt == "Delete 3 tasks?"
    assert event.details == {"task_ids": ["1", "2", "3"]}
    assert event.tier == 3
    assert event.risk_level == "HIGH"
    assert manager.is_waiting(ctx.request_id) is True
    assert ctx.permission_state == PermissionState.PENDING_CONFIRMATION

    # Confirm to finish cleanly
    manager.handle_verdict(ctx.request_id, confirmed=True)
    res = await task
    assert res.confirmed is True
    assert ctx.permission_state == PermissionState.GRANTED
    assert manager.is_waiting(ctx.request_id) is False


@pytest.mark.asyncio
async def test_confirmation_tier_4_critical(manager: ConfirmationManager, event_bus: EventBus):
    """Verify requesting Tier 4 confirmation emits critical risk level and publishes ConfirmationReceived."""
    captured_required: list[ConfirmationRequired] = []
    captured_received: list[ConfirmationReceived] = []

    event_bus.subscribe(ConfirmationRequired, lambda e: captured_required.append(e))
    event_bus.subscribe(ConfirmationReceived, lambda e: captured_received.append(e))

    ctx = ExecutionContext()
    task = asyncio.create_task(
        manager.request_confirmation(
            action="drop_database",
            details={"tier": 4, "database": "production"},
            context=ctx,
            prompt="Drop production database?",
        )
    )

    await asyncio.sleep(0.01)

    assert len(captured_required) == 1
    req = captured_required[0]
    assert req.tier == 4
    assert req.risk_level == "CRITICAL"

    # User confirms
    manager.handle_verdict(ctx.request_id, confirmed=True)
    res = await task

    assert res.confirmed is True
    await asyncio.sleep(0.01)
    assert len(captured_received) == 1
    assert captured_received[0].request_id == ctx.request_id
    assert captured_received[0].confirmed is True


@pytest.mark.asyncio
async def test_voice_confirmation_affirmative_resolves_true(manager: ConfirmationManager):
    """Verify answering 'yes', 'confirm', 'go ahead' resolves confirmed=True."""
    affirmative_inputs = ["yes", "Yes, please", "confirm", "go ahead", "sure", "do it", "yep", "okay"]

    for voice_input in affirmative_inputs:
        ctx = ExecutionContext()
        task = asyncio.create_task(
            manager.request_confirmation(
                action="send_email",
                details={"recipient": "team@work.com"},
                context=ctx,
            )
        )
        await asyncio.sleep(0.01)

        result = manager.handle_input(voice_input, request_id=ctx.request_id)
        assert result is not None
        assert result.confirmed is True

        res = await task
        assert res.confirmed is True
        assert manager.is_waiting(ctx.request_id) is False


@pytest.mark.asyncio
async def test_voice_confirmation_negative_resolves_false(manager: ConfirmationManager):
    """Verify answering 'no', 'cancel', 'stop' resolves confirmed=False."""
    negative_inputs = ["no", "No, stop", "cancel", "don't do that", "abort", "never mind", "nope"]

    for voice_input in negative_inputs:
        ctx = ExecutionContext()
        task = asyncio.create_task(
            manager.request_confirmation(
                action="execute_shell_command",
                details={"command": "rm -rf /"},
                context=ctx,
            )
        )
        await asyncio.sleep(0.01)

        result = manager.handle_input(voice_input, request_id=ctx.request_id)
        assert result is not None
        assert result.confirmed is False

        res = await task
        assert res.confirmed is False
        assert ctx.permission_state == PermissionState.DENIED
        assert manager.is_waiting(ctx.request_id) is False


@pytest.mark.asyncio
async def test_confirmation_timeout_resolves_false():
    """Verify confirmation times out after specified duration and resolves confirmed=False."""
    manager = ConfirmationManager(default_timeout_s=0.05)
    ctx = ExecutionContext()

    res = await manager.request_confirmation(
        action="bulk_delete",
        details={},
        context=ctx,
    )

    assert res.confirmed is False
    assert res.timed_out is True
    assert "timed out" in res.response_text.lower()
    assert ctx.permission_state == PermissionState.DENIED
    assert manager.is_waiting(ctx.request_id) is False


@pytest.mark.asyncio
async def test_concurrent_confirmations_isolated(manager: ConfirmationManager):
    """Verify two concurrent confirmation requests for different request_ids do not interfere."""
    ctx_a = ExecutionContext()
    ctx_b = ExecutionContext()

    task_a = asyncio.create_task(
        manager.request_confirmation(action="delete_task", details={"id": "A"}, context=ctx_a)
    )
    task_b = asyncio.create_task(
        manager.request_confirmation(action="send_email", details={"id": "B"}, context=ctx_b)
    )

    await asyncio.sleep(0.01)

    assert manager.is_waiting(ctx_a.request_id) is True
    assert manager.is_waiting(ctx_b.request_id) is True

    # Confirm B first, Reject A second
    manager.handle_verdict(ctx_b.request_id, confirmed=True, response_text="Email approved.")
    res_b = await task_b
    assert res_b.confirmed is True
    assert res_b.response_text == "Email approved."
    assert manager.is_waiting(ctx_b.request_id) is False
    assert manager.is_waiting(ctx_a.request_id) is True

    manager.handle_verdict(ctx_a.request_id, confirmed=False, response_text="Delete denied.")
    res_a = await task_a
    assert res_a.confirmed is False
    assert res_a.response_text == "Delete denied."
    assert manager.is_waiting(ctx_a.request_id) is False


@pytest.mark.asyncio
async def test_confirmation_via_event_bus(manager: ConfirmationManager, event_bus: EventBus):
    """Verify ConfirmationReceived published to event bus automatically resolves confirmation."""
    ctx = ExecutionContext()
    task = asyncio.create_task(
        manager.request_confirmation(action="send_email", details={}, context=ctx)
    )

    await asyncio.sleep(0.01)

    # Publish external ConfirmationReceived event (e.g. from GUI frontend or WebSocket bridge)
    await event_bus.publish(
        ConfirmationReceived(action="send_email", confirmed=True, request_id=ctx.request_id)
    )

    res = await task
    assert res.confirmed is True
    assert manager.is_waiting(ctx.request_id) is False
