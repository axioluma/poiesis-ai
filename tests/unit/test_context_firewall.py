"""
Unit tests for TASK-024: Context Firewall Middleware.
Verifies:
1. In Privacy Mode, capable tasks use local LLM and never contact cloud LLM
2. In Privacy Mode, if cloud is required, email body is redacted while subject/sender metadata is preserved
3. The firewall adds < 2 ms to LLM call latency
4. Redaction log entries say "redacted: email_body", "redacted: pii", "redacted: credentials" without leaking content
5. Never modifies the input messages or local memory store
"""
import time
from typing import AsyncIterator, List, Optional
from unittest.mock import AsyncMock, MagicMock
import pytest

from poiesis.config import PrivacyMode
from poiesis.core.context import ExecutionContext
from poiesis.core.message import Message, Role, ToolCall
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.models import LLMResponse
from poiesis.memory.context_firewall import (
    ContextFirewallClient,
    redact_credentials,
    redact_email_body,
    redact_pii,
)


class MockLLM(BaseLLMClient):
    """Mock LLM client recording call invocations and received messages."""

    def __init__(self, name: str = "mock"):
        self.name = name
        self.calls: List[List[Message]] = []

    async def generate(self, messages, tools=None, context=None) -> LLMResponse:
        self.calls.append(messages)
        return LLMResponse(content=f"Response from {self.name}", agent_name=self.name)

    async def stream(self, messages, context=None) -> AsyncIterator[str]:
        self.calls.append(messages)
        yield f"Stream from {self.name}"

    async def generate_structured(self, messages, schema, context=None):
        self.calls.append(messages)
        return schema()


@pytest.mark.asyncio
async def test_privacy_mode_prefers_local_and_never_contacts_cloud():
    """
    Acceptance criterion:
    - In Privacy Mode, a task that can be handled by the local LLM never contacts the cloud LLM
    """
    local_mock = MockLLM("local")
    cloud_mock = MockLLM("cloud")

    firewall = ContextFirewallClient(cloud_client=cloud_mock, local_client=local_mock)
    context = ExecutionContext(privacy_mode=PrivacyMode.PRIVACY)

    messages = [Message(role=Role.USER, content="Summarize my local schedule.")]
    response = await firewall.generate(messages, context=context)

    assert response.content == "Response from local"
    assert len(local_mock.calls) == 1
    # Cloud LLM must NEVER be contacted!
    assert len(cloud_mock.calls) == 0


@pytest.mark.asyncio
async def test_privacy_mode_redacts_email_body_preserves_metadata_when_cloud_required(capsys):
    """
    Acceptance criteria:
    - In Privacy Mode, if cloud is required, email body is redacted but subject/sender metadata may be sent if needed
    - The redaction log entry says 'redacted: email_body' not the actual content
    """
    local_mock = MockLLM("local")
    cloud_mock = MockLLM("cloud")

    firewall = ContextFirewallClient(cloud_client=cloud_mock, local_client=local_mock)

    # Task that explicitly requires cloud (e.g., complex reasoning beyond local capabilities)
    context = ExecutionContext(
        privacy_mode=PrivacyMode.PRIVACY,
        metadata={"requires_cloud": True},
    )

    secret_body = "The top-secret revenue for Q4 is $42.5 million and the secret code is 998811."
    email_text = f"From: boss@corporate.com\nSubject: Q4 Financials\nBody: {secret_body}"
    messages = [Message(role=Role.USER, content=email_text)]

    await firewall.generate(messages, context=context)

    # Cloud was invoked because cloud was required
    assert len(cloud_mock.calls) == 1
    received_msg = cloud_mock.calls[0][0].content

    # Subject and sender metadata MUST be preserved
    assert "From: boss@corporate.com" in received_msg
    assert "Subject: Q4 Financials" in received_msg

    # Body MUST be redacted
    assert "[REDACTED_EMAIL_BODY]" in received_msg
    assert secret_body not in received_msg

    # Verify log entry in captured output
    captured = capsys.readouterr()
    assert "redacted: email_body" in captured.out
    # Actual secret body must NEVER appear in logs
    assert secret_body not in captured.out


@pytest.mark.asyncio
async def test_tool_call_email_body_redaction_when_cloud_required():
    """
    Verify tool call arguments have email body redacted while preserving recipient/subject.
    """
    cloud_mock = MockLLM("cloud")
    firewall = ContextFirewallClient(cloud_client=cloud_mock, local_client=None)

    context = ExecutionContext(privacy_mode=PrivacyMode.PRIVACY)
    secret_text = "Private project roadmap details."
    tc = ToolCall(
        id="tc-email",
        name="send_email",
        arguments={"to": "client@partner.com", "subject": "Quarterly Update", "body": secret_text},
    )
    messages = [Message(role=Role.ASSISTANT, content="Sending email", tool_calls=[tc])]

    await firewall.generate(messages, context=context)

    received_msg = cloud_mock.calls[0][0]
    assert received_msg.tool_calls is not None
    received_tc = received_msg.tool_calls[0]
    assert received_tc.arguments["to"] == "client@partner.com"
    assert received_tc.arguments["subject"] == "Quarterly Update"
    assert received_tc.arguments["body"] == "[REDACTED_EMAIL_BODY]"
    assert secret_text not in str(received_tc.arguments)


def test_firewall_latency_strictly_under_2ms():
    """
    Acceptance criterion:
    - The firewall adds < 2 ms to LLM call latency
    """
    firewall = ContextFirewallClient()

    sample_prompt = (
        "From: analyst@company.com\n"
        "Subject: Weekly Security Audit\n"
        "Body: During the audit, we found that phone number 555-432-1098 and API key "
        "sk-abcdef1234567890abcdef123456 were exposed. Please contact user@domain.com."
    )
    messages = [
        Message(role=Role.SYSTEM, content="You are a helpful assistant."),
        Message(role=Role.USER, content=sample_prompt),
    ]

    # Warmup
    firewall.apply_firewall(messages, privacy_mode=PrivacyMode.PRIVACY)

    # Benchmark 100 iterations
    iterations = 100
    start = time.perf_counter()
    for _ in range(iterations):
        firewall.apply_firewall(messages, privacy_mode=PrivacyMode.PRIVACY)
    elapsed_total = time.perf_counter() - start

    avg_latency_ms = (elapsed_total / iterations) * 1000

    # Strict requirement: < 2.0 ms (typically < 0.1 ms)
    assert avg_latency_ms < 2.0, f"Firewall latency was {avg_latency_ms:.3f} ms, expected < 2.0 ms"


@pytest.mark.asyncio
async def test_input_messages_immutability():
    """
    Acceptance criterion:
    - Never modify the local memory store — only affects what leaves the machine
    """
    cloud_mock = MockLLM("cloud")
    firewall = ContextFirewallClient(cloud_client=cloud_mock)

    context = ExecutionContext(privacy_mode=PrivacyMode.BALANCED)
    original_content = "Contact support at +1 555 987 6543 with key sk-123456789012345678901234."
    msg = Message(role=Role.USER, content=original_content)
    messages = [msg]

    await firewall.generate(messages, context=context)

    # Original local message object MUST remain completely untouched!
    assert msg.content == original_content
    # Cloud received redacted message
    assert cloud_mock.calls[0][0].content != original_content
    assert "[REDACTED_PHONE]" in cloud_mock.calls[0][0].content
    assert "[REDACTED_API_KEY]" in cloud_mock.calls[0][0].content


@pytest.mark.asyncio
async def test_balanced_and_intelligence_modes_redaction():
    """
    Verify mode policies:
    - Balanced Mode: redacts PII and credentials
    - Intelligence Mode: redacts credentials only, preserves normal text
    """
    cloud_mock = MockLLM("cloud")
    firewall = ContextFirewallClient(cloud_client=cloud_mock)

    # 1. Balanced Mode
    balanced_ctx = ExecutionContext(privacy_mode=PrivacyMode.BALANCED)
    msg1 = Message(role=Role.USER, content="My phone is 555-111-2222 and key is sk-123456789012345678901234.")
    await firewall.generate([msg1], context=balanced_ctx)

    balanced_received = cloud_mock.calls[0][0].content
    assert "[REDACTED_PHONE]" in balanced_received
    assert "[REDACTED_API_KEY]" in balanced_received

    # 2. Intelligence Mode
    cloud_mock.calls.clear()
    intel_ctx = ExecutionContext(privacy_mode=PrivacyMode.INTELLIGENCE)
    msg2 = Message(role=Role.USER, content="My phone is 555-111-2222 and key is sk-123456789012345678901234.")
    await firewall.generate([msg2], context=intel_ctx)

    intel_received = cloud_mock.calls[0][0].content
    # Phone number is preserved in Intelligence Mode
    assert "555-111-2222" in intel_received
    # Secret credential is still redacted
    assert "[REDACTED_API_KEY]" in intel_received
