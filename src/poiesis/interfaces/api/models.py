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
    privacy_mode: str = Field(default="balanced", description="Privacy mode ('privacy' | 'balanced' | 'intelligence')")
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

