"""
Tests for SafetyPolicyEngine and FastInterruptDetector.
"""

import pytest

from poiesis.classifier.config import LayaConfig
from poiesis.classifier.interrupts import FastInterruptDetector
from poiesis.classifier.policy import SafetyPolicyEngine
from poiesis.classifier.schemas import (
    ClassificationDecision,
    FillerChoice,
    IntentAction,
    RouteChoice,
    TranscriptStage,
)


@pytest.fixture
def config():
    return LayaConfig()


@pytest.fixture
def policy_engine(config):
    return SafetyPolicyEngine(config)


@pytest.fixture
def interrupt_detector():
    return FastInterruptDetector()


def test_fast_interrupt_detector_matches(interrupt_detector):
    assert interrupt_detector.check_interrupt("stop") is True
    assert interrupt_detector.check_interrupt("Stop!") is True
    assert interrupt_detector.check_interrupt("cancel.") is True
    assert interrupt_detector.check_interrupt("never mind") is True
    assert interrupt_detector.check_interrupt("nevermind") is True
    assert interrupt_detector.check_interrupt("be quiet") is True
    assert interrupt_detector.check_interrupt("pause") is True

    # Non-interrupts
    assert interrupt_detector.check_interrupt("what time is it") is False
    assert interrupt_detector.check_interrupt("please stop by the grocery store") is False


def test_policy_engine_can_execute_direct(policy_engine):
    # Safe local system action with high confidence
    safe_decision = ClassificationDecision(
        turn_id="turn_1",
        transcript_revision=0,
        stage=TranscriptStage.FINAL,
        route=RouteChoice.LOCAL_SYSTEM,
        route_confidence=0.96,
        action=IntentAction.SET_VOLUME,
        action_confidence=0.95,
        is_safe_direct_execution=True,
        entropy=0.15,
        filler_action=FillerChoice.NONE,
        speculative=False,
        latency_ms=12.0,
    )
    assert policy_engine.can_execute_direct(safe_decision) is True

    # Mutating action barred even if confident
    mutating_decision = ClassificationDecision(
        turn_id="turn_2",
        transcript_revision=0,
        stage=TranscriptStage.FINAL,
        route=RouteChoice.LOCAL_SYSTEM,
        route_confidence=0.96,
        action=IntentAction.SEND_EMAIL,
        action_confidence=0.95,
        is_safe_direct_execution=True,
        entropy=0.15,
        filler_action=FillerChoice.NONE,
        speculative=False,
        latency_ms=12.0,
    )
    assert policy_engine.can_execute_direct(mutating_decision) is False

    # Low route confidence barred
    low_conf_decision = safe_decision.model_copy(update={"route_confidence": 0.70})
    assert policy_engine.can_execute_direct(low_conf_decision) is False

    # High entropy barred
    high_entropy_decision = safe_decision.model_copy(update={"entropy": 0.95})
    assert policy_engine.can_execute_direct(high_entropy_decision) is False


def test_policy_engine_can_speculate(policy_engine):
    # Speculative read on allowlist
    spec_read = ClassificationDecision(
        turn_id="turn_3",
        transcript_revision=0,
        stage=TranscriptStage.STABLE,
        route=RouteChoice.KOOKI_ORGANIZER,
        route_confidence=0.92,
        action=IntentAction.SEARCH_EMAIL,
        action_confidence=0.93,
        is_safe_direct_execution=True,
        entropy=0.20,
        filler_action=FillerChoice.THINKING_FILLER,
        speculative=True,
        latency_ms=14.0,
    )
    assert policy_engine.can_speculate(spec_read) is True

    # Non-speculative stage barred
    final_stage = spec_read.model_copy(update={"speculative": False})
    assert policy_engine.can_speculate(final_stage) is False

    # Mutating action barred from speculation
    spec_mutating = spec_read.model_copy(update={"action": IntentAction.SEND_EMAIL})
    assert policy_engine.can_speculate(spec_mutating) is False

    # Low action confidence barred
    low_conf_spec = spec_read.model_copy(update={"action_confidence": 0.85})
    assert policy_engine.can_speculate(low_conf_spec) is False
