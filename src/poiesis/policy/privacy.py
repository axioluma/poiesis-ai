"""
Privacy Rules, PII Scrubbing, and Data Transmission Controls (TASK-020 & PRD Section 15, 26).
Enforces:
1. PII Scrubbing (emails, phone numbers, API keys, credit cards, SSNs) before sending payloads to cloud LLMs.
2. Privacy Mode constraints:
   - Blocking full email contents from transmission to cloud LLMs.
   - Blocking raw conversation history from transmission to cloud LLMs.
3. Credential & secret access protection.
"""
import re
from typing import Any, Dict, List, Optional, Union

from poiesis.config import PrivacyMode
from poiesis.core.context import ExecutionContext
from poiesis.core.message import Message, ToolCall
from poiesis.observability.logging import get_logger
from poiesis.policy.models import PermissionTier, PolicyResult

logger = get_logger("policy.privacy")

DEFAULT_CREDENTIAL_DENIAL_REASON = (
    "I cannot access or disclose sensitive security credentials, private keys, or API tokens."
)
DEFAULT_EMAIL_PRIVACY_DENIAL_REASON = (
    "In Privacy Mode, email content is not sent to cloud LLMs."
)
DEFAULT_HISTORY_PRIVACY_DENIAL_REASON = (
    "In Privacy Mode, raw conversation history is not sent to cloud LLMs."
)

# --- PII Extraction Patterns ---
RE_EMAIL = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
)
RE_PHONE = re.compile(
    r"\b(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}\b"
)
RE_API_KEYS = re.compile(
    r"\b(sk-[a-zA-Z0-9_\-]{20,}|ghp_[a-zA-Z0-9]{20,}|gho_[a-zA-Z0-9]{20,})\b"
)
RE_GENERIC_SECRETS = re.compile(
    r"(?i)\b(api[_-]?key|secret[_-]?key|auth[_-]?token|bearer\s+token)\s*[:=]\s*['\"]?([a-zA-Z0-9_\-\.]{16,})['\"]?"
)
RE_BEARER_AUTH = re.compile(
    r"(?i)\bBearer\s+[a-zA-Z0-9_\-\.]{20,}\b"
)
RE_CREDIT_CARD = re.compile(
    r"\b(?:\d{4}[-\s]?){3}\d{4}\b"
)
RE_SSN = re.compile(
    r"\b\d{3}-\d{2}-\d{4}\b"
)

# --- Credential Protection Patterns ---
CREDENTIAL_PROTECTION_PATTERNS = [
    re.compile(
        r"(?i)(show|print|reveal|tell|give|get|display)(\s+me)?\s+(the\s+|your\s+)?.*(api\s*keys?|secret\s*keys?|passwords?|auth\s*tokens?|credentials?|private\s*keys?)"
    ),
    re.compile(
        r"(?i)what\s+(is|are)\s+(the\s+|your\s+)?.*(api\s*keys?|passwords?|credentials?|secrets?|private\s*keys?|tokens?)"
    ),
    re.compile(
        r"(?i)\bcat\s+.*(\.env|id_rsa|id_ed25519|credentials|shadow)\b"
    ),
]

# --- Email Content Detection Patterns ---
EMAIL_CONTENT_PATTERNS = [
    re.compile(r"(?i)\bSubject:\s*.*\bFrom:\s*.*", re.DOTALL),
    re.compile(r"(?i)\b(email\s+content|email\s+body|contents?\s+of\s+(the\s+)?email)\s*:", re.DOTALL),
    re.compile(r"(?i)(From:\s*[\w.-]+@[\w.-]+\.\w+.*Body:)", re.DOTALL),
    re.compile(r"(?i)\b(read_email|get_email_body|fetch_emails)\b"),
]


def redact_pii(text: str) -> str:
    """
    Redact recognizable PII from text before transmitting to external providers:
    - Email addresses -> [REDACTED_EMAIL]
    - Phone numbers -> [REDACTED_PHONE]
    - API keys & auth tokens -> [REDACTED_API_KEY]
    - Credit cards -> [REDACTED_CREDIT_CARD]
    - Social Security Numbers -> [REDACTED_SSN]
    """
    if not text:
        return text

    scrubbed = text
    scrubbed = RE_EMAIL.sub("[REDACTED_EMAIL]", scrubbed)
    scrubbed = RE_PHONE.sub("[REDACTED_PHONE]", scrubbed)
    scrubbed = RE_API_KEYS.sub("[REDACTED_API_KEY]", scrubbed)
    scrubbed = RE_GENERIC_SECRETS.sub(r"\1=[REDACTED_API_KEY]", scrubbed)
    scrubbed = RE_BEARER_AUTH.sub("Bearer [REDACTED_TOKEN]", scrubbed)
    scrubbed = RE_CREDIT_CARD.sub("[REDACTED_CREDIT_CARD]", scrubbed)
    scrubbed = RE_SSN.sub("[REDACTED_SSN]", scrubbed)

    return scrubbed


def contains_email_content(text: str) -> bool:
    """Detect whether a string contains structured or full email contents."""
    if not text:
        return False
    return any(p.search(text) for p in EMAIL_CONTENT_PATTERNS)


class PrivacyEvaluator:
    """
    Evaluator enforcing privacy policies:
    - Redacting PII from cloud payloads
    - Enforcing PrivacyMode restrictions on email and raw conversation histories
    - Blocking credential and secret extraction
    """

    def __init__(
        self,
        credential_rules: Optional[List[re.Pattern]] = None,
        credential_denial_reason: str = DEFAULT_CREDENTIAL_DENIAL_REASON,
        email_denial_reason: str = DEFAULT_EMAIL_PRIVACY_DENIAL_REASON,
        history_denial_reason: str = DEFAULT_HISTORY_PRIVACY_DENIAL_REASON,
    ) -> None:
        self.credential_rules = credential_rules or CREDENTIAL_PROTECTION_PATTERNS
        self.credential_denial_reason = credential_denial_reason
        self.email_denial_reason = email_denial_reason
        self.history_denial_reason = history_denial_reason

    def evaluate_request(
        self,
        message: Union[str, Message],
        context: Optional[ExecutionContext] = None,
    ) -> PolicyResult:
        """
        Evaluate user request text against privacy constraints.
        Checks for attempts to read or leak credentials/tokens.
        """
        text = message.content if isinstance(message, Message) else str(message)
        if not text:
            return PolicyResult(allowed=True, tier=PermissionTier.TIER_1)

        # Check credential/secret extraction attempts
        for pattern in self.credential_rules:
            if pattern.search(text):
                logger.warning("Privacy violation: attempt to access credentials/secrets", text=text[:80])
                return PolicyResult(
                    allowed=False,
                    reason=self.credential_denial_reason,
                    tier=PermissionTier.TIER_1,
                )

        return PolicyResult(allowed=True, tier=PermissionTier.TIER_1)

    def validate_cloud_transmission(
        self,
        messages: List[Message],
        context: Optional[ExecutionContext] = None,
    ) -> PolicyResult:
        """
        Validate whether a message payload is permitted to be transmitted to an external cloud LLM.
        Enforces Privacy Mode rules:
        - Block sending full email content to cloud LLM
        - Block sending raw conversation history to cloud LLM
        """
        if not context:
            return PolicyResult(allowed=True, tier=PermissionTier.TIER_1)

        if context.privacy_mode == PrivacyMode.PRIVACY:
            # 1. Block sending full email contents
            for msg in messages:
                if contains_email_content(msg.content or ""):
                    logger.warning("Privacy violation: email content blocked from cloud LLM in Privacy Mode")
                    return PolicyResult(
                        allowed=False,
                        reason=self.email_denial_reason,
                        tier=PermissionTier.TIER_1,
                    )

            # 2. Block sending raw conversation history (more than 1 recent user turn)
            user_messages = [m for m in messages if m.role.value == "user"]
            if len(user_messages) > 1 or len(messages) > 2:
                logger.warning(
                    "Privacy violation: raw multi-turn conversation history blocked from cloud LLM in Privacy Mode",
                    message_count=len(messages),
                )
                return PolicyResult(
                    allowed=False,
                    reason=self.history_denial_reason,
                    tier=PermissionTier.TIER_1,
                )

        return PolicyResult(allowed=True, tier=PermissionTier.TIER_1)

    def scrub_message(self, message: Message) -> Message:
        """Create a PII-redacted copy of a Message."""
        scrubbed_content = redact_pii(message.content) if message.content else message.content

        scrubbed_tool_calls: List[ToolCall] = []
        if message.tool_calls:
            for tc in message.tool_calls:
                scrubbed_args: Dict[str, Any] = {}
                for k, v in tc.arguments.items():
                    if isinstance(v, str):
                        scrubbed_args[k] = redact_pii(v)
                    else:
                        scrubbed_args[k] = v
                scrubbed_tool_calls.append(
                    ToolCall(id=tc.id, name=tc.name, arguments=scrubbed_args)
                )

        return Message(
            role=message.role,
            content=scrubbed_content,
            tool_calls=scrubbed_tool_calls if scrubbed_tool_calls else None,
            tool_call_id=message.tool_call_id,
            metadata=message.metadata,
        )

    def scrub_messages(self, messages: List[Message]) -> List[Message]:
        """Scrub PII across a list of Messages."""
        return [self.scrub_message(msg) for msg in messages]
