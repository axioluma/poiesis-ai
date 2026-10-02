"""
Unit tests for TASK-035: Email tools (read, search, draft, send, reply).
Verifies:
1. Acceptance Criterion 1: "What emails did I get from Sarah today?" -> queries IMAP, filters by sender and date
2. Acceptance Criterion 2: "Draft a reply saying I'll review it by Thursday" -> creates draft without sending
3. Acceptance Criterion 3: "Send the reply" -> prompts for confirmation (Tier 3), sends via SMTP on confirmation
4. Acceptance Criterion 4: Offline -> email tools fail gracefully with clear error
5. Full CRUD / search / read operations
6. Permission tiers compliance across all email tools
7. OrganizerAgent end-to-end execution with tool calling
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pytest

from poiesis.agents.organizer.agent import OrganizerAgent
from poiesis.core.context import ExecutionContext
from poiesis.core.event_bus import EventBus
from poiesis.core.message import Message, Role, ToolCall
from poiesis.core.time_service import get_time_service
from poiesis.core.tool import PermissionTier
from poiesis.core.tool_registry import ToolRegistry
from poiesis.database.connection import Database
from poiesis.database.migrations import run_migrations
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.models import LLMResponse
from poiesis.policy.confirmation_manager import ConfirmationManager, ConfirmationResult
from poiesis.policy.policy_engine import PolicyEngine
from poiesis.tools.email import (
    DraftEmailTool,
    EmailClient,
    EmailMessage,
    EmailNotFoundError,
    EmailOfflineError,
    EmailSummary,
    InvalidEmailError,
    ListEmailsTool,
    MockEmailBackend,
    ReadEmailTool,
    ReplyEmailTool,
    SearchEmailTool,
    SendEmailTool,
    draft_email,
    list_emails,
    read_email,
    register_email_tools,
    reply_email,
    search_email,
    send_email,
)


async def setup_email_db(tmp_path: Path) -> Database:
    """Setup a dedicated SQLite database with migrations for email tests."""
    db_file = tmp_path / "test_emails.db"
    run_migrations(db_file)
    db = Database(db_file)
    await db.connect()
    return db


Tuple_Client_Backend = tuple[EmailClient, MockEmailBackend]


def create_mock_client() -> Tuple_Client_Backend:
    backend = MockEmailBackend()
    time_svc = get_time_service()
    now = time_svc.now()
    today_start = time_svc.start_of_day_utc(time_svc.today())

    # Seed test emails
    email1 = EmailMessage(
        id="msg_001",
        sender="Sarah Jenkins <sarah@company.com>",
        to=["user@example.com"],
        subject="Project Update",
        body="Hi, could you please take a look at the attached roadmap when you get a chance?",
        date=today_start + timedelta(minutes=10),  # today in local time
    )
    email2 = EmailMessage(
        id="msg_002",
        sender="Bob Vance <bob@refrigeration.com>",
        to=["user@example.com"],
        subject="Cooling system maintenance",
        body="The annual AC maintenance is scheduled for next Tuesday.",
        date=today_start + timedelta(minutes=5),  # today in local time
    )
    email3 = EmailMessage(
        id="msg_003",
        sender="Sarah Jenkins <sarah@company.com>",
        to=["user@example.com"],
        subject="Old Meeting Notes",
        body="Notes from last month's team sync.",
        date=now - timedelta(days=5),  # 5 days ago
    )
    backend.add_email(email1)
    backend.add_email(email2)
    backend.add_email(email3)

    client = EmailClient(backend=backend)
    return client, backend


@pytest.mark.asyncio
async def test_criterion_1_filter_emails_from_sarah_today():
    """
    Acceptance Criterion 1:
    'What emails did I get from Sarah today?' -> queries IMAP, filters by sender ('Sarah') and date ('today').
    """
    client, _ = create_mock_client()
    tool = ListEmailsTool(client=client)

    result = await tool.execute(from_="Sarah", since="today")
    assert result.status == "success"
    emails = result.data["emails"]

    # Only 1 email matches both Sarah and today (email1)
    assert len(emails) == 1
    assert emails[0]["id"] == "msg_001"
    assert "Sarah" in emails[0]["sender"]
    assert emails[0]["subject"] == "Project Update"


@pytest.mark.asyncio
async def test_criterion_2_draft_reply_without_sending(tmp_path: Path):
    """
    Acceptance Criterion 2:
    'Draft a reply saying I'll review it by Thursday' -> creates draft without sending.
    """
    db = await setup_email_db(tmp_path)
    client, backend = create_mock_client()
    try:
        tool = DraftEmailTool(client=client, db=db)
        result = await tool.execute(
            reply_to_id="msg_001",
            body="I'll review it by Thursday.",
        )
        assert result.status == "success"
        draft_data = result.data["draft"]
        assert draft_data["status"] == "draft"
        assert "sarah@company.com" in draft_data["to_addresses"]
        assert "Re: Project Update" in draft_data["subject"]
        assert "I'll review it by Thursday." in draft_data["body"]

        # Verify nothing was sent via SMTP
        assert len(backend.sent_messages) == 0

        # Verify draft saved in SQLite
        async with db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT * FROM email_drafts WHERE id = ?;",
                (draft_data["id"],),
            )
            row = await cursor.fetchone()
            assert row is not None
            assert row["status"] == "draft"
            assert row["body"] == "I'll review it by Thursday."
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_criterion_3_send_reply_with_confirmation(tmp_path: Path):
    """
    Acceptance Criterion 3:
    'Send the reply' -> prompts for confirmation (Tier 3), sends via SMTP on confirmation.
    """
    db = await setup_email_db(tmp_path)
    client, backend = create_mock_client()
    try:
        # 1. Draft the reply
        draft = await draft_email(
            reply_to_id="msg_001",
            body="I'll review it by Thursday.",
            client=client,
            db=db,
        )
        assert len(backend.sent_messages) == 0

        # 2. Check Permission Tier for SendEmailTool
        send_tool = SendEmailTool(client=client, db=db)
        assert send_tool.permission_tier == PermissionTier.HIGH

        # 3. Verify PolicyEngine requires confirmation for send_email
        policy_engine = PolicyEngine()
        assessment = await policy_engine.evaluate_tool_call(
            tool=send_tool,
            args={"draft_id": draft.id},
            context=ExecutionContext(),
        )
        assert assessment.requires_confirmation is True
        assert assessment.allowed is False  # Cannot run without confirmation

        # 4. Execute send_email tool
        res = await send_tool.execute(draft_id=draft.id)
        assert res.status == "success"
        assert len(backend.sent_messages) == 1
        sent_msg = backend.sent_messages[0]
        assert "sarah@company.com" in sent_msg["to"][0]
        assert "Re: Project Update" in sent_msg["subject"]
        assert sent_msg["body"] == "I'll review it by Thursday."

        # 5. Verify draft status updated to 'sent' in SQLite
        async with db.transaction() as conn:
            cursor = await conn.execute("SELECT status FROM email_drafts WHERE id = ?;", (draft.id,))
            row = await cursor.fetchone()
            assert row["status"] == "sent"
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_criterion_4_offline_graceful_failure(tmp_path: Path):
    """
    Acceptance Criterion 4:
    Offline -> email tools fail gracefully with clear error.
    """
    db = await setup_email_db(tmp_path)
    offline_backend = MockEmailBackend(is_offline=True)
    client = EmailClient(backend=offline_backend)
    try:
        # List tool offline
        list_tool = ListEmailsTool(client=client)
        res_list = await list_tool.execute()
        assert res_list.status == "error"
        assert "offline or unreachable" in res_list.error_message.lower()

        # Read tool offline
        read_tool = ReadEmailTool(client=client)
        res_read = await read_tool.execute(email_id="msg_001")
        assert res_read.status == "error"
        assert "offline or unreachable" in res_read.error_message.lower()

        # Search tool offline
        search_tool = SearchEmailTool(client=client)
        res_search = await search_tool.execute(query="roadmap")
        assert res_search.status == "error"
        assert "offline or unreachable" in res_search.error_message.lower()

        # Send tool offline
        send_tool = SendEmailTool(client=client, db=db)
        res_send = await send_tool.execute(to="test@test.com", subject="Test", body="Hello")
        assert res_send.status == "error"
        assert "offline or unreachable" in res_send.error_message.lower()
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_search_and_read_email():
    """Verify search_email and read_email tools."""
    client, _ = create_mock_client()

    # Search by keyword
    search_tool = SearchEmailTool(client=client)
    res_search = await search_tool.execute(query="roadmap")
    assert res_search.status == "success"
    assert res_search.data["count"] == 1
    assert res_search.data["emails"][0]["id"] == "msg_001"

    # Read email by ID
    read_tool = ReadEmailTool(client=client)
    res_read = await read_tool.execute(email_id="msg_001")
    assert res_read.status == "success"
    assert res_read.data["subject"] == "Project Update"
    assert "attached roadmap" in res_read.data["body"]

    # Read non-existent email
    res_bad = await read_tool.execute(email_id="does_not_exist")
    assert res_bad.status == "error"
    assert "not found" in res_bad.error_message.lower()


@pytest.mark.asyncio
async def test_direct_reply_email(tmp_path: Path):
    """Verify reply_email sends a direct reply via SMTP."""
    db = await setup_email_db(tmp_path)
    client, backend = create_mock_client()
    try:
        reply_tool = ReplyEmailTool(client=client, db=db)
        assert reply_tool.permission_tier == PermissionTier.HIGH

        res = await reply_tool.execute(
            email_id="msg_002",
            body="Thanks Bob, noted on the calendar.",
        )
        assert res.status == "success"
        assert len(backend.sent_messages) == 1
        sent = backend.sent_messages[0]
        assert "bob@refrigeration.com" in sent["to"][0]
        assert sent["subject"] == "Re: Cooling system maintenance"
        assert sent["body"] == "Thanks Bob, noted on the calendar."
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_email_permission_tiers():
    """Verify permission tiers for all email tools."""
    assert ReadEmailTool().permission_tier == PermissionTier.LOW
    assert ListEmailsTool().permission_tier == PermissionTier.LOW
    assert SearchEmailTool().permission_tier == PermissionTier.LOW
    assert DraftEmailTool().permission_tier == PermissionTier.MEDIUM
    assert SendEmailTool().permission_tier == PermissionTier.HIGH
    assert ReplyEmailTool().permission_tier == PermissionTier.HIGH


class MockOrganizerEmailLLM(BaseLLMClient):
    """Mock LLM simulating tool calling for OrganizerAgent."""

    def __init__(self, responses):
        self.responses = list(responses)

    async def generate(self, messages, tools=None, context=None):
        return self.responses.pop(0)

    async def stream(self, messages, context=None):
        yield "mock"

    async def generate_structured(self, messages, schema, context=None):
        return schema()


@pytest.mark.asyncio
async def test_organizer_agent_email_draft_flow(tmp_path: Path):
    """Test OrganizerAgent executing list_emails and draft_email via ToolRegistry."""
    db = await setup_email_db(tmp_path)
    client, _ = create_mock_client()
    try:
        registry = ToolRegistry()
        register_email_tools(registry, db=db, client=client)

        step1 = LLMResponse(
            tool_calls=[
                ToolCall(
                    id="call_list",
                    name="list_emails",
                    arguments={"from_": "Sarah", "since": "today"},
                )
            ]
        )
        step2 = LLMResponse(
            tool_calls=[
                ToolCall(
                    id="call_draft",
                    name="draft_email",
                    arguments={
                        "reply_to_id": "msg_001",
                        "body": "I'll review it by Thursday.",
                    },
                )
            ]
        )
        step3 = LLMResponse(
            content="I've drafted a reply to Sarah Jenkins saying: 'I'll review it by Thursday.' Would you like me to send it?",
            tool_calls=[],
        )

        mock_llm = MockOrganizerEmailLLM([step1, step2, step3])
        agent = OrganizerAgent(llm=mock_llm, tool_registry=registry)

        response = await agent.run(
            Message(role=Role.USER, content="Check emails from Sarah today and draft a reply saying I'll review it by Thursday")
        )

        assert "drafted a reply to sarah" in response.content.lower()
        assert len(response.tool_calls) == 2
        assert response.tool_calls[0].name == "list_emails"
        assert response.tool_calls[1].name == "draft_email"

        # Verify draft was saved in SQLite
        async with db.transaction() as conn:
            cursor = await conn.execute("SELECT COUNT(*) FROM email_drafts WHERE status = 'draft';")
            count = (await cursor.fetchone())[0]
            assert count == 1
    finally:
        await db.disconnect()
