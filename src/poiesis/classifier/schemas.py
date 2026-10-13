"""
Typed Choice Decision Schemas and Classification Contracts (TASK-4.1).

Defines:
- TranscriptStage: Lifecycle stage of speech (INTERIM, STABLE, FINAL).
- RouteChoice: Target subsystem (LOCAL_SYSTEM, KOOKI_ORGANIZER, MEMORY_RECALL, KAIRO_FALLBACK).
- IntentAction: Fine-grained user action taxonomy (volume, calendar, email, tasks, memory, general).
- FillerChoice: Dynamic conversational backchannel and thinking cues (NONE, VOCAL_ACK, THINKING_FILLER).
- ChoiceOptionProbability: Calibrated probability for each categorical candidate.
- ClassificationDecision: Validated immutable decision output emitted by Laya and consumed by policy & pipeline.
"""
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class TranscriptStage(str, Enum):
    """Lifecycle stage of audio transcription."""
    INTERIM = "interim"   # Unstable streaming hypothesis; used for early pre-warming
    STABLE = "stable"     # Stable prefix confirmed across revisions; safe for read-only speculation
    FINAL = "final"       # Endpointed utterance; safe for final routing and mutation dispatch


class RouteChoice(str, Enum):
    """Primary execution subsystem destination."""
    LOCAL_SYSTEM = "LOCAL_SYSTEM"       # Hardware, audio volume, pause, resume, cancel, status
    KOOKI_ORGANIZER = "KOOKI_ORGANIZER" # Calendar, tasks, email, reminders, alarms, timers
    MEMORY_RECALL = "MEMORY_RECALL"     # Direct semantic memory recall, user facts
    KAIRO_FALLBACK = "KAIRO_FALLBACK"   # Complex reasoning, multi-step coordination, open chat


class IntentAction(str, Enum):
    """Fine-grained operational action classification."""
    # Local System (Hardware & Playback)
    SET_VOLUME = "set_volume"
    MUTE_AUDIO = "mute_audio"
    PAUSE_PLAYBACK = "pause_playback"
    RESUME_PLAYBACK = "resume_playback"
    STOP_PLAYBACK = "stop_playback"
    CANCEL_TURN = "cancel_turn"
    SYSTEM_STATUS = "system_status"
    OPEN_APP= "open_app"
    CLOSE_APP= "close_app"
    TAKE_SCREENSHOT = "take_screenshot"
    SET_BRIGHTNESS = "set_brightness"

    # Organizer Domains (Tasks, Calendar, Email)
    GET_CALENDAR = "get_calendar"
    SEARCH_EMAIL = "search_email"
    READ_EMAIL = "read_email"
    CREATE_EVENT = "create_event"
    SEND_EMAIL = "send_email"
    CREATE_TASK = "create_task"
    UPDATE_TASK = "update_task"
    COMPLETE_TASK = "complete_task"
    SET_TIMER = "set_timer"
    LIST_TASKS = "list_tasks"
    PRIORITIZE_TASK = "prioritize_task"
    DELETE_TASK = "delete_task"
    FIND_AVAILABILITY = "find_availability"


    # Memory
    MEMORY_RECALL = "memory_recall"

    # Fallback / General
    GENERAL = "general"


class FillerChoice(str, Enum):
    """Conversational vocal filler style driven by latency expectation."""
    NONE = "NONE"                       # Fast-path (<500ms); speak immediately without filler
    VOCAL_ACK = "VOCAL_ACK"             # Instant conversational acknowledgement ("Mm-hmm", "Right")
    THINKING_FILLER = "THINKING_FILLER" # Domain-aware thinking cue ("Checking your calendar...", "Searching inbox...")


class ChoiceOptionProbability(BaseModel):
    """Probability score for an individual candidate choice."""
    model_config = ConfigDict(frozen=True)

    option: str = Field(description="Name of the candidate choice")
    probability: float = Field(ge=0.0, le=1.0, description="Calibrated confidence probability [0.0, 1.0]")


class ClassificationDecision(BaseModel):
    """
    Standardized, validated decision structure returned by Laya System 1 classification.
    Fully typed and immutable to guarantee pipeline invariant safety.
    """
    model_config = ConfigDict(frozen=True)

    turn_id: str = Field(description="Unique session turn identifier")
    transcript_revision: int = Field(default=0, ge=0, description="Incremental revision of the streaming transcript")
    stage: TranscriptStage = Field(description="Transcript lifecycle stage")
    route: RouteChoice = Field(description="Subsystem destination")
    route_confidence: float = Field(ge=0.0, le=1.0, description="Confidence of the chosen route")
    route_distribution: List[ChoiceOptionProbability] = Field(
        default_factory=list, description="Complete probability distribution across all route candidates"
    )
    action: IntentAction = Field(description="Specific intent action classified")
    action_confidence: float = Field(ge=0.0, le=1.0, description="Confidence of the classified action")
    is_safe_direct_execution: bool = Field(
        default=False, description="Whether the action is proven read-only/idempotent with zero external side effects"
    )
    entropy: float = Field(ge=0.0, description="Shannon entropy across route distribution (uncertainty metric)")
    filler_action: FillerChoice = Field(default=FillerChoice.NONE, description="Vocal filler strategy")
    speculative: bool = Field(default=False, description="Whether decision was derived on a speculative stable prefix")
    latency_ms: float = Field(ge=0.0, description="Inference turnaround latency in milliseconds")
