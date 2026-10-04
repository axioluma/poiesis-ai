"""
End-to-End Voice-to-Task-Creation Integration Test (TASK-050).
Verifies the complete vertical stack operating in concert:
Audio/VAD -> STT Transcript -> EventBus -> VoicePipeline -> PoiesisApp.stream_voice_turn
-> Policy Layer -> ManagerAgent (Kairo) -> OrganizerAgent (Kooki) -> create_task tool
-> SQLite persistence -> Streaming response -> Sentence chunking -> TTS synthesis -> Speaker playback.
"""
import asyncio
from pathlib import Path
from typing import Any, AsyncIterator, List, Optional
import pytest

from poiesis.app import PoiesisApp
from poiesis.config import Settings
from poiesis.core.context import ExecutionContext
from poiesis.core.events import TranscriptFinal, TTSFinished, TTSStarted
from poiesis.core.message import Message, Role, ToolCall
from poiesis.database.connection import Database
from poiesis.database.models import TaskStatus
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.models import LLMResponse, TokenUsage
from poiesis.voice.pipeline import VoicePipeline
from poiesis.voice.stt.deepgram import DeepgramStreamingSTT
from poiesis.voice.vad.silero import SileroVAD
from tests.integration.conftest import MockAudioCapture, MockAudioPlayback, MockIntegrationTTS


class VoiceToTaskLLM(BaseLLMClient):
    """
    Coordinates mock responses across the full stack:
    1. Manager receives user utterance and calls delegate_to_organizer.
    2. Organizer receives instruction and calls create_task.
    3. Organizer synthesizes conversational voice confirmation.
    """

    async def generate(
        self,
        messages: List[Message],
        tools: Optional[List[Any]] = None,
        context: Optional[ExecutionContext] = None,
    ) -> LLMResponse:
        user_msgs = [m for m in messages if m.role == Role.USER]
        user_text = " ".join((m.content or "").lower() for m in user_msgs)
        tool_names = [t.name for t in (tools or [])]

        # Manager delegation step
        if "delegate_to_organizer" in tool_names:
            return LLMResponse(
                content="I will have Kooki create that task for you.",
                tool_calls=[
                    ToolCall(
                        id="call_del_voice",
                        name="delegate_to_organizer",
                        arguments={"instruction": user_msgs[-1].content if user_msgs else ""},
                    )
                ],
            )

        # Organizer task creation step
        if any(m.role == Role.TOOL for m in messages):
            return LLMResponse(
                content="I've created your task to finalize the release notes for Friday.",
                usage=TokenUsage(prompt_tokens=30, completion_tokens=15, total_tokens=45),
            )

        return LLMResponse(
            content="Creating task now.",
            tool_calls=[
                ToolCall(
                    id="call_create_relnotes",
                    name="create_task",
                    arguments={
                        "title": "Finalize the release notes",
                        "priority": "high",
                        "due_at": "Friday",
                    },
                )
            ],
        )

    async def stream(
        self,
        messages: List[Message],
        context: Optional[ExecutionContext] = None,
    ) -> AsyncIterator[str]:
        tokens = ["I've created ", "your task to finalize ", "the release notes ", "for Friday."]
        for t in tokens:
            yield t

    async def generate_structured(self, messages: List[Message], schema: Any, context: Optional[ExecutionContext] = None) -> Any:
        return schema()


@pytest.mark.asyncio
async def test_full_voice_to_task_creation_end_to_end(tmp_path: Path):
    """
    Criterion: A full voice-to-task-creation flow is tested end-to-end in the integration suite.
    Uses mocked providers with no real external API calls.
    """
    db_path = tmp_path / "voice_e2e.db"
    chroma_path = tmp_path / "chroma_e2e"
    chroma_path.mkdir(parents=True, exist_ok=True)

    app_settings = Settings(
        SQLITE_PATH=db_path,
        CHROMA_PATH=chroma_path,
        _env_file=None,
    )

    app = PoiesisApp(app_settings=app_settings)

    # Inject mock LLM and mock TTS
    mock_llm = VoiceToTaskLLM()
    mock_tts = MockIntegrationTTS()
    mock_playback = MockAudioPlayback()
    mock_capture = MockAudioCapture()

    # Boot app runtime with voice disabled initially to wire mock audio components
    await app.start(enable_voice=False)
    app.llm = mock_llm
    app.tts = mock_tts

    vad = SileroVAD(event_bus=app.event_bus)
    stt = DeepgramStreamingSTT(event_bus=app.event_bus, api_key="test-key")

    # Construct and attach VoicePipeline with mocked audio hardware
    pipeline = VoicePipeline(
        capture=mock_capture,
        vad=vad,
        stt=stt,
        playback=mock_playback,
        tts=mock_tts,
        llm=mock_llm,
        event_bus=app.event_bus,
        message_handler=app.stream_voice_turn,
        skin_manager=app.skin_manager,
    )
    app.voice_pipeline = pipeline

    # Track voice events across event bus
    started_events: List[TTSStarted] = []
    finished_events: List[TTSFinished] = []
    app.event_bus.subscribe(TTSStarted, lambda e: started_events.append(e))
    app.event_bus.subscribe(TTSFinished, lambda e: finished_events.append(e))

    try:
        # 1. Simulate voice transcription event arriving from STT
        speech_transcript = "Create a task to finalize the release notes by Friday"
        await app.event_bus.publish(TranscriptFinal(transcript=speech_transcript))

        # 2. Allow event bus, agent delegation, tool execution, and voice synthesis to process
        await asyncio.sleep(0.3)

        # 3. VERIFY PERSISTENCE: Task must exist in SQLite database
        async with app.db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT id, title, priority, status FROM tasks WHERE title = 'Finalize the release notes';"
            )
            task_row = await cursor.fetchone()

        assert task_row is not None, "Task was not created in SQLite database through voice pipeline!"
        t_id, t_title, t_priority, t_status = task_row
        assert t_title == "Finalize the release notes"
        assert t_priority == "high"
        assert t_status == TaskStatus.TODO.value

        # 4. VERIFY VOICE OUTPUT: TTS was called with spoken confirmation
        assert len(mock_tts.synthesized_chunks) > 0, "No speech was synthesized for the user!"
        full_speech = " ".join(mock_tts.synthesized_chunks)
        assert "release notes" in full_speech.lower()

        # 5. VERIFY AUDIO PLAYBACK: Audio frames were dispatched to speaker
        assert len(mock_playback.played_frames) > 0, "Audio frames were not played through speaker!"

    finally:
        await app.shutdown()
