"""
Unit Tests for Typed Choice Decision Schemas and Contracts (TASK-4.1).
"""
import pytest
from pydantic import ValidationError

from poiesis.classifier.schemas import (
    ChoiceOptionProbability,
    ClassificationDecision,
    FillerChoice,
    IntentAction,
    RouteChoice,
    TranscriptStage,
)


def test_transcript_stage_enum_members():
    """Verify transcript lifecycle stages."""
    assert TranscriptStage.INTERIM == "interim"
    assert TranscriptStage.STABLE == "stable"
    assert TranscriptStage.FINAL == "final"


def test_route_choice_enum_members():
    """Verify 4 core subsystem routes."""
    assert RouteChoice.LOCAL_SYSTEM == "LOCAL_SYSTEM"
    assert RouteChoice.KOOKI_ORGANIZER == "KOOKI_ORGANIZER"
    assert RouteChoice.MEMORY_RECALL == "MEMORY_RECALL"
    assert RouteChoice.KAIRO_FALLBACK == "KAIRO_FALLBACK"


def test_intent_action_enum_members():
    """Verify actions across local, organizer, and memory domains."""
    assert IntentAction.SET_VOLUME == "set_volume"
    assert IntentAction.GET_CALENDAR == "get_calendar"
    assert IntentAction.CREATE_TASK == "create_task"
    assert IntentAction.SEARCH_EMAIL == "search_email"
    assert IntentAction.MEMORY_RECALL == "memory_recall"
    assert IntentAction.GENERAL == "general"


def test_classification_decision_validation():
    """Verify valid ClassificationDecision instantiation and field constraints."""
    dist = [
        ChoiceOptionProbability(option="LOCAL_SYSTEM", probability=0.92),
        ChoiceOptionProbability(option="KAIRO_FALLBACK", probability=0.08),
    ]

    decision = ClassificationDecision(
        turn_id="turn_test_101",
        transcript_revision=2,
        stage=TranscriptStage.FINAL,
        route=RouteChoice.LOCAL_SYSTEM,
        route_confidence=0.92,
        route_distribution=dist,
        action=IntentAction.SET_VOLUME,
        action_confidence=0.95,
        is_safe_direct_execution=True,
        entropy=0.28,
        filler_action=FillerChoice.NONE,
        speculative=False,
        latency_ms=14.2,
    )

    assert decision.turn_id == "turn_test_101"
    assert decision.stage == TranscriptStage.FINAL
    assert decision.route == RouteChoice.LOCAL_SYSTEM
    assert decision.action == IntentAction.SET_VOLUME
    assert decision.is_safe_direct_execution is True
    assert decision.entropy == 0.28
    assert decision.latency_ms == 14.2


def test_classification_decision_immutability():
    """Verify ClassificationDecision is frozen to prevent pipeline mutation bugs."""
    decision = ClassificationDecision(
        turn_id="turn_immut",
        stage=TranscriptStage.FINAL,
        route=RouteChoice.KAIRO_FALLBACK,
        route_confidence=0.8,
        action=IntentAction.GENERAL,
        action_confidence=0.8,
        entropy=0.5,
        latency_ms=10.0,
    )

    with pytest.raises(ValidationError):
        decision.route = RouteChoice.LOCAL_SYSTEM  # type: ignore[misc]


def test_confidence_range_validation():
    """Verify probability fields strictly enforce [0.0, 1.0] bounds."""
    with pytest.raises(ValidationError):
        ClassificationDecision(
            turn_id="turn_invalid",
            stage=TranscriptStage.FINAL,
            route=RouteChoice.KAIRO_FALLBACK,
            route_confidence=1.5,  # Invalid: > 1.0
            action=IntentAction.GENERAL,
            action_confidence=0.5,
            entropy=0.0,
            latency_ms=1.0,
        )

    with pytest.raises(ValidationError):
        ChoiceOptionProbability(option="TEST", probability=-0.1)  # Invalid: < 0.0
