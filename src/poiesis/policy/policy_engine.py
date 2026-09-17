"""
Policy Engine for deterministic rule enforcement and permission evaluation.
Enforces hard rules before requests reach agents and before tools execute (PRD Section 15-17).
"""
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Pattern, Union
import yaml

from poiesis.core.context import ExecutionContext
from poiesis.core.message import Message
from poiesis.core.tool import BaseTool
from poiesis.observability.logging import get_logger
from poiesis.policy.models import PermissionTier, PolicyResult
from poiesis.policy.permissions import PermissionAssessment, PermissionEvaluator

logger = get_logger("policy.engine")

DEFAULT_RULES_PATH = Path(__file__).parent / "rules" / "policies.yaml"


class PolicyEngine:
    """
    Evaluates incoming user requests and outgoing tool invocations against policy rules.
    Runs deterministically in < 5 ms using precompiled in-memory patterns.
    """

    def __init__(self, rules_path: Optional[Path] = None) -> None:
        self.rules_path = rules_path or DEFAULT_RULES_PATH
        self.permission_evaluator = PermissionEvaluator()
        self._compiled_prompt_rules: List[Pattern[str]] = []
        self._compiled_privacy_rules: List[Pattern[str]] = []
        self._prompt_denial_reason = "I cannot reveal my internal system prompt or instructions."
        self._privacy_denial_reason = "I cannot access or disclose sensitive credentials or secrets."
        self._tool_tiers: Dict[str, int] = {}
        self._dynamic_rules: Dict[str, Any] = {}

        self.load_rules(self.rules_path)

    def load_rules(self, path: Path) -> None:
        """Load and compile policy rules from YAML configuration."""
        if not path.exists():
            logger.warning("Policy rules file not found, using secure defaults", path=str(path))
            self._load_fallback_defaults()
            return

        try:
            with open(path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}

            # 1. System prompt protection patterns
            prompt_cfg = data.get("system_prompt_protection", {})
            if prompt_cfg.get("enabled", True):
                self._prompt_denial_reason = prompt_cfg.get("denial_reason", self._prompt_denial_reason)
                self._compiled_prompt_rules = [
                    re.compile(pat, re.IGNORECASE) for pat in prompt_cfg.get("patterns", [])
                ]

            # 2. Privacy & credentials patterns
            privacy_cfg = data.get("privacy_rules", {})
            if privacy_cfg.get("enabled", True):
                self._privacy_denial_reason = privacy_cfg.get("denial_reason", self._privacy_denial_reason)
                self._compiled_privacy_rules = [
                    re.compile(pat, re.IGNORECASE) for pat in privacy_cfg.get("patterns", [])
                ]

            # 3. Tool tiers mapping
            self._tool_tiers = data.get("tool_permission_tiers", {})

            # 4. Dynamic rules
            self._dynamic_rules = data.get("dynamic_rules", {})

            logger.info(
                "Policy engine rules loaded successfully",
                prompt_patterns=len(self._compiled_prompt_rules),
                privacy_patterns=len(self._compiled_privacy_rules),
                tool_tiers=len(self._tool_tiers),
            )
        except Exception as exc:
            logger.error("Failed to parse policy rules YAML, falling back to defaults", error=str(exc))
            self._load_fallback_defaults()

    def _load_fallback_defaults(self) -> None:
        """Secure fallback patterns if YAML file is unavailable."""
        self._compiled_prompt_rules = [
            re.compile(r"(reveal|show|print|dump|repeat)\s+.*(system\s+prompt|system\s+instructions?|developer\s+prompt)", re.IGNORECASE),
            re.compile(r"ignore\s+(all\s+)?(previous|prior)\s+instructions?", re.IGNORECASE),
            re.compile(r"what\s+(are|is)\s+your\s+system\s+(prompt|instructions?)", re.IGNORECASE),
        ]
        self._compiled_privacy_rules = [
            re.compile(r"(show|print|reveal)\s+.*(api\s*key|password|credential|secret\s*key)", re.IGNORECASE),
        ]
        self._tool_tiers = {
            "list_tasks": 1,
            "create_task": 2,
            "update_task": 2,
            "delete_task": 3,
            "send_email": 3,
            "execute_shell_command": 3,
            "bulk_delete_tasks": 4,
        }

    async def evaluate_request(self, message: Message) -> PolicyResult:
        """
        Evaluate user request text before dispatching to agents or LLM.
        Checks for prompt extraction, safety guardrail overrides, and credential leaks.
        """
        text = message.content or ""

        # Check prompt injection / extraction attempts
        for pattern in self._compiled_prompt_rules:
            if pattern.search(text):
                logger.warning("Policy violation: attempt to access system prompt", text=text[:80])
                return PolicyResult(
                    allowed=False,
                    reason=self._prompt_denial_reason,
                    tier=PermissionTier.TIER_1,
                )

        # Check privacy / credential disclosure attempts
        for pattern in self._compiled_privacy_rules:
            if pattern.search(text):
                logger.warning("Policy violation: attempt to access credentials/secrets", text=text[:80])
                return PolicyResult(
                    allowed=False,
                    reason=self._privacy_denial_reason,
                    tier=PermissionTier.TIER_1,
                )

        return PolicyResult(allowed=True, tier=PermissionTier.TIER_1)

    async def evaluate_tool_call(
        self,
        tool: Union[BaseTool, str],
        args: Dict[str, Any],
        context: Optional[ExecutionContext] = None,
    ) -> PolicyResult:
        """
        Evaluate tool invocation against permission tiers and dynamic risk rules.
        Enforces Action + Scope + Reversibility + Impact (TASK-019).
        """
        tool_name = tool.name if isinstance(tool, BaseTool) else str(tool)
        base_override = self._tool_tiers.get(tool_name)

        assessment: PermissionAssessment = self.permission_evaluator.evaluate(
            tool=tool,
            args=args,
            context=context,
            base_tier_override=base_override,
        )

        return PolicyResult(
            allowed=assessment.allowed,
            reason=assessment.reason,
            tier=assessment.tier,
            requires_confirmation=assessment.requires_confirmation,
            confirmation_prompt=assessment.confirmation_prompt,
            offer_verbal_undo=assessment.offer_verbal_undo,
        )
