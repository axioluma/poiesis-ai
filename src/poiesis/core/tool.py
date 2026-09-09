"""
Base classes and schemas for deterministic tools.
"""
from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, Dict, Literal, Optional
from pydantic import BaseModel, Field


class PermissionTier(str, Enum):
    LOW = "low"          # Read operations (execute silently)
    MEDIUM = "medium"    # Non-destructive writes (execute + verbal feedback)
    HIGH = "high"        # Impactful actions (explicit confirmation required)
    CRITICAL = "critical"# Destructive actions (strong GUI/password confirmation)


class UndoAction(BaseModel):
    """Reserved structure for future universal undo support."""
    action_type: str
    target_id: str
    payload: Dict[str, Any] = Field(default_factory=dict)


class ToolResult(BaseModel):
    """Standard result returned by every tool execution."""
    status: Literal["success", "error"]
    data: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    undo_action: Optional[UndoAction] = None


class BaseTool(ABC):
    """Abstract base class for all deterministic execution tools."""
    name: str
    description: str
    agent_type: str
    permission_tier: PermissionTier = PermissionTier.LOW

    @abstractmethod
    async def execute(self, **kwargs: Any) -> ToolResult:
        """Execute the tool deterministically with validated arguments."""
        pass
