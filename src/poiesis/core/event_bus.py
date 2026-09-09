"""
Asynchronous publish/subscribe event bus for decoupling application components.
"""
import asyncio
import inspect
import logging
from typing import Any, Callable, Dict, List, Type, TypeVar
from poiesis.core.events import Event

logger = logging.getLogger(__name__)

E = TypeVar("E", bound=Event)
Handler = Callable[[Any], Any]


class EventBus:
    """Thread-safe and async-aware publish/subscribe event bus."""

    def __init__(self) -> None:
        # Maps event class types to list of subscribed callback handlers
        self._subscribers: Dict[Type[Event], List[Handler]] = {}

    def subscribe(self, event_type: Type[E], handler: Handler) -> None:
        """
        Subscribe a callable handler to a specific event type.
        
        Args:
            event_type: The class of Event to listen for.
            handler: An async or sync callable that accepts the event as argument.
        """
        if event_type not in self._subscribers:
            self._subscribers[event_type] = []

        if handler not in self._subscribers[event_type]:
            self._subscribers[event_type].append(handler)

    def unsubscribe(self, event_type: Type[E], handler: Handler) -> None:
        """
        Unsubscribe a callable handler from an event type.
        """
        if event_type in self._subscribers and handler in self._subscribers[event_type]:
            self._subscribers[event_type].remove(handler)
            if not self._subscribers[event_type]:
                del self._subscribers[event_type]

    async def publish(self, event: Event) -> None:
        """
        Publish an event to all registered subscribers concurrently.
        
        Fault-tolerant: An unhandled exception in one subscriber handler
        will not crash the bus or block other subscribers.
        """
        event_type = type(event)
        handlers = self._subscribers.get(event_type, []).copy()

        if not handlers:
            return

        tasks = []
        for handler in handlers:
            tasks.append(self._invoke_handler(handler, event))

        # Run all handlers concurrently
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _invoke_handler(self, handler: Handler, event: Event) -> None:
        """Invoke a single handler safely, handling both async and sync callables."""
        try:
            if inspect.iscoroutinefunction(handler):
                await handler(event)
            else:
                handler(event)
        except Exception as exc:
            logger.error(
                "Error executing event handler %s for event %s: %s",
                getattr(handler, "__name__", str(handler)),
                type(event).__name__,
                exc,
                exc_info=True,
            )

    def clear(self) -> None:
        """Clear all registered event subscribers (primarily for testing)."""
        self._subscribers.clear()
