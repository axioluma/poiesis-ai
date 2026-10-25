"""
Turn ID and Cancellation Manager for the Voice Pipeline (TASK-7.1).
Coordinates multi-stage async lifecycle, pipeline events, and instant barge-in cancellation.
"""
import asyncio
from typing import Dict, Optional
import uuid

from poiesis.observability.logging import get_logger

logger = get_logger("voice.turn")


class TurnCancellationManager:
    """
    Manages turn IDs and deterministic cancellation tokens across the voice loop.
    Enables instant cancellation of LLM generation, tool execution, and TTS playback
    when the user interrupts (barge-in).
    """

    def __init__(self, max_history: int = 100) -> None:
        self._current_turn_id: Optional[str] = None
        self._tokens: Dict[str, asyncio.Event] = {}
        self._max_history = max_history

    @property
    def current_turn_id(self) -> Optional[str]:
        """Return the ID of the currently active turn, if any."""
        return self._current_turn_id

    def new_turn(self) -> str:
        """
        Generate a fresh turn ID, register its cancellation token,
        and update current active turn.
        """
        turn_id = str(uuid.uuid4())
        self._current_turn_id = turn_id
        self._tokens[turn_id] = asyncio.Event()

        # Prune old turn tokens if collection exceeds max_history
        if len(self._tokens) > self._max_history:
            oldest_keys = list(self._tokens.keys())[:-self._max_history]
            for old_id in oldest_keys:
                self._tokens.pop(old_id, None)

        logger.debug("New voice turn registered", turn_id=turn_id)
        return turn_id

    def cancel_turn(self, turn_id: Optional[str] = None) -> Optional[str]:
        """
        Set the cancellation event for the specified turn (or current turn if None).
        Returns the cancelled turn ID, or None if no active token found.
        """
        target_id = turn_id or self._current_turn_id
        if target_id and target_id in self._tokens:
            self._tokens[target_id].set()
            logger.info("Voice turn cancelled", turn_id=target_id)
            return target_id
        return None

    def is_cancelled(self, turn_id: Optional[str] = None) -> bool:
        """
        Check whether the given turn ID (or active current turn) has been cancelled.
        Returns True if cancelled, False otherwise.
        """
        target_id = turn_id or self._current_turn_id
        if not target_id:
            return False
        token = self._tokens.get(target_id)
        return token.is_set() if token is not None else False

    def get_cancellation_event(self, turn_id: Optional[str] = None) -> asyncio.Event:
        """
        Retrieve the asyncio.Event cancellation token for a given turn ID.
        Creates a new event if the turn ID is not registered.
        """
        target_id = turn_id or self._current_turn_id
        if not target_id:
            # Fallback unset event
            return asyncio.Event()
        if target_id not in self._tokens:
            self._tokens[target_id] = asyncio.Event()
        return self._tokens[target_id]

    def clear(self) -> None:
        """Reset all turn tokens and clear current turn."""
        self._tokens.clear()
        self._current_turn_id = None
