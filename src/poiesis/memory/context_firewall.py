"""
Context Firewall Middleware (TASK-024 & PRD Section 15, 26).
Transparent wrapper around LLM clients enforcing privacy policies:
- Privacy Mode:
  * Prefers local LLM for capable tasks without contacting cloud LLM.
  * If cloud is required, redacts email bodies while preserving subject/sender metadata,
    redacts PII and credentials, and minimizes context.
- Balanced Mode:
  * Uses local or cloud as appropriate.
  * Redacts obvious PII and credentials before sending to cloud.
- Intelligence Mode:
  * Prefers cloud for best reasoning.
  * Redacts credentials and secrets only.
- Redaction latency strictly < 2 ms.
- Structured logging: "redacted: email_body", "redacted: pii", "redacted: credentials"
  without logging actual sensitive content.
- Never modifies local memory store — only affects outbound payload to cloud.
"""
import copy
import json
import re
import time
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple, Type, TypeVar

from pydantic import BaseModel

from poiesis.config import LLMProvider, PrivacyMode, settings
from poiesis.core.context import ExecutionContext
from poiesis.core.message import Message, Role, ToolCall
from poiesis.core.tool_registry import ToolSchema
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.models import LLMResponse
from poiesis.observability.logging import get_logger

logger = get_logger("memory.context_firewall")
T = TypeVar("T", bound=BaseModel)

# --- Pre-compiled Redaction Patterns (< 2 ms latency) ---
RE_EMAIL = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
)
RE_PHONE = re.compile(
    r"\b(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}\b"
)
RE_CREDIT_CARD = re.compile(
    r"\b(?:\d{4}[-\s]?){3}\d{4}\b"
)
RE_SSN = re.compile(
    r"\b\d{3}-\d{2}-\d{4}\b"
)

# Credential patterns
RE_API_KEYS = re.compile(
    r"\b(sk-[a-zA-Z0-9_\-]{20,}|ghp_[a-zA-Z0-9]{20,}|gho_[a-zA-Z0-9]{20,})\b"
)
RE_GENERIC_SECRETS = re.compile(
    r"(?i)\b(api[_-]?key|secret[_-]?key|auth[_-]?token|bearer\s+token)\s*[:=]\s*['\"]?([a-zA-Z0-9_\-\.]{16,})['\"]?"
)
RE_BEARER_AUTH = re.compile(
    r"(?i)\bBearer\s+[a-zA-Z0-9_\-\.]{20,}\b"
)

# Email body detection patterns that preserve Subject / Sender metadata
RE_EMAIL_HEADER_BODY = re.compile(
    r"(?i)^((?:.*?\b(?:Subject|From|Sender|To|Date):[^\n]*\n)+)\s*(?:Body|Content)?:\s*(.+)$",
    re.MULTILINE | re.DOTALL,
)
RE_EMAIL_HEADER_BLANK_LINE = re.compile(
    r"(?i)^((?:.*?\b(?:Subject|From|Sender|To|Date):[^\n]*\n)+)\s*\n+(.+)$",
    re.MULTILINE | re.DOTALL,
)
RE_EMAIL_CONTENT_PREFIX = re.compile(
    r"(?i)(\b(?:email\s+content|email\s+body|contents?\s+of\s+(?:the\s+)?email)\s*:\s*)(.+)$",
    re.DOTALL,
)


def redact_email_body(text: str) -> Tuple[str, bool]:
    """
    Redact the body of an email while preserving subject and sender metadata.
    Returns (scrubbed_text, was_redacted).
    """
    if not text:
        return text, False

    # 1. Header with explicit Body: label
    m = RE_EMAIL_HEADER_BODY.search(text)
    if m:
        header, body = m.group(1), m.group(2)
        if body.strip() != "[REDACTED_EMAIL_BODY]":
            scrubbed = f"{header}Body: [REDACTED_EMAIL_BODY]"
            return scrubbed, True

    # 2. Header followed by blank line and body
    m = RE_EMAIL_HEADER_BLANK_LINE.search(text)
    if m:
        header, body = m.group(1), m.group(2)
        if body.strip() != "[REDACTED_EMAIL_BODY]":
            scrubbed = f"{header}\n[REDACTED_EMAIL_BODY]"
            return scrubbed, True

    # 3. Explicit 'Email content:' or 'Email body:' prefix
    m = RE_EMAIL_CONTENT_PREFIX.search(text)
    if m:
        prefix, body = m.group(1), m.group(2)
        if body.strip() != "[REDACTED_EMAIL_BODY]":
            scrubbed = f"{prefix}[REDACTED_EMAIL_BODY]"
            return scrubbed, True

    return text, False


def redact_credentials(text: str) -> Tuple[str, bool]:
    """
    Redact API keys, tokens, and secret strings.
    Returns (scrubbed_text, was_redacted).
    """
    if not text:
        return text, False

    scrubbed = text
    was_redacted = False

    if RE_API_KEYS.search(scrubbed):
        scrubbed = RE_API_KEYS.sub("[REDACTED_API_KEY]", scrubbed)
        was_redacted = True

    if RE_GENERIC_SECRETS.search(scrubbed):
        scrubbed = RE_GENERIC_SECRETS.sub(r"\1=[REDACTED_API_KEY]", scrubbed)
        was_redacted = True

    if RE_BEARER_AUTH.search(scrubbed):
        scrubbed = RE_BEARER_AUTH.sub("Bearer [REDACTED_TOKEN]", scrubbed)
        was_redacted = True

    return scrubbed, was_redacted


def redact_pii(text: str, preserve_email_headers: bool = False) -> Tuple[str, bool]:
    """
    Redact recognizable PII (emails, phone numbers, credit cards, SSN).
    Returns (scrubbed_text, was_redacted).
    """
    if not text:
        return text, False

    scrubbed = text
    was_redacted = False

    if RE_PHONE.search(scrubbed):
        scrubbed = RE_PHONE.sub("[REDACTED_PHONE]", scrubbed)
        was_redacted = True

    if RE_CREDIT_CARD.search(scrubbed):
        scrubbed = RE_CREDIT_CARD.sub("[REDACTED_CREDIT_CARD]", scrubbed)
        was_redacted = True

    if RE_SSN.search(scrubbed):
        scrubbed = RE_SSN.sub("[REDACTED_SSN]", scrubbed)
        was_redacted = True

    if not preserve_email_headers and RE_EMAIL.search(scrubbed):
        scrubbed = RE_EMAIL.sub("[REDACTED_EMAIL]", scrubbed)
        was_redacted = True

    return scrubbed, was_redacted


class ContextFirewallClient(BaseLLMClient):
    """
    Middleware wrapper around LLM clients that enforces context firewall policies:
    - Privacy Mode: routes to local LLM if capable; if cloud is required, redacts email bodies,
      PII, credentials, and minimizes context.
    - Balanced Mode: routes to configured provider, redacting PII and credentials for cloud calls.
    - Intelligence Mode: routes to cloud provider, redacting credentials only.
    - Transparent execution: callers simply invoke generate(), stream(), or generate_structured().
    """

    def __init__(
        self,
        cloud_client: Optional[BaseLLMClient] = None,
        local_client: Optional[BaseLLMClient] = None,
        default_provider: Optional[LLMProvider] = None,
    ) -> None:
        self.cloud_client = cloud_client
        self.local_client = local_client
        self.default_provider = default_provider or settings.LLM_PROVIDER

    def _resolve_routing(self, context: Optional[ExecutionContext]) -> Tuple[str, BaseLLMClient]:
        """
        Determine target provider ('local' vs 'cloud') and client instance
        based on PrivacyMode and context requirements.
        """
        mode = context.privacy_mode if context else PrivacyMode.BALANCED
        requires_cloud = False
        if context and hasattr(context, "metadata") and context.metadata.get("requires_cloud"):
            requires_cloud = True

        if mode == PrivacyMode.PRIVACY:
            # Local-first principle: if local LLM is available and task can be handled locally, use local!
            if self.local_client is not None and not requires_cloud:
                return "local", self.local_client

            if self.cloud_client is not None:
                return "cloud", self.cloud_client

            if self.local_client is not None:
                return "local", self.local_client

            raise RuntimeError("No LLM clients available for execution.")

        elif mode == PrivacyMode.BALANCED:
            # Balanced: use configured default provider
            if self.default_provider == LLMProvider.LOCAL and self.local_client:
                return "local", self.local_client
            if self.cloud_client:
                return "cloud", self.cloud_client
            if self.local_client:
                return "local", self.local_client
            raise RuntimeError("No LLM clients available for execution.")

        else:  # PrivacyMode.INTELLIGENCE
            # Intelligence: prefer cloud for best reasoning
            if self.cloud_client:
                return "cloud", self.cloud_client
            if self.local_client:
                return "local", self.local_client
            raise RuntimeError("No LLM clients available for execution.")

    def apply_firewall(
        self,
        messages: List[Message],
        tools: Optional[List[ToolSchema]] = None,
        privacy_mode: PrivacyMode = PrivacyMode.BALANCED,
    ) -> Tuple[List[Message], Optional[List[ToolSchema]]]:
        """
        Apply context firewall filtering and redaction (< 2 ms latency).
        Does not mutate existing Message objects or local database records.
        """
        start_time = time.perf_counter()

        redacted_email = False
        redacted_pii_flag = False
        redacted_cred = False

        filtered_messages = messages

        # In Privacy Mode with cloud transmission, minimize multi-turn history
        if privacy_mode == PrivacyMode.PRIVACY and len(messages) > 2:
            system_msgs = [m for m in messages if m.role == Role.SYSTEM]
            last_user_msg = [m for m in reversed(messages) if m.role == Role.USER]
            if last_user_msg:
                filtered_messages = system_msgs + [last_user_msg[0]]
                logger.info("redacted: conversation_history")

        out_messages: List[Message] = []
        for msg in filtered_messages:
            content = msg.content or ""
            msg_redacted_email = False
            msg_redacted_pii = False
            msg_redacted_cred = False

            # 1. Email body redaction (Privacy Mode)
            if privacy_mode == PrivacyMode.PRIVACY:
                content, msg_redacted_email = redact_email_body(content)
                if msg_redacted_email:
                    redacted_email = True

            # 2. PII redaction (Privacy and Balanced Modes)
            if privacy_mode in (PrivacyMode.PRIVACY, PrivacyMode.BALANCED):
                preserve_headers = (privacy_mode == PrivacyMode.PRIVACY and msg_redacted_email)
                content, msg_redacted_pii = redact_pii(content, preserve_email_headers=preserve_headers)
                if msg_redacted_pii:
                    redacted_pii_flag = True

            # 3. Credential & secret redaction (All Modes)
            content, msg_redacted_cred = redact_credentials(content)
            if msg_redacted_cred:
                redacted_cred = True

            # Process tool calls if present on message
            out_tool_calls: Optional[List[ToolCall]] = None
            if msg.tool_calls:
                out_tool_calls = []
                for tc in msg.tool_calls:
                    tc_args = copy.deepcopy(tc.arguments)
                    if "email" in tc.name.lower():
                        for k in ["body", "content", "email_body", "message"]:
                            if k in tc_args and tc_args[k] != "[REDACTED_EMAIL_BODY]":
                                tc_args[k] = "[REDACTED_EMAIL_BODY]"
                                redacted_email = True
                    # Redact credentials/PII in string arguments
                    for k, v in list(tc_args.items()):
                        if isinstance(v, str):
                            v, c_red = redact_credentials(v)
                            if c_red:
                                redacted_cred = True
                            if privacy_mode in (PrivacyMode.PRIVACY, PrivacyMode.BALANCED):
                                preserve_arg_email = (
                                    privacy_mode == PrivacyMode.PRIVACY
                                    and k.lower() in ("to", "from", "recipient", "sender", "subject")
                                )
                                v, p_red = redact_pii(v, preserve_email_headers=preserve_arg_email)
                                if p_red:
                                    redacted_pii_flag = True
                            tc_args[k] = v

                    out_tool_calls.append(
                        ToolCall(id=tc.id, name=tc.name, arguments=tc_args)
                    )

            out_messages.append(
                Message(
                    role=msg.role,
                    content=content,
                    tool_calls=out_tool_calls,
                    tool_call_id=msg.tool_call_id,
                    metadata=msg.metadata.copy(),
                )
            )

        # Log redaction events (exact categories without logging sensitive content)
        if redacted_email:
            logger.info("redacted: email_body")
        if redacted_pii_flag:
            logger.info("redacted: pii")
        if redacted_cred:
            logger.info("redacted: credentials")

        elapsed_ms = (time.perf_counter() - start_time) * 1000
        logger.debug("Context firewall evaluated", elapsed_ms=f"{elapsed_ms:.3f}ms")

        return out_messages, tools

    async def generate(
        self,
        messages: List[Message],
        tools: Optional[List[ToolSchema]] = None,
        context: Optional[ExecutionContext] = None,
    ) -> LLMResponse:
        """Transparent generate with context firewall enforcement."""
        target, client = self._resolve_routing(context)

        if target == "cloud":
            mode = context.privacy_mode if context else PrivacyMode.BALANCED
            messages, tools = self.apply_firewall(messages, tools, privacy_mode=mode)

        return await client.generate(messages, tools=tools, context=context)

    async def stream(
        self,
        messages: List[Message],
        context: Optional[ExecutionContext] = None,
    ) -> AsyncIterator[str]:
        """Transparent stream with context firewall enforcement."""
        target, client = self._resolve_routing(context)

        if target == "cloud":
            mode = context.privacy_mode if context else PrivacyMode.BALANCED
            messages, _ = self.apply_firewall(messages, None, privacy_mode=mode)

        async for token in client.stream(messages, context=context):
            yield token

    async def generate_structured(
        self,
        messages: List[Message],
        schema: Type[T],
        context: Optional[ExecutionContext] = None,
    ) -> T:
        """Transparent structured generation with context firewall enforcement."""
        target, client = self._resolve_routing(context)

        if target == "cloud":
            mode = context.privacy_mode if context else PrivacyMode.BALANCED
            messages, _ = self.apply_firewall(messages, None, privacy_mode=mode)

        return await client.generate_structured(messages, schema, context=context)
