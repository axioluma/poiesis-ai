"""
Integration tests for Manager + Organizer agents (TASK-050).
Verifies:
1. Manager delegates task creation requests to Organizer specialist.
2. Organizer calls create_task tool and persists task directly into SQLite.
3. Subsequent update/completion requests route to Organizer and modify task state in SQLite.
"""
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator, List, Optional
import pytest

from poiesis.agents.organizer.agent import OrganizerAgent
from poiesis.core.agent_registry import AgentRegistry
from poiesis.core.context import ExecutionContext
from poiesis.core.message import Message, Response, Role, ToolCall
from poiesis.core.tool_registry import ToolRegistry
from poiesis.database.connection import Database
from poiesis.database.models import TaskModel, TaskStatus
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.models import LLMResponse
from poiesis.manager.manager import ManagerAgent
from poiesis.memory.conversation.store import ConversationStore
from poiesis.memory.service import MemoryService
from poiesis.policy.confirmation_manager import ConfirmationManager
from poiesis.policy.policy_engine import PolicyEngine
from poiesis.tools.tasks import register_task_tools


class DelegatingManagerAndOrganizerLLM(BaseLLMClient):
    """
    Simulates dual agent LLM completions:
    - Manager: generates delegation tool call or direct response
    - Organizer: generates create_task / complete_task tool call and final conversational response
    """

    def __init__(self) -> None:
        self.call_history: List[List[Message]] = []

    async def generate(
        self,
        messages: List[Message],
        tools: Optional[List[Any]] = None,
        context: Optional[ExecutionContext] = None,
    ) -> LLMResponse:
        self.call_history.append(messages)
        user_msgs = [m for m in messages if m.role == Role.USER]
        user_text = " ".join(m.content.lower() for m in user_msgs)
        has_tool_res = any(m.role == Role.TOOL for m in messages)

        # Manager context: when delegate_to_organizer tool is present
        tool_names = [t.name for t in (tools or [])]
        if "delegate_to_organizer" in tool_names:
            return LLMResponse(
                content="I'll pass this to your Organizer.",
                tool_calls=[
                    ToolCall(
                        id="call_del_org",
                        name="delegate_to_organizer",
                        arguments={"instruction": user_msgs[-1].content if user_msgs else ""},
                    )
                ],
            )

        # Organizer context: completing task
        if "done" in user_text or "complete" in user_text:
            if has_tool_res:
                return LLMResponse(content="I have marked the task as completed.")
            return LLMResponse(
                content="Marking task complete.",
                tool_calls=[
                    ToolCall(
                        id="call_complete_milk",
                        name="complete_task",
                        arguments={"title": "Buy milk"},
                    )
                ],
            )

        # Organizer context: handling task creation
        if "milk" in user_text:
            if has_tool_res:
                return LLMResponse(content="I've added buying milk to your tasks for 10 AM.")
            return LLMResponse(
                content="Creating your milk task now.",
                tool_calls=[
                    ToolCall(
                        id="call_create_milk",
                        name="create_task",
                        arguments={
                            "title": "Buy milk",
                            "priority": "medium",
                            "due_at": "tomorrow at 10:00 AM",
                        },
                    )
                ],
            )

        return LLMResponse(content="Processed instruction.")

    async def stream(self, messages: List[Message], context: Optional[ExecutionContext] = None) -> AsyncIterator[str]:
        yield "Task processed."

    async def generate_structured(self, messages: List[Message], schema: Any, context: Optional[ExecutionContext] = None) -> Any:
        return schema()


@pytest.mark.asyncio
async def test_manager_organizer_task_creation_in_sqlite(
    integration_db: Database,
    integration_memory: MemoryService,
):
    """
    Criterion: Manager + Organizer: send a task creation message, verify the task is in SQLite.
    """
    tool_registry = ToolRegistry()
    register_task_tools(tool_registry, db=integration_db)

    agent_registry = AgentRegistry()
    conv_store = ConversationStore(db=integration_db)
    policy = PolicyEngine()
    conf_manager = ConfirmationManager()

    mock_llm = DelegatingManagerAndOrganizerLLM()

    organizer = OrganizerAgent(
        llm=mock_llm,
        tool_registry=tool_registry,
        memory_service=integration_memory,
        policy_engine=policy,
        confirmation_manager=conf_manager,
        conversation_store=conv_store,
    )
    agent_registry.register(organizer)

    manager = ManagerAgent(
        llm=mock_llm,
        memory_service=integration_memory,
        conversation_store=conv_store,
        agent_registry=agent_registry,
        tool_registry=tool_registry,
        organizer=organizer,
    )
    agent_registry.register(manager)

    ctx = ExecutionContext(session_id="integration_task_flow")

    # 1. Send task creation request through Manager
    user_msg = Message(role=Role.USER, content="Remind me to buy milk at 10 AM.")
    response = await manager.run(user_msg, context=ctx)

    assert response is not None
    assert "milk" in response.content.lower()

    # 2. Query SQLite directly to verify the task was written to the tasks table
    async with integration_db.transaction() as conn:
        cursor = await conn.execute("SELECT id, title, status, priority FROM tasks WHERE title = 'Buy milk';")
        row = await cursor.fetchone()

    assert row is not None, "Task was not found in SQLite tasks table!"
    task_id, title, status, priority = row
    assert title == "Buy milk"
    assert status == TaskStatus.TODO.value

    # 3. Now send task completion request through Manager
    complete_msg = Message(role=Role.USER, content="Mark the buy milk task as done.")
    comp_response = await manager.run(complete_msg, context=ctx)

    assert comp_response is not None
    assert "completed" in comp_response.content.lower() or "marked" in comp_response.content.lower()

    # 4. Verify SQLite state was updated to COMPLETED
    async with integration_db.transaction() as conn:
        cursor = await conn.execute("SELECT status, completed_at FROM tasks WHERE id = ?;", (task_id,))
        updated_row = await cursor.fetchone()

    assert updated_row is not None
    upd_status, completed_at = updated_row
    assert upd_status == TaskStatus.DONE.value
    assert completed_at is not None
