"""
Skin Data Model (TASK-039).
Encapsulates agent visual identity, personality prompt, and TTS voice mapping.
"""
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field, model_validator


class Skin(BaseModel):
    """
    Representation of an agent skin / persona.
    Separates voice and personality prompts from core agent capabilities and tools.
    """
    id: str = Field(description="Unique skin selector key (e.g. 'kairo', 'kooki')")
    name: str = Field(description="Human-readable display name (e.g. 'Kairo', 'Kooki')")
    agent_type: str = Field(description="Target agent capability ('manager' | 'organizer')")
    voice_id: str = Field(description="Deepgram voice identifier (e.g. 'aura-asteria-en')")
    personality_prompt: str = Field(description="Persona and conversational tone prepended to agent prompt")
    avatar_path: Optional[str] = Field(default=None, description="Path or asset URI for HUD avatar image")
    accent_color: str = Field(default="#4A9EFF", description="Hex color for HUD identity styling")
    is_active: bool = Field(default=True, description="Whether this skin is active/enabled")

    @model_validator(mode="before")
    @classmethod
    def handle_db_aliases(cls, values: Any) -> Any:
        """Allow seamless loading from SQLite skins table which uses 'personality_description'."""
        if isinstance(values, dict):
            if "personality_prompt" not in values and "personality_description" in values:
                values["personality_prompt"] = values["personality_description"]
            elif "personality_description" not in values and "personality_prompt" in values:
                values["personality_description"] = values["personality_prompt"]
        return values

    @property
    def personality_description(self) -> str:
        """Alias for backward compatibility with database models."""
        return self.personality_prompt

    def to_record(self) -> Dict[str, Any]:
        """Convert skin to SQLite table row representation."""
        return {
            "id": self.id,
            "name": self.name,
            "agent_type": self.agent_type,
            "voice_id": self.voice_id,
            "personality_description": self.personality_prompt,
            "accent_color": self.accent_color,
            "avatar_path": self.avatar_path,
            "is_active": 1 if self.is_active else 0,
        }

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> "Skin":
        """Construct a Skin instance from a database row dictionary."""
        return cls(
            id=row["id"],
            name=row["name"],
            agent_type=row["agent_type"],
            voice_id=row["voice_id"],
            personality_prompt=row.get("personality_description") or row.get("personality_prompt", ""),
            accent_color=row.get("accent_color", "#4A9EFF"),
            avatar_path=row.get("avatar_path"),
            is_active=bool(row.get("is_active", 1)),
        )
