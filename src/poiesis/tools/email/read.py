"""
Email reading and querying tools for Organizer agent (TASK-035).
Fetches email headers, summaries, or full message bodies from IMAP.
"""
from datetime import datetime, time, timezone
from typing import Any, Dict, List, Optional, Union
from pydantic import BaseModel, Field

from poiesis.core.time_service import get_time_service
from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.observability.logging import get_logger
from poiesis.tools.email.client import EmailClient, get_email_client
from poiesis.tools.email.common import (
    EmailMessage,
    EmailNotFoundError,
    EmailOfflineError,
    EmailSummary,
)

logger = get_logger("tools.email.read")


def _parse_since_filter(since_val: Optional[Union[str, datetime]]) -> Optional[datetime]:
    """Parse 'today', date string, or datetime into timezone-aware start boundary."""
    if not since_val:
        return None
    ts = get_time_service()
    if isinstance(since_val, datetime):
        return since_val if since_val.tzinfo else since_val.replace(tzinfo=ts.user_timezone).astimezone(timezone.utc)

    val_str = str(since_val).strip().lower()
    if val_str == "today":
        return ts.start_of_day_utc(ts.today())
    if val_str == "yesterday":
        from datetime import timedelta
        return ts.start_of_day_utc(ts.today() - timedelta(days=1))

    try:
        dt = datetime.fromisoformat(val_str.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=ts.user_timezone).astimezone(timezone.utc)
    except Exception:
        return None


async def read_email(
    email_id: Optional[str] = None,
    from_: Optional[str] = None,
    sender: Optional[str] = None,
    client: Optional[EmailClient] = None,
) -> EmailMessage:
    """Fetch and return full email message content by ID or sender."""
    active_client = client or get_email_client()
    target_id = email_id

    # If email_id is missing, or is 'latest', 'recent', or a sender filter was given
    target_sender = sender or from_
    if not target_id or target_id.lower() in {"latest", "recent", "newest", "last"} or target_sender:
        summaries = await active_client.list_emails(from_=target_sender, limit=1)
        if not summaries:
            who = f" from '{target_sender}'" if target_sender else ""
            raise EmailNotFoundError(f"No recent emails found{who}.")
        target_id = summaries[0].id

    msg = await active_client.get_email(email_id=target_id)
    if not msg:
        # Try checking if target_id was passed as a sender name (e.g. email_id='Rahul')
        summaries = await active_client.list_emails(from_=target_id, limit=1)
        if summaries:
            msg = await active_client.get_email(email_id=summaries[0].id)
        if not msg:
            raise EmailNotFoundError(f"Email with ID or sender '{target_id}' was not found.")
    return msg


async def list_emails(
    query: Optional[str] = None,
    from_: Optional[str] = None,
    since: Optional[Union[str, datetime]] = None,
    limit: int = 10,
    client: Optional[EmailClient] = None,
) -> List[EmailSummary]:
    """List email headers/summaries matching query filters."""
    active_client = client or get_email_client()
    since_dt = _parse_since_filter(since)
    return await active_client.list_emails(
        query=query,
        from_=from_,
        since_date=since_dt,
        limit=limit,
    )


from pydantic import AliasChoices, BaseModel, Field


class ReadEmailInput(BaseModel):
    email_id: Optional[str] = Field(
        default=None,
        description="Unique message identifier in mailbox, or 'latest'.",
        validation_alias=AliasChoices("email_id", "id"),
    )
    from_: Optional[str] = Field(
        default=None,
        description="Sender name or email address filter.",
        validation_alias=AliasChoices("from_", "from", "sender", "query", "search"),
    )
    sender: Optional[str] = Field(
        default=None,
        description="Sender name or email address filter.",
        validation_alias=AliasChoices("sender", "from_", "from", "query", "search"),
    )
    query: Optional[str] = Field(
        default=None,
        description="Search term or sender name.",
        validation_alias=AliasChoices("query", "search", "q"),
    )


class ListEmailsInput(BaseModel):
    query: Optional[str] = Field(
        default=None,
        description="Keywords to match in subject or body.",
        validation_alias=AliasChoices("query", "search", "q", "subject"),
    )
    from_: Optional[str] = Field(
        default=None,
        description="Sender name or email address filter (e.g. 'Sarah').",
        validation_alias=AliasChoices("from_", "from", "sender"),
    )
    since: Optional[str] = Field(
        default=None,
        description="Date filter, e.g. 'today', 'yesterday', or ISO date.",
        validation_alias=AliasChoices("since", "date", "after", "time"),
    )
    limit: int = Field(
        default=10,
        description="Maximum number of emails to return.",
        validation_alias=AliasChoices("limit", "count", "max"),
    )


class ReadEmailTool(BaseTool):
    """Tier 1 tool for reading a full email message."""
    name: str = "read_email"
    description: str = "Read the full subject, sender, and body of a specific email message, or the latest email from a sender."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="read_email",
        description="Read the full subject, sender, and body of a specific email message, or the latest email from a sender.",
        parameters={
            "type": "object",
            "properties": {
                "email_id": {"type": "string", "description": "The unique ID of the email to read, or 'latest'."},
                "from_": {"type": "string", "description": "Sender name or email address to read the latest email from (e.g. 'Rahul')."},
            },
        },
    )

    def __init__(self, client: Optional[EmailClient] = None) -> None:
        self.client = client

    async def execute(
        self,
        email_id: Optional[str] = None,
        from_: Optional[str] = None,
        sender: Optional[str] = None,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            raw_payload: Dict[str, Any] = dict(kwargs)
            if email_id is not None:
                raw_payload["email_id"] = email_id
            if from_ is not None:
                raw_payload["from_"] = from_
            if sender is not None:
                raw_payload["sender"] = sender

            validated = ReadEmailInput.model_validate(raw_payload)
            target_id = validated.email_id
            target_from = validated.from_ or validated.sender or validated.query
            target_sender = validated.sender or validated.from_ or validated.query
            if not target_id and target_sender:
                target_id = "latest"

            email_msg = await read_email(
                email_id=target_id,
                from_=target_from,
                sender=target_sender,
                client=self.client,
            )
            return ToolResult(
                status="success",
                data={
                    "email": email_msg.to_dict(),
                    "id": email_msg.id,
                    "subject": email_msg.subject,
                    "sender": email_msg.sender,
                    "body": email_msg.body,
                    "date": email_msg.date.isoformat(),
                    "message": f"From: {email_msg.sender} | Subject: '{email_msg.subject}'\n\n{email_msg.body}",
                },
            )
        except EmailOfflineError as off_err:
            logger.warning("Email read failed due to offline status", error=str(off_err))
            return ToolResult(
                status="error",
                error_message=f"Email service is currently offline or unreachable: {off_err}",
            )
        except EmailNotFoundError as nf_err:
            return ToolResult(status="error", error_message=str(nf_err))
        except Exception as exc:
            logger.error("Error reading email", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))


class ListEmailsTool(BaseTool):
    """Tier 1 tool for listing incoming emails."""
    name: str = "list_emails"
    description: str = "List recent emails or search by sender ('Sarah') and date ('today')."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="list_emails",
        description="List recent emails or search by sender ('Sarah') and date ('today').",
        parameters={
            "type": "object",
            "properties": {
                "from_": {"type": "string", "description": "Filter emails by sender name or address (e.g. 'Sarah')."},
                "since": {"type": "string", "description": "Filter by date: 'today', 'yesterday', or ISO date."},
                "query": {"type": "string", "description": "Filter by keyword in subject or content."},
                "limit": {"type": "integer", "description": "Max number of emails to retrieve (default 10)."},
            },
        },
    )

    def __init__(self, client: Optional[EmailClient] = None) -> None:
        self.client = client

    async def execute(
        self,
        from_: Optional[str] = None,
        since: Optional[str] = None,
        query: Optional[str] = None,
        limit: int = 10,
        **kwargs: Any,
    ) -> ToolResult:
        try:
            raw_payload: Dict[str, Any] = dict(kwargs)
            if from_ is not None:
                raw_payload["from_"] = from_
            if since is not None:
                raw_payload["since"] = since
            if query is not None:
                raw_payload["query"] = query
            if limit is not None:
                raw_payload["limit"] = limit

            validated = ListEmailsInput.model_validate(raw_payload)
            summaries = await list_emails(
                query=validated.query,
                from_=validated.from_,
                since=validated.since,
                limit=validated.limit,
                client=self.client,
            )

            if not summaries:
                filter_info = []
                if from_:
                    filter_info.append(f"from '{from_}'")
                if since:
                    filter_info.append(f"since {since}")
                extra = f" ({', '.join(filter_info)})" if filter_info else ""
                return ToolResult(
                    status="success",
                    data={
                        "emails": [],
                        "count": 0,
                        "message": f"No emails found{extra}.",
                    },
                )

            ts = get_time_service()
            formatted = []
            for s in summaries:
                local_dt = ts.from_utc(s.date) if s.date else s.date
                time_str = local_dt.strftime("%b %d, %I:%M %p").replace(" 0", " ") if local_dt else ""
                formatted.append(f"• From: {s.sender} | Subject: '{s.subject}' ({time_str}) [ID: {s.id}]")

            summary_text = "\n".join(formatted)
            return ToolResult(
                status="success",
                data={
                    "emails": [s.to_dict() for s in summaries],
                    "count": len(summaries),
                    "summary": summary_text,
                    "message": f"Found {len(summaries)} emails:\n{summary_text}",
                },
            )
        except EmailOfflineError as off_err:
            logger.warning("Email list failed due to offline status", error=str(off_err))
            return ToolResult(
                status="error",
                error_message=f"Email service is currently offline or unreachable: {off_err}",
            )
        except Exception as exc:
            logger.error("Error listing emails", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
