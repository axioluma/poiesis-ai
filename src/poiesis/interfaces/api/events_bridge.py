"""
Server-Sent Events (SSE) Bridge for Poiesis Event Bus (TASK-040, TASK-040A).
Forwards backend events in real-time to connected desktop GUI clients.
"""
import asyncio
import json
from typing import AsyncIterator, List, Set
from poiesis.core.event_bus import EventBus
from poiesis.core.events import (
    AgentChanged,
    BargeIn,
    ConfirmationReceived,
    ConfirmationRequired,
    Event,
    PrivacyModeChanged,
    SchedulerTriggered,
    SkinChanged,
    SpeechEnded,
    SpeechStarted,
    ToolFinished,
    ToolStarted,
    TranscriptFinal,
    TranscriptPartial,
    TTSFinished,
    TTSStarted,
    MetricsRecorded,
    SystemLog,
)
from poiesis.observability.logging import get_logger

logger = get_logger("api.events_bridge")


class EventSSEBridge:
    """
    Bridges the internal Poiesis EventBus to Server-Sent Events subscribers.
    """

    def __init__(self, event_bus: EventBus) -> None:
        self.event_bus = event_bus
        self._subscribers: Set[asyncio.Queue] = set()
        self._subscribed = False

    def setup_subscriptions(self) -> None:
        """Subscribe to all relevant EventBus events."""
        if self._subscribed:
            return

        event_types: List[type] = [
            TranscriptPartial,
            TranscriptFinal,
            AgentChanged,
            SkinChanged,
            SpeechStarted,
            SpeechEnded,
            BargeIn,
            TTSStarted,
            TTSFinished,
            ToolStarted,
            ToolFinished,
            ConfirmationRequired,
            ConfirmationReceived,
            PrivacyModeChanged,
            SchedulerTriggered,
            MetricsRecorded,
            SystemLog,
        ]

        for et in event_types:
            self.event_bus.subscribe(et, self._on_event)

        self._subscribed = True
        logger.info("SSE Event Bridge subscribed to EventBus events", count=len(event_types))

    async def _on_event(self, event: Event) -> None:
        """Broadcast incoming event to all active subscriber queues."""
        if not self._subscribers:
            return

        event_name = self._resolve_event_name(event)
        try:
            payload = event.model_dump(mode="json")
        except Exception:
            payload = {"event_id": getattr(event, "event_id", ""), "name": type(event).__name__}

        message = {
            "type": event_name,
            "data": payload,
        }

        # Deliver to all active subscriber queues
        for queue in list(self._subscribers):
            try:
                queue.put_nowait(message)
            except asyncio.QueueFull:
                try:
                    queue.get_nowait()
                except Exception:
                    pass
                try:
                    queue.put_nowait(message)
                except Exception:
                    pass
                logger.warning("Subscriber queue full, evicted oldest event", event=event_name)

    def _resolve_event_name(self, event: Event) -> str:
        """Derive standard lower_snake_case event type name."""
        mapping = {
            TranscriptPartial: "transcript_partial",
            TranscriptFinal: "transcript_final",
            AgentChanged: "agent_changed",
            SkinChanged: "skin_changed",
            SpeechStarted: "speech_started",
            SpeechEnded: "speech_ended",
            BargeIn: "barge_in",
            TTSStarted: "tts_started",
            TTSFinished: "tts_finished",
            ToolStarted: "tool_started",
            ToolFinished: "tool_finished",
            ConfirmationRequired: "confirmation_required",
            ConfirmationReceived: "confirmation_received",
            PrivacyModeChanged: "privacy_mode_changed",
            SchedulerTriggered: "scheduler_triggered",
            MetricsRecorded: "metrics_recorded",
            SystemLog: "system_log",
        }
        return mapping.get(type(event), type(event).__name__.lower())

    def close(self) -> None:
        """Signal all active SSE subscriber streams to terminate cleanly on server shutdown."""
        for queue in list(self._subscribers):
            try:
                queue.put_nowait(None)
            except Exception:
                pass

    async def subscribe(self) -> AsyncIterator[str]:
        """
        Yield SSE formatted strings to a connected HTTP client.
        Format:
        event: <type>\ndata: <json>\n\n
        """
        self.setup_subscriptions()
        queue: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._subscribers.add(queue)
        logger.info("New SSE client connected", total_subscribers=len(self._subscribers))

        try:
            # Yield initial connection confirmation event
            init_packet = json.dumps({"status": "connected"})
            yield f"event: connected\ndata: {init_packet}\n\n"

            while True:
                try:
                    # Wait for next event with a 15-second heartbeat timeout
                    item = await asyncio.wait_for(queue.get(), timeout=15.0)
                    if item is None:
                        # Server shutdown sentinel: exit stream cleanly
                        break
                    event_type = item["type"]
                    data_str = json.dumps(item["data"])
                    yield f"event: {event_type}\ndata: {data_str}\n\n"
                except asyncio.TimeoutError:
                    # Heartbeat comment to keep connection alive
                    yield ": ping\n\n"
        except (asyncio.CancelledError, GeneratorExit):
            pass
        finally:
            self._subscribers.discard(queue)
            logger.info("SSE client disconnected", remaining=len(self._subscribers))
