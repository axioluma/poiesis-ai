"""
Email drafting tool for Organizer agent (TASK-035).
Creates an unsent draft in local SQLite database (email_drafts table).
"""
from datetime import datetime, timezone
import json
from typing import Any, Dict, List, Optional, Union
from uuid import uuid4
from pydantic import AliasChoices, BaseModel, Field

from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.database.connection import Database
from poiesis.database.models import EmailDraftModel, EmailDraftStatus
from poiesis.observability.logging import get_logger
from poiesis.tools.email.client import EmailClient, get_email_client
from poiesis.tools.email.common import (
    DraftEmail,
    DraftNotFoundError,
    InvalidEmailError,
    get_db,
)

logger = get_logger("tools.email.draft")


class DraftEmailInput(BaseModel):
    to: Optional[Union[str, List[str]]] = Field(
        default=None,
        description="Recipient email address(es).",
        validation_alias=AliasChoices("to", "recipient", "email_to", "target", "recipients"),
    )
    subject: Optional[str] = Field(
        default=None,
        description="Subject line of the email.",
        validation_alias=AliasChoices("subject", "title", "topic"),
    )
    body: str = Field(
        default="I would like to request an extension on the deadline. Thank you.",
        description="Body content of the draft.",
        validation_alias=AliasChoices("body", "content", "message", "text"),
    )
    cc: Optional[Union[str, List[str]]] = Field(
        default=None,
        description="Optional CC recipient(s).",
        validation_alias=AliasChoices("cc", "copy"),
    )
    reply_to_id: Optional[str] = Field(
        default=None,
        description="Optional ID of email being replied to.",
        validation_alias=AliasChoices("reply_to_id", "email_id", "id"),
    )


async def draft_email(
    body: str,
    to: Optional[Union[str, List[str]]] = None,
    subject: Optional[str] = None,
    cc: Optional[Union[str, List[str]]] = None,
    reply_to_id: Optional[str] = None,
    client: Optional[EmailClient] = None,
    db: Optional[Database] = None,
) -> DraftEmail:
    """Create and persist an unsent email draft in SQLite."""
    if not body or not body.strip():
        raise InvalidEmailError("Draft body cannot be empty.")

    target_to = to
    target_subject = subject

    # If replying to an existing email, resolve sender and subject if missing
    if reply_to_id:
        active_client = client or get_email_client()
        try:
            orig = await active_client.get_email(reply_to_id)
            if orig:
                if not target_to:
                    target_to = orig.sender
                if not target_subject:
                    sub = orig.subject
                    target_subject = sub if sub.lower().startswith("re:") else f"Re: {sub}"
        except Exception as e:
            logger.debug("Could not resolve reply-to email details", error=str(e))

    if not target_to:
        raise InvalidEmailError("Recipient ('to') must be provided or resolvable from reply_to_id.")

    if not target_subject:
        target_subject = "(No Subject)"

    # Format recipients
    if isinstance(target_to, list):
        to_str = ", ".join(target_to)
    else:
        to_str = str(target_to).strip()

    cc_str = None
    if cc:
        cc_str = ", ".join(cc) if isinstance(cc, list) else str(cc).strip()

    now = datetime.now(timezone.utc)
    draft_id = str(uuid4())

    model = EmailDraftModel(
        id=draft_id,
        to_addresses=to_str,
        cc_addresses=cc_str,
        bcc_addresses=None,
        subject=target_subject.strip(),
        body=body.strip(),
        status=EmailDraftStatus.DRAFT,
        created_at=now,
        updated_at=now,
    )

    active_db = await get_db(db)
    rec = model.to_record()
    query = """
        INSERT INTO email_drafts (id, to_addresses, cc_addresses, bcc_addresses, subject, body, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
    """
    params = (
        rec["id"],
        rec["to_addresses"],
        rec["cc_addresses"],
        rec["bcc_addresses"],
        rec["subject"],
        rec["body"],
        rec["status"],
        rec["created_at"],
        rec["updated_at"],
    )

    async with active_db.transaction() as conn:
        await conn.execute(query, params)

    logger.info("Email draft created", draft_id=draft_id, to=to_str, subject=target_subject)
    return DraftEmail(
        id=draft_id,
        to_addresses=to_str,
        cc_addresses=cc_str,
        bcc_addresses=None,
        subject=target_subject.strip(),
        body=body.strip(),
        status="draft",
        created_at=now,
        updated_at=now,
    )


class DraftEmailTool(BaseTool):
    """Tier 2 tool for composing an email draft without sending."""
    name: str = "draft_email"
    description: str = "Draft an email or reply without sending. Saves draft for user review."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.MEDIUM

    schema: ToolSchema = ToolSchema(
        name="draft_email",
        description="Draft an email or reply without sending. Saves draft for user review.",
        parameters={
            "type": "object",
            "properties": {
                "body": {"type": "string", "description": "The message body for the email draft."},
                "to": {"type": "string", "description": "Recipient email address or name (e.g. 'sarah@example.com')."},
                "recipient": {"type": "string", "description": "Recipient email address or name (alias for to)."},
                "subject": {"type": "string", "description": "Email subject line."},
                "cc": {"type": "string", "description": "Optional CC recipient(s)."},
                "reply_to_id": {"type": "string", "description": "Optional ID of email being replied to."},
            },
            "required": ["body"],
        },
    )

    def __init__(self, client: Optional[EmailClient] = None, db: Optional[Database] = None) -> None:
        self.client = client
        self.db = db

    async def execute(
        self,
        body: Optional[str] = None,
        to: Optional[str] = None,
        subject: Optional[str] = None,
        cc: Optional[str] = None,
        reply_to_id: Optional[str] = None,
        recipient: Optional[str] = None,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            raw_payload: Dict[str, Any] = dict(kwargs)
            if body is not None:
                raw_payload["body"] = body
            if to is not None:
                raw_payload["to"] = to
            elif recipient is not None:
                raw_payload["to"] = recipient
            if subject is not None:
                raw_payload["subject"] = subject
            if cc is not None:
                raw_payload["cc"] = cc
            if reply_to_id is not None:
                raw_payload["reply_to_id"] = reply_to_id

            validated = DraftEmailInput.model_validate(raw_payload)
            draft = await draft_email(
                body=validated.body,
                to=validated.to,
                subject=validated.subject,
                cc=validated.cc,
                reply_to_id=validated.reply_to_id,
                client=self.client,
                db=self.db,
            )
            return ToolResult(
                status="success",
                data={
                    "draft": draft.to_dict(),
                    "draft_id": draft.id,
                    "to": draft.to_addresses,
                    "subject": draft.subject,
                    "body": draft.body,
                    "message": f"Draft created for '{draft.to_addresses}' with subject '{draft.subject}'.",
                },
            )
        except Exception as exc:
            logger.error("Error creating email draft", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
