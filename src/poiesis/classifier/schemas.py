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
    GET_VOLUME = "get_volume"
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
    GET_BRIGHTNESS = "get_brightness"
    SET_BRIGHTNESS = "set_brightness"

    # Organizer Domains (Tasks, Calendar, Email)
    GET_CALENDAR = "get_calendar"
    CREATE_EVENT = "create_event"
    UPDATE_EVENT = "update_event"
    DELETE_EVENT = "delete_event"
    FIND_AVAILABILITY = "find_availability"
    SEARCH_EMAIL = "search_email"
    READ_EMAIL = "read_email"
    SEND_EMAIL = "send_email"
    CREATE_TASK = "create_task"
    UPDATE_TASK = "update_task"
    COMPLETE_TASK = "complete_task"
    SET_TIMER = "set_timer"
    CREATE_REMINDER = "create_reminder"
    UPDATE_REMINDER = "update_reminder"
    DELETE_REMINDER = "delete_reminder"
    LIST_REMINDERS = "list_reminders"
    GET_REMINDER = "get_reminder"
    LIST_TASKS = "list_tasks"
    PRIORITIZE_TASK = "prioritize_task"
    DELETE_TASK = "delete_task"
    CREATE_ROUTINE = "create_routine"
    UPDATE_ROUTINE = "update_routine"
    DELETE_ROUTINE = "delete_routine"
    PAUSE_ROUTINE = "pause_routine"
    RESUME_ROUTINE = "resume_routine"
    LIST_ROUTINES = "list_routines"
    GET_ROUTINE = "get_routine"


    # Memory & Persona
    MEMORY_RECALL = "memory_recall"
    SWITCH_AGENT = "switch_agent"
    IDENTITY_CHECK = "identity_check"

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


class AgentChoice(str, Enum):
    """Primary executive agent domain."""
    MANAGER = "MANAGER"       # Dialogue, reasoning, user memory, local OS/system controls
    ORGANIZER = "ORGANIZER"   # Tasks, scheduling, calendar, reminders, habits, email


class CapabilityChoice(str, Enum):
    """Specific agent capability clusters namespaced by owning agent."""
    # Manager capabilities
    MANAGER_CONVERSATION = "MANAGER_CONVERSATION"  # Dialogue, reasoning, general knowledge, greetings
    MANAGER_MEMORY = "MANAGER_MEMORY"              # Remembering or recalling user personal facts & preferences
    MANAGER_SYSTEM = "MANAGER_SYSTEM"              # Hardware settings, volume, brightness, screenshots, apps

    # Organizer capabilities
    ORGANIZER_CALENDAR = "ORGANIZER_CALENDAR"      # Calendar events, appointments, schedule availability
    ORGANIZER_TASK = "ORGANIZER_TASK"              # To-dos, tasks, task list management, prioritization
    ORGANIZER_REMINDER = "ORGANIZER_REMINDER"      # Scheduled reminders, countdown timers, alarms
    ORGANIZER_ROUTINE = "ORGANIZER_ROUTINE"        # Daily habits, recurring routines, workouts
    ORGANIZER_EMAIL = "ORGANIZER_EMAIL"            # Searching, reading, drafting, and sending email


class OperationChoice(str, Enum):
    """Operational action verb executed against the capability."""
    CONVERSE = "CONVERSE"  # Open-ended discussion, answering questions, chatting
    QUERY = "QUERY"        # Reading, listing, checking, searching, or getting status
    CREATE = "CREATE"      # Creating, scheduling, setting, adding, or drafting new items
    UPDATE = "UPDATE"      # Modifying, rescheduling, postponing, editing, or adjusting
    DELETE = "DELETE"      # Deleting, clearing, canceling, removing, or purging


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

    # Namespaced matrix fields (backward-compatible extensions)
    target_agent: Optional[AgentChoice] = Field(default=None, description="Classified primary executive agent domain")
    capability: Optional[CapabilityChoice] = Field(default=None, description="Classified agent capability domain")
    operation: Optional[OperationChoice] = Field(default=None, description="Classified operational verb")
