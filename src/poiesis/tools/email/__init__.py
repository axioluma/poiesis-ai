"""
Email tools package for Organizer agent (TASK-035).
Exports reading, searching, drafting, sending, and replying tools and registration helper.
"""
from typing import Optional
from poiesis.core.tool_registry import ToolRegistry
from poiesis.database.connection import Database
from poiesis.tools.email.client import (
    BaseEmailBackend,
    EmailClient,
    IMAPSMTPEmailBackend,
    MockEmailBackend,
    get_email_client,
)
from poiesis.tools.email.common import (
    DraftEmail,
    DraftNotFoundError,
    EmailMessage,
    EmailNotFoundError,
    EmailOfflineError,
    EmailSummary,
    InvalidEmailError,
    ToolError,
)
from poiesis.tools.email.draft import DraftEmailTool, draft_email
from poiesis.tools.email.read import ListEmailsTool, ReadEmailTool, list_emails, read_email
from poiesis.tools.email.reply import ReplyEmailTool, reply_email
from poiesis.tools.email.search import SearchEmailTool, search_email
from poiesis.tools.email.send import SendEmailTool, send_email

__all__ = [
    # Models & Exceptions
    "EmailSummary",
    "EmailMessage",
    "DraftEmail",
    "ToolError",
    "EmailOfflineError",
    "EmailNotFoundError",
    "DraftNotFoundError",
    "InvalidEmailError",
    # Client & Backends
    "BaseEmailBackend",
    "IMAPSMTPEmailBackend",
    "MockEmailBackend",
    "EmailClient",
    "get_email_client",
    # Functions
    "read_email",
    "list_emails",
    "search_email",
    "draft_email",
    "send_email",
    "reply_email",
    # Tools
    "ReadEmailTool",
    "ListEmailsTool",
    "SearchEmailTool",
    "DraftEmailTool",
    "SendEmailTool",
    "ReplyEmailTool",
    # Registration
    "register_email_tools",
]


def register_email_tools(
    registry: ToolRegistry,
    db: Optional[Database] = None,
    client: Optional[EmailClient] = None,
) -> None:
    """Register email tools with the ToolRegistry for the Organizer agent."""
    active_client = client or get_email_client()
    tools = [
        ReadEmailTool(client=active_client),
        ListEmailsTool(client=active_client),
        SearchEmailTool(client=active_client),
        DraftEmailTool(client=active_client, db=db),
        SendEmailTool(client=active_client, db=db),
        ReplyEmailTool(client=active_client, db=db),
    ]
    for tool in tools:
        if tool.name not in registry._tools:
            registry.register(tool, schema=getattr(tool, "schema", None))
