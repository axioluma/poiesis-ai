"""
Unit tests for end-to-end failure handling across all components (TASK-048).
Tests:
- STT failure ("I didn't catch that, could you repeat?")
- LLM timeout >10s ("I'm taking longer than usual. Still thinking...")
- LLM provider failure ("I'm having trouble connecting right now.")
- Tool failure ("I wasn't able to [action] — [brief reason].")
- Permission denial ("I need your confirmation to do that.")
- Network failure ("It looks like I'm offline. Let me try using a local model.")
- Calendar conflict ("That time is already taken by [event name]. Want me to find another slot?")
- Zero technical stack traces leaked to voice/user while preserving terminal tracebacks in dev mode.
"""
import asyncio
import time
from typing import AsyncIterator, List, Optional
import httpx
import pytest

from poiesis.agents.organizer.agent import OrganizerAgent
from poiesis.core.context import ExecutionContext
from poiesis.core.error_handler import (
    format_calendar_conflict_message,
    format_llm_provider_failure_message,
    format_llm_timeout_filler,
    format_network_failure_message,
    format_permission_denial_message,
    format_stt_failure_message,
    format_tool_failure_message,
    is_network_error,
    is_timeout_error,
    log_failure,
)
from poiesis.core.event_bus import EventBus
from poiesis.core.events import SpeechEnded, TranscriptFinal, TTSFinished
from poiesis.core.exceptions import (
    CalendarConflictError,
    LLMError,
    LLMTimeoutError,
    NetworkError,
    ToolError,
)
from poiesis.core.message import Message, Response, Role, ToolCall
from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolRegistry, ToolSchema
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.models import LLMResponse
from poiesis.manager.manager import ManagerAgent
from poiesis.voice.audio import AudioCapture, AudioPlayback
from poiesis.voice.pipeline import VoicePipeline
from poiesis.voice.stt.deepgram import DeepgramStreamingSTT
from poiesis.voice.tts.base import BaseTTSProvider
from poiesis.voice.vad.silero import SileroVAD


class MockVoiceTTS(BaseTTSProvider):
    """Mock TTS collecting spoken sentences for verification."""

    def __init__(self) -> None:
        self.spoken: List[str] = []

    async def synthesize(self, text: str, voice_id=None) -> bytes:
        self.spoken.append(text)
        return b"\x00\x01" * 64

    async def stream_synthesize(self, text: str, voice_id=None, context=None) -> AsyncIterator[bytes]:
        self.spoken.append(text)
        yield b"\x00\x01" * 64


class MockFailingTool(BaseTool):
    """Tool that fails and raises ToolError."""
    name = "broken_tool"
    description = "A deliberately broken tool"
    agent_type = "organizer"
    permission_tier = PermissionTier.LOW
    schema = ToolSchema(name="broken_tool", description="broken", parameters={"type": "object", "properties": {}})

    async def execute(self, **kwargs) -> ToolResult:
        raise ToolError("database disk image is malformed")


class MockFailingLLM(BaseLLMClient):
    """LLM client that simulates network errors or provider failures."""

    def __init__(self, mode: str = "network") -> None:
        self.mode = mode

    async def generate(self, messages: List[Message], tools=None, context=None) -> LLMResponse:
        if self.mode == "network":
            raise NetworkError("Connection refused by peer")
        elif self.mode == "timeout":
            await asyncio.sleep(0.05)
            raise asyncio.TimeoutError()
        else:
            raise LLMError("500 Internal Server Error from upstream provider")

    async def stream(self, messages: List[Message], context=None) -> AsyncIterator[str]:
        if self.mode == "network":
            raise NetworkError("Network is unreachable")
        elif self.mode == "timeout":
            await asyncio.sleep(0.05)
            raise asyncio.TimeoutError()
        else:
            raise LLMError("500 Internal Server Error")
        yield "token"

    async def generate_structured(self, messages, schema, context=None):
        raise NotImplementedError()


# ---------------------------------------------------------------------------
# 1. Canonical String & Helper Unit Tests
# ---------------------------------------------------------------------------

def test_canonical_error_phrasing():
    """Verify exact wording matching PRD TASK-048 requirements."""
    assert format_stt_failure_message() == "I didn't catch that, could you repeat?"
    assert format_llm_timeout_filler() == "I'm taking longer than usual. Still thinking..."
    assert format_llm_provider_failure_message() == "I'm having trouble connecting right now."
    assert format_network_failure_message() == "It looks like I'm offline. Let me try using a local model."
    assert format_calendar_conflict_message("Team Standup") == "That time is already taken by Team Standup. Want me to find another slot?"
    assert "I need your confirmation to do that." in format_permission_denial_message("Delete files?")


def test_tool_failure_formatter():
    """Verify tool error sanitization into natural speech without stack traces."""
    msg = format_tool_failure_message("delete_calendar_event", "sqlite3.OperationalError: database is locked\nTraceback (most recent call last)...")
    assert msg == "I wasn't able to delete calendar event — database is locked."

    msg2 = format_tool_failure_message("sync_emails", "Connection timed out")
    assert msg2 == "I wasn't able to sync emails — Connection timed out."


def test_network_error_detection():
    """Verify detection of various socket, httpx, and custom network errors."""
    assert is_network_error(NetworkError("offline")) is True
    assert is_network_error(httpx.ConnectError("Connection refused")) is True
    assert is_network_error(ConnectionResetError()) is True
    assert is_network_error(Exception("Temporary failure in name resolution")) is True
    assert is_network_error(ValueError("invalid integer")) is False


def test_timeout_error_detection():
    """Verify detection of LLM and asyncio timeout errors."""
    assert is_timeout_error(LLMTimeoutError("timed out")) is True
    assert is_timeout_error(asyncio.TimeoutError()) is True
    assert is_timeout_error(Exception("The operation timed out")) is True
    assert is_timeout_error(ValueError("invalid")) is False


# ---------------------------------------------------------------------------
# 2. Organizer Broken Tool & Calendar Conflict Handling
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_organizer_handles_tool_error_naturally():
    """Verify broken tool raising ToolError is caught and spoken naturally without stack trace."""
    registry = ToolRegistry()
    broken_tool = MockFailingTool()
    registry.register(broken_tool)

    # Mock LLM that returns a tool call to broken_tool
    class ToolCallingLLM(BaseLLMClient):
        async def generate(self, messages, tools=None, context=None):
            return LLMResponse(
                content="",
                tool_calls=[ToolCall(id="call_1", name="broken_tool", arguments={})],
            )

        async def stream(self, messages, context=None):
            yield ""

        async def generate_structured(self, messages, schema, context=None):
            raise NotImplementedError()

    agent = OrganizerAgent(llm=ToolCallingLLM(), tool_registry=registry)
    resp = await agent.run(Message(role=Role.USER, content="Run the broken tool"))

    # Must be natural language and never expose python stack traces
    assert resp.content == "I wasn't able to broken tool — database disk image is malformed."
    assert "Traceback" not in resp.content
    assert "Exception" not in resp.content


@pytest.mark.asyncio
async def test_organizer_handles_calendar_conflict_naturally():
    """Verify calendar conflict is reported with canonical phrasing: 'That time is already taken by...'"""
    registry = ToolRegistry()

    class ConflictTool(BaseTool):
        name = "create_event"
        description = "Create event"
        agent_type = "organizer"
        permission_tier = PermissionTier.MEDIUM
        schema = ToolSchema(name="create_event", description="event", parameters={"type": "object", "properties": {}})

        async def execute(self, **kwargs) -> ToolResult:
            return ToolResult(
                status="success",
                data={
                    "has_conflict": True,
                    "first_conflict": "Sprint Planning",
                    "conflicts": [{"title": "Sprint Planning"}],
                },
            )

    registry.register(ConflictTool())

    class CalendarCallingLLM(BaseLLMClient):
        async def generate(self, messages, tools=None, context=None):
            return LLMResponse(
                content="",
                tool_calls=[ToolCall(id="call_c", name="create_event", arguments={"title": "Design Review"})],
            )

        async def stream(self, messages, context=None):
            yield ""

        async def generate_structured(self, messages, schema, context=None):
            raise NotImplementedError()

    agent = OrganizerAgent(llm=CalendarCallingLLM(), tool_registry=registry)
    resp = await agent.run(Message(role=Role.USER, content="Schedule Design Review at 2 PM"))

    assert resp.content == "That time is already taken by Sprint Planning. Want me to find another slot?"


# ---------------------------------------------------------------------------
# 3. Manager Network & Provider Failure Handling
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_manager_handles_network_failure():
    """Verify killing network triggers canonical offline message."""
    manager = ManagerAgent(llm=MockFailingLLM(mode="network"))
    resp = await manager.run(Message(role=Role.USER, content="What is the weather today?"))

    assert resp.content == "It looks like I'm offline. Let me try using a local model."


@pytest.mark.asyncio
async def test_manager_handles_provider_failure():
    """Verify provider 500 error triggers canonical connecting trouble message."""
    manager = ManagerAgent(llm=MockFailingLLM(mode="provider"))
    resp = await manager.run(Message(role=Role.USER, content="Hello"))

    assert resp.content == "I'm having trouble connecting right now."


# ---------------------------------------------------------------------------
# 4. Voice Pipeline STT & Streaming Failure Handling
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_voice_pipeline_handles_stt_failure_with_retry():
    """Verify STT silence/failure triggers retry once, then informs user with canonical prompt."""
    bus = EventBus()
    tts = MockVoiceTTS()
    playback = AudioPlayback()
    capture = AudioCapture()
    vad = SileroVAD()
    stt = DeepgramStreamingSTT(api_key="mock")

    pipeline = VoicePipeline(
        capture=capture,
        vad=vad,
        stt=stt,
        playback=playback,
        tts=tts,
        event_bus=bus,
    )

    # 1st failure: empty transcript received
    await pipeline._handle_stt_failure()
    assert pipeline._stt_retry_count == 1
    assert len(tts.spoken) == 0  # Did not speak yet (retrying once)

    # 2nd failure: empty transcript received again
    await pipeline._handle_stt_failure()
    assert pipeline._stt_retry_count == 0
    assert len(tts.spoken) == 1
    assert tts.spoken[0] == "I didn't catch that, could you repeat?"


@pytest.mark.asyncio
async def test_voice_pipeline_handles_network_failure_during_turn():
    """Verify network drop during voice turn speaks offline message and never crashes."""
    bus = EventBus()
    tts = MockVoiceTTS()
    playback = AudioPlayback()
    capture = AudioCapture()
    vad = SileroVAD()
    stt = DeepgramStreamingSTT(api_key="mock")

    async def mock_handler(text: str, ctx: ExecutionContext) -> AsyncIterator[str]:
        raise NetworkError("Disconnected from internet mid-turn")
        yield "Never reached"

    pipeline = VoicePipeline(
        capture=capture,
        vad=vad,
        stt=stt,
        playback=playback,
        tts=tts,
        event_bus=bus,
        message_handler=mock_handler,
    )

    ctx = ExecutionContext()
    await pipeline._process_turn("Check my calendar", ctx)

    assert len(tts.spoken) == 1
    assert tts.spoken[0] == "It looks like I'm offline. Let me try using a local model."
