"""
Unit tests for ExecutionContext and CancellationToken.
"""
import pytest
from poiesis.core.context import ExecutionContext, CancellationToken, PermissionState
from poiesis.core.exceptions import OperationCancelled
from poiesis.config import PrivacyMode


def test_execution_context_creation():
    """Verify context generates unique request_id and default attributes."""
    ctx1 = ExecutionContext()
    ctx2 = ExecutionContext()

    assert ctx1.request_id != ctx2.request_id
    assert ctx1.current_agent == "manager"
    assert ctx1.current_skin == "kairo"
    assert ctx1.permission_state == PermissionState.GRANTED
    assert ctx1.privacy_mode == PrivacyMode.BALANCED
    assert ctx1.cancellation_token is not None
    assert not ctx1.cancellation_token.is_cancelled


def test_cancellation_token_state():
    """Verify cancel() updates is_cancelled and triggers state."""
    token = CancellationToken()
    assert not token.is_cancelled

    token.cancel()
    assert token.is_cancelled


def test_raise_if_cancelled():
    """Verify raise_if_cancelled raises OperationCancelled only when cancelled."""
    token = CancellationToken()
    # Should not raise
    token.raise_if_cancelled()

    token.cancel()
    with pytest.raises(OperationCancelled, match="Operation cancelled"):
        token.raise_if_cancelled()


def test_cancellation_callbacks():
    """Verify registered callbacks fire when token is cancelled."""
    token = CancellationToken()
    fired = []

    def on_cancel():
        fired.append(True)

    token.add_callback(on_cancel)
    assert len(fired) == 0

    token.cancel()
    assert len(fired) == 1


@pytest.mark.asyncio
async def test_streaming_loop_cancellation():
    """Simulate an LLM or TTS streaming loop checking token cancellation."""
    ctx = ExecutionContext()
    chunks_yielded = []

    async def mock_stream():
        for i in range(10):
            ctx.cancellation_token.raise_if_cancelled()
            chunks_yielded.append(i)
            if i == 3:
                # User barges in at chunk 3
                ctx.cancellation_token.cancel()

    with pytest.raises(OperationCancelled):
        await mock_stream()

    # Streaming halted early instead of producing all 10 chunks
    assert chunks_yielded == [0, 1, 2, 3]
