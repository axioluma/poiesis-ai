"""
Stateful Confirmation Manager for Tier 3 and Tier 4 actions (TASK-019A & PRD Section 16-17).
Manages confirmation lifecycle across voice responses, GUI events, and timeouts.
"""
import asyncio
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Set
from pydantic import BaseModel, Field

from poiesis.core.context import ExecutionContext, PermissionState
from poiesis.core.event_bus import EventBus
from poiesis.core.events import ConfirmationReceived, ConfirmationRequired
from poiesis.observability.logging import get_logger

logger = get_logger("policy.confirmation")

DEFAULT_CONFIRMATION_TIMEOUT_S = 30.0


class ConfirmationResult(BaseModel):
    """Result of an interactive confirmation request."""
    confirmed: bool = Field(description="True if the user confirmed, False if rejected or timed out")
    response_text: str = Field(description="Explanation or transcription of user response")
    timed_out: bool = Field(default=False, description="True if confirmation expired due to timeout")


@dataclass
class _PendingConfirmation:
    """Internal state for an in-flight confirmation."""
    request_id: str
    action: str
    details: Dict[str, Any]
    prompt: Optional[str]
    future: asyncio.Future[ConfirmationResult]
    context: ExecutionContext
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class ConfirmationManager:
    """
    Stateful manager for user confirmation lifecycle.
    Prevents race conditions, manages timeouts, and decouples voice/GUI confirmations.
    """

    AFFIRMATIVE_PATTERN = re.compile(
        r"\b(yes|yep|yeah|confirm|go\s*ahead|do\s*it|sure|proceed|please\s*do|ok|okay|yes\s*please)\b",
        re.IGNORECASE,
    )
    NEGATIVE_PATTERN = re.compile(
        r"\b(no|cancel|stop|don'?t|abort|never\s*mind|nope|deny|reject)\b",
        re.IGNORECASE,
    )

    def __init__(
        self,
        event_bus: Optional[EventBus] = None,
        default_timeout_s: float = DEFAULT_CONFIRMATION_TIMEOUT_S,
    ) -> None:
        self.event_bus = event_bus
        self.default_timeout_s = default_timeout_s
        self._pending: Dict[str, _PendingConfirmation] = {}

        if self.event_bus:
            self.event_bus.subscribe(ConfirmationReceived, self._on_confirmation_received)

    async def _on_confirmation_received(self, event: ConfirmationReceived) -> None:
        """Handle confirmation verdict published to the event bus (e.g. from GUI or API)."""
        target_id = event.request_id
        if not target_id:
            # If no request_id specified, resolve the oldest pending confirmation matching the action
            for req_id, pending in list(self._pending.items()):
                if pending.action == event.action:
                    target_id = req_id
                    break

        if target_id and target_id in self._pending:
            self.handle_verdict(
                request_id=target_id,
                confirmed=event.confirmed,
                response_text=event.response_text or ("Confirmed." if event.confirmed else "Cancelled."),
            )

    def is_waiting(self, request_id: Optional[str] = None) -> bool:
        """Check if a confirmation is currently pending."""
        if request_id is not None:
            return request_id in self._pending
        return len(self._pending) > 0

    def get_pending_actions(self) -> Dict[str, str]:
        """Return a mapping of request_id -> action for all active confirmations."""
        return {req_id: p.action for req_id, p in self._pending.items()}

    async def request_confirmation(
        self,
        action: str,
        details: Dict[str, Any],
        context: ExecutionContext,
        prompt: Optional[str] = None,
        timeout_s: Optional[float] = None,
    ) -> ConfirmationResult:
        """
        Request user confirmation for an impactful action (Tier 3 / Tier 4).
        Blocks until confirmed, rejected, timed out, or cancelled.
        """
        req_id = context.request_id
        timeout = timeout_s if timeout_s is not None else self.default_timeout_s

        # 1. Update context permission state
        context.permission_state = PermissionState.PENDING_CONFIRMATION

        # 2. Setup internal future
        loop = asyncio.get_running_loop()
        future: asyncio.Future[ConfirmationResult] = loop.create_future()
        pending = _PendingConfirmation(
            request_id=req_id,
            action=action,
            details=details,
            prompt=prompt,
            future=future,
            context=context,
        )
        self._pending[req_id] = pending

        tier = details.get("tier", 3) if isinstance(details, dict) else 3
        risk_level = (
            details.get("risk_level", "HIGH" if tier == 3 else "CRITICAL")
            if isinstance(details, dict)
            else "HIGH"
        )

        # 3. Publish ConfirmationRequired event
        if self.event_bus:
            await self.event_bus.publish(
                ConfirmationRequired(
                    action=action,
                    request_id=req_id,
                    prompt=prompt,
                    details=details,
                    tier=tier,
                    risk_level=risk_level,
                )
            )

        logger.info(
            "Waiting for confirmation",
            action=action,
            request_id=req_id,
            timeout_s=timeout,
        )

        # 4. Wait for resolution, timeout, or cancellation
        try:
            # Check if already cancelled
            if context.cancellation_token.is_cancelled:
                result = ConfirmationResult(confirmed=False, response_text="Operation cancelled.")
            else:
                # Wait with timeout
                result = await asyncio.wait_for(future, timeout=timeout)

        except asyncio.TimeoutError:
            logger.warning("Confirmation timed out", action=action, request_id=req_id)
            result = ConfirmationResult(
                confirmed=False,
                response_text="Confirmation timed out.",
                timed_out=True,
            )
        except asyncio.CancelledError:
            logger.info("Confirmation waiting task cancelled", request_id=req_id)
            result = ConfirmationResult(confirmed=False, response_text="Operation cancelled.")
        finally:
            # 5. Clean up pending state
            self._pending.pop(req_id, None)
            context.permission_state = (
                PermissionState.GRANTED if result.confirmed else PermissionState.DENIED
            )
            if self.event_bus:
                await self.event_bus.publish(
                    ConfirmationReceived(
                        action=action,
                        request_id=req_id,
                        confirmed=result.confirmed,
                        response_text=result.response_text,
                    )
                )

        return result

    def handle_verdict(
        self,
        request_id: str,
        confirmed: bool,
        response_text: Optional[str] = None,
    ) -> bool:
        """
        Directly resolve a pending confirmation (e.g. from GUI button or REST API).
        Returns True if resolved, False if request_id was not pending.
        """
        pending = self._pending.get(request_id)
        if not pending or pending.future.done():
            return False

        resp = response_text or ("Confirmed." if confirmed else "Cancelled.")
        result = ConfirmationResult(confirmed=confirmed, response_text=resp)
        pending.future.set_result(result)
        logger.info("Confirmation resolved", request_id=request_id, confirmed=confirmed)
        return True

    def handle_input(
        self,
        text: str,
        request_id: Optional[str] = None,
    ) -> Optional[ConfirmationResult]:
        """
        Parse user voice or text input against affirmative/negative patterns.
        If request_id is omitted, resolves the most recent pending confirmation.
        """
        if not self._pending:
            return None

        # Resolve target request
        target_id = request_id
        if not target_id:
            # Use most recently created pending request
            target_id = list(self._pending.keys())[-1]

        pending = self._pending.get(target_id)
        if not pending or pending.future.done():
            return None

        clean_text = text.strip()

        # Check affirmative
        if self.AFFIRMATIVE_PATTERN.search(clean_text):
            result = ConfirmationResult(confirmed=True, response_text=clean_text)
            pending.future.set_result(result)
            logger.info("User confirmed action via speech/text", action=pending.action, text=clean_text)
            return result

        # Check negative
        if self.NEGATIVE_PATTERN.search(clean_text):
            result = ConfirmationResult(confirmed=False, response_text=clean_text)
            pending.future.set_result(result)
            logger.info("User rejected action via speech/text", action=pending.action, text=clean_text)
            return result

        return None
