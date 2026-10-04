"""
Integration tests for Memory Service + Manager Agent (TASK-050).
Verifies:
1. Stored memories (preferences/facts) in MemoryService are dynamically retrieved via vector search.
2. Injected into ManagerAgent prompt context before LLM reasoning.
3. Fast-path memory commands ('What do you remember...') return accurate recalled facts.
"""
from typing import Any, AsyncIterator, List, Optional
import pytest

from poiesis.core.context import ExecutionContext
from poiesis.core.message import Message, Response, Role
from poiesis.core.tool_registry import ToolRegistry
from poiesis.database.connection import Database
from poiesis.database.models import MemoryCategory
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.models import LLMResponse
from poiesis.manager.manager import ManagerAgent
from poiesis.memory.editing import MemoryCommandHandler
from poiesis.memory.conversation.store import ConversationStore
from poiesis.memory.service import MemoryService


class ContextInspectingLLM(BaseLLMClient):
    """Inspects received messages to assert memory injection into LLM prompt."""

    def __init__(self) -> None:
        self.received_messages: List[List[Message]] = []

    async def generate(
        self,
        messages: List[Message],
        tools: Optional[List[Any]] = None,
        context: Optional[ExecutionContext] = None,
    ) -> LLMResponse:
        self.received_messages.append(messages)
        # Check if memory context was injected into the prompt
        system_text = " ".join(m.content for m in messages if m.role == Role.SYSTEM)
        if "mondays and fridays" in system_text.lower():
            return LLMResponse(content="You work from home on Mondays and Fridays.")
        return LLMResponse(content="I do not see that in my memory.")

    async def stream(self, messages: List[Message], context: Optional[ExecutionContext] = None) -> AsyncIterator[str]:
        yield "Memory inspected."

    async def generate_structured(self, messages: List[Message], schema: Any, context: Optional[ExecutionContext] = None) -> Any:
        return schema()


@pytest.mark.asyncio
async def test_stored_memory_injected_into_agent_context(
    integration_db: Database,
    integration_memory: MemoryService,
):
    """
    Criterion: Memory + agent: verify that stored memory is retrieved and injected into agent context.
    """
    # 1. Store a user preference in MemoryService
    memory_text = "The user works remotely from home on Mondays and Fridays."
    stored_mem = await integration_memory.store(
        content=memory_text,
        category="preference",
    )
    assert stored_mem.id is not None

    conv_store = ConversationStore(db=integration_db)
    tool_reg = ToolRegistry()
    mock_llm = ContextInspectingLLM()

    manager = ManagerAgent(
        llm=mock_llm,
        memory_service=integration_memory,
        conversation_store=conv_store,
        tool_registry=tool_reg,
    )

    ctx = ExecutionContext(session_id="mem_inject_test")

    # 2. Ask Manager about the schedule
    query_msg = Message(role=Role.USER, content="What is my remote work schedule?")
    response = await manager.run(query_msg, context=ctx)

    # 3. Verify LLM received prompt containing the retrieved memory
    assert len(mock_llm.received_messages) > 0
    first_call_messages = mock_llm.received_messages[0]

    system_content = " ".join(m.content for m in first_call_messages if m.role == Role.SYSTEM)
    assert "mondays and fridays" in system_content.lower(), (
        f"Stored memory was not injected into system prompt! System content:\n{system_content}"
    )

    # 4. Verify agent response incorporates the remembered fact
    assert "mondays and fridays" in response.content.lower()


@pytest.mark.asyncio
async def test_memory_command_handler_direct_retrieval(
    integration_db: Database,
    integration_memory: MemoryService,
):
    """
    Verify memory command handler retrieves stored facts via deterministic fast-path.
    """
    await integration_memory.store(
        content="User prefers dark roast pour-over coffee with oat milk.",
        category="preference",
    )

    handler = MemoryCommandHandler(memory_service=integration_memory)

    assert handler.is_memory_command("What do you remember about my coffee?")
    reply = await handler.handle_command("What do you remember about my coffee?")

    assert reply is not None
    assert "coffee" in reply.lower() or "oat milk" in reply.lower()
