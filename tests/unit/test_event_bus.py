"""
Unit tests for EventBus and canonical events.
"""
import pytest
from poiesis.core.event_bus import EventBus
from poiesis.core.events import (
    AgentChanged,
    BargeIn,
    ConfirmationReceived,
    SpeechStarted,
    ToolFinished,
    TranscriptFinal,
)


@pytest.mark.asyncio
async def test_publish_and_subscribe_async():
    """Verify async subscriber receives published event."""
    bus = EventBus()
    received_events = []

    async def handle_speech(event: SpeechStarted):
        received_events.append(event)

    bus.subscribe(SpeechStarted, handle_speech)
    await bus.publish(SpeechStarted())

    assert len(received_events) == 1
    assert isinstance(received_events[0], SpeechStarted)


@pytest.mark.asyncio
async def test_publish_and_subscribe_sync():
    """Verify synchronous subscriber receives published event safely."""
    bus = EventBus()
    received = []

    def handle_barge_in(event: BargeIn):
        received.append(event)

    bus.subscribe(BargeIn, handle_barge_in)
    await bus.publish(BargeIn())

    assert len(received) == 1
    assert isinstance(received[0], BargeIn)


@pytest.mark.asyncio
async def test_event_type_filtering():
    """Verify handlers only receive the specific event types they subscribed to."""
    bus = EventBus()
    transcript_events = []
    agent_events = []

    async def on_transcript(event: TranscriptFinal):
        transcript_events.append(event)

    async def on_agent(event: AgentChanged):
        agent_events.append(event)

    bus.subscribe(TranscriptFinal, on_transcript)
    bus.subscribe(AgentChanged, on_agent)

    # Publish only TranscriptFinal
    await bus.publish(TranscriptFinal(transcript="Create task"))

    assert len(transcript_events) == 1
    assert transcript_events[0].transcript == "Create task"
    assert len(agent_events) == 0  # AgentChanged listener was not triggered


@pytest.mark.asyncio
async def test_fault_tolerant_handler_failure():
    """Verify an exception in one handler does not crash the bus or block others."""
    bus = EventBus()
    successful_calls = []

    async def faulty_handler(event: ToolFinished):
        raise RuntimeError("Handler failure!")

    async def healthy_handler(event: ToolFinished):
        successful_calls.append(event.tool_name)

    bus.subscribe(ToolFinished, faulty_handler)
    bus.subscribe(ToolFinished, healthy_handler)

    # Publishing should complete cleanly despite faulty_handler raising an error
    await bus.publish(ToolFinished(tool_name="create_task", status="success"))

    assert successful_calls == ["create_task"]


@pytest.mark.asyncio
async def test_unsubscribe():
    """Verify unsubscribing stops a handler from receiving future events."""
    bus = EventBus()
    received = []

    async def on_confirmation(event: ConfirmationReceived):
        received.append(event.confirmed)

    bus.subscribe(ConfirmationReceived, on_confirmation)
    await bus.publish(ConfirmationReceived(action="send_email", confirmed=True))
    assert received == [True]

    # Unsubscribe
    bus.unsubscribe(ConfirmationReceived, on_confirmation)
    await bus.publish(ConfirmationReceived(action="send_email", confirmed=False))

    # Should not have received the second event
    assert received == [True]
