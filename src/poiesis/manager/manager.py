"""
Manager Agent (skinned as Kairo) - Top-level executive orchestrator of Poiesis.
Coordinates context retrieval, prompt assembly, direct reasoning, system tool execution,
and specialist delegation (TASK-026).
"""
from pathlib import Path
from typing import Any, Dict, List, Optional
from poiesis.core.agent import BaseAgent
from poiesis.core.agent_registry import AgentRegistry
from poiesis.core.context import ExecutionContext
from poiesis.core.message import Message, Response, Role, ToolCall
from poiesis.core.tool import ToolResult
from poiesis.core.tool_registry import ToolRegistry, ToolSchema
from poiesis.llm.client import BaseLLMClient
from poiesis.memory.conversation.store import ConversationStore
from poiesis.memory.editing import MemoryCommandHandler
from poiesis.memory.service import MemoryService
from poiesis.observability.logging import get_logger

logger = get_logger("manager.agent")

DEFAULT_PROMPT_PATH = Path(__file__).parent / "prompts" / "manager.txt"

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
    ) -> None:
        self.llm = llm
        self.memory_service = memory_service
        self.conversation_store = conversation_store
        self.agent_registry = agent_registry
        self.tool_registry = tool_registry
        self.memory_handler = memory_handler or (MemoryCommandHandler(memory_service) if memory_service else None)
        self._explicit_organizer = organizer

        # Specialist mode state (TASK-027 foundation)
        self.current_mode: str = "manager"

        # Load system prompt
        self.prompt_path = prompt_path or DEFAULT_PROMPT_PATH
        self.system_prompt = system_prompt or self._load_prompt(self.prompt_path)

    def _load_prompt(self, path: Path) -> str:
        """Load system prompt from file if present, else return default persona prompt."""
        if path.exists():
            return path.read_text(encoding="utf-8").strip()
        return (
            "You are Kairo, the voice-first Manager Agent of Poiesis. "
            "Respond calmly, directly, and naturally. Never lecture or claim to be an AI. "
            "For tasks, routines, and schedules, delegate to the Organizer specialist. "
            "For system controls, call the system tool directly."
        )

    def get_organizer(self) -> Optional[BaseAgent]:
        """Resolve the Organizer specialist agent from registry or explicit instance."""
        if self._explicit_organizer:
            return self._explicit_organizer
        if self.agent_registry and self.agent_registry.has("organizer"):
            return self.agent_registry.get("organizer")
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
            return f"Volume set to {level}%." if level is not None else "Volume updated."
        elif tool_name == "take_screenshot":
            return "Screenshot captured successfully."
        elif tool_name in {"set_brightness", "adjust_brightness"}:
            level = arguments.get("level")
            return f"Brightness set to {level}%." if level is not None else "Brightness updated."

        return f"Executed {tool_name} successfully."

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

        # 1. Direct Memory Command handling (< 1 ms fast path)
        if self.memory_handler and self.memory_handler.is_memory_command(user_text):
            reply = await self.memory_handler.handle_command(user_text)
            if reply:
                if self.conversation_store:
                    await self.conversation_store.save_turn(message, session_id=ctx.session_id)
                    asst_msg = Message(role=Role.ASSISTANT, content=reply)
                    await self.conversation_store.save_turn(asst_msg, session_id=ctx.session_id)
                return Response(content=reply, agent_name=self.agent_type)

        # 2. Check specialist mode (if currently locked into Organizer specialist mode)
        if self.current_mode == "organizer":
            organizer = self.get_organizer()
            if organizer:
                return await organizer.run(message, context=ctx)

        # 3. Retrieve memory context and recent conversation turns
        memory_ctx = ""
        if self.memory_service:
            memory_ctx = await self.memory_service.get_relevant_context(user_text)

        recent_turns: List[Message] = []
        if self.conversation_store:
            recent_turns = await self.conversation_store.get_recent_turns(
                max_tokens=800,
                session_id=ctx.session_id,
            )

        # 4. Assemble prompt
        if self.memory_service:
            assembled_messages = self.memory_service.assemble_prompt(
                system_prompt=self.system_prompt,
                recent_turns=recent_turns,
                memory_context=memory_ctx,
                user_message=user_text,
            )
        else:
            assembled_messages = [
                Message(role=Role.SYSTEM, content=self.system_prompt),
                *recent_turns,
                Message(role=Role.USER, content=user_text),
            ]

        # 5. Gather available tools for the Manager
        tools: List[ToolSchema] = []
        if self.tool_registry:
            tools.extend(self.tool_registry.get_schemas("manager"))

        # Add delegation tool schema
        tools.append(DELEGATE_ORGANIZER_TOOL)

        # 6. LLM Decision & Generation
        llm_response = await self.llm.generate(
            messages=assembled_messages,
            tools=tools,
            context=ctx,
        )

        # 7. Evaluate Tool Calls & Delegation
        if llm_response.tool_calls:
            for tc in llm_response.tool_calls:
                # 7a. Delegate to Organizer specialist
                if tc.name == "delegate_to_organizer":
                    instruction = tc.arguments.get("instruction", user_text)
                    logger.info("Manager delegating to Organizer", instruction=instruction)
                    organizer = self.get_organizer()
                    if organizer:
                        organizer_resp = await organizer.run(
                            Message(role=Role.USER, content=instruction),
                            context=ctx,
                        )
                        # Silent delegation incorporates the organizer's result seamlessly
                        final_content = organizer_resp.content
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

                # 7b. System-level tool execution
                if self.tool_registry and tc.name in self.tool_registry._tools:
                    logger.info("Manager executing system tool", tool_name=tc.name, arguments=tc.arguments)
                    tool = self.tool_registry.get(tc.name)
                    tool_res = await tool.execute(**tc.arguments)
                    result_msg = self._format_tool_result_response(tc.name, tc.arguments, tool_res)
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
        response_content = llm_response.content or "I understand."
        if self.conversation_store:
            await self.conversation_store.save_turn(message, session_id=ctx.session_id)
            await self.conversation_store.save_turn(
                Message(role=Role.ASSISTANT, content=response_content),
                session_id=ctx.session_id,
            )

        return Response(content=response_content, agent_name=self.agent_type)
