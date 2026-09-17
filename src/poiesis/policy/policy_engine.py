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
from poiesis.policy.privacy import PrivacyEvaluator
from poiesis.policy.safety import SafetyEvaluator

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
        self.safety_evaluator: SafetyEvaluator = SafetyEvaluator()
        self.privacy_evaluator: PrivacyEvaluator = PrivacyEvaluator()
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
            prompt_rules = None
            prompt_denial = "I cannot reveal my internal system prompt, developer instructions, or architectural secrets."
            if prompt_cfg.get("enabled", True):
                prompt_denial = prompt_cfg.get("denial_reason", prompt_denial)
                if prompt_cfg.get("patterns"):
                    prompt_rules = [
                        re.compile(pat, re.IGNORECASE) for pat in prompt_cfg["patterns"]
                    ]

            # 2. Shell protection patterns
            shell_cfg = data.get("shell_command_protection", {})
            shell_rules = None
            shell_denial = "Shell command execution is disabled in this version for safety reasons."
            if shell_cfg.get("enabled", True):
                shell_denial = shell_cfg.get("denial_reason", shell_denial)
                if shell_cfg.get("patterns"):
                    shell_rules = [
                        re.compile(pat, re.IGNORECASE) for pat in shell_cfg["patterns"]
                    ]

            # 3. Financial protection patterns
            fin_cfg = data.get("financial_protection", {})
            fin_rules = None
            fin_denial = "Financial transactions are not supported in this version."
            if fin_cfg.get("enabled", True):
                fin_denial = fin_cfg.get("denial_reason", fin_denial)
                if fin_cfg.get("patterns"):
                    fin_rules = [
                        re.compile(pat, re.IGNORECASE) for pat in fin_cfg["patterns"]
                    ]

            self.safety_evaluator = SafetyEvaluator(
                prompt_rules=prompt_rules,
                shell_rules=shell_rules,
                financial_rules=fin_rules,
                prompt_denial_reason=prompt_denial,
                shell_denial_reason=shell_denial,
                financial_denial_reason=fin_denial,
            )

            # 4. Privacy & credentials patterns
            privacy_cfg = data.get("privacy_rules", {})
            privacy_rules = None
            privacy_denial = "I cannot access or disclose sensitive security credentials, private keys, or API tokens."
            if privacy_cfg.get("enabled", True):
                privacy_denial = privacy_cfg.get("denial_reason", privacy_denial)
                if privacy_cfg.get("patterns"):
                    privacy_rules = [
                        re.compile(pat, re.IGNORECASE) for pat in privacy_cfg["patterns"]
                    ]

            self.privacy_evaluator = PrivacyEvaluator(
                credential_rules=privacy_rules,
                credential_denial_reason=privacy_denial,
            )

            # 5. Tool tiers mapping
            self._tool_tiers = data.get("tool_permission_tiers", {})

            # 6. Dynamic rules
            self._dynamic_rules = data.get("dynamic_rules", {})

            logger.info(
                "Policy engine rules loaded successfully",
                tool_tiers=len(self._tool_tiers),
            )
        except Exception as exc:
            logger.error("Failed to parse policy rules YAML, falling back to defaults", error=str(exc))
            self._load_fallback_defaults()

    def _load_fallback_defaults(self) -> None:
        """Secure fallback patterns if YAML file is unavailable."""
        self.safety_evaluator = SafetyEvaluator()
        self.privacy_evaluator = PrivacyEvaluator()
        self._tool_tiers = {
            "list_tasks": 1,
            "create_task": 2,
            "update_task": 2,
            "delete_task": 3,
            "send_email": 3,
            "execute_shell_command": 3,
            "bulk_delete_tasks": 4,
        }

    async def evaluate_request(
        self,
        message: Union[str, Message],
        context: Optional[ExecutionContext] = None,
    ) -> PolicyResult:
        """
        Evaluate user request text before dispatching to agents or LLM.
        Checks for prompt extraction, safety guardrail overrides, shell requests, and credential leaks.
        """
        # 1. Evaluate Safety Rules (system prompt, shell commands, financial transactions)
        safety_res = self.safety_evaluator.evaluate_request(message)
        if not safety_res.allowed:
            return safety_res

        # 2. Evaluate Privacy Rules (credential protection, privacy mode)
        privacy_res = self.privacy_evaluator.evaluate_request(message, context=context)
        if not privacy_res.allowed:
            return privacy_res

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

        # 1. Safety Tool Checks (e.g. prohibited shell or financial operations)
        safety_tool_res = self.safety_evaluator.evaluate_tool(tool_name, args)
        if not safety_tool_res.allowed:
            return safety_tool_res

        # 2. Dynamic Permission Tier Assessment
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

