"""
Email reply tool for Organizer agent (TASK-035).
Sends a direct reply to a specific email via SMTP (Tier 3 High Risk - requires confirmation).
"""
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from uuid import uuid4
from pydantic import AliasChoices, BaseModel, Field

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.models import EmailDraftModel, EmailDraftStatus
from poiesis.observability.logging import get_logger
from poiesis.tools.email.client import EmailClient, get_email_client
from poiesis.tools.email.common import (
    EmailNotFoundError,
    EmailOfflineError,
    InvalidEmailError,
    get_db,
)

logger = get_logger("tools.email.reply")


class ReplyEmailInput(BaseModel):
    email_id: str = Field(
        description="The ID or search query/sender of the email to reply to.",
        validation_alias=AliasChoices("email_id", "id", "query", "reply_to", "to", "recipient"),
    )
    body: str = Field(
        min_length=1,
        description="The content of the reply message.",
        validation_alias=AliasChoices("body", "content", "message", "text"),
    )


async def reply_email(
    email_id: str,
    body: str,
    client: Optional[EmailClient] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Send an immediate reply to an email via SMTP and log it as a sent draft in SQLite."""
    if not body or not body.strip():
        raise InvalidEmailError("Reply body cannot be empty.")

    active_client = client or get_email_client()
    original_email = await active_client.get_email(email_id=email_id)
    if not original_email:
        try:
            matches = await active_client.search_emails(query=email_id, limit=1)
            if matches:
                original_email = await active_client.get_email(email_id=matches[0].id)
        except Exception:
            pass
    if not original_email:
        raise EmailNotFoundError(f"Cannot reply: Original email with ID '{email_id}' was not found.")

    recipient = original_email.sender
    orig_sub = original_email.subject
    reply_subject = orig_sub if orig_sub.lower().startswith("re:") else f"Re: {orig_sub}"

    # Send via SMTP
    await active_client.send_email(
        to=[recipient],
        subject=reply_subject,
        body=body.strip(),
        in_reply_to=email_id,
    )

    # Record in email_drafts as sent
    active_db = await get_db(db)
    draft_id = str(uuid4())
    now = datetime.now(timezone.utc)
    model = EmailDraftModel(
        id=draft_id,
        to_addresses=recipient,
        cc_addresses=None,
        bcc_addresses=None,
        subject=reply_subject,
        body=body.strip(),
        status=EmailDraftStatus.SENT,
        created_at=now,
        updated_at=now,
    )
    rec = model.to_record()
    async with active_db.transaction() as conn:
        await conn.execute(
            """
            INSERT INTO email_drafts (id, to_addresses, cc_addresses, bcc_addresses, subject, body, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                rec["id"],
                rec["to_addresses"],
                rec["cc_addresses"],
                rec["bcc_addresses"],
                rec["subject"],
                rec["body"],
                rec["status"],
                rec["created_at"],
                rec["updated_at"],
            ),
        )

    logger.info("Email reply sent", email_id=email_id, to=recipient, subject=reply_subject)
    return {
        "status": "sent",
        "to": recipient,
        "subject": reply_subject,
        "email_id": email_id,
        "message": f"Reply successfully sent to '{recipient}' regarding '{reply_subject}'.",
    }


class ReplyEmailTool(BaseTool):
    """Tier 3 tool for replying to an email via SMTP. Requires explicit user confirmation."""
    name: str = "reply_email"
    description: str = "Send a direct reply to an email via SMTP. Requires user confirmation before sending."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.HIGH

    schema: ToolSchema = ToolSchema(
        name="reply_email",
        description="Send a direct reply to an email via SMTP. Requires user confirmation before sending.",
        parameters={
            "type": "object",
            "properties": {
                "email_id": {"type": "string", "description": "The ID of the email to reply to."},
                "query": {"type": "string", "description": "Sender name or query to reply to (alias for email_id, e.g. 'Rahul')."},
                "body": {"type": "string", "description": "The message body for the reply."},
            },
            "required": ["body"],
        },
    )

    def __init__(self, client: Optional[EmailClient] = None, db: Optional[Database] = None) -> None:
        self.client = client
        self.db = db

    async def execute(self, email_id: Optional[str] = None, body: Optional[str] = None, query: Optional[str] = None, **kwargs: Any) -> ToolResult:
        try:
            raw_payload: Dict[str, Any] = dict(kwargs)
            if email_id is not None:
                raw_payload["email_id"] = email_id
            elif query is not None:
                raw_payload["email_id"] = query
            if body is not None:
                raw_payload["body"] = body

            validated = ReplyEmailInput.model_validate(raw_payload)
            res = await reply_email(
                email_id=validated.email_id,
                body=validated.body,
                client=self.client,
                db=self.db,
            )
            return ToolResult(status="success", data=res)
        except EmailOfflineError as off_err:
            logger.warning("Email reply failed due to offline status", error=str(off_err))
            return ToolResult(
                status="error",
                error_message=f"Email service is currently offline or unreachable: {off_err}",
            )
        except Exception as exc:
            logger.error("Error replying to email", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
