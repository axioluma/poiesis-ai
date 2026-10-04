"""
Pytest configuration and shared fixtures for Poiesis integration tests.
Provides isolated SQLite test databases, ChromaDB stores, mock LLM/TTS providers,
and mock voice hardware streams so integration tests run deterministically in CI without external dependencies.
"""
import asyncio
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List, Optional
import pytest
import pytest_asyncio

from poiesis.config import Settings
from poiesis.core.context import ExecutionContext
from poiesis.core.event_bus import EventBus
from poiesis.core.message import Message, ToolCall
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.migrations import run_migrations
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.models import LLMResponse, TokenUsage
from poiesis.memory.service import MemoryService
from poiesis.memory.vector.chroma import ChromaVectorStore
from poiesis.voice.audio import AudioCapture, AudioPlayback
from poiesis.voice.tts.base import BaseTTSProvider


class MockIntegrationTTS(BaseTTSProvider):
    """Mock TTS provider recording synthesized sentences for assertion verification."""

    def __init__(self) -> None:
        self.synthesized_chunks: List[str] = []
        self.synthesized_audio_frames: List[bytes] = []

    async def synthesize(self, text: str, voice_id: Optional[str] = None) -> bytes:
        self.synthesized_chunks.append(text)
        frame = b"\x01\x02" * 128
        self.synthesized_audio_frames.append(frame)
        return frame

    async def stream_synthesize(
        self,
        text: str,
        voice_id: Optional[str] = None,
        context: Optional[ExecutionContext] = None,
    ) -> AsyncIterator[bytes]:
        self.synthesized_chunks.append(text)
        frame = b"\x01\x02" * 128
        self.synthesized_audio_frames.append(frame)
        yield frame


class MockIntegrationLLM(BaseLLMClient):
    """
    Configurable mock LLM for integration testing.
    Can be configured to return canned text responses, tool calls, or sequential responses.
    """

    def __init__(
        self,
        default_content: str = "Integration response",
        tool_calls: Optional[List[ToolCall]] = None,
        sequential_responses: Optional[List[LLMResponse]] = None,
    ) -> None:
        self.default_content = default_content
        self.tool_calls = tool_calls or []
        self.sequential_responses = list(sequential_responses or [])
        self.history: List[List[Message]] = []
        self.received_tools: Optional[List[ToolSchema]] = None

    async def generate(
        self,
        messages: List[Message],
        tools: Optional[List[ToolSchema]] = None,
        context: Optional[ExecutionContext] = None,
    ) -> LLMResponse:
        self.history.append(messages)
        self.received_tools = tools
        if self.sequential_responses:
            return self.sequential_responses.pop(0)
        return LLMResponse(
            content=self.default_content,
            tool_calls=list(self.tool_calls),
            usage=TokenUsage(prompt_tokens=10, completion_tokens=10, total_tokens=20),
        )

    async def stream(
        self,
        messages: List[Message],
        context: Optional[ExecutionContext] = None,
    ) -> AsyncIterator[str]:
        self.history.append(messages)
        # Yield words
        words = self.default_content.split(" ")
        for i, word in enumerate(words):
            yield word + (" " if i < len(words) - 1 else "")

    async def generate_structured(
        self,
        messages: List[Message],
        schema: Any,
        context: Optional[ExecutionContext] = None,
    ) -> Any:
        return schema()


class MockAudioPlayback(AudioPlayback):
    """In-memory mock audio playback avoiding ALSA/PulseAudio hardware calls."""

    def __init__(self) -> None:
        super().__init__()
        self.played_frames: List[bytes] = []
        self._mock_playing: bool = False

    @property
    def is_playing_audio(self) -> bool:
        return self._mock_playing

    @is_playing_audio.setter
    def is_playing_audio(self, val: bool) -> None:
        self._mock_playing = val

    async def start(self) -> None:
        self._mock_playing = True

    async def write(self, audio_data: bytes) -> None:
        self.played_frames.append(audio_data)

    def stop(self) -> None:
        super().stop()
        self._mock_playing = False

    def reset(self) -> None:
        super().reset()
        self._mock_playing = False

    async def play_stream(self, frame_stream: AsyncIterator[bytes], context: Optional[ExecutionContext] = None) -> None:
        self._mock_playing = True
        try:
            async for frame in frame_stream:
                if self._stop_requested or (context and context.cancellation_token.is_cancelled):
                    break
                self.played_frames.append(frame)
                await asyncio.sleep(0.002)
        finally:
            self._mock_playing = False


class MockAudioCapture(AudioCapture):
    """In-memory mock audio capture avoiding physical microphone devices."""

    def __init__(self) -> None:
        super().__init__()
        self.is_capturing = False

    async def start(self) -> None:
        self.is_capturing = True

    async def stop(self) -> None:
        self.is_capturing = False

    async def stream(self) -> AsyncIterator[bytes]:
        while self.is_capturing:
            yield b"\x00" * 320
            await asyncio.sleep(0.02)


@pytest_asyncio.fixture
async def integration_db(tmp_path: Path):
    """Provide a real SQLite database with all migrations applied."""
    db_file = tmp_path / "integration_test.db"
    run_migrations(db_file)
    db = Database(db_file)
    await db.connect()
    try:
        yield db
    finally:
        await db.disconnect()


@pytest_asyncio.fixture
async def integration_memory(integration_db: Database, tmp_path: Path):
    """Provide a MemoryService instance with local Chroma vector store."""
    chroma_dir = tmp_path / "chroma"
    chroma_dir.mkdir(parents=True, exist_ok=True)
    vector_store = ChromaVectorStore(persist_directory=chroma_dir)
    service = MemoryService(db=integration_db, vector_store=vector_store)
    return service
