"""
Tests for OfficialLayaAdapter.
"""

import pytest
from unittest.mock import MagicMock

from poiesis.classifier.adapters.official import OfficialLayaAdapter
from poiesis.classifier.config import LayaConfig
from poiesis.classifier.schemas import (
    FillerChoice,
    IntentAction,
    RouteChoice,
    TranscriptStage,
)


@pytest.fixture
def laya_config():
    return LayaConfig(
        enabled=False,
        model_name="convaiinnovations/laya-typed-decisions",
        device="cpu",
    )


@pytest.mark.asyncio
async def test_heuristic_fallback_volume(laya_config):
    adapter = OfficialLayaAdapter(laya_config)
    adapter.agent = None  # Ensure heuristic mode is tested

    decision = await adapter.decide(
        transcript="turn down the volume to 20 percent",
        stage=TranscriptStage.FINAL,
        turn_id="turn_vol_1",
    )

    assert decision.route == RouteChoice.LOCAL_SYSTEM
    assert decision.action == IntentAction.SET_VOLUME
    assert decision.is_safe_direct_execution is True
    assert decision.route_confidence >= 0.90
    assert decision.turn_id == "turn_vol_1"
    assert decision.stage == TranscriptStage.FINAL
    assert decision.filler_action == FillerChoice.NONE


@pytest.mark.asyncio
async def test_heuristic_fallback_cancel(laya_config):
    adapter = OfficialLayaAdapter(laya_config)
    adapter.agent = None

    decision = await adapter.decide(
        transcript="stop please cancel that",
        stage=TranscriptStage.FINAL,
        turn_id="turn_cancel_1",
    )

    assert decision.route == RouteChoice.LOCAL_SYSTEM
    assert decision.action == IntentAction.CANCEL_TURN
    assert decision.is_safe_direct_execution is True


@pytest.mark.asyncio
async def test_heuristic_fallback_email_speculative(laya_config):
    adapter = OfficialLayaAdapter(laya_config)
    adapter.agent = None

    decision = await adapter.decide(
        transcript="search my emails from Sarah",
        stage=TranscriptStage.STABLE,
        turn_id="turn_email_1",
    )

    assert decision.route == RouteChoice.KOOKI_ORGANIZER
    assert decision.action == IntentAction.SEARCH_EMAIL
    assert decision.speculative is True
    assert decision.filler_action == FillerChoice.THINKING_FILLER


@pytest.mark.asyncio
async def test_agent_prediction_mock(laya_config):
    adapter = OfficialLayaAdapter(laya_config)
    mock_agent = MagicMock()
    mock_agent.predict.return_value = {
        "route": {
            "selection": "LOCAL_SYSTEM",
            "probability": 0.96,
            "distribution": {"LOCAL_SYSTEM": 0.96, "KAIRO_FALLBACK": 0.04},
        },
        "action": {
            "selection": "set_volume",
            "probability": 0.94,
        },
        "is_safe_direct": {
            "probability": 0.95,
        },
    }
    adapter.agent = mock_agent

    decision = await adapter.decide(
        transcript="set volume to 50",
        stage=TranscriptStage.FINAL,
        turn_id="turn_mock_1",
    )

    assert decision.route == RouteChoice.LOCAL_SYSTEM
    assert decision.action == IntentAction.SET_VOLUME
    assert decision.is_safe_direct_execution is True
    assert decision.route_confidence == 0.96
    assert decision.action_confidence == 0.94
    assert decision.latency_ms > 0
