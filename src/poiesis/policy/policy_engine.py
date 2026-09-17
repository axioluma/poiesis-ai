"""
Policy Engine for deterministic rule enforcement and permission evaluation.
Enforces hard rules before requests reach agents and before tools execute (PRD Section 15-17).
"""
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Pattern
import yaml

from poiesis.core.context import ExecutionContext
from poiesis.core.message import Message
from poiesis.observability.logging import get_logger
from poiesis.policy.models import PermissionTier, PolicyResult

logger = get_logger("policy.engine")

DEFAULT_RULES_PATH = Path(__file__).parent / "rules" / "policies.yaml"


class PolicyEngine:
    """
    Evaluates incoming user requests and outgoing tool invocations against policy rules.
    Runs deterministically in < 5 ms using precompiled in-memory patterns.
    """

    def __init__(self, rules_path: Optional[Path] = None) -> None:
        self.rules_path = rules_path or DEFAULT_RULES_PATH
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
        tool_name: str,
        args: Dict[str, Any],
        context: Optional[ExecutionContext] = None,
    ) -> PolicyResult:
        """
        Evaluate tool invocation against permission tiers and dynamic risk rules.
        Enforces Action + Scope + Reversibility + Impact.
        """
        # 1. Dynamic evaluation for task deletion (Single vs Bulk)
        if tool_name == "delete_task":
            return self._evaluate_delete_task(args)

        # 2. Check general dynamic rules with prompt formatting
        if tool_name in self._dynamic_rules:
            rule = self._dynamic_rules[tool_name]
            prompt_template = rule.get("confirmation_prompt")
            prompt = None
            if prompt_template:
                try:
                    prompt = prompt_template.format(**args)
                except Exception:
                    prompt = prompt_template

            tier_val = self._tool_tiers.get(tool_name, 3)
            tier = PermissionTier(tier_val)
            req_confirm = tier >= PermissionTier.TIER_3

            return PolicyResult(
                allowed=not req_confirm,
                tier=tier,
                requires_confirmation=req_confirm,
                confirmation_prompt=prompt,
                reason="Confirmation required for high-risk action" if req_confirm else None,
            )

        # 3. Standard static tier evaluation
        tier_val = self._tool_tiers.get(tool_name, 2)  # default to Tier 2 if unspecified
        try:
            tier = PermissionTier(tier_val)
        except ValueError:
            tier = PermissionTier.TIER_2

        if tier >= PermissionTier.TIER_3:
            return PolicyResult(
                allowed=False,
                tier=tier,
                requires_confirmation=True,
                confirmation_prompt=f"Are you sure you want to perform {tool_name}?",
                reason=f"Action '{tool_name}' requires confirmation (Tier {tier.value})",
            )

        return PolicyResult(
            allowed=True,
            tier=tier,
            requires_confirmation=False,
        )

    def _evaluate_delete_task(self, args: Dict[str, Any]) -> PolicyResult:
        """
        Dynamically distinguish single task deletion from bulk deletion (PRD Section 17).
        - Single delete: Tier 2 (executes immediately with verbal undo offer)
        - Bulk delete: Tier 3 (blocked until user explicitly confirms)
        """
        rule = self._dynamic_rules.get("delete_task", {})
        bulk_indicators = rule.get("bulk_indicators", ["all", "*", "bulk"])

        is_bulk = False
        task_id = args.get("task_id")
        task_ids = args.get("task_ids")
        is_all = args.get("all", False)

        if is_all:
            is_bulk = True
        elif isinstance(task_id, str) and task_id.lower().strip() in bulk_indicators:
            is_bulk = True
        elif isinstance(task_ids, list) and len(task_ids) > 1:
            is_bulk = True
        elif task_id is None and not task_ids:
            # No specific ID provided means intent to clear or delete all
            is_bulk = True

        if is_bulk:
            logger.info("Policy evaluation: bulk delete detected, requiring Tier 3 confirmation", args=args)
            return PolicyResult(
                allowed=False,
                tier=PermissionTier.TIER_3,
                requires_confirmation=True,
                confirmation_prompt=rule.get(
                    "bulk_confirmation_prompt",
                    "This will delete multiple tasks. Are you sure you want to proceed?",
                ),
                reason="Bulk task deletion requires explicit confirmation",
            )

        # Single task deletion
        logger.info("Policy evaluation: single delete detected, executing with verbal undo", task_id=task_id)
        return PolicyResult(
            allowed=True,
            tier=PermissionTier.TIER_2,
            requires_confirmation=False,
            offer_verbal_undo=True,
            reason="Single task deletion executes immediately with verbal undo",
        )
