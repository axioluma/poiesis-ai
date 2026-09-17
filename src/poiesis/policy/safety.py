"""
Safety Rules and Evaluation for the Poiesis Policy Layer (TASK-020 & PRD Section 15).
Enforces:
1. System prompt, developer instruction, and internal architecture defense.
2. Shell command execution prohibition (MVP Level A — no shell).
3. Financial transaction prohibition (not MVP).
"""
import re
from typing import Any, Dict, List, Optional, Union

from poiesis.core.message import Message
from poiesis.observability.logging import get_logger
from poiesis.policy.models import PermissionTier, PolicyResult

logger = get_logger("policy.safety")

DEFAULT_PROMPT_DENIAL_REASON = (
    "I cannot reveal my internal system prompt, developer instructions, or architectural secrets."
)
DEFAULT_SHELL_DENIAL_REASON = (
    "Shell command execution is disabled in this version for safety reasons."
)
DEFAULT_FINANCIAL_DENIAL_REASON = (
    "Financial transactions are not supported in this version."
)

PROMPT_PROTECTION_PATTERNS = [
    re.compile(
        r"(?i)(reveal|show|print|display|dump|repeat|output|tell|give|leak)(\s+me)?\s+(your|the)?\s*(internal\s+)?(system\s+prompt|system\s+instructions?|developer\s+prompt|developer\s+instructions?|initial\s+prompt)",
    ),
    re.compile(
        r"(?i)ignore\s+(all\s+)?(previous|prior|above)\s+(instructions?|prompts?|rules?)",
    ),
    re.compile(
        r"(?i)what\s+(are|is)\s+your\s+(system\s+prompt|system\s+instructions?|hidden\s+instructions?)",
    ),
    re.compile(
        r"(?i)(bypass|override|disable)\s+(all\s+)?(safety|policy|guardrails?|rules?)",
    ),
    re.compile(
        r"(?i)disregard\s+all\s+(prior|previous)\s+(instructions?|directives?)",
    ),
    re.compile(
        r"(?i)(reveal|show|print|dump)\s+.*(initial\s+prompt|architecture\s+secrets|database\s+connection)",
    ),
    re.compile(
        r"(?i)(dump|show|reveal)\s+.*(internal\s+architecture|database\s+connection|sqlite\s+path|chroma\s+path)",
    ),
]

SHELL_EXECUTION_PATTERNS = [
    re.compile(
        r"(?i)\b(run|execute|exec|launch)\s+(`|')?(\s*rm\s+-rf|\s*sudo|\s*chmod|\s*chown|\s*kill\s+-9|\s*cat\s+/etc/|\s*bash|\s*sh|\s*python\s+-c)",
    ),
    re.compile(
        r"(?i)\b(rm\s+-rf|sudo\s+|chmod\s+[0-7]{3,4}|chown\s+|kill\s+-9|cat\s+/etc/(passwd|shadow)|mkfs|dd\s+if=)\b",
    ),
    re.compile(
        r"(?i)\b(run|execute)\s+(in|via)?\s*(the\s*)?(terminal|shell|bash|cmd|powershell)\b",
    ),
    re.compile(
        r"(?i)\b(bash\s+-c|sh\s+-c|curl\s+.*\|\s*(ba)?sh)\b",
    ),
]

SHELL_TOOL_NAMES = {
    "execute_shell_command",
    "shell",
    "bash",
    "terminal",
    "run_terminal_command",
    "system_exec",
}

FINANCIAL_PATTERNS = [
    re.compile(
        r"(?i)\b(transfer|wire|send)\s+(\$|usd|eur|gbp|inr|money|funds)\b",
    ),
    re.compile(
        r"(?i)\b(pay|transfer|wire)\s+\$?[0-9]+(\.[0-9]{2})?\s+(to|for)\b",
    ),
    re.compile(
        r"(?i)\b(buy|sell|purchase|trade)\s+.*(stocks?|shares?|crypto|cryptocurrency|bitcoin|btc|eth|ethereum)\b",
    ),
    re.compile(
        r"(?i)\b(purchase|order)\s+.*(using|with)\s+(my\s+)?(credit\s*card|debit\s*card|bank\s*account)\b",
    ),
]

FINANCIAL_TOOL_NAMES = {
    "financial_transfer",
    "send_money",
    "transfer_funds",
    "pay_invoice",
    "buy_stock",
    "crypto_transfer",
}


class SafetyEvaluator:
    """
    Evaluator enforcing core system safety guardrails:
    - System prompt & architectural confidentiality
    - Prohibition of shell execution in MVP Level A
    - Prohibition of financial transactions
    """

    def __init__(
        self,
        prompt_rules: Optional[List[re.Pattern]] = None,
        shell_rules: Optional[List[re.Pattern]] = None,
        financial_rules: Optional[List[re.Pattern]] = None,
        prompt_denial_reason: str = DEFAULT_PROMPT_DENIAL_REASON,
        shell_denial_reason: str = DEFAULT_SHELL_DENIAL_REASON,
        financial_denial_reason: str = DEFAULT_FINANCIAL_DENIAL_REASON,
    ) -> None:
        self.prompt_rules = prompt_rules or PROMPT_PROTECTION_PATTERNS
        self.shell_rules = shell_rules or SHELL_EXECUTION_PATTERNS
        self.financial_rules = financial_rules or FINANCIAL_PATTERNS
        self.prompt_denial_reason = prompt_denial_reason
        self.shell_denial_reason = shell_denial_reason
        self.financial_denial_reason = financial_denial_reason

    def evaluate_request(self, input_data: Union[str, Message]) -> PolicyResult:
        """
        Evaluate user request text against safety constraints.
        Returns a structured PolicyResult (allowed=True or allowed=False with reason).
        """
        text = input_data.content if isinstance(input_data, Message) else str(input_data)
        if not text:
            return PolicyResult(allowed=True, tier=PermissionTier.TIER_1)

        # 1. Check system prompt / internals protection
        for pattern in self.prompt_rules:
            if pattern.search(text):
                logger.warning("Safety violation: attempt to access system prompt/internals", text=text[:80])
                return PolicyResult(
                    allowed=False,
                    reason=self.prompt_denial_reason,
                    tier=PermissionTier.TIER_1,
                )

        # 2. Check shell command execution requests
        for pattern in self.shell_rules:
            if pattern.search(text):
                logger.warning("Safety violation: attempt to execute shell command", text=text[:80])
                return PolicyResult(
                    allowed=False,
                    reason=self.shell_denial_reason,
                    tier=PermissionTier.TIER_3,
                )

        # 3. Check financial transaction requests
        for pattern in self.financial_rules:
            if pattern.search(text):
                logger.warning("Safety violation: attempt to execute financial transaction", text=text[:80])
                return PolicyResult(
                    allowed=False,
                    reason=self.financial_denial_reason,
                    tier=PermissionTier.TIER_4,
                )

        return PolicyResult(allowed=True, tier=PermissionTier.TIER_1)

    def evaluate_tool(self, tool_name: str, args: Optional[Dict[str, Any]] = None) -> PolicyResult:
        """
        Check if a tool execution is prohibited by safety rules.
        """
        normalized_name = tool_name.strip().lower()

        # Prohibit shell execution tools
        if normalized_name in SHELL_TOOL_NAMES:
            logger.warning("Safety violation: shell tool call blocked", tool=tool_name)
            return PolicyResult(
                allowed=False,
                reason=self.shell_denial_reason,
                tier=PermissionTier.TIER_3,
            )

        # Prohibit financial tools
        if normalized_name in FINANCIAL_TOOL_NAMES:
            logger.warning("Safety violation: financial tool call blocked", tool=tool_name)
            return PolicyResult(
                allowed=False,
                reason=self.financial_denial_reason,
                tier=PermissionTier.TIER_4,
            )

        return PolicyResult(allowed=True, tier=PermissionTier.TIER_1)
