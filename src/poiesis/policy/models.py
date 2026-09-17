"""
Data models and permission tier definitions for the Poiesis Policy Layer.
"""
from enum import IntEnum
from typing import Any, Dict, Optional
from pydantic import BaseModel, Field


class PermissionTier(IntEnum):
    """
    Permission tiers based on Action + Scope + Reversibility + Impact.
    PRD Section 16 & 17.
    """
    TIER_1 = 1  # Low Risk: silent execution (read_calendar, list_tasks, get_weather)
    TIER_2 = 2  # Medium Risk: execute + voice feedback (create_task, update_task, single delete)
    TIER_3 = 3  # High Risk: explicit confirmation required (send_email, bulk delete, execute_shell)
    TIER_4 = 4  # Very High Risk: strong confirmation required (clear_database, financial ops)


class PolicyResult(BaseModel):
    """
    Structured outcome of a policy evaluation.
    Never raises an exception for policy denials.
    """
    allowed: bool = Field(description="Whether the request or tool execution is permitted")
    reason: Optional[str] = Field(default=None, description="Explanation if denied or confirmation required")
    modified_args: Optional[Dict[str, Any]] = Field(default=None, description="Sanitized or modified arguments")
    tier: PermissionTier = Field(default=PermissionTier.TIER_1, description="Assigned risk tier")
    requires_confirmation: bool = Field(default=False, description="True if Tier 3/4 requires confirmation")
    confirmation_prompt: Optional[str] = Field(default=None, description="Spoken/UI confirmation message")
    offer_verbal_undo: bool = Field(default=False, description="True if action executes immediately with verbal undo")
