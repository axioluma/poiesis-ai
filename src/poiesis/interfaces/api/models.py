"""
Pydantic Request and Response Models for Poiesis FastAPI Backend (TASK-040, TASK-040A).
"""
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class StatusResponse(BaseModel):
    """System and voice state response for the HUD client."""
    agent: str = Field(description="Currently active agent capability ('manager' | 'organizer')")
    skin: str = Field(description="Active skin identifier (e.g. 'kairo', 'kooki')")
    skin_name: str = Field(default="Kairo", description="Display name of the active skin")
    voice_state: str = Field(
        default="idle",
        description="Current voice pipeline state ('idle' | 'listening' | 'processing' | 'speaking' | 'waiting_for_confirmation')",
    )
    privacy_mode: str = Field(default="privacy", description="Privacy mode ('privacy' | 'balanced' | 'intelligence')")
    llm_provider: str = Field(default="local", description="Active LLM provider ('local' | 'cloudflare')")
    session_id: str = Field(description="Active conversation session ID")
    avatar_path: Optional[str] = Field(default=None, description="Path or asset URI for avatar image")
    accent_color: Optional[str] = Field(default=None, description="Hex or CSS accent color")


class MessageRequest(BaseModel):
    """Text query input from GUI client."""
    text: str = Field(description="The user input text message")
    session_id: Optional[str] = Field(default=None, description="Optional conversation session ID")


class MessageResponse(BaseModel):
    """Agent response to a user text message."""
    response: str = Field(description="Conversational response text")
    agent: str = Field(description="Name or skin of the agent that produced the response")
    session_id: str = Field(description="Conversation session ID")


class ConfirmationRequest(BaseModel):
    """User decision for pending confirmation dialog."""
    request_id: Optional[str] = Field(default=None, description="Confirmation request ID")
    confirmed: bool = Field(description="True if confirmed, False if rejected")


class ConfirmationResponse(BaseModel):
    """Result of confirmation dispatch."""
    status: str = Field(default="ok", description="Status code ('ok' | 'ignored')")
    message: Optional[str] = Field(default=None, description="Optional informational message")


class MemoryItem(BaseModel):
    """Individual memory record for GUI display."""
    id: str
    content: str
    category: str
    created_at: str


class MemoryListResponse(BaseModel):
    """List of retrieved memory records."""
    memories: List[MemoryItem] = Field(default_factory=list)
    count: int = 0


class PrivacyModeRequest(BaseModel):
    """Request to update active privacy mode (TASK-046)."""
    mode: str = Field(description="Target mode ('privacy' | 'balanced' | 'intelligence')")


class PrivacyModeResponse(BaseModel):
    """Response after updating privacy mode."""
    status: str = Field(default="ok", description="Status code ('ok' | 'error')")
    privacy_mode: str = Field(description="Active privacy mode after update")
    message: Optional[str] = Field(default=None, description="Tradeoff explanation and confirmation message")


class ModeRequest(BaseModel):
    """Request to directly switch specialist agent mode."""
    mode: str = Field(description="Target specialist mode: 'organizer' or 'manager'")


class TaskItem(BaseModel):
    """Individual task item for GUI display."""
    id: str
    title: str
    description: Optional[str] = None
    status: str = "todo"
    priority: str = "medium"
    due_at: Optional[str] = None
    completed_at: Optional[str] = None
    created_at: str


class TaskListResponse(BaseModel):
    """Response containing list of tasks."""
    tasks: List[TaskItem] = Field(default_factory=list)
    count: int = 0


class CalendarItem(BaseModel):
    """Individual calendar event for GUI display."""
    id: str
    title: str
    description: Optional[str] = None
    start_at: str
    end_at: str
    location: Optional[str] = None
    is_all_day: bool = False
    created_at: str


class CalendarListResponse(BaseModel):
    """Response containing list of calendar events."""
    events: List[CalendarItem] = Field(default_factory=list)
    count: int = 0


class ReminderItem(BaseModel):
    """Individual reminder item for GUI display."""
    id: str
    title: str
    remind_at: str
    is_recurring: bool = False
    recurrence_rule: Optional[str] = None
    is_done: bool = False
    created_at: str


class ReminderListResponse(BaseModel):
    """Response containing list of reminders."""
    reminders: List[ReminderItem] = Field(default_factory=list)
    count: int = 0


class AudioDeviceItem(BaseModel):
    """Audio hardware device item."""
    index: int
    name: str
    type: str  # "input" | "output"
    channels: int
    is_default: bool = False


class AudioDevicesResponse(BaseModel):
    """Enumeration of available input and output audio hardware."""
    input_devices: List[AudioDeviceItem] = Field(default_factory=list)
    output_devices: List[AudioDeviceItem] = Field(default_factory=list)
    default_input: Optional[int] = None
    default_output: Optional[int] = None


class SelectDeviceRequest(BaseModel):
    """Request to configure preferred input/output audio devices."""
    input_device_index: Optional[int] = None
    output_device_index: Optional[int] = None


class SetupStatusResponse(BaseModel):
    """First-run onboarding status and model availability."""
    first_run_completed: bool = False
    models_ready: bool = False
    models: Dict[str, bool] = Field(default_factory=dict)
    active_manager: str = "kairo"
    active_organizer: str = "kooki"
    llm_provider: str = "local"
    llm_ready: bool = False
    local_llm_available: bool = False
    local_llm_model: str = "qwen2.5:1.5b"
    local_llm_models: List[str] = Field(default_factory=list)


class SetupCompleteRequest(BaseModel):
    """Request payload to finalize first-run onboarding setup."""
    input_device_index: Optional[int] = None
    output_device_index: Optional[int] = None
    privacy_mode: Optional[str] = "balanced"
    active_manager_skin: Optional[str] = "kairo"
    active_organizer_skin: Optional[str] = "kooki"


class ModelInfoItem(BaseModel):
    """Status record for an individual voice, intent, or intelligence model."""
    name: str
    category: str  # "vad" | "stt" | "tts" | "router" | "llm"
    provider: str
    is_installed: bool
    is_active: bool
    size_mb: float = 0.0
    description: str = ""


class ModelsStatusResponse(BaseModel):
    """Full inventory of supported and installed voice/routing models."""
    models: List[ModelInfoItem] = Field(default_factory=list)
    total_installed_mb: float = 0.0
    active_stt: str = "moonshine"
    active_tts: str = "kokoro"
    active_router: str = "laya"
    active_llm: str = "qwen2.5:1.5b"


class LLMConfigRequest(BaseModel):
    """Request to update active LLM engine (Local vs Cloud API Key)."""
    provider: str = Field(description="Target LLM provider ('local' | 'cloudflare' | 'openrouter')")
    model: Optional[str] = Field(default=None, description="Optional model identifier")
    cloudflare_account_id: Optional[str] = Field(default=None, description="Cloudflare Account ID")
    cloudflare_api_token: Optional[str] = Field(default=None, description="Cloudflare API Token")
    openrouter_api_key: Optional[str] = Field(default=None, description="OpenRouter API Key")
    openrouter_model: Optional[str] = Field(default=None, description="OpenRouter Model Identifier")
    local_url: Optional[str] = Field(default=None, description="Local Ollama endpoint URL")


class LLMConfigResponse(BaseModel):
    """Response after updating LLM engine."""
    status: str = Field(default="ok")
    provider: str
    model: str
    message: str


class CpuTelemetry(BaseModel):
    percent: float = Field(description="Total CPU usage percentage (0-100)")
    cores: int = Field(description="Total logical cores available")
    freq_mhz: float = Field(description="Current average CPU clock speed in MHz")


class GpuTelemetry(BaseModel):
    available: bool = Field(description="Whether a dedicated GPU is detected")
    name: str = Field(description="GPU hardware model name")
    util_percent: float = Field(description="GPU core compute utilization percentage")
    vram_used_mb: float = Field(description="Allocated VRAM in megabytes")
    vram_total_mb: float = Field(description="Total onboard VRAM in megabytes")
    vram_percent: float = Field(description="VRAM utilization percentage")
    temp_c: Optional[float] = Field(default=None, description="GPU temperature in degrees Celsius")


class MemoryTelemetry(BaseModel):
    used_bytes: int = Field(description="Used RAM in bytes")
    total_bytes: int = Field(description="Total system RAM in bytes")
    percent: float = Field(description="Memory usage percentage")
    used_gb: float = Field(description="Used RAM in gigabytes")
    total_gb: float = Field(description="Total system RAM in gigabytes")


class NetworkTelemetry(BaseModel):
    rx_bytes_per_sec: float = Field(description="Instantaneous download rate in bytes/sec")
    tx_bytes_per_sec: float = Field(description="Instantaneous upload rate in bytes/sec")
    total_rx_bytes: int = Field(description="Cumulative bytes received across interfaces")
    total_tx_bytes: int = Field(description="Cumulative bytes transmitted across interfaces")


class SystemTelemetryResponse(BaseModel):
    """Real-time hardware status metrics for the Cyberpunk HUD."""
    timestamp: float = Field(description="Unix timestamp of the metric snapshot")
    cpu: CpuTelemetry
    memory: MemoryTelemetry
    gpu: GpuTelemetry
    network: NetworkTelemetry





