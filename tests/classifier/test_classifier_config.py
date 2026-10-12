"""
Tests for Laya configuration loading, validation, and thresholds.
"""

from pathlib import Path
import pytest
from pydantic import ValidationError

from poiesis.classifier.config import (
    LayaConfig,
    LayaThresholds,
    LayaPolicy,
    load_laya_config,
)


def test_laya_config_defaults():
    config = LayaConfig()
    assert config.enabled is False
    assert config.model_name == "convaiinnovations/laya-typed-decisions"
    assert config.device == "cuda"
    assert config.thresholds.route_confidence_min == 0.85
    assert config.thresholds.action_confidence_min == 0.88
    assert config.thresholds.direct_execute_confidence_min == 0.92
    assert config.thresholds.speculative_execution_min == 0.90
    assert config.thresholds.max_decision_entropy == 0.80
    assert config.latency_budget_ms == 35.0
    assert "send_email" in config.policy.mutating_actions
    assert "search_email" in config.policy.allow_speculative_reads


def test_load_laya_config_from_file():
    config_file = Path("config/laya.yaml")
    assert config_file.is_file(), "config/laya.yaml should exist"

    config = load_laya_config(config_file)
    assert config.model_name == "convaiinnovations/laya-typed-decisions"
    assert config.thresholds.route_confidence_min == 0.35
    assert config.thresholds.action_confidence_min == 0.35
    assert len(config.policy.mutating_actions) == 5
    assert len(config.policy.allow_speculative_reads) == 5


def test_laya_config_threshold_validation():
    # Valid bounds 0.0 <= x <= 1.0
    with pytest.raises(ValidationError):
        LayaThresholds(route_confidence_min=1.5)

    with pytest.raises(ValidationError):
        LayaThresholds(action_confidence_min=-0.1)

    with pytest.raises(ValidationError):
        LayaConfig(latency_budget_ms=-5.0)


def test_load_laya_config_nonexistent_fallback(tmp_path):
    missing_file = tmp_path / "nonexistent.yaml"
    config = load_laya_config(missing_file)
    assert isinstance(config, LayaConfig)
    assert config.enabled is False
