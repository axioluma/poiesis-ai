"""
Email sending tool for Organizer agent (TASK-035).
Sends an existing draft or direct message via SMTP (Tier 3 High Risk - requires confirmation).
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from pydantic import AliasChoices, BaseModel, Field

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.models import EmailDraftModel, EmailDraftStatus
from poiesis.observability.logging import get_logger
from poiesis.tools.email.client import EmailClient, get_email_client
from poiesis.tools.email.common import (
    DraftNotFoundError,
    EmailOfflineError,
    InvalidEmailError,
    get_db,
)

logger = get_logger("tools.email.send")


class SendEmailInput(BaseModel):
    draft_id: Optional[str] = Field(
        default=None,
        description="The unique ID of the draft to send.",
        validation_alias=AliasChoices("draft_id", "id"),
    )
    to: Optional[str] = Field(
        default=None,
        description="Recipient address if sending without a pre-existing draft ID.",
        validation_alias=AliasChoices("to", "recipient", "email_to", "target", "recipients"),
    )
    subject: Optional[str] = Field(
        default=None,
        description="Subject line if sending without a pre-existing draft ID.",
        validation_alias=AliasChoices("subject", "title", "topic"),
    )
    body: Optional[str] = Field(
        default=None,
        description="Email body if sending without a pre-existing draft ID.",
        validation_alias=AliasChoices("body", "content", "message", "text"),
    )


async def send_email(
    draft_id: Optional[str] = None,
    to: Optional[str] = None,
    subject: Optional[str] = None,
    body: Optional[str] = None,
    client: Optional[EmailClient] = None,
    db: Optional[Database] = None,
) -> Dict[str, Any]:
    """Send an email draft via SMTP and update draft status in SQLite."""
    active_client = client or get_email_client()
    active_db = await get_db(db)

    target_to: List[str] = []
    target_subject: str = ""
    target_body: str = ""
    target_cc: Optional[List[str]] = None
    target_draft_id: Optional[str] = draft_id

    # 1. Resolve from draft if draft_id is provided or look for most recent draft if omitted
    if target_draft_id:
        async with active_db.transaction() as conn:
            cursor = await conn.execute(
                "SELECT * FROM email_drafts WHERE id = ?;",
                (target_draft_id,),
            )
            row = await cursor.fetchone()
            if not row:
                raise DraftNotFoundError(f"Draft with ID '{target_draft_id}' was not found.")
            draft_model = EmailDraftModel.from_row(dict(row))
            target_to = [t.strip() for t in draft_model.to_addresses.split(",") if t.strip()]
            target_subject = draft_model.subject
            target_body = draft_model.body
            if draft_model.cc_addresses:
                target_cc = [c.strip() for c in draft_model.cc_addresses.split(",") if c.strip()]
    elif to and body:
        target_to = [t.strip() for t in to.split(",") if t.strip()]
        target_subject = subject or "(No Subject)"
        target_body = body
    else:
        # Check for the latest pending draft matching recipient if provided, or latest overall
        async with active_db.transaction() as conn:
            row = None
            if to:
                cursor = await conn.execute(
                    "SELECT * FROM email_drafts WHERE status = 'draft' AND to_addresses LIKE ? ORDER BY created_at DESC LIMIT 1;",
                    (f"%{to}%",),
                )
                row = await cursor.fetchone()
            if not row:
                cursor = await conn.execute(
                    "SELECT * FROM email_drafts WHERE status = 'draft' ORDER BY created_at DESC LIMIT 1;"
                )
                row = await cursor.fetchone()
            if not row:
                raise InvalidEmailError("No draft found to send, and no recipient/body provided.")
            draft_model = EmailDraftModel.from_row(dict(row))
            target_draft_id = draft_model.id
            target_to = [t.strip() for t in draft_model.to_addresses.split(",") if t.strip()]
            target_subject = draft_model.subject
            target_body = draft_model.body
            if draft_model.cc_addresses:
                target_cc = [c.strip() for c in draft_model.cc_addresses.split(",") if c.strip()]

    # 2. Dispatch via SMTP
    await active_client.send_email(
        to=target_to,
        subject=target_subject,
        body=target_body,
        cc=target_cc,
    )

    # 3. Update draft record in SQLite if associated
    if target_draft_id:
        now_str = datetime.now(timezone.utc).isoformat()
        async with active_db.transaction() as conn:
            await conn.execute(
                "UPDATE email_drafts SET status = 'sent', updated_at = ? WHERE id = ?;",
                (now_str, target_draft_id),
            )

    logger.info("Email sent successfully", to=target_to, subject=target_subject, draft_id=target_draft_id)
    return {
        "status": "sent",
        "to": target_to,
        "subject": target_subject,
        "draft_id": target_draft_id,
        "message": f"Email successfully sent to {', '.join(target_to)} ('{target_subject}').",
    }


class SendEmailTool(BaseTool):
    """Tier 3 tool for sending an email via SMTP. Requires explicit user confirmation."""
    name: str = "send_email"
    description: str = "Send an email or pending draft via SMTP to a recipient."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.HIGH

    schema: ToolSchema = ToolSchema(
        name="send_email",
        description="Send an email or pending draft via SMTP to a recipient.",
        parameters={
            "type": "object",
            "properties": {
                "to": {"type": "string", "description": "Recipient name or email address to send the pending draft to (e.g. 'Rahul')."},
                "recipient": {"type": "string", "description": "Recipient name or email address (alias for to)."},
                "draft_id": {"type": "string", "description": "Optional specific ID of the draft to send."},
                "subject": {"type": "string", "description": "Email subject if sending directly."},
                "body": {"type": "string", "description": "Email body content if sending directly."},
            },
        },
    )

    def __init__(self, client: Optional[EmailClient] = None, db: Optional[Database] = None) -> None:
        self.client = client
        self.db = db

    async def execute(
        self,
        draft_id: Optional[str] = None,
        to: Optional[str] = None,
        subject: Optional[str] = None,
        body: Optional[str] = None,
        recipient: Optional[str] = None,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            raw_payload: Dict[str, Any] = dict(kwargs)
            if draft_id is not None:
                raw_payload["draft_id"] = draft_id
            if to is not None:
                raw_payload["to"] = to
            elif recipient is not None:
                raw_payload["to"] = recipient
            if subject is not None:
                raw_payload["subject"] = subject
            if body is not None:
                raw_payload["body"] = body

            validated = SendEmailInput.model_validate(raw_payload)
            res = await send_email(
                draft_id=validated.draft_id,
                to=validated.to,
                subject=validated.subject,
                body=validated.body,
                client=self.client,
                db=self.db,
            )
            return ToolResult(status="success", data=res)
        except EmailOfflineError as off_err:
            logger.warning("Email send failed due to offline status", error=str(off_err))
            return ToolResult(
                status="error",
                error_message=f"Email service is currently offline or unreachable: {off_err}",
            )
        except Exception as exc:
            logger.error("Error sending email", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
