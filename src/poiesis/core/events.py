"""
Base and canonical event definitions for the internal event bus.
"""
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from uuid import uuid4
from pydantic import BaseModel, Field


class Event(BaseModel):
    """Base event published to the internal event bus."""
    event_id: str = Field(default_factory=lambda: str(uuid4()))
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    turn_id: Optional[str] = None


# --- Voice & Audio Events ---

class SpeechStarted(Event):
    """Fired by VAD when user speech is first detected."""
    pass


class SpeechEnded(Event):
    """Fired by VAD when user speech stops after silence threshold."""
    pass


class BargeIn(Event):
    """Fired when user interrupts active TTS playback or generation."""
    pass


class TranscriptPartial(Event):
    """Fired when streaming STT receives interim transcript."""
    transcript: str


class TranscriptFinal(Event):
    """Fired when streaming STT finalizes an utterance transcript."""
    transcript: str


class TTSStarted(Event):
    """Fired when speech synthesizer begins audio playback."""
    text: Optional[str] = None


class TTSFinished(Event):
    """Fired when speech synthesizer finishes audio playback."""
    pass


# --- Agent & Routing Events ---

class AgentChanged(Event):
    """Fired when active conversational agent changes (e.g. manager -> organizer)."""
    from_agent: str
    to_agent: str
    skin_id: Optional[str] = None
    skin_name: Optional[str] = None
    voice_id: Optional[str] = None
    accent_color: Optional[str] = None
    avatar_path: Optional[str] = None


class SkinChanged(Event):
    """Fired when active skin is updated or dynamically switched."""
    agent_type: str
    skin_id: str
    name: str
    voice_id: str
    accent_color: str
    avatar_path: Optional[str] = None
    personality_prompt: Optional[str] = None


# --- Tool Execution Events ---

class ToolStarted(Event):
    """Fired when deterministic tool begins execution."""
    tool_name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)


class ToolFinished(Event):
    """Fired when deterministic tool completes execution."""
    tool_name: str
    status: str
    result_data: Dict[str, Any] = Field(default_factory=dict)


# --- Policy & Permission Events ---

class ConfirmationRequired(Event):
    """Fired when an action requires user verbal or GUI confirmation."""
    action: str
    request_id: Optional[str] = None
    prompt: Optional[str] = None
    details: Dict[str, Any] = Field(default_factory=dict)
    tier: Optional[int] = 3
    risk_level: Optional[str] = None


class ConfirmationReceived(Event):
    """Fired when user provides confirmation verdict (yes/no)."""
    action: str
    confirmed: bool
    request_id: Optional[str] = None
    response_text: Optional[str] = None


# --- Scheduler Events ---

class SchedulerTriggered(Event):
    """Fired when a scheduled reminder, routine, or deadline triggers."""
    job_id: str
    job_type: str
    payload: Dict[str, Any] = Field(default_factory=dict)


# --- Privacy Mode Events (TASK-046) ---

class PrivacyModeChanged(Event):
    """Fired when active privacy/intelligence mode is toggled."""
    mode: str
    description: Optional[str] = None


# --- Observability & Performance Events (TASK-047) ---

class MetricsRecorded(Event):
    """Fired when turn performance and latency metrics are finalized."""
    turn_id: str
    session_id: str
    ttfa_ms: Optional[float] = None
    stt_latency_ms: Optional[float] = None
    llm_ttft_ms: Optional[float] = None
    tts_latency_ms: Optional[float] = None
    full_response_ms: Optional[float] = None
    metrics: Dict[str, Any] = Field(default_factory=dict)


# --- Real-Time Activity & Debug Events ---

class SystemLog(Event):
    """Fired to stream live debug and system activity to HUD and diagnostics."""
    level: str = "info"  # "info", "debug", "warning", "error"
    source: str = "system"  # "vad", "stt", "router", "manager", "organizer", "tool", "tts", "policy"
    message: str
    details: Optional[Dict[str, Any]] = None
    timestamp: Optional[str] = None

