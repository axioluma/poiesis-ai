"""
Manager Agent (skinned as Kairo) - Top-level executive orchestrator of Poiesis.
Coordinates context retrieval, prompt assembly, direct reasoning, system tool execution,
and specialist delegation (TASK-026).
"""
import re
import time
import uuid
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple
import asyncio
from poiesis.core.agent import BaseAgent
from poiesis.core.agent_registry import AgentRegistry
from poiesis.core.context import ExecutionContext
from poiesis.core.error_handler import (
    format_llm_provider_failure_message,
    format_network_failure_message,
    format_tool_failure_message,
    is_network_error,
    log_failure,
)
from datetime import datetime, timezone
from poiesis.core.event_bus import EventBus
from poiesis.core.events import AgentChanged, SkinChanged, SystemLog
from poiesis.core.message import Message, Response, Role, ToolCall
from poiesis.core.tool import ToolResult
from poiesis.core.tool_registry import ToolRegistry, ToolSchema
from poiesis.llm.client import BaseLLMClient
from poiesis.memory.conversation.store import ConversationStore
from poiesis.memory.editing import MemoryCommandHandler
from poiesis.memory.service import MemoryService
from poiesis.manager.router import ManagerRouter, RouteIntent
from poiesis.core.time_service import get_time_service
from poiesis.observability.logging import get_logger
from poiesis.skins import SkinManager, get_skin_manager

logger = get_logger("manager.agent")

DEFAULT_PROMPT_PATH = Path(__file__).parent / "prompts" / "manager.txt"

RE_SWITCH_TO_ORGANIZER = re.compile(
    r"\b(?:switch|change|swap|talk|connect|speak|bring\s+up|open|activate|go)\s+(?:(?:the\s+)?(?:agent|specialist|mode)\s+)?(?:(?:back\s+)?(?:to|with)\s+)?(?:my\s+)?(?:the\s+)?(?:specialist\s+)?(organi[zs]er|kooki)\b|"
    r"\b(?:i\s+want\s+to\s+(?:talk|speak)\s+to\s+(?:my\s+)?(?:the\s+)?(organi[zs]er|kooki))\b|"
    r"\b(?:(?:switch\s+to|change\s+to|enter)\s+)?(organi[zs]er|kooki)\s+(?:mode|specialist)\b|"
    r"\b(?:talk\s+to\s+(?:my\s+)?(organi[zs]er|kooki))\b",
    re.IGNORECASE,
)

RE_SWITCH_TO_MANAGER = re.compile(
    r"\b(?:switch|change|swap|talk|connect|speak|return|go|bring\s+up|restore|activate)\s+(?:(?:the\s+)?(?:agent|specialist|mode)\s+)?(?:(?:back\s+)?(?:to|with)\s+)?(?:my\s+)?(?:the\s+)?(manager|kairo)\b|"
    r"\b(?:back\s+to\s+(?:the\s+)?(manager|kairo))\b|"
    r"\b(?:(?:switch\s+to|change\s+to|enter)\s+)?(manager|kairo)\s+(?:mode|specialist)\b|"
    r"\b(?:talk\s+to\s+(?:the\s+)?(manager|kairo))\b",
    re.IGNORECASE,
)

RE_IDENTITY_INQUIRY = re.compile(
    r"(?i)\b(?:who\s+(?:are\s+you|am\s+i\s+(?:speaking|talking)\s+with|is\s+this)|what\s+is\s+your\s+name|who's\s+this)\b"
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

DELEGATE_ORGANIZER_TOOL = ToolSchema(
    name="delegate_to_organizer",
    description="Delegate task management, routines, calendar events, reminders, schedules, or productivity operations to the Organizer specialist.",
    parameters={
        "type": "object",
        "properties": {
            "instruction": {
                "type": "string",
                "description": "The specific task, calendar, or routine instruction to delegate to the Organizer.",
            }
        },
        "required": ["instruction"],
    },
)

SWITCH_SPECIALIST_TOOL = ToolSchema(
    name="switch_to_specialist",
    description="Explicitly switch to a specialist agent mode (e.g. 'organizer' / Kooki) when the user asks to talk directly to them.",
    parameters={
        "type": "object",
        "properties": {
            "specialist": {
                "type": "string",
                "description": "The specialist agent to switch to (e.g. 'organizer').",
                "enum": ["organizer"],
            }
        },
        "required": ["specialist"],
    },
)


class ManagerAgent(BaseAgent):
    """
    Manager Agent (Kairo).
    Acts as the top-level orchestration layer:
    1. Fast-path handles memory management commands directly.
    2. Retrieves relevant context from MemoryService and historical turns.
    3. Prompts LLM to decide whether to respond directly, execute a system tool,
       or silently delegate to the Organizer specialist.
    """
    name: str = "kairo"
    agent_type: str = "manager"

    def __init__(
        self,
        llm: BaseLLMClient,
        memory_service: Optional[MemoryService] = None,
        conversation_store: Optional[ConversationStore] = None,
        agent_registry: Optional[AgentRegistry] = None,
        tool_registry: Optional[ToolRegistry] = None,
        memory_handler: Optional[MemoryCommandHandler] = None,
        system_prompt: Optional[str] = None,
        prompt_path: Optional[Path] = None,
        organizer: Optional[BaseAgent] = None,
        router: Optional[Any] = None,
        skin_manager: Optional[SkinManager] = None,
        event_bus: Optional[EventBus] = None,
        laya_adapter: Optional[Any] = None,
    ) -> None:
        self._llm = llm
        self.memory_service = memory_service
        self.conversation_store = conversation_store
        self.agent_registry = agent_registry
        self.tool_registry = tool_registry
        self.memory_handler = memory_handler or (MemoryCommandHandler(memory_service) if memory_service else None)
        self._explicit_organizer = organizer
        self.laya_adapter = laya_adapter
        self.router = router or ManagerRouter(llm=self._llm, laya_adapter=self.laya_adapter)
        self.skin_manager = skin_manager or get_skin_manager()
        self.event_bus = event_bus

        # Specialist mode state (TASK-027 foundation)
        self.current_mode: str = "manager"

        # Load system prompt
        self.prompt_path = prompt_path or DEFAULT_PROMPT_PATH
        self.system_prompt = system_prompt or self._load_prompt(self.prompt_path)

    async def _publish_agent_change(
        self,
        from_agent: str,
        to_agent: str,
        skin_id: str,
        skin_name: str,
        accent_color: Optional[str] = None,
    ) -> None:
        """Publish AgentChanged and SkinChanged events to EventBus to notify HUD (TASK-044)."""
        if not self.event_bus:
            return

        skin_obj = self.skin_manager.get_skin(skin_id) if self.skin_manager else None
        voice_id = skin_obj.voice_id if skin_obj else None
        color = accent_color or (skin_obj.accent_color if skin_obj else None)
        avatar = skin_obj.avatar_path if skin_obj else None

        await self.event_bus.publish(
            AgentChanged(
                from_agent=from_agent,
                to_agent=to_agent,
                skin_id=skin_id,
                skin_name=skin_name,
                voice_id=voice_id,
                accent_color=color,
                avatar_path=avatar,
            )
        )
        if skin_obj:
            await self.event_bus.publish(
                SkinChanged(
                    agent_type=to_agent,
                    skin_id=skin_obj.id,
                    name=skin_obj.name,
                    voice_id=skin_obj.voice_id,
                    accent_color=skin_obj.accent_color,
                    avatar_path=skin_obj.avatar_path,
                    personality_prompt=skin_obj.personality_prompt,
                )
            )

        await self.event_bus.publish(
            SystemLog(
                level="info",
                source="manager",
                message=f"Mode switched from {from_agent} to {to_agent} (Skin: {skin_name})",
                details={"from": from_agent, "to": to_agent, "skin": skin_id},
                timestamp=datetime.now(timezone.utc).isoformat(),
            )
        )

    @property
    def llm(self) -> BaseLLMClient:
        return self._llm

    @llm.setter
    def llm(self, new_llm: BaseLLMClient) -> None:
        self._llm = new_llm
        if hasattr(self, "router") and self.router is not None:
            self.router.llm = new_llm

    def _load_prompt(self, path: Path) -> str:
        """Load system prompt from file if present, else return default persona prompt."""
        if path.exists():
            return path.read_text(encoding="utf-8").strip()
        return (
            "You are Kairo, the voice-first Manager Agent of Poiesis. "
            "Respond calmly, directly, and naturally in 1-2 clear spoken sentences. Never lecture or claim to be an AI. "
            "Be strictly truthful: never invent facts or assume tool outcomes. Never output internal code or tool syntax."
        )

    def get_organizer(self) -> Optional[BaseAgent]:
        """Resolve the Organizer specialist agent from registry or explicit instance."""
        org = None
        if self._explicit_organizer:
            org = self._explicit_organizer
        elif self.agent_registry and self.agent_registry.has("organizer"):
            org = self.agent_registry.get("organizer")

        if org and hasattr(org, "conversation_store") and not org.conversation_store:
            org.conversation_store = self.conversation_store
        return org

    def _resolve_system_tool(self, user_text: str) -> Optional[Tuple[str, Dict[str, Any]]]:
        """Resolve system tool name and arguments deterministically."""
        text = user_text.lower().strip()
        # 1. Audio / Volume controls
        if re.search(r"\b(?:volume|mute|unmute|sound|audio|louder|quieter)\b", text):
            if re.search(r"\b(?:unmute)\b", text):
                return ("unmute", {})
            if re.search(r"\b(?:mute|silence)\b", text):
                return ("mute", {})
            if re.search(r"\b(?:what(?:'s|\s+is)|how\s+loud|check|current|level)\b", text) and not re.search(r"\b(?:set|turn|make|increase|decrease|lower|raise)\b", text):
                return ("get_volume", {})
            digits = re.findall(r"\d+", text)
            # Check relative volume adjustment first (e.g. 'lower volume by 20%', 'turn up by 10%')
            if any(w in text for w in ["quieter", "lower", "decrease", "down"]) and digits and any(w in text for w in ["by", "points", "percent", "%"]):
                return ("set_volume", {"change": -int(digits[0])})
            if any(w in text for w in ["louder", "raise", "increase", "up"]) and digits and any(w in text for w in ["by", "points", "percent", "%"]):
                return ("set_volume", {"change": int(digits[0])})
            if digits:
                return ("set_volume", {"level": int(digits[0])})
            if any(w in text for w in ["louder", "raise", "increase", "up"]):
                return ("set_volume", {"change": 15})
            if any(w in text for w in ["quieter", "lower", "decrease", "down"]):
                return ("set_volume", {"change": -15})
            return ("set_volume", {"level": 50})

        # 2. Screen Brightness
        if re.search(r"\b(?:brightness|screen\s+light)\b", text) or ("screen" in text and "bright" in text):
            if re.search(r"\b(?:what(?:'s|\s+is)|how\s+bright|check|current)\b", text) and not re.search(r"\b(?:set|turn|make|increase|decrease|lower|raise)\b", text):
                return ("get_brightness", {})
            digits = re.findall(r"\d+", text)
            if digits:
                return ("set_brightness", {"level": int(digits[0])})
            if any(w in text for w in ["brighter", "raise", "increase", "up"]):
                return ("set_brightness", {"change": 15})
            if any(w in text for w in ["dimmer", "lower", "decrease", "down", "darker"]):
                return ("set_brightness", {"change": -15})
            return ("set_brightness", {"level": 50})

        # 3. Screenshot
        if re.search(r"\b(?:screenshot|screen\s*grab|capture\s+(?:the\s+)?screen)\b", text):
            # Extract optional filename (e.g. 'take a screenshot as user_screen.png' or 'save screenshot to file.png')
            fn_match = re.search(r"\b(?:as|to|named|filename)\s+([a-zA-Z0-9_\-\.]+\.png)\b", text)
            if fn_match:
                return ("take_screenshot", {"filename": fn_match.group(1)})
            return ("take_screenshot", {})

        # 4. App Launch / Termination
        if re.search(r"\b(?:open|launch|start)\s+(?:the\s+)?([a-zA-Z0-9_-]+)", text):
            m = re.search(r"\b(?:open|launch|start)\s+(?:the\s+)?([a-zA-Z0-9_-]+)", text)
            app_name = m.group(1).lower() if m else ""
            if not app_name or app_name in ["the", "a", "an", "app", "application"]:
                for candidate in ["firefox", "chrome", "google-chrome", "browser", "terminal", "spotify", "code", "vscode", "calculator"]:
                    if candidate in text:
                        app_name = candidate
                        break
            if app_name and app_name not in ["the", "a", "an", "app", "application"]:
                return ("open_application", {"name": app_name})

        if re.search(r"\b(?:close|quit|kill|terminate|exit)\s+(?:the\s+)?([a-zA-Z0-9_-]+)", text):
            m = re.search(r"\b(?:close|quit|kill|terminate|exit)\s+(?:the\s+)?([a-zA-Z0-9_-]+)", text)
            app_name = m.group(1).lower() if m else ""
            if not app_name or app_name in ["the", "a", "an", "app", "application"]:
                for candidate in ["firefox", "chrome", "google-chrome", "browser", "terminal", "spotify", "code", "vscode", "calculator"]:
                    if candidate in text:
                        app_name = candidate
                        break
            if app_name and app_name not in ["the", "a", "an", "app", "application"]:
                return ("close_application", {"name": app_name})

        # 5. Telemetry / System info
        if re.search(r"\b(?:battery|charge|power\s+level)\b", text):
            return ("get_battery_status", {})
        if re.search(r"\b(?:wifi|wi-fi|network|internet\s+connection)\b", text):
            return ("get_wifi_status", {})
        if re.search(r"\b(?:bluetooth)\b", text):
            return ("get_bluetooth_status", {})
        if re.search(r"\b(?:system\s+(?:status|info)|hardware\s+status|os\s+info)\b", text):
            return ("get_system_info", {})

        return None

    def _format_tool_result_response(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        result: ToolResult,
    ) -> str:
        """Format spoken feedback for system tool executions."""
        if result.status == "error":
            return f"Failed to execute {tool_name}: {result.error_message or 'Unknown error'}."

        if tool_name in {"set_volume", "adjust_volume"}:
            level = arguments.get("level")
            if level is None and result.data and "level" in result.data:
                level = result.data["level"]
            return f"Volume set to {level}%." if level is not None else "Volume updated."
        elif tool_name == "take_screenshot":
            return "Screenshot captured successfully."
        elif tool_name in {"set_brightness", "adjust_brightness"}:
            level = arguments.get("level")
            if level is None and result.data and "level" in result.data:
                level = result.data["level"]
            return f"Brightness set to {level}%." if level is not None else "Brightness updated."
        elif tool_name in {"open_application", "open_app"}:
            app = arguments.get("name", "application")
            return f"Opened {app}."
        elif tool_name in {"close_application", "close_app"}:
            app = arguments.get("name", "application")
            return f"Closed {app}."

        if result.data and "message" in result.data:
            return str(result.data["message"])

        return f"Executed {tool_name} successfully."

    async def is_specialist_exit(self, message: Message, context: Optional[ExecutionContext] = None) -> bool:
        """
        Check if the incoming message signals an exit from specialist mode.
        Uses fast deterministic regex / phrase matching (< 1 ms), falling back to LLM intent classifier (TASK-027).
        """
        user_text = message.content.strip()
        cleaned = user_text.lower().rstrip(".,!?")
        fast_exits = {"thanks", "thank you", "back to manager", "go back", "that's all", "exit", "done", "bye"}
        if cleaned in fast_exits or RE_SWITCH_TO_MANAGER.search(user_text):
            return True

        if not self.llm:
            return False

        prompt = [
            Message(
                role=Role.SYSTEM,
                content=(
                    "You are an intent classifier for a voice assistant. "
                    "The user is currently in a dedicated conversation with a specialist agent (Organizer). "
                    "Determine if the user's message indicates they want to finish the specialist session and return to the main manager. "
                    "Examples of exiting: 'thanks', 'thank you', 'back to manager', 'go back', 'that is all', 'all done', 'return to kairo'. "
                    "Examples of continuing: 'add a task', 'what else is on my schedule', 'create a meeting tomorrow', 'no, change time to 4pm'. "
                    "Respond with ONLY 'YES' if the user is exiting, or 'NO' if the user is continuing."
                ),
            ),
            Message(role=Role.USER, content=message.content),
        ]
        try:
            res = await self.llm.generate(prompt, context=context)
            text = (res.content or "").strip().upper()
            return "YES" in text
        except Exception as exc:
            logger.warning("LLM exit detection failed, falling back to continuing mode", error=str(exc))
            return False

    async def _synthesize_delegated_response(
        self,
        user_text: str,
        organizer_resp: Response,
        context: ExecutionContext,
    ) -> str:
        """
        Synthesize the final spoken response using Manager's persona prompt (manager.txt)
        after Organizer executes tools.
        """
        org_content = (organizer_resp.content or "").strip()
        if not self.llm or not org_content:
            return self._sanitize_voice_output(org_content)

        # Fast path (Option A - Unified Manager Voice):
        # If Organizer already produced natural conversational speech (e.g. from a verified tool
        # spoken_message template), directly deliver it in Manager's voice.
        # This completely eliminates 8-11s of redundant LLM generation and prevents 1.5B list hallucinations.
        is_raw_data = org_content.startswith("{") or org_content.startswith("[") or org_content.startswith("```")
        if not is_raw_data:
            conversational_starters = (
                "you have",
                "you don't have",
                "your active",
                "today,",
                "found ",
                "reminder",
                "event",
                "task",
                "routine",
                "schedule",
                "i've ",
                "i have",
                "no ",
                "there are",
                "the reminder",
                "the task",
                "the event",
                "alright",
                "sure",
            )
            lower_content = org_content.lower()
            if any(lower_content.startswith(starter) for starter in conversational_starters) or len(org_content.split()) < 35:
                logger.info("Manager adopting Organizer verified spoken response directly", response=org_content[:80])
                return self._sanitize_voice_output(org_content)

        mgr_skin = self.skin_manager.get_active_skin("manager") if self.skin_manager else None
        temporal_ctx = get_time_service().get_temporal_context_prompt()
        if mgr_skin:
            system_with_skin = self.skin_manager.apply_skin_to_prompt(mgr_skin, self.system_prompt)
        else:
            system_with_skin = self.system_prompt
        base_system_prompt = f"{system_with_skin}\n\n{temporal_ctx}"

        recent_turns: List[Message] = []
        if self.conversation_store and context.session_id:
            try:
                recent_turns = await self.conversation_store.get_recent_turns(
                    max_tokens=800,
                    session_id=context.session_id,
                )
            except Exception as e:
                logger.debug("Failed retrieving recent turns for manager synthesis", error=str(e))
        elif context.metadata and "recent_turns" in context.metadata:
            recent_turns = context.metadata["recent_turns"]

        synth_messages: List[Message] = [
            Message(role=Role.SYSTEM, content=base_system_prompt),
        ]
        for turn in recent_turns:
            if turn.role == Role.USER and (turn.content or "").strip() == user_text:
                continue
            synth_messages.append(turn)

        synth_messages.append(Message(role=Role.USER, content=user_text))

        tool_history = (organizer_resp.metadata or {}).get("tool_history")
        if tool_history:
            synth_messages.extend(tool_history)
        elif organizer_resp.tool_calls:
            synth_messages.append(
                Message(role=Role.ASSISTANT, content="", tool_calls=organizer_resp.tool_calls)
            )
            synth_messages.append(
                Message(
                    role=Role.TOOL,
                    content=organizer_resp.content,
                    tool_call_id=organizer_resp.tool_calls[-1].id,
                )
            )
        else:
            synth_messages.append(
                Message(
                    role=Role.ASSISTANT,
                    content=f"[Organizer Specialist Report: {organizer_resp.content}]",
                )
            )

        try:
            synth_res = await self.llm.generate(messages=synth_messages, tools=None, context=context)
            content = (synth_res.content or "").strip()
            if not content:
                content = organizer_resp.content

            return self._sanitize_voice_output(content)
        except Exception as e:
            logger.warning("Manager synthesis failed, falling back to organizer content", error=str(e))
            return self._sanitize_voice_output(organizer_resp.content)

    def _sanitize_voice_output(self, content: str) -> str:
        """
        Enforce strict voice-first constraints on agent spoken output:
        1. Strip theatrical script prefixes emitted by small local LLMs ('Kairo:', 'Assistant:').
        2. Strip markdown headers ('###'), code blocks ('```...```'), and inline backticks.
        3. Convert markdown bullet points or numbered lists into natural spoken cadence.
        4. Strip markdown bolding and italics (**text**, *text*).
        5. Enforce conversational spoken length (max 2-3 sentences for voice delivery).
        """
        if not content:
            return ""

        text = content.strip()

        # 1. Strip theatrical script prefixes
        text = re.sub(r"^(?:kairo|kooki|manager|organizer|assistant):\s*", "", text, flags=re.IGNORECASE).strip()

        # 1b. Strip pseudo-markdown list headers (e.g. "Active Tasks::", "Tasks:", "Reminders::")
        text = re.sub(r"^(?:active\s+)?(?:tasks|reminders|events|schedule|routines):+[\s\n]*", "", text, flags=re.IGNORECASE).strip()

        # 2. Strip code blocks and markdown headers
        text = re.sub(r"```[\s\S]*?```", "", text).strip()
        text = re.sub(r"(?m)^#{1,6}\s+.*$", "", text).strip()
        text = text.replace("`", "")

        # 3. Convert markdown bullet points or numbered lists into natural spoken cadence
        if re.search(r"(?:^|\n)\s*(?:[-*•]|\d+[\.\)])\s+", text):
            lines = [l.strip() for l in text.splitlines() if l.strip()]
            header = ""
            items = []
            for l in lines:
                m_item = re.match(r"^(?:[-*•]|\d+[\.\)])\s+(.*)", l)
                if m_item:
                    cleaned_item = re.sub(r"\*{1,3}(.*?)\*{1,3}", r"\1", m_item.group(1)).rstrip(".")
                    cleaned_item = re.sub(r"^[^:]+:\s*", "", cleaned_item).strip()
                    if cleaned_item:
                        items.append(cleaned_item)
                elif not items and not header:
                    header = l.rstrip(":")
            if items:
                if len(items) == 1:
                    items_str = items[0]
                elif len(items) == 2:
                    items_str = f"{items[0]}, and {items[1]}"
                else:
                    items_str = f"{items[0]}, and {items[1]}"
                text = f"{header}: {items_str}." if header else f"{items_str}."

        # 4. Strictly voice-first: strip markdown bolding and italics
        text = re.sub(r"\*{1,3}(.*?)\*{1,3}", r"\1", text).strip()

        # 5. Clean extra whitespace & collapse multiple newlines into single spaces
        text = re.sub(r"\s+", " ", text).strip()

        # 6. Enforce conversational brevity: if output exceeds 3 sentences, keep first 2 clear sentences
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
        if len(sentences) > 3:
            text = " ".join(sentences[:2])

        return text.strip()

    async def run(self, message: Message, context: Optional[ExecutionContext] = None) -> Response:
        """
        Execute an incoming user message through Kairo's reasoning and orchestration loop:
        1. Handle direct memory commands (TASK-025)
        2. Handle explicit specialist mode routing (TASK-027)
        3. Assemble prompt with MemoryService context & sliding conversation window
        4. Request LLM decision with system tools and delegation tool
        5. Execute tool / delegate to Organizer / return direct response
        """
        ctx = context or ExecutionContext()
        user_text = message.content.strip()

        # Resolve active skins for identity and context tracking
        mgr_skin = self.skin_manager.get_active_skin("manager") if self.skin_manager else None
        org_skin = self.skin_manager.get_active_skin("organizer") if self.skin_manager else None
        mgr_skin_id = mgr_skin.id if mgr_skin else "kairo"
        mgr_skin_name = mgr_skin.name if mgr_skin else "Kairo"
        org_skin_id = org_skin.id if org_skin else "kooki"
        org_skin_name = org_skin.name if org_skin else "Kooki"

        if ctx.current_agent == "manager":
            ctx.current_skin = mgr_skin_id

        # 1. Direct Memory Command handling (< 1 ms fast path)
        if self.memory_handler and self.memory_handler.is_memory_command(user_text):
            reply = await self.memory_handler.handle_command(user_text)
            if reply:
                if self.conversation_store:
                    await self.conversation_store.save_turn(message, session_id=ctx.session_id)
                    asst_msg = Message(role=Role.ASSISTANT, content=reply)
                    await self.conversation_store.save_turn(asst_msg, session_id=ctx.session_id)
                return Response(content=reply, agent_name=self.agent_type)

        # 2. Check for explicit switch to specialist command (TASK-027)
        if RE_SWITCH_TO_ORGANIZER.search(user_text):
            self.current_mode = "organizer"
            ctx.current_agent = "organizer"
            ctx.current_skin = org_skin_id
            await self._publish_agent_change(
                from_agent="manager",
                to_agent="organizer",
                skin_id=org_skin_id,
                skin_name=org_skin_name,
                accent_color=org_skin.accent_color if org_skin else None,
            )
            reply = f"Switched to Organizer ({org_skin_name}). How can I help with your tasks or schedule?"
            if self.conversation_store:
                await self.conversation_store.save_turn(message, session_id=ctx.session_id)
                asst_msg = Message(role=Role.ASSISTANT, content=reply)
                await self.conversation_store.save_turn(asst_msg, session_id=ctx.session_id)
            return Response(content=reply, agent_name=org_skin_id)

        # 3. Check for direct identity inquiry (e.g. "Who am I speaking with right now?")
        if RE_IDENTITY_INQUIRY.search(user_text):
            if self.current_mode == "organizer":
                reply = (
                    f"I'm {org_skin_name}, your voice-first Organizer Specialist in Poiesis. "
                    f"I manage your tasks, daily routines, calendar schedules, reminders, and emails."
                )
                agent_name = org_skin_id
            else:
                reply = (
                    f"I'm {mgr_skin_name}, your executive Manager Agent in Poiesis. "
                    f"I coordinate your system, oversee your memory and preferences, and work closely with specialists like {org_skin_name} (Organizer) to manage your tasks and schedule."
                )
                agent_name = self.agent_type

            if self.conversation_store:
                await self.conversation_store.save_turn(message, session_id=ctx.session_id)
                asst_msg = Message(role=Role.ASSISTANT, content=reply)
                await self.conversation_store.save_turn(asst_msg, session_id=ctx.session_id)
            return Response(content=reply, agent_name=agent_name)

        # 4. Check specialist mode (if currently locked into Organizer specialist mode)
        if self.current_mode == "organizer":
            is_exit = await self.is_specialist_exit(message, context=ctx)
            if is_exit:
                self.current_mode = "manager"
                ctx.current_agent = "manager"
                ctx.current_skin = mgr_skin_id
                await self._publish_agent_change(
                    from_agent="organizer",
                    to_agent="manager",
                    skin_id=mgr_skin_id,
                    skin_name=mgr_skin_name,
                    accent_color=mgr_skin.accent_color if mgr_skin else None,
                )
                reply = "Switched back to Manager. How can I help?"
                if self.conversation_store:
                    await self.conversation_store.save_turn(message, session_id=ctx.session_id)
                    asst_msg = Message(role=Role.ASSISTANT, content=reply)
                    await self.conversation_store.save_turn(asst_msg, session_id=ctx.session_id)
                return Response(content=reply, agent_name=self.agent_type)

            # Route directly to Organizer while in specialist mode
            organizer = self.get_organizer()
            if organizer:
                ctx.current_agent = "organizer"
                ctx.current_skin = org_skin_id
                organizer_resp = await organizer.run(message, context=ctx)
                if self.conversation_store:
                    await self.conversation_store.save_turn(message, session_id=ctx.session_id)
                    asst_msg = Message(role=Role.ASSISTANT, content=organizer_resp.content)
                    await self.conversation_store.save_turn(asst_msg, session_id=ctx.session_id)
                return Response(
                    content=organizer_resp.content,
                    agent_name=organizer.name,
                    tool_calls=organizer_resp.tool_calls,
                )

        # 5. Check for direct time & date inquiry (< 1 ms fast-path, 100% accurate, no hallucination)
        cleaned_text = re.sub(r"[?!.,]+$", "", user_text).strip()
        time_date_reply: Optional[str] = None
        if RE_TIME_AND_DATE_INQUIRY.search(cleaned_text):
            time_date_reply = get_time_service().format_time_and_date_speech()
        elif RE_TIME_INQUIRY.search(cleaned_text):
            time_date_reply = get_time_service().format_time_speech()
        elif RE_DATE_INQUIRY.search(cleaned_text):
            time_date_reply = get_time_service().format_date_speech()

        if time_date_reply:
            if self.conversation_store:
                await self.conversation_store.save_turn(message, session_id=ctx.session_id)
                asst_msg = Message(role=Role.ASSISTANT, content=time_date_reply)
                await self.conversation_store.save_turn(asst_msg, session_id=ctx.session_id)
            return Response(content=time_date_reply, agent_name=self.agent_type)

        # 6. Check routing decision (TASK-028)
        decision: Optional[RoutingDecision] = None
        if hasattr(self, "router") and self.router:
            decision = await self.router.route(user_text, context=ctx)
            if self.event_bus and decision:
                await self.event_bus.publish(
                    SystemLog(
                        level="info",
                        source="router",
                        message=f"Router intent: {decision.intent.value} ({decision.reasoning or 'Keyword heuristic'})",
                        details={"intent": decision.intent.value, "confidence": decision.confidence},
                        timestamp=datetime.now(timezone.utc).isoformat(),
                    )
                )
            if decision and decision.intent == RouteIntent.ORGANIZER_DELEGATE:
                organizer = self.get_organizer()
                if organizer:
                    logger.info("Manager delegating directly to Organizer", instruction=user_text)
                    if self.conversation_store and "recent_turns" not in ctx.metadata:
                        try:
                            ctx.metadata["recent_turns"] = await self.conversation_store.get_recent_turns(
                                max_tokens=800,
                                session_id=ctx.session_id,
                            )
                        except Exception as e:
                            logger.debug("Could not attach recent turns to context metadata", error=str(e))

                    if decision and hasattr(decision, "action"):
                        # Forward Laya pre-classified action to Organizer
                        ctx.metadata["laya_decision"] = decision

                    ctx.metadata["delegated_by_manager"] = True

                    tc = ToolCall(
                        id=f"call_{uuid.uuid4().hex[:8]}",
                        name="delegate_to_organizer",
                        arguments={"instruction": user_text},
                    )
                    organizer_resp = await organizer.run(
                        Message(role=Role.USER, content=user_text),
                        context=ctx,
                    )
                    ctx.metadata.pop("delegated_by_manager", None)
                    ctx.current_agent = self.agent_type
                    ctx.current_skin = mgr_skin_id
                    final_content = await self._synthesize_delegated_response(user_text, organizer_resp, ctx)
                    if self.conversation_store:
                        await self.conversation_store.save_turn(message, session_id=ctx.session_id)
                        await self.conversation_store.save_turn(
                            Message(role=Role.ASSISTANT, content=final_content),
                            session_id=ctx.session_id,
                        )
                    return Response(
                        content=final_content,
                        agent_name=self.agent_type,
                        tool_calls=[tc] + (organizer_resp.tool_calls or []),
                    )

            if decision and decision.intent == RouteIntent.SYSTEM_TOOL and getattr(decision, "is_safe_direct_execution", False):
                resolved = self._resolve_system_tool(user_text)
                if resolved and self.tool_registry and resolved[0] in self.tool_registry._tools:
                    tool_name, tool_args = resolved
                    logger.info("Manager executing resolved system tool", tool_name=tool_name, arguments=tool_args)
                    tool = self.tool_registry.get(tool_name)
                    tool_t0 = time.perf_counter()
                    try:
                        tool_res = await tool.execute(**tool_args)
                        tool_ms = round((time.perf_counter() - tool_t0) * 1000, 2)
                        ctx.metadata.setdefault("tool_timings", {})[tool_name] = tool_ms
                        result_msg = self._format_tool_result_response(tool_name, tool_args, tool_res)
                    except Exception as exec_err:
                        log_failure(logger, "System tool execution failed", exc=exec_err, tool=tool_name)
                        result_msg = format_tool_failure_message(tool_name, exec_err)

                    tc = ToolCall(id=f"call_{uuid.uuid4().hex[:8]}", name=tool_name, arguments=tool_args)
                    if self.conversation_store:
                        await self.conversation_store.save_turn(message, session_id=ctx.session_id)
                        await self.conversation_store.save_turn(
                            Message(role=Role.ASSISTANT, content=result_msg),
                            session_id=ctx.session_id,
                        )
                    return Response(
                        content=result_msg,
                        agent_name=self.agent_type,
                        tool_calls=[tc],
                    )

        # 6. Retrieve memory context and recent conversation turns
        memory_ctx = ""
        if self.memory_service:
            memory_ctx = await self.memory_service.get_relevant_context(user_text)

        recent_turns: List[Message] = []
        if self.conversation_store:
            recent_turns = await self.conversation_store.get_recent_turns(
                max_tokens=800,
                session_id=ctx.session_id,
            )

        # 7. Assemble prompt
        temporal_ctx = get_time_service().get_temporal_context_prompt()
        if mgr_skin:
            ctx.current_skin = mgr_skin.id
            self.name = mgr_skin.name.lower()
            system_with_skin = self.skin_manager.apply_skin_to_prompt(mgr_skin, self.system_prompt)
        else:
            system_with_skin = self.system_prompt
        base_system_prompt = f"{system_with_skin}\n\n{temporal_ctx}"
        if self.memory_service:
            assembled_messages = self.memory_service.assemble_prompt(
                system_prompt=base_system_prompt,
                recent_turns=recent_turns,
                memory_context=memory_ctx,
                user_message=user_text,
            )
        else:
            assembled_messages = [
                Message(role=Role.SYSTEM, content=base_system_prompt),
                *recent_turns,
                Message(role=Role.USER, content=user_text),
            ]

        # 8. Gather available tools for the Manager based on Router Intent (TASK-028)
        tools: Optional[List[ToolSchema]] = None
        if decision:
            if decision.intent == RouteIntent.DIRECT_RESPONSE:
                tools = None
            elif decision.intent == RouteIntent.SYSTEM_TOOL:
                tools = list(self.tool_registry.get_schemas("manager")) if self.tool_registry else []
                tools.append(SWITCH_SPECIALIST_TOOL)
            elif decision.intent == RouteIntent.ORGANIZER_DELEGATE:
                tools = [DELEGATE_ORGANIZER_TOOL, SWITCH_SPECIALIST_TOOL]
            else:
                tools = None
        else:
            tools = []
            if self.tool_registry:
                tools.extend(self.tool_registry.get_schemas("manager"))
            tools.append(DELEGATE_ORGANIZER_TOOL)
            tools.append(SWITCH_SPECIALIST_TOOL)

        # 6. LLM Decision & Generation with timeout & failure resilience
        try:
            try:
                llm_response = await asyncio.wait_for(
                    self.llm.generate(
                        messages=assembled_messages,
                        tools=tools,
                        context=ctx,
                    ),
                    timeout=10.0,
                )
            except asyncio.TimeoutError:
                logger.warning("Manager LLM request exceeded 10s timeout, retrying once")
                llm_response = await asyncio.wait_for(
                    self.llm.generate(
                        messages=assembled_messages,
                        tools=tools,
                        context=ctx,
                    ),
                    timeout=15.0,
                )
        except Exception as exc:
            log_failure(logger, "Manager LLM request failed", exc=exc)
            if is_network_error(exc):
                return Response(content=format_network_failure_message(), agent_name=self.agent_type)
            else:
                return Response(content=format_llm_provider_failure_message(exc), agent_name=self.agent_type)

        # 7. Evaluate Tool Calls & Delegation
        if llm_response.tool_calls:
            for tc in llm_response.tool_calls:
                # 7a. Delegate to Organizer specialist
                if tc.name == "delegate_to_organizer":
                    instruction = tc.arguments.get("instruction", user_text)
                    logger.info("Manager delegating to Organizer", instruction=instruction)
                    organizer = self.get_organizer()
                    if organizer:
                        ctx.metadata["delegated_by_manager"] = True
                        organizer_resp = await organizer.run(
                            Message(role=Role.USER, content=instruction),
                            context=ctx,
                        )
                        ctx.metadata.pop("delegated_by_manager", None)
                        ctx.current_agent = self.agent_type
                        ctx.current_skin = mgr_skin_id
                        # Silent delegation incorporates the organizer's result seamlessly via Manager persona
                        final_content = await self._synthesize_delegated_response(instruction, organizer_resp, ctx)
                        if self.conversation_store:
                            await self.conversation_store.save_turn(message, session_id=ctx.session_id)
                            await self.conversation_store.save_turn(
                                Message(role=Role.ASSISTANT, content=final_content),
                                session_id=ctx.session_id,
                            )
                        return Response(
                            content=final_content,
                            agent_name=self.agent_type,
                            tool_calls=organizer_resp.tool_calls or [tc],
                        )
                    else:
                        fallback_msg = f"Task acknowledged: {instruction}."
                        return Response(content=fallback_msg, agent_name=self.agent_type, tool_calls=[tc])

                # 7b. Explicit switch to specialist mode
                if tc.name == "switch_to_specialist":
                    specialist = tc.arguments.get("specialist", "organizer")
                    self.current_mode = specialist
                    skin_obj = self.skin_manager.get_active_skin(specialist) if self.skin_manager else None
                    skin = skin_obj.id if skin_obj else ("kooki" if specialist == "organizer" else specialist)
                    skin_name = skin_obj.name if skin_obj else skin.capitalize()
                    ctx.current_agent = specialist
                    ctx.current_skin = skin
                    await self._publish_agent_change(
                        from_agent="manager",
                        to_agent=specialist,
                        skin_id=skin,
                        skin_name=skin_name,
                        accent_color=skin_obj.accent_color if skin_obj else None,
                    )
                    reply = f"Switched to {specialist.capitalize()} ({skin_name}). How can I help with your tasks or schedule?"
                    if self.conversation_store:
                        await self.conversation_store.save_turn(message, session_id=ctx.session_id)
                        await self.conversation_store.save_turn(
                            Message(role=Role.ASSISTANT, content=reply),
                            session_id=ctx.session_id,
                        )
                    return Response(
                        content=reply,
                        agent_name=skin,
                        tool_calls=[tc],
                    )

                # 7c. System-level tool execution
                if self.tool_registry and tc.name in self.tool_registry._tools:
                    logger.info("Manager executing system tool", tool_name=tc.name, arguments=tc.arguments)
                    if self.event_bus:
                        await self.event_bus.publish(
                            SystemLog(
                                level="info",
                                source="tool",
                                message=f"Executing tool '{tc.name}'",
                                details=tc.arguments,
                                timestamp=datetime.now(timezone.utc).isoformat(),
                            )
                        )
                    tool = self.tool_registry.get(tc.name)
                    tool_t0 = time.perf_counter()
                    try:
                        tool_res = await tool.execute(**tc.arguments)
                        tool_ms = round((time.perf_counter() - tool_t0) * 1000, 2)
                        ctx.metadata.setdefault("tool_timings", {})[tc.name] = tool_ms
                        result_msg = self._format_tool_result_response(tc.name, tc.arguments, tool_res)
                        if self.event_bus:
                            await self.event_bus.publish(
                                SystemLog(
                                    level="info",
                                    source="tool",
                                    message=f"Tool '{tc.name}' finished in {tool_ms}ms",
                                    timestamp=datetime.now(timezone.utc).isoformat(),
                                )
                            )
                    except Exception as exec_err:
                        log_failure(logger, "System tool execution failed", exc=exec_err, tool=tc.name)
                        result_msg = format_tool_failure_message(tc.name, exec_err)

                    if self.conversation_store:
                        await self.conversation_store.save_turn(message, session_id=ctx.session_id)
                        await self.conversation_store.save_turn(
                            Message(role=Role.ASSISTANT, content=result_msg),
                            session_id=ctx.session_id,
                        )
                    return Response(
                        content=result_msg,
                        agent_name=self.agent_type,
                        tool_calls=[tc],
                    )

        # Safety net: If LLM output text pseudo-code "delegate_to_organizer(...)" or natural speech "Delegate to Organizer..."
        content_str = llm_response.content or ""
        content_lower = content_str.lower()
        if "delegate_to_organizer" in content_lower or "delegate to organizer" in content_lower:
            organizer = self.get_organizer()
            if organizer:
                logger.info("Manager executing text-based delegate_to_organizer fallback", query=user_text)
                tc = ToolCall(id=f"call_{uuid.uuid4().hex[:8]}", name="delegate_to_organizer", arguments={"instruction": user_text})
                ctx.metadata["delegated_by_manager"] = True
                organizer_resp = await organizer.run(
                    Message(role=Role.USER, content=user_text),
                    context=ctx,
                )
                ctx.metadata.pop("delegated_by_manager", None)
                ctx.current_agent = self.agent_type
                ctx.current_skin = mgr_skin_id
                final_content = await self._synthesize_delegated_response(user_text, organizer_resp, ctx)
                if self.conversation_store:
                    await self.conversation_store.save_turn(message, session_id=ctx.session_id)
                    await self.conversation_store.save_turn(
                        Message(role=Role.ASSISTANT, content=final_content),
                        session_id=ctx.session_id,
                    )
                return Response(
                    content=final_content,
                    agent_name=self.agent_type,
                    tool_calls=[tc] + (organizer_resp.tool_calls or []),
                )

        # Fallback for system tool execution if LLM failed to emit a tool call
        if decision and decision.intent == RouteIntent.SYSTEM_TOOL:
            resolved = self._resolve_system_tool(user_text)
            if resolved and self.tool_registry and resolved[0] in self.tool_registry._tools:
                tool_to_call, tool_args = resolved
                logger.info("Manager auto-executing system tool fallback", tool_name=tool_to_call, arguments=tool_args)
                tool = self.tool_registry.get(tool_to_call)
                tool_res = await tool.execute(**tool_args)
                result_msg = self._format_tool_result_response(tool_to_call, tool_args, tool_res)
                tc = ToolCall(id=f"call_{uuid.uuid4().hex[:8]}", name=tool_to_call, arguments=tool_args)
                if self.conversation_store:
                    await self.conversation_store.save_turn(message, session_id=ctx.session_id)
                    await self.conversation_store.save_turn(
                        Message(role=Role.ASSISTANT, content=result_msg),
                        session_id=ctx.session_id,
                    )
                return Response(
                    content=result_msg,
                    agent_name=self.agent_type,
                    tool_calls=[tc],
                )

        # 8. Direct Response
        response_content = self._sanitize_voice_output(llm_response.content or "I understand.")
        if self.conversation_store:
            await self.conversation_store.save_turn(message, session_id=ctx.session_id)
            await self.conversation_store.save_turn(
                Message(role=Role.ASSISTANT, content=response_content),
                session_id=ctx.session_id,
            )

        return Response(content=response_content, agent_name=self.agent_type)

    async def stream(
        self,
        message: Message,
        context: Optional[ExecutionContext] = None,
    ) -> AsyncIterator[str]:
        """
        Stream agent response tokens or sentences for voice pipeline.
        For direct conversation inquiries, streams tokens directly from LLM client.
        For tool execution, specialist delegation, or quick paths, yields generated results.
        """
        ctx = context or ExecutionContext()
        user_text = message.content.strip()

        # Resolve active skins for identity and context tracking
        mgr_skin = self.skin_manager.get_active_skin("manager") if self.skin_manager else None
        mgr_skin_id = mgr_skin.id if mgr_skin else "kairo"

        if ctx.current_agent == "manager":
            ctx.current_skin = mgr_skin_id

        # Fast path 1: Direct Memory Command
        if self.memory_handler and self.memory_handler.is_memory_command(user_text):
            reply = await self.memory_handler.handle_command(user_text)
            if reply:
                if self.conversation_store:
                    await self.conversation_store.save_turn(message, session_id=ctx.session_id)
                    await self.conversation_store.save_turn(Message(role=Role.ASSISTANT, content=reply), session_id=ctx.session_id)
                yield reply
                return

        # Fast path 2: Direct Time & Date inquiry
        cleaned_text = re.sub(r"[?!.,]+$", "", user_text).strip()
        time_date_reply: Optional[str] = None
        if RE_TIME_AND_DATE_INQUIRY.search(cleaned_text):
            time_date_reply = get_time_service().format_time_and_date_speech()
        elif RE_TIME_INQUIRY.search(cleaned_text):
            time_date_reply = get_time_service().format_time_speech()
        elif RE_DATE_INQUIRY.search(cleaned_text):
            time_date_reply = get_time_service().format_date_speech()

        if time_date_reply:
            if self.conversation_store:
                await self.conversation_store.save_turn(message, session_id=ctx.session_id)
                await self.conversation_store.save_turn(Message(role=Role.ASSISTANT, content=time_date_reply), session_id=ctx.session_id)
            yield time_date_reply
            return

        # Check routing decision
        decision: Optional[RoutingDecision] = None
        if hasattr(self, "router") and self.router:
            decision = await self.router.route(user_text, context=ctx)

        # If delegated to Organizer or executing System tool, route through run()
        if decision and decision.intent in (RouteIntent.ORGANIZER_DELEGATE, RouteIntent.SYSTEM_TOOL):
            resp = await self.run(message, context=ctx)
            if resp and resp.content:
                yield resp.content
            return

        # Check specialist mode switch or lock
        if RE_SWITCH_TO_ORGANIZER.search(user_text) or self.current_mode == "organizer":
            resp = await self.run(message, context=ctx)
            if resp and resp.content:
                yield resp.content
            return

        # Direct Response path: Stream tokens directly from LLM
        # 1. Retrieve memory context and recent turns
        memory_ctx = ""
        if self.memory_service:
            memory_ctx = await self.memory_service.get_relevant_context(user_text)

        recent_turns: List[Message] = []
        if self.conversation_store:
            recent_turns = await self.conversation_store.get_recent_turns(
                max_tokens=800,
                session_id=ctx.session_id,
            )

        # 2. Assemble prompt
        temporal_ctx = get_time_service().get_temporal_context_prompt()
        if mgr_skin:
            ctx.current_skin = mgr_skin.id
            self.name = mgr_skin.name.lower()
            system_with_skin = self.skin_manager.apply_skin_to_prompt(mgr_skin, self.system_prompt)
        else:
            system_with_skin = self.system_prompt
        base_system_prompt = f"{system_with_skin}\n\n{temporal_ctx}"
        if self.memory_service:
            assembled_messages = self.memory_service.assemble_prompt(
                system_prompt=base_system_prompt,
                recent_turns=recent_turns,
                memory_context=memory_ctx,
                user_message=user_text,
            )
        else:
            assembled_messages = [
                Message(role=Role.SYSTEM, content=base_system_prompt),
                *recent_turns,
                Message(role=Role.USER, content=user_text),
            ]

        # 3. Stream tokens from LLM
        accumulated: List[str] = []
        try:
            async for token in self.llm.stream(messages=assembled_messages, context=ctx):
                if context and context.cancellation_token.is_cancelled:
                    break
                accumulated.append(token)
                yield token
        except Exception as exc:
            log_failure(logger, "Streaming LLM failed, falling back to one-shot run", exc=exc)
            if not accumulated:
                resp = await self.run(message, context=ctx)
                if resp and resp.content:
                    yield resp.content
                return

        full_content = "".join(accumulated)
        if full_content.strip() and self.conversation_store:
            sanitized = self._sanitize_voice_output(full_content)
            await self.conversation_store.save_turn(message, session_id=ctx.session_id)
            await self.conversation_store.save_turn(
                Message(role=Role.ASSISTANT, content=sanitized),
                session_id=ctx.session_id,
            )
