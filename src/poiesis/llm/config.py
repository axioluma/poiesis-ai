"""
Multi-Tier LLM Configuration (Phase 5).

Loads and validates declarative LLM tiers (Local Ollama, BYOK, Cloud Subscription)
and fallback policies from config/llm.yaml with Pydantic.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Literal, Optional
import yaml
from pydantic import BaseModel, Field


class LLMTierConfig(BaseModel):
    """Configuration for a specific LLM provider tier."""

    provider_type: str = Field(default="openai_compat")
    base_url: str = Field(default="http://localhost:11434/v1")
    model: str = Field(default="qwen3:4b")
    api_key: str = Field(default="ollama")
    timeout: float = Field(default=30.0, gt=0.0)


class LLMFallbackConfig(BaseModel):
    """Fallback policy when local daemon fails or latency exceeds budget."""

    enabled: bool = Field(default=True)
    max_local_ttft_ms: float = Field(default=500.0, gt=0.0)
    fallback_to: Literal["byok", "cloud_subscription", "none"] = Field(default="byok")


class LLMConfig(BaseModel):
    """Top-level LLM configuration schema."""

    mode: Literal["local", "byok", "cloud_subscription", "auto"] = Field(default="local")
    local: LLMTierConfig = Field(default_factory=LLMTierConfig)
    byok: Optional[LLMTierConfig] = None
    cloud_subscription: Optional[LLMTierConfig] = None
    fallback: LLMFallbackConfig = Field(default_factory=LLMFallbackConfig)


def _interpolate_env_vars(raw: str) -> str:
    """Expand ${VAR_NAME} environment variables in raw YAML string."""
    pattern = re.compile(r"\$\{([A-Za-z0-9_]+)\}")

    def replace(match):
        var_name = match.group(1)
        return os.environ.get(var_name, match.group(0))

    return pattern.sub(replace, raw)


def load_llm_config(config_path: Optional[Path] = None) -> LLMConfig:
    """
    Load LLM configuration from config/llm.yaml with environment variable interpolation.
    Falls back to safe defaults if the file does not exist.
    """
    if config_path is None:
        candidates = [
            Path("config/llm.yaml"),
            Path(__file__).parents[3] / "config" / "llm.yaml",
        ]
        for c in candidates:
            if c.is_file():
                config_path = c
                break

    if config_path and config_path.is_file():
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                raw_text = f.read()
                interpolated = _interpolate_env_vars(raw_text)
                data = yaml.safe_load(interpolated) or {}
                llm_data = data.get("llm", data)
                return LLMConfig.model_validate(llm_data)
        except Exception:
            return LLMConfig()

    return LLMConfig()
