"""
Laya Typed Decision Engine Configuration and Policy Definitions.

Loads and validates declarative thresholds, device configurations,
and safety policies from config/laya.yaml with Pydantic.
"""

from pathlib import Path
from typing import List, Literal, Optional
import yaml
from pydantic import BaseModel, Field


class LayaThresholds(BaseModel):
    """Confidence thresholds for routing, intent actions, and speculation."""

    route_confidence_min: float = Field(default=0.85, ge=0.0, le=1.0)
    action_confidence_min: float = Field(default=0.88, ge=0.0, le=1.0)
    direct_execute_confidence_min: float = Field(default=0.92, ge=0.0, le=1.0)
    speculative_execution_min: float = Field(default=0.90, ge=0.0, le=1.0)
    max_decision_entropy: float = Field(default=0.80, ge=0.0)


class LayaPolicy(BaseModel):
    """Safety execution policies (Invariants #6, #7, #18, #19)."""

    mutating_actions: List[str] = Field(
        default_factory=lambda: [
            "send_email",
            "create_event",
            "delete_task",
            "create_task",
            "complete_task",
        ]
    )
    allow_speculative_reads: List[str] = Field(
        default_factory=lambda: [
            "search_email",
            "read_email",
            "get_calendar",
            "system_status",
            "memory_recall",
            "get_volume",
            "get_brightness",
        ]
    )


class LayaConfig(BaseModel):
    """Top-level Laya configuration schema."""

    enabled: bool = Field(default=False)
    model_name: str = Field(default="convaiinnovations/laya-typed-decisions")
    device: Literal["cuda", "cpu", "auto"] = Field(default="cuda")
    thresholds: LayaThresholds = Field(default_factory=LayaThresholds)
    latency_budget_ms: float = Field(default=35.0, gt=0.0)
    policy: LayaPolicy = Field(default_factory=LayaPolicy)


def load_laya_config(config_path: Optional[Path] = None) -> LayaConfig:
    """
    Load Laya configuration from yaml file.
    Falls back to defaults if file does not exist.
    """
    if config_path is None:
        candidates = [
            Path("config/laya.yaml"),
            Path(__file__).parents[3] / "config" / "laya.yaml",
        ]
        for c in candidates:
            if c.is_file():
                config_path = c
                break

    if config_path and config_path.is_file():
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
                laya_data = data.get("laya", data)
                return LayaConfig.model_validate(laya_data)
        except Exception:
            return LayaConfig()

    return LayaConfig()
