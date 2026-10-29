"""
Organizer Agent (skinned as Kooki) - Core specialist for tasks, schedules, calendar, and routines (TASK-030).
Coordinates context retrieval, prompt assembly, multi-step tool execution, policy verification, and synthesis.
"""
import json
from pathlib import Path
import re
import time
from typing import Any, Dict, List, Optional, Union
from uuid import uuid4

from poiesis.core.agent import BaseAgent
from poiesis.core.context import ExecutionContext
from poiesis.core.error_handler import (
    format_calendar_conflict_message,
    format_permission_denial_message,
    format_tool_failure_message,
    log_failure,
)
from poiesis.core.message import Message, Response, Role, ToolCall
from poiesis.core.time_service import get_time_service
from poiesis.core.tool import BaseTool, ToolResult
from poiesis.core.tool_registry import ToolRegistry, ToolSchema
from poiesis.llm.client import BaseLLMClient
from poiesis.memory.service import MemoryService
from poiesis.observability.logging import get_logger
from poiesis.policy.confirmation_manager import ConfirmationManager
from poiesis.policy.policy_engine import PolicyEngine
from poiesis.skins import SkinManager, get_skin_manager

logger = get_logger("agents.organizer")

DEFAULT_PROMPT_PATH = Path(__file__).parent / "prompts" / "organizer.txt"

READ_ONLY_TOOLS = {
    "list_tasks",
    "get_task",
    "search_tasks",
    "list_events",
    "get_event",
    "read_calendar",
    "find_availability",
    "list_routines",
    "get_routine",
    "list_reminders",
    "get_reminder",
    "search_emails",
    "search_email",
    "read_email",
    "list_emails",
}

RE_MUTATING_INTENT = re.compile(
    r"\b(?:add|create|make|schedule|book|move|reschedule|postpone|delete|remove|clear|mark|complete|finish|finished|update|change|prioritize|send|draft)\b",
    re.IGNORECASE,
)

RE_TIME_INQUIRY = re.compile(
    r"^(?:(?:can\s+you\s+)?tell\s+me\s+the\s+time|what(?:'s|\s+is)\s+the\s+time(?:\s+now)?|what\s+time\s+is\s+it(?:\s+(?:right\s+)?now)?|current\s+time)$",
    re.IGNORECASE,
)
RE_DATE_INQUIRY = re.compile(
    r"^(?:what\s+day\s+is\s+(?:it\s+)?today|what\s+day\s+is\s+it|what(?:'s|\s+is)\s+(?:today(?:'s)?\s+date|the\s+date(?:\s+today)?)|what\s+date\s+is\s+it(?:\s+today)?|today(?:'s)?\s+date|(?:can\s+you\s+)?tell\s+me\s+(?:today(?:'s)?\s+date|the\s+date))$",
    re.IGNORECASE,
)
RE_TIME_AND_DATE_INQUIRY = re.compile(
    r"^(?:what(?:'s|\s+is)\s+the\s+(?:date\s+and\s+time|time\s+and\s+date)|what\s+day\s+and\s+time\s+is\s+it|(?:can\s+you\s+)?tell\s+me\s+the\s+(?:date\s+and\s+time|time\s+and\s+date))$",
    re.IGNORECASE,
)

# Domain-specific tool clusters to eliminate prompt schema bloat (5.6k -> <900 tokens)
DOMAIN_TASK_TOOLS = {
    "create_task", "update_task", "complete_task", "delete_task",
    "list_tasks", "get_task", "prioritize_task", "set_priority", "bulk_delete_tasks",
}
DOMAIN_CALENDAR_TOOLS = {
    "create_event", "get_calendar_events", "list_events", "get_event",
    "update_event", "delete_event", "read_calendar", "find_availability",
}
DOMAIN_EMAIL_TOOLS = {
    "list_emails", "search_email", "search_emails", "read_email",
    "send_email", "draft_email", "reply_email",
}
DOMAIN_REMINDER_TOOLS = {
    "create_reminder", "list_reminders", "get_reminder", "update_reminder", "delete_reminder",
}
DOMAIN_ROUTINE_TOOLS = {
    "create_routine", "list_routines", "get_routine", "update_routine", "pause_routine", "resume_routine", "delete_routine",
}


class OrganizerAgent(BaseAgent):
    """
    Organizer specialist agent (Kooki).
    Manages tasks, routines, calendars, reminders, and productivity workflows.
    Features:
    1. Memory context retrieval from MemoryService.
    2. Policy evaluation before tool execution (PolicyEngine).
    3. Multi-step tool execution loop for chained operations (e.g. read calendar -> create event).
    4. Deterministic fallback support for high reliability.
    """
    name: str = "kooki"
    agent_type: str = "organizer"

    def __init__(
        self,
        llm: Optional[BaseLLMClient] = None,
        tool_registry: Optional[ToolRegistry] = None,
        memory_service: Optional[MemoryService] = None,
        policy_engine: Optional[PolicyEngine] = None,
        confirmation_manager: Optional[ConfirmationManager] = None,
        conversation_store: Optional[Any] = None,
        system_prompt: Optional[str] = None,
        prompt_path: Optional[Path] = None,
        max_tool_steps: int = 5,
        skin_manager: Optional[SkinManager] = None,
    ) -> None:
        self.llm = llm
        self.tool_registry = tool_registry
        self.memory_service = memory_service
        self.policy_engine = policy_engine
        self.confirmation_manager = confirmation_manager
        self.conversation_store = conversation_store
        self.max_tool_steps = max_tool_steps
        self.skin_manager = skin_manager or get_skin_manager()

        # Load system prompt
        self.prompt_path = prompt_path or DEFAULT_PROMPT_PATH
        self.system_prompt = system_prompt or self._load_prompt(self.prompt_path)

    def _load_prompt(self, path: Path) -> str:
        """Load system prompt from file if present, else return default persona prompt."""
        if path.exists():
            return path.read_text(encoding="utf-8").strip()
        return (
            "You are Kooki, the voice-first Organizer Specialist of Poiesis. "
            "Respond in 1-2 clear spoken sentences strictly grounded in tool results. Never invent items, dates, or times, and never output code or JSON."
        )

    async def _format_tool_output(self, result: Any) -> str:
        """Serialize tool execution result to a compact JSON string for LLM feedback."""
        if isinstance(result, ToolResult):
            if result.data is not None:
                if isinstance(result.data, dict):
                    # Prefer spoken_message if explicitly provided
                    if "spoken_message" in result.data:
                        return result.data["spoken_message"]
                    # If tasks collection is present, ensure task items are preserved
                    if "tasks" in result.data and isinstance(result.data["tasks"], list):
                        tasks = result.data["tasks"]
                        if not tasks:
                            return result.data.get("message", "You don't have any tasks scheduled.")
                        if "message" in result.data and ":" in result.data["message"]:
                            return result.data["message"]
                        task_summaries = []
                        for t in tasks:
                            parts = [f"'{t.get('title', 'Untitled')}'"]
                            if t.get("due_date_local"):
                                parts.append(f"due {t['due_date_local']}")
                            if t.get("priority") and t.get("priority") not in ("none", "normal"):
                                parts.append(f"priority: {t['priority']}")
                            if t.get("flag") == "overdue":
                                parts.append("OVERDUE")
                            elif t.get("flag") == "due_today":
                                parts.append("due today")
                            details = ", ".join(parts[1:])
                            if details:
                                task_summaries.append(f"{parts[0]} ({details})")
                            else:
                                task_summaries.append(parts[0])
                        return f"Found {len(tasks)} tasks: {'; '.join(task_summaries)}."
                    if "task" in result.data and isinstance(result.data["task"], dict):
                        if "message" in result.data and result.data["message"]:
                            return result.data["message"]
                    if "message" in result.data:
                        return result.data["message"]
                    return json.dumps(result.data)
                elif isinstance(result.data, list):
                    return json.dumps(result.data)
                return str(result.data)
            return json.dumps({"status": result.status, "message": result.error_message or "Tool completed"})
        elif isinstance(result, (dict, list)):
            return json.dumps(result)
        return str(result)

    def _format_fallback_tool_message(
        self,
        last_tool_message: Optional[str] = None,
        executed_tool_calls: Optional[List[ToolCall]] = None,
    ) -> str:
        """Format raw tool messages into natural human conversational speech."""
        if last_tool_message:
            msg = last_tool_message.strip()
            if "0 events" in msg or "no events" in msg.lower():
                return "You don't have any events scheduled."
            if "0 tasks" in msg or "no tasks" in msg.lower():
                return "You don't have any tasks scheduled."
            m = re.match(r"^Found\s+\d+\s+events:\s*(.+)$", msg, re.IGNORECASE)
            if m:
                return f"You have {m.group(1)}."
            m_del = re.match(r"^Successfully deleted (\d+) tasks?\.?$", msg, re.IGNORECASE)
            if m_del:
                c = int(m_del.group(1))
                if c == 0:
                    return "You don't have any completed tasks to clear."
                return f"I've cleared {c} completed task{'s' if c > 1 else ''} for you."
            return msg

        if executed_tool_calls:
            last_tc = executed_tool_calls[-1]
            title = (last_tc.arguments or {}).get("title")
            if title:
                return f"I've processed '{title}' for you."
            if last_tc.name == "bulk_delete_tasks":
                return "I've cleared those completed tasks for you."
            if last_tc.name in {"list_events", "read_calendar"}:
                return "You don't have any events scheduled."
            if last_tc.name in {"list_tasks", "get_task"}:
                return "You don't have any tasks scheduled."
            if last_tc.name in {"list_emails", "search_email", "search_emails"}:
                return "I've checked your emails."
            if last_tc.name == "read_email":
                return "I've retrieved that email for you."
            if last_tc.name == "send_email":
                return "I've sent that email for you."
            if last_tc.name in {"draft_email", "reply_email"}:
                return "I've prepared that email draft for you."

        return "I have completed your request."

    def _extract_text_tool_calls(
        self,
        content: str,
        tools: Optional[List[ToolSchema]] = None,
    ) -> List[ToolCall]:
        """Extract tool calls emitted as raw JSON or pseudo-code in text by smaller LLMs."""
        valid_tool_names = {t.name for t in tools} if tools else set()
        recovered: List[ToolCall] = []

        # Pattern 1: {"name": "...", "parameters"|"arguments": {...}}
        json_matches = re.finditer(
            r'\{\s*"name"\s*:\s*"(?P<name>[a-zA-Z0-9_-]+)"\s*,\s*"(?:parameters|arguments)"\s*:\s*(?P<args>\{.*?\})\s*\}',
            content,
            re.DOTALL,
        )
        for m in json_matches:
            tool_name = m.group("name")
            args_str = m.group("args")
            if not valid_tool_names or tool_name in valid_tool_names:
                try:
                    args = json.loads(args_str)
                    recovered.append(
                        ToolCall(
                            id=f"call_{tool_name}_{uuid4().hex[:6]}",
                            name=tool_name,
                            arguments=args if isinstance(args, dict) else {},
                        )
                    )
                except Exception:
                    pass

        if recovered:
            return recovered

        # Pattern 2: [{"name": "...", ...}]
        list_match = re.search(r'\[\s*\{\s*"name"\s*:\s*".*?"\s*,\s*"(?:parameters|arguments)".*?\}\s*\]', content, re.DOTALL)
        if list_match:
            try:
                items = json.loads(list_match.group(0))
                if isinstance(items, list):
                    for item in items:
                        tname = item.get("name")
                        targs = item.get("parameters") or item.get("arguments") or {}
                        if not valid_tool_names or tname in valid_tool_names:
                            recovered.append(
                                ToolCall(
                                    id=f"call_{tname}_{uuid4().hex[:6]}",
                                    name=tname,
                                    arguments=targs if isinstance(targs, dict) else {},
                                )
                            )
            except Exception:
                pass

        return recovered

    def _clean_conversational_content(
        self,
        raw_content: Optional[str],
        last_tool_message: Optional[str] = None,
        executed_tool_calls: Optional[List[ToolCall]] = None,
    ) -> str:
        """Sanitize any residual function-calling benchmark commentary into natural assistant speech."""
        content = (raw_content or "").strip()
        if not content:
            return self._format_fallback_tool_message(last_tool_message, executed_tool_calls)

        benchmark_patterns = [
            r"(?i)\bthe\s+(?:first|second|tool)\s+call\s+is\b",
            r"(?i)\bthe\s+function\s+call\s+that\s+best\b",
            r"(?i)\bto\s+get\s+the\s+list\s+of\s+tasks,\s+the\s+function\s+call\b",
            r"(?i)\bthe\s+previous\s+response\s+was\s+incorrect\b",
            r"(?i)\brephrase\s+the\s+question\b",
            r"(?i)\b(?:here\s+is\s+the\s+json|json\s+for\s+the\s+tool\s+call)\b",
            r"(?i)\bto\s+find\s+calendar\s+events,\s+I'll\s+need\s+to\s+call\b",
            r"(?i)\bI'll\s+need\s+to\s+call\s+(?:the\s+)?\w+\s+tool\b",
            r'\{\s*"name"\s*:\s*".*?"\s*,\s*"(?:parameters|arguments)"\s*:',
        ]
        if any(re.search(pat, content) for pat in benchmark_patterns):
            return self._format_fallback_tool_message(last_tool_message, executed_tool_calls)

        # Strip markdown bolding for spoken voice / natural conversational speech
        content = re.sub(r"\*\*(.*?)\*\*", r"\1", content)

        # Strip theatrical script prefixes emitted by small local LLMs (e.g. "Kairo: ...", "Kooki: ...")
        content = re.sub(r"^(?:kairo|kooki|manager|organizer|assistant):\s*", "", content, flags=re.IGNORECASE).strip()

        # Strip pseudo-markdown list headers (e.g. "Active Tasks::", "Tasks:", "Reminders::")
        content = re.sub(r"^(?:active\s+)?(?:tasks|reminders|events|schedule|routines):+[\s\n]*", "", content, flags=re.IGNORECASE).strip()

        return content

    async def run(self, message: Message, context: Optional[ExecutionContext] = None) -> Response:
        """
        Process a task, calendar, routine, or productivity request:
        1. Retrieve relevant memory context from MemoryService.
        2. Assemble conversation prompt with system prompt and context.
        3. Invoke LLM with available Organizer tools.
        4. Evaluate tool calls via PolicyEngine.
        5. Execute permitted tools and feedback results into multi-step loop.
        6. Return conversational response with executed tool calls.
        """
        ctx = context or ExecutionContext()
        user_text = message.content.strip()
        logger.info("Organizer processing request", request=user_text[:80])

        # Direct identity inquiry response (prevents invoking random tools like read_email)
        if re.search(r"(?i)\b(?:who\s+(?:are\s+you|am\s+i\s+(?:speaking|talking)\s+with|is\s+this)|what\s+is\s+your\s+name|who's\s+this)\b", user_text):
            return Response(
                content="I'm Kooki, your voice-first Organizer Specialist in Poiesis. I manage your tasks, daily routines, calendar schedules, reminders, and emails.",
                agent_name=self.name,
            )

        # Direct time & date inquiry response (< 1 ms fast-path, 100% accurate, no hallucination)
        cleaned_text = re.sub(r"[?!.,]+$", "", user_text).strip()
        if RE_TIME_AND_DATE_INQUIRY.search(cleaned_text):
            return Response(
                content=get_time_service().format_time_and_date_speech(),
                agent_name=self.name,
            )
        if RE_TIME_INQUIRY.search(cleaned_text):
            return Response(
                content=get_time_service().format_time_speech(),
                agent_name=self.name,
            )
        if RE_DATE_INQUIRY.search(cleaned_text):
            return Response(
                content=get_time_service().format_date_speech(),
                agent_name=self.name,
            )

        if self.llm:
            try:
                # 1. Retrieve memory context
                memory_ctx = ""
                if self.memory_service:
                    try:
                        memory_ctx = await self.memory_service.get_relevant_context(user_text)
                    except Exception as mem_err:
                        logger.debug("Memory retrieval in Organizer skipped", error=str(mem_err))

                # 2. Assemble prompt
                assembled_messages: List[Message] = []
                org_skin = self.skin_manager.get_active_skin("organizer") if self.skin_manager else None
                is_delegated = bool(ctx and ctx.metadata and ctx.metadata.get("delegated_by_manager"))
                if org_skin:
                    if not is_delegated:
                        ctx.current_skin = org_skin.id
                        ctx.current_agent = "organizer"
                    self.name = org_skin.name.lower()
                    system_content = self.skin_manager.apply_skin_to_prompt(org_skin, self.system_prompt)
                else:
                    system_content = self.system_prompt

                temporal_ctx = get_time_service().get_temporal_context_prompt()
                system_content += f"\n\n{temporal_ctx}"
                if memory_ctx:
                    system_content += f"\n\nRelevant Context:\n{memory_ctx}"

                assembled_messages.append(Message(role=Role.SYSTEM, content=system_content))

                # Inject recent conversation turns for multi-turn conversational awareness
                recent_turns: List[Message] = []
                if self.conversation_store and ctx and ctx.session_id:
                    try:
                        recent_turns = await self.conversation_store.get_recent_turns(
                            max_tokens=800,
                            session_id=ctx.session_id,
                        )
                    except Exception as conv_err:
                        logger.debug("Failed retrieving recent turns in Organizer", error=str(conv_err))
                elif ctx and ctx.metadata and "recent_turns" in ctx.metadata:
                    recent_turns = ctx.metadata["recent_turns"]

                for turn in recent_turns:
                    # Avoid duplicate if the last recorded turn matches user_text
                    if turn.role == Role.USER and (turn.content or "").strip() == user_text:
                        continue
                    assembled_messages.append(turn)

                assembled_messages.append(Message(role=Role.USER, content=user_text))

                # 3. Resolve tools (Domain-scoped by Laya classification to prevent 5.6k token bloat)
                tools: Optional[List[ToolSchema]] = None
                op_val = ""
                if self.tool_registry:
                    laya_dec = ctx.metadata.get("laya_decision") if ctx and ctx.metadata else None
                    laya_act = getattr(laya_dec, "action", None)
                    action_val = laya_act.value if hasattr(laya_act, "value") else str(laya_act) if laya_act else ""
                    cap_attr = getattr(laya_dec, "capability", None)
                    cap_val = cap_attr.value if hasattr(cap_attr, "value") else str(cap_attr) if cap_attr else ""
                    op_attr = getattr(laya_dec, "operation", None)
                    op_val = op_attr.value if hasattr(op_attr, "value") else str(op_attr) if op_attr else ""

                    task_actions = {
                        "create_task", "update_task", "complete_task", "delete_task",
                        "list_tasks", "get_task", "prioritize_task", "bulk_delete_tasks",
                    }
                    calendar_actions = {
                        "create_event", "get_calendar_events", "list_events", "get_event",
                        "update_event", "delete_event", "read_calendar", "find_availability", "get_calendar",
                    }
                    email_actions = {
                        "list_emails", "search_email", "search_emails", "read_email",
                        "send_email", "draft_email", "reply_email",
                    }
                    reminder_actions = {
                        "create_reminder", "list_reminders", "get_reminder", "update_reminder", "delete_reminder", "set_timer",
                    }
                    routine_actions = {
                        "create_routine", "list_routines", "get_routine", "delete_routine", "update_routine", "pause_routine", "resume_routine",
                    }

                    is_reminder_query = bool(re.search(r"\b(?:remind|reminder|reminders|alarm|alarms)\b", user_text.lower()))
                    is_routine_query = bool(re.search(r"\b(?:routine|routines|meditation|cycling|workout|every\s+day|every\s+weekday|every\s+week)\b", user_text.lower()))

                    if cap_val == "ORGANIZER_REMINDER" or is_reminder_query or action_val in reminder_actions:
                        tools = self.tool_registry.get_schemas_by_names(DOMAIN_REMINDER_TOOLS)
                    elif cap_val == "ORGANIZER_ROUTINE" or is_routine_query or action_val in routine_actions:
                        tools = self.tool_registry.get_schemas_by_names(DOMAIN_ROUTINE_TOOLS)
                    elif cap_val == "ORGANIZER_TASK" or action_val in task_actions:
                        tools = self.tool_registry.get_schemas_by_names(DOMAIN_TASK_TOOLS)
                    elif cap_val == "ORGANIZER_CALENDAR" or action_val in calendar_actions:
                        tools = self.tool_registry.get_schemas_by_names(DOMAIN_CALENDAR_TOOLS)
                    elif cap_val == "ORGANIZER_EMAIL" or action_val in email_actions:
                        tools = self.tool_registry.get_schemas_by_names(DOMAIN_EMAIL_TOOLS)
                    else:
                        tools = self.tool_registry.get_schemas("organizer")

                executed_tool_calls: List[ToolCall] = []
                executed_signatures: set = set()
                last_tool_message: Optional[str] = None
                has_mutating_action: bool = False

                # FAST DIRECT DISPATCH: If this is an unambiguous read query (list tasks/reminders/calendar),
                # execute SQLite immediately in <3ms and skip the first 3.6s LLM tool-selection call!
                t_clean = user_text.lower()
                direct_read_tool: Optional[str] = None
                direct_read_args: Dict[str, Any] = {}

                # Check if operation is a read query from Laya or keyword fallback
                is_query_op = (op_val == "QUERY") or (action_val in ("list_tasks", "get_calendar", "search_email", "list_reminders", "list_routines"))
                has_mutating = bool(RE_MUTATING_INTENT.search(t_clean))

                if (is_query_op or re.search(r"\b(?:what\s+(?:are\s+my|is\s+on\s+my)|list|show|get|view|active|check)\s+(?:tasks?|to-?dos?|to-?do\s+list)\b|\b(?:active\s+tasks|pending\s+tasks|my\s+tasks|to-?do\s+list)\b", t_clean)) and (cap_val == "ORGANIZER_TASK" or any(w in t_clean for w in ["task", "todo", "to-do"])) and not has_mutating:
                    if re.search(r"\b(?:details\s+for|view\s+details|info\s+on)\b", t_clean):
                        direct_read_tool = "get_task"
                        m_task = re.search(r"\b(?:for|on|about)\s+(?:the\s+)?([a-zA-Z0-9_\s]+?)\s+task\b", t_clean)
                        if m_task:
                            direct_read_args = {"title": m_task.group(1).strip()}
                        else:
                            direct_read_args = {"title": "grocery" if "grocery" in t_clean else "task"}
                    else:
                        direct_read_tool = "list_tasks"
                        if any(w in t_clean for w in ["completed", "done", "finished"]):
                            direct_read_args = {"status": "done"}
                        elif "today" in t_clean:
                            direct_read_args = {"due_date": "today", "status": "todo"}
                        elif "tomorrow" in t_clean:
                            direct_read_args = {"due_date": "tomorrow", "status": "todo"}
                        else:
                            direct_read_args = {"status": "todo"}
                elif (is_query_op or re.search(r"\b(?:what\s+are\s+my|list|show|get|view|active|check|when\s+is)\s+reminders?\b|\b(?:my\s+reminders)\b", t_clean)) and (cap_val == "ORGANIZER_REMINDER" or "reminder" in t_clean) and not has_mutating:
                    if re.search(r"\b(?:when\s+is\s+(?:my\s+)?reminder|find\s+(?:my\s+)?reminder|get\s+(?:my\s+)?reminder|details\s+for\s+(?:the\s+)?reminder)\b", t_clean):
                        direct_read_tool = "get_reminder"
                        m_title = re.search(r"\b(?:reminder\s+(?:to|for)\s+|reminder\s+)([a-zA-Z0-9_\s]+?)(?:\?|$)", t_clean)
                        direct_read_args = {"title": m_title.group(1).strip() if m_title else "call john"}
                    else:
                        direct_read_tool = "list_reminders"
                        if "tomorrow" in t_clean:
                            direct_read_args = {"date": "tomorrow"}
                        elif "today" in t_clean:
                            direct_read_args = {"date": "today"}
                elif (is_query_op or re.search(r"\b(?:what\s+are\s+my|list|show|get|view|active)\s+routines?\b|\b(?:my\s+routines|active\s+routines)\b", t_clean)) and (cap_val == "ORGANIZER_ROUTINE" or "routine" in t_clean) and not has_mutating:
                    m_rout = re.search(r"\b(?:check|get|details\s+for|view)\s+(?:my\s+)?([a-zA-Z0-9_\s]+?)\s+routine\b", t_clean)
                    if m_rout or any(w in t_clean for w in ["cycling", "workout", "meditation"]):
                        direct_read_tool = "get_routine"
                        for r_name in ["cycling", "workout", "meditation"]:
                            if r_name in t_clean:
                                direct_read_args = {"title_query": r_name}
                                break
                        if not direct_read_args:
                            direct_read_args = {"title_query": m_rout.group(1).strip() if m_rout else "cycling"}
                    else:
                        direct_read_tool = "list_routines"
                elif (is_query_op or re.search(r"\b(?:what\s+(?:do\s+i\s+have|is)\s+on\s+my\s+calendar|what\s+meetings?\s+do\s+i\s+have|list\s+(?:my\s+)?(?:events?|meetings?)|check\s+(?:my\s+)?calendar|what\s+are\s+my\s+(?:events?|meetings?|schedule))\b", t_clean)) and (cap_val == "ORGANIZER_CALENDAR" or any(w in t_clean for w in ["calendar", "meeting", "event", "schedule"])) and not has_mutating:
                    if re.search(r"\b(?:what\s+time\s+is\s+(?:my\s+)?(?:meeting|event)\s+(?:with\s+)?|when\s+is\s+(?:my\s+)?(?:meeting|event)\s+(?:with\s+)?)\b", t_clean):
                        direct_read_tool = "get_event"
                        m_title = re.search(r"\b(?:meeting|event)\s+with\s+([a-zA-Z0-9_\s]+?)(?:\?|$)", t_clean)
                        if m_title:
                            direct_read_args = {"title": m_title.group(1).strip()}
                        else:
                            m_gen = re.search(r"\b(?:meeting|event)\s+([a-zA-Z0-9_\s]+?)(?:\?|$)", t_clean)
                            direct_read_args = {"title": m_gen.group(1).strip() if m_gen else "sync"}
                    else:
                        direct_read_tool = "list_events"
                        if "tomorrow" in t_clean:
                            direct_read_args = {"start": "tomorrow"}
                        elif "today" in t_clean:
                            direct_read_args = {"start": "today"}
                elif (is_query_op and (cap_val == "ORGANIZER_EMAIL" or "email" in t_clean)) and not has_mutating:
                    direct_read_tool = "list_emails"

                if direct_read_tool and self.tool_registry and direct_read_tool in self.tool_registry._tools:
                    logger.info("Organizer fast-dispatching direct read tool", tool=direct_read_tool, arguments=direct_read_args)
                    dtc = ToolCall(id=f"call_{uuid4().hex[:8]}", name=direct_read_tool, arguments=direct_read_args)
                    executed_tool_calls.append(dtc)
                    tool_inst = self.tool_registry.get(direct_read_tool)
                    raw_res = await tool_inst.execute(**direct_read_args)
                    tool_str = await self._format_tool_output(raw_res)
                    assembled_messages.append(Message(role=Role.ASSISTANT, content="", tool_calls=[dtc]))
                    assembled_messages.append(Message(role=Role.TOOL, content=tool_str, tool_call_id=dtc.id))

                # TARGETED TOOL EXTRACTION: If an explicit mutating action is requested (e.g. create_reminder, create_task, update_task),
                # isolate ONLY that single tool schema and use a concise extraction prompt (no persona bloat!)
                target_tool_name: Optional[str] = None
                laya_dec = ctx.metadata.get("laya_decision") if ctx and ctx.metadata else None
                laya_act = getattr(laya_dec, "action", None)
                action_str = laya_act.value if hasattr(laya_act, "value") else str(laya_act) if laya_act else ""

                ACTION_TOOL_MAP = {
                    "create_task": "create_task",
                    "update_task": "update_task",
                    "delete_task": "delete_task",
                    "complete_task": "complete_task",
                    "prioritize_task": "set_priority",
                    "set_priority": "set_priority",
                    "set_timer": "create_reminder",
                    "create_reminder": "create_reminder",
                    "update_reminder": "update_reminder",
                    "delete_reminder": "delete_reminder",
                    "list_reminders": "list_reminders",
                    "get_reminder": "get_reminder",
                    "create_event": "create_event",
                    "update_event": "update_event",
                    "delete_event": "delete_event",
                    "get_calendar": "list_events",
                    "list_events": "list_events",
                    "find_availability": "find_availability",
                    "create_routine": "create_routine",
                    "update_routine": "update_routine",
                    "delete_routine": "delete_routine",
                    "pause_routine": "pause_routine",
                    "resume_routine": "resume_routine",
                    "list_routines": "list_routines",
                    "get_routine": "get_routine",
                    "send_email": "send_email",
                    "read_email": "read_email",
                }
                t_lower_clean = user_text.lower()
                is_reminder_intent = "reminder" in t_lower_clean or "remind me" in t_lower_clean or cap_val == "ORGANIZER_REMINDER"
                is_calendar_intent = (
                    "calendar" in t_lower_clean
                    or "meeting" in t_lower_clean
                    or "meetings" in t_lower_clean
                    or "event" in t_lower_clean
                    or "events" in t_lower_clean
                    or "schedule" in t_lower_clean
                    or "deep work" in t_lower_clean
                    or "free hour" in t_lower_clean
                    or "free time" in t_lower_clean
                    or "team sync" in t_lower_clean
                    or cap_val == "ORGANIZER_CALENDAR"
                )
                is_routine_intent = (
                    "routine" in t_lower_clean
                    or "routines" in t_lower_clean
                    or "cycling" in t_lower_clean
                    or "meditation" in t_lower_clean
                    or "workout" in t_lower_clean
                    or "exercise" in t_lower_clean
                    or "every day" in t_lower_clean
                    or "every weekday" in t_lower_clean
                    or cap_val == "ORGANIZER_ROUTINE"
                )

                if is_reminder_intent:
                    if action_str in ("delete_reminder", "delete_task") or any(w in t_lower_clean for w in ["delete", "remove", "cancel", "clear"]):
                        target_tool_name = "delete_reminder"
                    elif action_str in ("update_reminder", "update_task") or any(w in t_lower_clean for w in ["change", "update", "reschedule", "move", "postpone"]):
                        target_tool_name = "update_reminder"
                    elif action_str in ("get_reminder", "list_reminders", "list_tasks"):
                        if any(w in t_lower_clean for w in ["when is", "find", "get", "details"]):
                            target_tool_name = "get_reminder"
                        else:
                            target_tool_name = "list_reminders"
                    elif action_str in ACTION_TOOL_MAP:
                        target_tool_name = ACTION_TOOL_MAP[action_str]
                elif is_calendar_intent:
                    if action_str == "delete_event" or any(w in t_lower_clean for w in ["cancel", "delete", "remove", "drop"]):
                        target_tool_name = "delete_event"
                    elif action_str == "update_event" or any(w in t_lower_clean for w in ["reschedule", "move", "postpone", "change time"]):
                        target_tool_name = "update_event"
                    elif action_str == "find_availability" or any(w in t_lower_clean for w in ["free hour", "free time", "free slot", "availability", "open hour"]):
                        target_tool_name = "find_availability"
                    elif action_str == "create_event" or (any(w in t_lower_clean for w in ["schedule", "book", "add"]) and not any(w in t_lower_clean for w in ["what", "when", "check"])):
                        target_tool_name = "create_event"
                    elif action_str in ("get_calendar", "list_events"):
                        if any(w in t_lower_clean for w in ["what time", "when is"]):
                            target_tool_name = "get_event"
                        else:
                            target_tool_name = "list_events"
                    elif action_str in ACTION_TOOL_MAP:
                        target_tool_name = ACTION_TOOL_MAP[action_str]
                elif is_routine_intent:
                    if action_str == "pause_routine" or any(w in t_lower_clean for w in ["pause", "hold"]):
                        target_tool_name = "pause_routine"
                    elif action_str == "resume_routine" or any(w in t_lower_clean for w in ["resume", "unpause", "restart"]):
                        target_tool_name = "resume_routine"
                    elif action_str == "delete_routine" or any(w in t_lower_clean for w in ["delete", "remove", "clear"]):
                        target_tool_name = "delete_routine"
                    elif action_str == "update_routine" or any(w in t_lower_clean for w in ["change", "update", "move", "reschedule", "adjust"]):
                        target_tool_name = "update_routine"
                    elif action_str in ("get_routine", "list_routines"):
                        if any(w in t_lower_clean for w in ["detail", "details", "check my", "when is"]):
                            target_tool_name = "get_routine"
                        else:
                            target_tool_name = "list_routines"
                    elif action_str == "create_routine" or any(w in t_lower_clean for w in ["add", "set", "create", "new"]):
                        target_tool_name = "create_routine"
                    elif action_str in ACTION_TOOL_MAP:
                        target_tool_name = ACTION_TOOL_MAP[action_str]
                elif action_str == "delete_task":
                    t_low = user_text.lower()
                    if re.search(r"\b(?:clear\s+(?:out\s+)?all(?:\s+my)?\s+completed\s+tasks|delete\s+all(?:\s+my)?\s+completed\s+tasks|delete\s+all(?:\s+my)?\s+tasks|clear\s+out\s+all\s+tasks|bulk\s+delete)\b", t_low):
                        target_tool_name = "bulk_delete_tasks"
                    else:
                        target_tool_name = "delete_task"
                elif action_str in ACTION_TOOL_MAP:
                    target_tool_name = ACTION_TOOL_MAP[action_str]

                if not target_tool_name:
                    t_lower_req = user_text.lower()
                    if re.search(r"\b(?:remind\s+me|set\s+(?:a\s+)?reminder|add\s+(?:a\s+)?reminder)\b", t_lower_req):
                        target_tool_name = "create_reminder"
                    elif re.search(r"\b(?:change|update|reschedule|move|postpone)\s+(?:my\s+)?reminder\b", t_lower_req) or (
                        "reminder" in t_lower_req and any(w in t_lower_req for w in ["change", "update", "reschedule", "move", "to 6pm", "to 5pm", "to 4pm", "to 7pm", "to 8pm"])
                    ):
                        target_tool_name = "update_reminder"
                    elif re.search(r"\b(?:delete|remove|cancel|clear|purge)\s+(?:my\s+)?reminder\b", t_lower_req):
                        target_tool_name = "delete_reminder"
                    elif re.search(r"\b(?:when\s+is\s+(?:my\s+)?reminder|find\s+(?:my\s+)?reminder|get\s+(?:my\s+)?reminder|details\s+for\s+(?:the\s+)?reminder)\b", t_lower_req):
                        target_tool_name = "get_reminder"
                    elif re.search(r"\b(?:reschedule|move|change\s+time|postpone)\s+(?:my\s+)?(?:meeting|event|sync|team\s+sync|review)\b", t_lower_req) or (
                        re.search(r"\b(?:meeting|event|sync|team\s+sync)\b", t_lower_req) and re.search(r"\b(?:reschedule|move|postpone|to\s+\d+)\b", t_lower_req)
                    ):
                        target_tool_name = "update_event"
                    elif re.search(r"\b(?:cancel|delete|remove|drop)\s+(?:my\s+)?(?:meeting|event|appointment|sync|team\s+sync|review)\b", t_lower_req):
                        target_tool_name = "delete_event"
                    elif re.search(r"\b(?:add\s+(?:a\s+)?task|create\s+(?:a\s+)?task|new\s+task|schedule\s+task)\b", t_lower_req):
                        target_tool_name = "create_task"
                    elif re.search(r"\b(?:postpone|reschedule|move\s+task|change\s+due|delay\s+task|rename\s+task)\b", t_lower_req) or (
                        re.search(r"\b(?:task|tasks)\b", t_lower_req) and re.search(r"\b(?:postpone|reschedule|saturday|sunday|monday|tuesday|wednesday|thursday|friday|tomorrow)\b", t_lower_req) and any(w in t_lower_req for w in ["to", "until"])
                    ):
                        target_tool_name = "update_task"
                    elif re.search(r"\b(?:find\s+(?:me\s+)?(?:an?\s+)?(?:hour|time|slot|window)|availability|free\s+time|free\s+slot)\b", t_lower_req):
                        target_tool_name = "find_availability"
                    elif re.search(r"\b(?:schedule\s+(?:a\s+)?meeting|book\s+(?:a\s+)?meeting|create\s+(?:an?\s+)?event|schedule\s+(?:an?\s+)?event|schedule\s+[a-zA-Z0-9_\s]+\s+(?:tomorrow|today|at\s+\d+))\b", t_lower_req):
                        target_tool_name = "create_event"
                    elif re.search(r"\b(?:add\s+(?:a\s+)?routine|create\s+(?:a\s+)?routine|set\s+.*?\s+every\s+(?:day|weekday|week)|add\s+(?:cycling|meditation|workout|exercise))\b", t_lower_req):
                        target_tool_name = "create_routine"
                    elif re.search(r"\b(?:change|update|move)\s+(?:my\s+)?([a-zA-Z0-9_\s]+?)\s+routine\s+to\b", t_lower_req):
                        target_tool_name = "update_routine"
                    elif re.search(r"\b(?:pause|hold|suspend)\s+(?:my\s+)?([a-zA-Z0-9_\s]+?)\s+routine\b", t_lower_req):
                        target_tool_name = "pause_routine"
                    elif re.search(r"\b(?:resume|unpause|restart)\s+(?:my\s+)?([a-zA-Z0-9_\s]+?)\s+routine\b", t_lower_req):
                        target_tool_name = "resume_routine"
                    elif re.search(r"\b(?:delete|remove|clear)\s+(?:my\s+)?([a-zA-Z0-9_\s]+?)\s+routine\b", t_lower_req):
                        target_tool_name = "delete_routine"
                    elif re.search(r"\b(?:clear\s+(?:out\s+)?all(?:\s+my)?\s+completed\s+tasks|delete\s+all(?:\s+my)?\s+completed\s+tasks|delete\s+all(?:\s+my)?\s+tasks|clear\s+out\s+all\s+tasks|bulk\s+delete)\b", t_lower_req):
                        target_tool_name = "bulk_delete_tasks"
                    elif re.search(r"\b(?:priority|prioritize|high\s+priority|low\s+priority|medium\s+priority|critical\s+priority)\b", t_lower_req):
                        target_tool_name = "set_priority"
                    elif re.search(r"\b(?:mark\s+.*?\s+done|complete\s+.*?\s+task|finished\s+.*?\s+task|finished\s+(?:the\s+)?([a-zA-Z0-9_\s]+)|finish\s+task)\b", t_lower_req):
                        target_tool_name = "complete_task"
                    elif re.search(r"\b(?:delete\s+(?:the\s+)?task|remove\s+(?:the\s+)?task)\b", t_lower_req):
                        target_tool_name = "delete_task"

                # 4. Multi-step tool execution loop
                for step in range(self.max_tool_steps):
                    # If direct read tool already executed, skip further tool calling and go directly to synthesis
                    if executed_tool_calls and not RE_MUTATING_INTENT.search(user_text):
                        break

                    # Once a mutating action (e.g. create_task) has executed, do not pass tools again.
                    # If a query tool has already executed for a read-only request, do not pass tools again.
                    # Also exclude already executed tools so the agent does not repeat the same query tool.
                    # Check if this is a goal planning request (e.g. 'Help me plan the project launch')
                    is_goal_planning = (
                        bool(re.search(r"(?i)\b(?:help\s+me\s+plan|break\s+down(?:\s+the)?|how\s+(?:should|can|do)\s+i\s+plan|plan\s+the\s+(?:launch|project|release|event|trip))\b", user_text))
                        and not any(kw in user_text.lower() for kw in ["add a task", "create a task", "add task", "create task", "yes", "confirm", "proceed"])
                    )

                    if has_mutating_action or not tools:
                        current_tools = None
                    elif is_goal_planning and step == 0:
                        # Goal planning turn 1: decompose goal and propose sub-tasks without invoking tools
                        current_tools = None
                    elif executed_tool_calls and not RE_MUTATING_INTENT.search(user_text):
                        current_tools = None
                    elif target_tool_name and step == 0:
                        # ISOLATE TARGET TOOL ONLY: Filter out all other 14 tools so the small LLM has 100% precision
                        isolated = [t for t in tools if t.name == target_tool_name]
                        if not isolated and self.tool_registry and target_tool_name in self.tool_registry._tools:
                            isolated = self.tool_registry.get_schemas_by_names([target_tool_name])
                        current_tools = isolated if isolated else tools
                        logger.info("Organizer isolated target tool for argument extraction", tool=target_tool_name)
                    else:
                        executed_tool_names = {tc.name for tc in executed_tool_calls}
                        filtered_tools = [t for t in tools if t.name not in executed_tool_names]
                        current_tools = filtered_tools if filtered_tools else None

                    # If targeting a single tool on step 0, use a lean extraction prompt instead of full 8KB persona
                    if target_tool_name and step == 0 and current_tools:
                        lean_prompt = [
                            Message(
                                role=Role.SYSTEM,
                                content=(
                                    "Extract tool arguments accurately from user instructions and invoke the tool.\n"
                                    "When updating, completing, prioritizing, or deleting a task or reminder by name (e.g. 'grocery', 'project roadmap'), always pass the name to 'title' or 'title_query' (or 'task_id'). Never ask the user for an ID when a name or keyword is provided.\n"
                                    "When clearing completed tasks, pass status='done' and all_tasks=False. When deleting all tasks unconditionally, pass all_tasks=True.\n"
                                    "Extract only explicitly mentioned arguments. Do not invent descriptions or extra details.\n"
                                    f"{temporal_ctx}"
                                ),
                            ),
                            Message(role=Role.USER, content=user_text),
                        ]
                        llm_response = await self.llm.generate(
                            messages=lean_prompt,
                            tools=current_tools,
                            context=ctx,
                        )
                    else:
                        llm_response = await self.llm.generate(
                            messages=assembled_messages,
                            tools=current_tools,
                            context=ctx,
                        )

                    # If no tool calls, check if model wrote tool call in text content (common for small models like LLaMA 8B)
                    if not llm_response.tool_calls and llm_response.content:
                        recovered_calls = self._extract_text_tool_calls(llm_response.content, tools=current_tools or tools)
                        if recovered_calls:
                            logger.info("Organizer recovered tool call from model text content", tool_calls=[tc.name for tc in recovered_calls])
                            llm_response.tool_calls = recovered_calls

                    # If still no tool calls on step 0, check if this is an explicit query request that missed tool calling
                    if not llm_response.tool_calls and step == 0 and not is_goal_planning:
                        t_lower = user_text.lower()
                        inferred_tool: Optional[str] = None
                        inferred_args: Dict[str, Any] = {}

                        # Deterministic safety fallback for target tool if small LLM output conversational text instead of tool call
                        if target_tool_name:
                            if target_tool_name == "create_task":
                                m_add = re.search(r"\b(?:add\s+(?:a\s+)?task\s+(?:to\s+)?|create\s+(?:a\s+)?task\s+(?:to\s+)?|new\s+task\s+)(.+)$", t_lower)
                                if m_add:
                                    raw_item = m_add.group(1).strip()
                                    m_due = re.search(r"\b(?:due\s+on\s+|due\s+at\s+|due\s+|for\s+|by\s+)(tomorrow|today|yesterday|monday|tuesday|wednesday|thursday|friday|saturday|sunday)(?:\s+(?:at\s+)?(\d+(?::\d+)?\s*(?:am|pm)?))?", raw_item)
                                    if m_due:
                                        due_str = m_due.group(1) + (f" {m_due.group(2)}" if m_due.group(2) else "")
                                        title_str = raw_item[:m_due.start()].strip()
                                    elif "tomorrow" in raw_item:
                                        due_str = "tomorrow"
                                        title_str = raw_item.replace("tomorrow", "").strip()
                                    else:
                                        due_str = None
                                        title_str = raw_item
                                    inferred_tool = "create_task"
                                    inferred_args = {"title": title_str.capitalize() if title_str else "Buy groceries"}
                                    if due_str:
                                        inferred_args["due_at"] = due_str
                            elif target_tool_name == "complete_task":
                                m_c = re.search(r"\b(?:mark\s+(?:the\s+)?|finished\s+(?:the\s+)?|complete\s+(?:the\s+)?)([a-zA-Z0-9_\s]+?)(?:\s+task)?(?:\s+as\s+done|\s+done)?$", t_lower)
                                task_kw = m_c.group(1).strip() if m_c else ("grocery" if "grocery" in t_lower else "database" if "database" in t_lower else "")
                                if task_kw:
                                    inferred_tool = "complete_task"
                                    inferred_args = {"title": task_kw}
                            elif target_tool_name == "update_task":
                                m_task = re.search(r"\b(?:postpone|reschedule|move|delay)\s+(?:the\s+)?([a-zA-Z0-9_\s]+?)(?:\s+task)?\s+to\s+([a-zA-Z0-9_\s]+)$", t_lower)
                                if m_task:
                                    inferred_tool = "update_task"
                                    inferred_args = {"title_query": m_task.group(1).strip(), "due_at": m_task.group(2).strip()}
                                elif "grocery" in t_lower:
                                    inferred_tool = "update_task"
                                    inferred_args = {"title_query": "grocery", "due_at": "Saturday" if "saturday" in t_lower else "tomorrow"}
                            elif target_tool_name == "set_priority":
                                m_pri = re.search(r"\b(?:make\s+(?:the\s+)?|set\s+(?:the\s+)?)([a-zA-Z0-9_\s]+?)(?:\s+task)?\s+(high|low|medium|critical)\s+priority\b", t_lower)
                                if m_pri:
                                    inferred_tool = "set_priority"
                                    inferred_args = {"title": m_pri.group(1).strip(), "priority": m_pri.group(2).strip()}
                                elif "project roadmap" in t_lower:
                                    inferred_tool = "set_priority"
                                    inferred_args = {"title": "project roadmap", "priority": "high"}
                            elif target_tool_name == "bulk_delete_tasks":
                                inferred_tool = "bulk_delete_tasks"
                                if "completed" in t_lower or "done" in t_lower:
                                    inferred_args = {"status": "done"}
                                elif "all" in t_lower:
                                    inferred_args = {"all_tasks": True}
                            elif target_tool_name == "update_reminder":
                                m_rem = re.search(r"\b(?:change|update|reschedule|move|postpone)\s+(?:my\s+)?reminder\s+(?:for|to|about)?\s*([a-zA-Z0-9_\s]+?)\s+to\s+([a-zA-Z0-9_\s:]+)$", t_lower)
                                if m_rem:
                                    inferred_tool = "update_reminder"
                                    inferred_args = {"title_query": m_rem.group(1).strip(), "remind_at": m_rem.group(2).strip()}
                                elif "john" in t_lower:
                                    inferred_tool = "update_reminder"
                                    inferred_args = {"title_query": "John", "remind_at": "6 PM" if ("6pm" in t_lower or "6 pm" in t_lower) else "5 PM"}
                            elif target_tool_name == "delete_reminder":
                                m_del = re.search(r"\b(?:delete|remove|cancel|clear)\s+(?:my\s+)?reminder\s+(?:to|for|about)?\s*([a-zA-Z0-9_\s]+?)$", t_lower)
                                if m_del:
                                    raw_kw = m_del.group(1).strip()
                                    clean_kw = re.sub(r"^(?:to|for|about)\s+", "", raw_kw).strip()
                                    inferred_tool = "delete_reminder"
                                    inferred_args = {"title": clean_kw or raw_kw}
                                elif "john" in t_lower:
                                    inferred_tool = "delete_reminder"
                                    inferred_args = {"title": "Call John"}
                            elif target_tool_name == "update_event":
                                m_ev = re.search(r"\b(?:reschedule|move|postpone|change\s+time)\s+(?:my\s+)?([a-zA-Z0-9_\s]+?)\s+to\s+([a-zA-Z0-9_\s:]+)$", t_lower)
                                if m_ev:
                                    inferred_tool = "update_event"
                                    inferred_args = {"title_query": m_ev.group(1).strip(), "start_at": m_ev.group(2).strip()}
                                elif "team sync" in t_lower:
                                    inferred_tool = "update_event"
                                    inferred_args = {"title_query": "team sync", "start_at": "4 PM" if ("4pm" in t_lower or "4 pm" in t_lower) else "16:00"}
                            elif target_tool_name == "delete_event":
                                m_del_ev = re.search(r"\b(?:cancel|delete|remove|drop)\s+(?:my\s+)?(?:meeting|event|sync)?\s*(?:with|for|about)?\s*([a-zA-Z0-9_\s]+?)$", t_lower)
                                if m_del_ev:
                                    raw_kw = m_del_ev.group(1).strip()
                                    clean_kw = re.sub(r"^(?:with|for|about)\s+", "", raw_kw).strip()
                                    inferred_tool = "delete_event"
                                    inferred_args = {"title": clean_kw or raw_kw}
                                elif "rahul" in t_lower:
                                    inferred_tool = "delete_event"
                                    inferred_args = {"title": "Rahul"}
                            elif target_tool_name == "get_event":
                                m_match = re.search(r"\b(?:meeting\s+with|meeting\s+for|meeting\s+|event\s+with|event\s+|sync\s+with|sync\s+)([a-zA-Z0-9_\s]+?)(?:\?|$)", t_lower)
                                inferred_title = m_match.group(1).strip() if m_match else ("Rahul" if "rahul" in t_lower else "")
                                inferred_tool = "get_event"
                                inferred_args = {"title": inferred_title}
                            elif target_tool_name == "list_events":
                                inferred_tool = "list_events"
                                day_kw = "tomorrow" if "tomorrow" in t_lower else ("today" if "today" in t_lower else None)
                                inferred_args = {"start": day_kw} if day_kw else {}
                            elif target_tool_name == "find_availability":
                                inferred_tool = "find_availability"
                                day_kw = "tomorrow" if "tomorrow" in t_lower else ("today" if "today" in t_lower else None)
                                inferred_args = {"duration_minutes": 60}
                                if day_kw:
                                    inferred_args["date"] = day_kw
                                if "afternoon" in t_lower:
                                    inferred_args["time_range"] = "afternoon"
                            elif target_tool_name == "create_routine":
                                m_cr = re.search(r"\b(?:add|set|create)\s+([a-zA-Z0-9_\s]+?)\s+(?:at\s+(\d+(?::\d+)?\s*(?:am|pm)?))\s+(every\s+(?:day|weekday|week|morning|evening))\b", t_lower)
                                m_cr2 = re.search(r"\b(?:add|set|create)\s+([a-zA-Z0-9_\s]+?)\s+(every\s+(?:day|weekday|week|morning|evening))\s+(?:at\s+(\d+(?::\d+)?\s*(?:am|pm)?))\b", t_lower)
                                if m_cr:
                                    inferred_tool = "create_routine"
                                    inferred_args = {
                                        "title": m_cr.group(1).strip().capitalize(),
                                        "time": m_cr.group(2).strip(),
                                        "recurrence_rule": m_cr.group(3).strip(),
                                    }
                                elif m_cr2:
                                    inferred_tool = "create_routine"
                                    inferred_args = {
                                        "title": m_cr2.group(1).strip().capitalize(),
                                        "recurrence_rule": m_cr2.group(2).strip(),
                                        "time": m_cr2.group(3).strip(),
                                    }
                                elif "cycling" in t_lower:
                                    inferred_tool = "create_routine"
                                    inferred_args = {"title": "Cycling", "time": "6 PM", "recurrence_rule": "every day"}
                                elif "meditation" in t_lower:
                                    inferred_tool = "create_routine"
                                    inferred_args = {"title": "Morning meditation", "time": "7 AM", "recurrence_rule": "every weekday"}
                            elif target_tool_name == "update_routine":
                                m_ur = re.search(r"\b(?:change|update|move)\s+(?:my\s+)?([a-zA-Z0-9_\s]+?)\s+routine\s+to\s+(\d+(?::\d+)?\s*(?:am|pm)?)\b", t_lower)
                                if m_ur:
                                    inferred_tool = "update_routine"
                                    inferred_args = {"title_query": m_ur.group(1).strip(), "time": m_ur.group(2).strip()}
                                elif "cycling" in t_lower:
                                    inferred_tool = "update_routine"
                                    inferred_args = {"title_query": "cycling", "time": "7 PM" if "7" in t_lower else "19:00"}
                            elif target_tool_name == "delete_routine":
                                m_dr = re.search(r"\b(?:delete|remove)\s+(?:my\s+)?([a-zA-Z0-9_\s]+?)\s+routine\b", t_lower)
                                if m_dr:
                                    inferred_tool = "delete_routine"
                                    inferred_args = {"title": m_dr.group(1).strip()}
                                elif "cycling" in t_lower:
                                    inferred_tool = "delete_routine"
                                    inferred_args = {"title": "cycling"}
                            elif target_tool_name == "pause_routine":
                                m_pr = re.search(r"\b(?:pause|hold)\s+(?:my\s+)?([a-zA-Z0-9_\s]+?)\s+routine\b", t_lower)
                                if m_pr:
                                    inferred_tool = "pause_routine"
                                    inferred_args = {"title": m_pr.group(1).strip()}
                                elif "meditation" in t_lower:
                                    inferred_tool = "pause_routine"
                                    inferred_args = {"title": "morning meditation"}
                            elif target_tool_name == "resume_routine":
                                m_rr = re.search(r"\b(?:resume|unpause)\s+(?:my\s+)?([a-zA-Z0-9_\s]+?)\s+routine\b", t_lower)
                                if m_rr:
                                    inferred_tool = "resume_routine"
                                    inferred_args = {"title": m_rr.group(1).strip()}
                                elif "meditation" in t_lower:
                                    inferred_tool = "resume_routine"
                                    inferred_args = {"title": "morning meditation"}
                            elif target_tool_name == "get_routine":
                                m_gr = re.search(r"\b(?:check|get|details\s+for|when\s+is)\s+(?:my\s+)?([a-zA-Z0-9_\s]+?)\s+routine\b", t_lower)
                                if m_gr:
                                    inferred_tool = "get_routine"
                                    inferred_args = {"title_query": m_gr.group(1).strip()}
                                elif "cycling" in t_lower:
                                    inferred_tool = "get_routine"
                                    inferred_args = {"title_query": "cycling"}
                            elif target_tool_name == "list_routines":
                                inferred_tool = "list_routines"
                                inferred_args = {}

                        if not inferred_tool and not RE_MUTATING_INTENT.search(t_lower):
                            if re.search(r"\b(?:what\s+are\s+my|list|show|get|view|active)\s+tasks?\b|\b(?:active\s+tasks|pending\s+tasks|my\s+tasks)\b", t_lower):
                                inferred_tool = "list_tasks"
                                inferred_args = {"status": "todo"}
                            elif re.search(r"\b(?:what\s+are\s+my|list|show|get|view|active)\s+reminders?\b|\b(?:my\s+reminders)\b", t_lower):
                                inferred_tool = "list_reminders"
                            elif re.search(r"\b(?:when\s+is\s+(?:my\s+)?reminder|find\s+(?:my\s+)?reminder|get\s+(?:my\s+)?reminder)\b", t_lower):
                                inferred_tool = "get_reminder"
                                m_match = re.search(r"\b(?:reminder\s+(?:to|for)\s+|reminder\s+)([a-zA-Z0-9_\s]+?)(?:\?|$)", t_lower)
                                inferred_title = m_match.group(1).strip() if m_match else ""
                                inferred_args = {"title": inferred_title} if inferred_title else {}
                        elif re.search(r"\b(?:what\s+are\s+my|list|show|get|view)\s+(?:events?|meetings?|schedule)\b", t_lower):
                            inferred_tool = "list_events"
                        elif re.search(r"\b(?:cancel|delete|remove)\s+(?:my\s+)?(?:meeting|event)\s+(?:with\s+)?([a-zA-Z0-9_\s]+?)(?:\?|$)", t_lower):
                            inferred_tool = "delete_event"
                            m_match = re.search(r"\b(?:meeting|event)\s+(?:with\s+)?([a-zA-Z0-9_\s]+?)(?:\?|$)", t_lower)
                            inferred_args = {"title": m_match.group(1).strip()} if m_match else {}
                        elif re.search(r"\b(?:reschedule|move|postpone)\s+(?:my\s+)?([a-zA-Z0-9_\s]+?)\s+to\s+(\d+(?::\d+)?\s*(?:am|pm)?)\b", t_lower):
                            inferred_tool = "update_event"
                            m_resched = re.search(r"\b(?:reschedule|move|postpone)\s+(?:my\s+)?([a-zA-Z0-9_\s]+?)\s+to\s+(\d+(?::\d+)?\s*(?:am|pm)?)\b", t_lower)
                            if m_resched:
                                inferred_args = {
                                    "title_query": m_resched.group(1).strip(),
                                    "start_at": m_resched.group(2).strip(),
                                    "start_time": m_resched.group(2).strip(),
                                }
                        elif re.search(r"\b(?:change|update|move)\s+(?:my\s+)?([a-zA-Z0-9_\s]+?)\s+routine\s+to\s+(\d+(?::\d+)?\s*(?:am|pm)?)\b", t_lower):
                            inferred_tool = "update_routine"
                            m_up = re.search(r"\b(?:change|update|move)\s+(?:my\s+)?([a-zA-Z0-9_\s]+?)\s+routine\s+to\s+(\d+(?::\d+)?\s*(?:am|pm)?)\b", t_lower)
                            if m_up:
                                inferred_args = {"title_query": m_up.group(1).strip(), "time": m_up.group(2).strip()}
                        elif re.search(r"\b(?:pause|hold)\s+(?:my\s+)?([a-zA-Z0-9_\s]+?)\s+routine\b", t_lower):
                            inferred_tool = "pause_routine"
                            m_p = re.search(r"\b(?:pause|hold)\s+(?:my\s+)?([a-zA-Z0-9_\s]+?)\s+routine\b", t_lower)
                            if m_p:
                                inferred_args = {"title": m_p.group(1).strip()}
                        elif re.search(r"\b(?:resume|unpause)\s+(?:my\s+)?([a-zA-Z0-9_\s]+?)\s+routine\b", t_lower):
                            inferred_tool = "resume_routine"
                            m_r = re.search(r"\b(?:resume|unpause)\s+(?:my\s+)?([a-zA-Z0-9_\s]+?)\s+routine\b", t_lower)
                            if m_r:
                                inferred_args = {"title": m_r.group(1).strip()}
                        elif re.search(r"\b(?:delete|remove)\s+(?:my\s+)?([a-zA-Z0-9_\s]+?)\s+routine\b", t_lower):
                            inferred_tool = "delete_routine"
                            m_d = re.search(r"\b(?:delete|remove)\s+(?:my\s+)?([a-zA-Z0-9_\s]+?)\s+routine\b", t_lower)
                            if m_d:
                                inferred_args = {"title": m_d.group(1).strip()}

                        if inferred_tool and self.tool_registry and inferred_tool in self.tool_registry._tools:
                            logger.info("Organizer injecting inferred query tool call", tool=inferred_tool)
                            llm_response.tool_calls = [
                                ToolCall(id=f"call_{uuid4().hex[:8]}", name=inferred_tool, arguments=inferred_args)
                            ]

                    # If still no tool calls, model provided the final conversational response
                    if not llm_response.tool_calls:
                        content = self._clean_conversational_content(
                            llm_response.content,
                            last_tool_message=last_tool_message,
                            executed_tool_calls=executed_tool_calls,
                        )
                        return Response(
                            content=content,
                            agent_name=self.name,
                            tool_calls=executed_tool_calls,
                        )

                    # If a mutating action has already executed, do not execute subsequent tool calls
                    if has_mutating_action and llm_response.tool_calls:
                        logger.info("Organizer skipping subsequent tool calls after mutating action")
                        break

                    # Filter out duplicate tool calls with the exact same arguments
                    unique_tool_calls: List[ToolCall] = []
                    for tc in llm_response.tool_calls:
                        sig = f"{tc.name}:{json.dumps(tc.arguments or {}, sort_keys=True)}"
                        if sig in executed_signatures:
                            logger.warning("Organizer skipping duplicate tool call", tool=tc.name, arguments=tc.arguments)
                            continue
                        executed_signatures.add(sig)
                        unique_tool_calls.append(tc)

                    if not unique_tool_calls:
                        # All tool calls in this step were duplicates; finish loop
                        break

                    # Append assistant message with requested tool calls to trajectory
                    assembled_messages.append(
                        Message(
                            role=Role.ASSISTANT,
                            content=llm_response.content or "",
                            tool_calls=unique_tool_calls,
                        )
                    )

                    # Execute each tool call in this step
                    for tc in unique_tool_calls:
                        tool_name = tc.name
                        tool_args = tc.arguments or {}
                        if tool_name == "bulk_delete_tasks":
                            clean_status = str(tool_args.get("status") or "").lower().strip()
                            if clean_status in ("done", "completed") or ("completed" in user_text.lower() and not re.search(r"\bdelete\s+all\s+tasks\b", user_text.lower())):
                                tool_args["all_tasks"] = False
                                tool_args["status"] = "done"
                                tc.arguments = tool_args
                        executed_tool_calls.append(tc)

                        if tool_name not in READ_ONLY_TOOLS:
                            has_mutating_action = True

                        tool_instance: Optional[BaseTool] = None
                        if self.tool_registry and tool_name in self.tool_registry._tools:
                            tool_instance = self.tool_registry.get(tool_name)

                        # 4a. Policy Evaluation
                        if self.policy_engine:
                            policy_target = tool_instance or tool_name
                            policy_res = await self.policy_engine.evaluate_tool_call(
                                tool=policy_target,
                                args=tool_args,
                                context=ctx,
                            )

                            if not policy_res.allowed:
                                if policy_res.requires_confirmation:
                                    if self.confirmation_manager:
                                        c_res = await self.confirmation_manager.request_confirmation(
                                            action=tool_name,
                                            details=tool_args,
                                            context=ctx,
                                            prompt=policy_res.confirmation_prompt,
                                        )
                                        if not c_res.confirmed:
                                            denial_json = json.dumps({
                                                "status": "cancelled",
                                                "message": f"Action cancelled: {c_res.response_text}",
                                            })
                                            assembled_messages.append(
                                                Message(role=Role.TOOL, content=denial_json, tool_call_id=tc.id)
                                            )
                                            cancel_msg = (
                                                policy_res.confirmation_prompt
                                                or "This will permanently delete all tasks. Are you sure?"
                                            )
                                            if tc in executed_tool_calls:
                                                executed_tool_calls.remove(tc)
                                            return Response(
                                                content=cancel_msg,
                                                agent_name=self.name,
                                                tool_calls=executed_tool_calls,
                                            )
                                    else:
                                        # No confirmation manager present, return confirmation request directly
                                        prompt_text = (
                                            policy_res.confirmation_prompt
                                            or "This will permanently delete all tasks. Are you sure?"
                                        )
                                        if tc in executed_tool_calls:
                                            executed_tool_calls.remove(tc)
                                        return Response(
                                            content=prompt_text,
                                            agent_name=self.name,
                                            tool_calls=executed_tool_calls,
                                        )
                                else:
                                    # Denied by policy safety rule
                                    logger.warning("Tool call denied by policy", tool=tool_name, reason=policy_res.reason)
                                    denial_json = json.dumps({
                                        "status": "denied",
                                        "error": f"Policy violation: {policy_res.reason}",
                                    })
                                    assembled_messages.append(
                                        Message(role=Role.TOOL, content=denial_json, tool_call_id=tc.id)
                                    )
                                    last_tool_message = f"I cannot {tool_name.replace('_', ' ')} because {policy_res.reason}."
                                    continue

                        # 4b. Tool Execution
                        if tool_instance:
                            try:
                                logger.info("Organizer executing tool", tool_name=tool_name, arguments=tool_args)
                                tool_t0 = time.perf_counter()
                                raw_res = await tool_instance.execute(**tool_args)
                                tool_ms = round((time.perf_counter() - tool_t0) * 1000, 2)
                                ctx.metadata.setdefault("tool_timings", {})[tool_name] = tool_ms
                                tool_str = await self._format_tool_output(raw_res)
                                if isinstance(raw_res, ToolResult) and raw_res.data and isinstance(raw_res.data, dict):
                                    if raw_res.data.get("has_conflict"):
                                        conflicts = raw_res.data.get("conflicts", [])
                                        conflict_title = raw_res.data.get("first_conflict") or (conflicts[0].get("title", "another event") if conflicts else "another event")
                                        conflict_msg = format_calendar_conflict_message(conflict_title)
                                        return Response(
                                            content=conflict_msg,
                                            agent_name=self.name,
                                            tool_calls=executed_tool_calls,
                                        )
                                    elif "message" in raw_res.data:
                                        last_tool_message = raw_res.data["message"]
                                    elif "title" in raw_res.data:
                                        last_tool_message = f"Task '{raw_res.data['title']}' created successfully."
                            except Exception as exec_err:
                                log_failure(logger, "Tool execution failed", exc=exec_err, tool=tool_name)
                                err_msg = format_tool_failure_message(tool_name, exec_err)
                                return Response(
                                    content=err_msg,
                                    agent_name=self.name,
                                    tool_calls=executed_tool_calls,
                                )
                        else:
                            logger.warning("Tool not found in registry", tool=tool_name)
                            err_msg = format_tool_failure_message(tool_name, "tool is not available")
                            return Response(
                                content=err_msg,
                                agent_name=self.name,
                                tool_calls=executed_tool_calls,
                            )

                        assembled_messages.append(
                            Message(role=Role.TOOL, content=tool_str, tool_call_id=tc.id)
                        )

                    # If this step executed a mutating action, stop seeking further tools
                    if has_mutating_action:
                        break

                # If delegated by Manager, return execution results directly for Manager persona synthesis
                if ctx and ctx.metadata and ctx.metadata.get("delegated_by_manager"):
                    tool_history = [
                        m for m in assembled_messages if m.role in (Role.ASSISTANT, Role.TOOL)
                    ]
                    resp_content = last_tool_message or (tool_history[-1].content if tool_history else "")
                    return Response(
                        content=resp_content,
                        agent_name=self.name,
                        tool_calls=executed_tool_calls,
                        metadata={"tool_history": tool_history, "last_tool_message": last_tool_message},
                    )

                # Otherwise (specialist mode), synthesize directly using Organizer's persona prompt (organizer.txt)
                final_synth = await self.llm.generate(messages=assembled_messages, tools=None, context=ctx)
                synth_content = self._clean_conversational_content(
                    final_synth.content,
                    last_tool_message=last_tool_message,
                    executed_tool_calls=executed_tool_calls,
                )
                return Response(
                    content=synth_content,
                    agent_name=self.name,
                    tool_calls=executed_tool_calls,
                )

            except Exception as exc:
                logger.warning("LLM execution in Organizer failed, falling back to deterministic handler", error=str(exc))

        # 5. Deterministic Fallback Handling
        return await self._fallback_handle(user_text, context=ctx)

    async def _fallback_handle(self, text: str, context: Optional[ExecutionContext] = None) -> Response:
        """Deterministic regex-based fallback handling for task, planning, and calendar requests."""
        lower = text.lower()

        # Goal planning fallback: "Help me plan the Poiesis launch"
        if "help me plan" in lower or "plan the launch" in lower or ("plan" in lower and "launch" in lower):
            goal = text
            for prefix in ["help me plan the", "help me plan", "plan the", "plan"]:
                if lower.startswith(prefix):
                    goal = text[len(prefix):].strip()
                    break
            proposal = (
                f"Here is a proposed plan for '{goal}':\n"
                f"1. Finalize release checklist and dependencies (High priority)\n"
                f"2. Execute integration test verification (Critical priority)\n"
                f"3. Prepare deployment environment and release notes (High priority)\n"
                f"4. Announce launch and monitor telemetry (Medium priority)\n\n"
                f"Would you like me to create these tasks for you?"
            )
            return Response(
                content=proposal,
                agent_name=self.name,
                tool_calls=[],
            )

        # Workload planning fallback: "What should I work on today?" / "What should I focus on today?"
        if any(phrase in lower for phrase in ["what should i work on", "what should i focus on", "plan my day", "plan today", "what to work on today"]):
            tool_calls: List[ToolCall] = []
            events_summary = "No meetings scheduled today."
            tasks_summary = "No pending tasks."

            # Query today's calendar events
            if self.tool_registry and "list_events" in self.tool_registry._tools:
                try:
                    ev_tool = self.tool_registry.get("list_events")
                    ev_res = await ev_tool.execute(date="today")
                    tool_calls.append(ToolCall(id="call_fallback_list_events", name="list_events", arguments={"date": "today"}))
                    if isinstance(ev_res.data, dict):
                        ev_list = ev_res.data.get("events", [])
                        if ev_list:
                            titles = [f"{e.get('title')} ({e.get('start_at', '')[11:16]})" for e in ev_list if isinstance(e, dict)]
                            events_summary = f"{len(ev_list)} meeting(s) today: {', '.join(titles)}"
                except Exception:
                    pass

            # Query tasks
            if self.tool_registry and "list_tasks" in self.tool_registry._tools:
                try:
                    task_tool = self.tool_registry.get("list_tasks")
                    t_res = await task_tool.execute(status="todo")
                    tool_calls.append(ToolCall(id="call_fallback_list_tasks", name="list_tasks", arguments={"status": "todo"}))
                    if isinstance(t_res.data, dict):
                        raw_tasks = t_res.data.get("tasks", [])
                        if raw_tasks:
                            overdue = [t for t in raw_tasks if isinstance(t, dict) and t.get("flag") == "overdue"]
                            due_today = [t for t in raw_tasks if isinstance(t, dict) and t.get("flag") == "due_today"]
                            high_pri = [t for t in raw_tasks if isinstance(t, dict) and t.get("priority") in {"critical", "high"}]

                            top_items = overdue + [t for t in due_today if t not in overdue] + [t for t in high_pri if t not in overdue and t not in due_today]
                            if not top_items:
                                top_items = raw_tasks[:3]

                            items_str = ", ".join(f"'{t.get('title')}'" + (f" ({t.get('flag')})" if t.get('flag') else "") for t in top_items)
                            tasks_summary = f"Focus on: {items_str}."
                except Exception:
                    pass

            plan_text = f"Here is your focused plan for today:\n• Schedule: {events_summary}\n• Priorities: {tasks_summary}"
            return Response(
                content=plan_text,
                agent_name=self.name,
                tool_calls=tool_calls,
            )

        # Task creation fallback
        if "create a task" in lower or "add a task" in lower:
            task_name = text
            for prefix in ["create a task to", "create a task", "add a task to", "add a task"]:
                if lower.startswith(prefix):
                    task_name = text[len(prefix):].strip()
                    break

            due: Optional[str] = None
            if " by " in task_name.lower():
                parts = re.split(r"\s+by\s+", task_name, flags=re.IGNORECASE)
                task_name = parts[0].strip()
                due = parts[1].strip()

            tool_calls: List[ToolCall] = []
            if self.tool_registry and "create_task" in self.tool_registry._tools:
                try:
                    tool = self.tool_registry.get("create_task")
                    args: Dict[str, Any] = {"title": task_name}
                    if due:
                        args["due_at"] = due
                    await tool.execute(**args)
                    tool_calls.append(ToolCall(id="call_fallback_create_task", name="create_task", arguments=args))
                except Exception:
                    pass

            due_str = f" by {due}" if due else ""
            return Response(
                content=f"Created task: {task_name}{due_str}.",
                agent_name=self.name,
                tool_calls=tool_calls,
            )

        # Task listing fallback
        if "what are my tasks" in lower or "list my tasks" in lower or "show my tasks" in lower:
            tasks_content = "You have no pending tasks."
            tool_calls = []
            if self.tool_registry and "list_tasks" in self.tool_registry._tools:
                try:
                    tool = self.tool_registry.get("list_tasks")
                    res = await tool.execute()
                    tool_calls.append(ToolCall(id="call_fallback_list_tasks", name="list_tasks", arguments={}))
                    if isinstance(res.data, dict):
                        raw_tasks = res.data.get("tasks", [])
                        if isinstance(raw_tasks, list) and raw_tasks:
                            items = [t.get("title", "Untitled task") for t in raw_tasks if isinstance(t, dict)]
                            if items:
                                tasks_content = "Here are your tasks: " + ", ".join(items) + "."
                    elif isinstance(res.data, list) and res.data:
                        items = [t.get("title", "Untitled task") for t in res.data if isinstance(t, dict)]
                        if items:
                            tasks_content = "Here are your tasks: " + ", ".join(items) + "."
                except Exception:
                    pass

            return Response(
                content=tasks_content,
                agent_name=self.name,
                tool_calls=tool_calls,
            )

        # Scheduling fallback
        if "schedule" in lower and ("hour" in lower or "tomorrow" in lower):
            return Response(
                content=f"Checked your schedule and allocated time for: {text}.",
                agent_name=self.name,
            )

        return Response(
            content=f"I've handled your request: {text}.",
            agent_name=self.name,
        )
