"""
Safety Policy Engine.

Enforces Invariants #6, #7, #18, #19:
Authorizes execution deterministically based on thresholds and policy rules.
Mutating actions are never executed directly or speculatively.
"""

from __future__ import annotations

from poiesis.classifier.config import LayaConfig
from poiesis.classifier.schemas import ClassificationDecision, RouteChoice


class SafetyPolicyEngine:
    """
    Enforces deterministic safety gating for Laya decisions.
    Direct execution and speculative reads require explicit threshold clearance
    and policy whitelist verification.
    """

    def __init__(self, config: LayaConfig):
        self.config = config

    def can_execute_direct(self, decision: ClassificationDecision) -> bool:
        """
        Check if decision qualifies for direct execution without LLM reasoning.
        Must meet route confidence, action confidence, entropy ceiling,
        must NOT be mutating, and must be verified safe.
        """
        if decision.route_confidence < self.config.thresholds.route_confidence_min:
            return False
        if decision.action_confidence < self.config.thresholds.action_confidence_min:
            return False
        if decision.entropy > self.config.thresholds.max_decision_entropy:
            return False

        # Mutating actions are strictly barred from direct execution (Invariant #7)
        if decision.action.value in self.config.policy.mutating_actions:
            return False

        # Only local system or pre-approved read actions can execute direct
        is_system = (decision.route == RouteChoice.LOCAL_SYSTEM) or (
            decision.capability is not None and getattr(decision.capability, "value", str(decision.capability)) == "MANAGER_SYSTEM"
        )
        return is_system and decision.is_safe_direct_execution

    def can_speculate(self, decision: ClassificationDecision) -> bool:
        """
        Check if decision qualifies for speculative read execution.
        Must be speculative stage, meet speculation threshold, and be on allowlist.
        """
        if not decision.speculative:
            return False
        if decision.action_confidence < self.config.thresholds.speculative_execution_min:
            return False
        return decision.action.value in self.config.policy.allow_speculative_reads
