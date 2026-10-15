"""
Execution context and cancellation primitive for managing request lifecycle and barge-in.
"""
import asyncio
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable, Dict, List, Optional
from uuid import uuid4
from pydantic import BaseModel, Field
from poiesis.config import PrivacyMode
from poiesis.core.exceptions import OperationCancelled


class PermissionState(str, Enum):
    GRANTED = "granted"
    PENDING_CONFIRMATION = "pending_confirmation"
    DENIED = "denied"


class CancellationToken:
    """Thread-safe and async-aware cancellation token."""

    def __init__(self) -> None:
        self._is_cancelled: bool = False
        self._event: asyncio.Event = asyncio.Event()
        self._callbacks: List[Callable[[], None]] = []

    @property
    def is_cancelled(self) -> bool:
        """Check if cancellation has been requested."""
        return self._is_cancelled

    def cancel(self) -> None:
        """Trigger cancellation and invoke any registered callbacks immediately."""
        if not self._is_cancelled:
            self._is_cancelled = True
            self._event.set()
            for cb in self._callbacks:
                try:
                    cb()
                except Exception:
                    pass  # Prevent a failing callback from blocking others

    def add_callback(self, callback: Callable[[], None]) -> None:
        """Register a callback to run when cancel() is triggered."""
        if self._is_cancelled:
            callback()
        else:
            self._callbacks.append(callback)

    def raise_if_cancelled(self) -> None:
        """Raise OperationCancelled if the token has been cancelled."""
        if self._is_cancelled:
            raise OperationCancelled("Operation cancelled by user or barge-in.")

    async def wait_cancelled(self) -> None:
        """Asynchronously wait until the token is cancelled."""
        await self._event.wait()


class ExecutionContext(BaseModel):
    """
    Context passed across the entire pipeline for a single interaction turn.
    """
    request_id: str = Field(default_factory=lambda: str(uuid4()))
    session_id: str = Field(default_factory=lambda: str(uuid4()))
    current_agent: str = "manager"
    current_skin: str = "kairo"
    privacy_mode: PrivacyMode = PrivacyMode.BALANCED
    permission_state: PermissionState = PermissionState.GRANTED
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    cancellation_token: CancellationToken = Field(default_factory=CancellationToken)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    llm_calls: int = 0

    def record_tokens(self, prompt: int = 0, completion: int = 0, total: Optional[int] = None) -> None:
        """Accumulate token consumption across operations in this execution turn."""
        self.llm_calls += 1
        self.prompt_tokens += prompt
        self.completion_tokens += completion
        if total is not None and total > 0:
            self.total_tokens += total
        else:
            self.total_tokens += (prompt + completion)

    model_config = {
        "arbitrary_types_allowed": True  # Allows CancellationToken object inside Pydantic
    }
