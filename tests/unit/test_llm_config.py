"""
Tests for LLM multi-tier configuration loading and validation (Task 5.3).
"""

from pathlib import Path
import pytest
from pydantic import ValidationError

from poiesis.llm.config import (
    LLMConfig,
    LLMFallbackConfig,
    LLMTierConfig,
    load_llm_config,
)


def test_llm_config_defaults():
    config = LLMConfig()
    assert config.mode == "local"
    assert config.local.provider_type == "openai_compat"
    assert config.local.base_url == "http://localhost:11434/v1"
    assert config.local.model == "qwen3:4b"
    assert config.fallback.enabled is True
    assert config.fallback.max_local_ttft_ms == 500.0
    assert config.fallback.fallback_to == "byok"


def test_load_llm_config_from_file():
    config_file = Path("config/llm.yaml")
    assert config_file.is_file(), "config/llm.yaml should exist"

    config = load_llm_config(config_file)
    assert config.mode == "local"
    assert config.local.base_url == "http://localhost:11434/v1"
    assert config.local.model == "qwen3:4b"
    assert config.byok is not None
    assert config.byok.model == "gpt-4o-mini"
    assert config.cloud_subscription is not None
    assert config.cloud_subscription.model == "claude-3-5-sonnet"
    assert config.fallback.enabled is True


def test_llm_config_validation():
    # Negative timeout should raise validation error
    with pytest.raises(ValidationError):
        LLMTierConfig(timeout=-10.0)

    # Negative latency budget should raise validation error
    with pytest.raises(ValidationError):
        LLMFallbackConfig(max_local_ttft_ms=-50.0)


def test_load_llm_config_fallback_nonexistent(tmp_path):
    missing_file = tmp_path / "nonexistent.yaml"
    config = load_llm_config(missing_file)
    assert isinstance(config, LLMConfig)
    assert config.mode == "local"
