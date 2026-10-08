"""
Email search tool for Organizer agent (TASK-035).
Queries mailbox across sender, subject, and message content.
"""
from typing import Any, Dict, List, Optional
from pydantic import AliasChoices, BaseModel, Field

from poiesis.core.time_service import get_time_service
from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolSchema
from poiesis.observability.logging import get_logger
from poiesis.tools.email.client import EmailClient, get_email_client
from poiesis.tools.email.common import EmailOfflineError, EmailSummary

logger = get_logger("tools.email.search")


class SearchEmailInput(BaseModel):
    query: Optional[str] = Field(
        default="",
        description="Keywords or text to search for across emails.",
        validation_alias=AliasChoices("query", "search", "q", "keywords", "term", "subject"),
    )
    sender: Optional[str] = Field(
        default=None,
        description="Sender name or email address filter.",
        validation_alias=AliasChoices("sender", "from_email", "from_user", "from_address", "from_"),
    )
    limit: int = Field(
        default=10,
        description="Maximum number of results to return.",
        validation_alias=AliasChoices("limit", "count", "max"),
    )


async def search_email(
    query: str,
    limit: int = 10,
    client: Optional[EmailClient] = None,
) -> List[EmailSummary]:
    """Search emails matching keywords in sender, subject, or message body."""
    active_client = client or get_email_client()
    return await active_client.search_emails(query=query, limit=limit)


class SearchEmailTool(BaseTool):
    """Tier 1 tool for searching email messages by keywords."""
    name: str = "search_email"
    description: str = "Search emails by keyword in subject, sender, or content."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="search_email",
        description="Search emails by keyword in subject, sender, or content.",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search term or phrase (e.g. 'quarterly report', 'Sarah')."},
                "sender": {"type": "string", "description": "Sender name or email address."},
                "limit": {"type": "integer", "description": "Maximum number of search results (default 10)."},
            },
        },
    )

    def __init__(self, client: Optional[EmailClient] = None) -> None:
        self.client = client

    async def execute(self, query: Optional[str] = None, limit: int = 10, **kwargs: Any) -> ToolResult:
        try:
            raw_payload: Dict[str, Any] = dict(kwargs)
            if query is not None:
                raw_payload["query"] = query
            if limit is not None:
                raw_payload["limit"] = limit

            validated = SearchEmailInput.model_validate(raw_payload)
            search_query = validated.query or ""
            if validated.sender:
                search_query = f"{validated.sender} {search_query}".strip()
            if not search_query:
                search_query = "all"

            summaries = await search_email(query=search_query, limit=validated.limit, client=self.client)

            if not summaries:
                return ToolResult(
                    status="success",
                    data={
                        "emails": [],
                        "count": 0,
                        "message": f"No emails found matching '{query}'.",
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
                    "message": f"Found {len(summaries)} matching emails:\n{summary_text}",
                },
            )
        except EmailOfflineError as off_err:
            logger.warning("Email search failed due to offline status", error=str(off_err))
            return ToolResult(
                status="error",
                error_message=f"Email service is currently offline or unreachable: {off_err}",
            )
        except Exception as exc:
            logger.error("Error searching emails", error=str(exc))
            return ToolResult(status="error", error_message=str(exc))
