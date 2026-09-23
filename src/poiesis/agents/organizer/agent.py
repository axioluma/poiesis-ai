"""
Organizer Agent (skinned as Kooki) - Core specialist for tasks, schedules, and routines.
"""
from typing import Any, Optional
from poiesis.core.agent import BaseAgent
from poiesis.core.context import ExecutionContext
from poiesis.core.message import Message, Response, Role
from poiesis.llm.client import BaseLLMClient
from poiesis.observability.logging import get_logger

logger = get_logger("agents.organizer")


class OrganizerAgent(BaseAgent):
    """
    Organizer specialist agent (Kooki).
    Manages tasks, routines, calendars, reminders, and productivity workflows.
    """
    name: str = "kooki"
    agent_type: str = "organizer"

    def __init__(
        self,
        llm: Optional[BaseLLMClient] = None,
        tool_registry: Optional[Any] = None,
        memory_service: Optional[Any] = None,
    ) -> None:
        self.llm = llm
        self.tool_registry = tool_registry
        self.memory_service = memory_service

    async def run(self, message: Message, context: Optional[ExecutionContext] = None) -> Response:
        """Process a task/productivity request and return a response."""
        content = message.content.strip()
        logger.info("Organizer processing request", request=content[:80])

        if self.llm:
            try:
                system_prompt = (
                    "You are Kooki, the Organizer specialist in Poiesis. "
                    "You handle tasks, schedules, routines, and calendar planning. "
                    "Respond concisely and confirm the requested action."
                )
                messages = [
                    Message(role=Role.SYSTEM, content=system_prompt),
                    Message(role=Role.USER, content=content),
                ]
                llm_res = await self.llm.generate(messages=messages, context=context)
                if llm_res.content:
                    return Response(
                        content=llm_res.content,
                        agent_name=self.name,
                        tool_calls=llm_res.tool_calls,
                    )
            except Exception as exc:
                logger.warning(
                    "LLM generation in Organizer failed, falling back to deterministic response",
                    error=str(exc),
                )

        # Fallback deterministic response for task operations
        lower = content.lower()
        if "create a task" in lower or "add a task" in lower:
            task_name = content
            for prefix in ["create a task to", "create a task", "add a task to", "add a task"]:
                if lower.startswith(prefix):
                    task_name = content[len(prefix):].strip()
                    break
            return Response(
                content=f"Created task: {task_name}.",
                agent_name=self.name,
            )

        return Response(
            content=f"I've handled your request: {content}.",
            agent_name=self.name,
        )
