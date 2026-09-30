"""
Unit tests for TASK-030: Organizer agent core (Kooki).
Verifies:
1. Memory context retrieval from MemoryService
2. Prompt assembly and tool schema passing
3. PolicyEngine evaluation before tool execution (allow, deny, confirm)
4. Multi-step sequential tool calling loop
5. Conversational response synthesis
6. Deterministic fallback execution for acceptance criteria
"""
import json
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List, Optional
import pytest

from poiesis.agents.organizer.agent import OrganizerAgent
from poiesis.core.context import ExecutionContext
from poiesis.core.message import Message, Response, Role, ToolCall
from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolRegistry, ToolSchema
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.models import LLMResponse
from poiesis.database.connection import Database
from poiesis.database.migrations import run_migrations
from poiesis.memory.conversation.store import ConversationStore
from poiesis.policy.confirmation_manager import ConfirmationManager, ConfirmationResult
from poiesis.policy.models import PolicyResult
from poiesis.policy.policy_engine import PolicyEngine


class MockLLM(BaseLLMClient):
    """Mock LLM that can return predefined sequential LLM responses."""

    def __init__(self, responses: Optional[List[LLMResponse]] = None) -> None:
        self.responses = list(responses or [LLMResponse(content="Default mock organizer response")])
        self.call_history: List[List[Message]] = []
        self.received_tools: Optional[List[ToolSchema]] = None

    async def generate(
        self,
        messages: List[Message],
        tools: Optional[List[ToolSchema]] = None,
        context: Optional[ExecutionContext] = None,
    ) -> LLMResponse:
        self.call_history.append(messages)
        self.received_tools = tools
        if self.responses:
            return self.responses.pop(0)
        return LLMResponse(content="Mock response finished.")

    async def stream(self, messages: List[Message], context: Optional[ExecutionContext] = None) -> AsyncIterator[str]:
        yield "mock "

    async def generate_structured(self, messages: List[Message], schema: Any, context: Optional[ExecutionContext] = None):
        return schema()


class MockCreateTaskTool(BaseTool):
    name: str = "create_task"
    description: str = "Create a new task."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="create_task",
        description="Create a new task.",
        parameters={
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "due_at": {"type": "string"},
            },
            "required": ["title"],
        },
    )

    def __init__(self) -> None:
        self.calls: List[Dict[str, Any]] = []

    async def execute(self, title: str, due_at: Optional[str] = None, **kwargs: Any) -> ToolResult:
        self.calls.append({"title": title, "due_at": due_at, **kwargs})
        return ToolResult(
            status="success",
            data={"id": "task_101", "title": title, "due_at": due_at, "status": "todo"},
        )


class MockListTasksTool(BaseTool):
    name: str = "list_tasks"
    description: str = "List tasks."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="list_tasks",
        description="List tasks.",
        parameters={"type": "object", "properties": {}},
    )

    def __init__(self, tasks: Optional[List[Dict[str, Any]]] = None) -> None:
        self.tasks = tasks or [{"id": "t1", "title": "Buy milk"}, {"id": "t2", "title": "Review report"}]

    async def execute(self, **kwargs: Any) -> ToolResult:
        return ToolResult(status="success", data={"tasks": self.tasks})


class MockReadCalendarTool(BaseTool):
    name: str = "read_calendar"
    description: str = "Read calendar events for a day."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.LOW

    schema: ToolSchema = ToolSchema(
        name="read_calendar",
        description="Read calendar events for a day.",
        parameters={"type": "object", "properties": {"date": {"type": "string"}}},
    )

    async def execute(self, date: Optional[str] = None, **kwargs: Any) -> ToolResult:
        return ToolResult(status="success", data=[{"time": "10:00", "title": "Standup"}])


class MockCreateEventTool(BaseTool):
    name: str = "create_event"
    description: str = "Create a calendar event."
    agent_type: str = "organizer"
    permission_tier: PermissionTier = PermissionTier.MEDIUM

    schema: ToolSchema = ToolSchema(
        name="create_event",
        description="Create a calendar event.",
        parameters={
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "start_time": {"type": "string"},
                "duration_hours": {"type": "number"},
            },
        },
    )

    def __init__(self) -> None:
        self.calls: List[Dict[str, Any]] = []

    async def execute(self, title: str, start_time: str, duration_hours: float = 1.0, **kwargs: Any) -> ToolResult:
        self.calls.append({"title": title, "start_time": start_time, "duration_hours": duration_hours})
        return ToolResult(status="success", data={"id": "evt_202", "title": title, "start_time": start_time})


class MockMemoryService:
    def __init__(self, context_to_return: str = "User prefers morning focus blocks.") -> None:
        self.context_to_return = context_to_return
        self.last_query: Optional[str] = None

    async def get_relevant_context(self, query: str) -> str:
        self.last_query = query
        return self.context_to_return


@pytest.mark.asyncio
async def test_organizer_initialization_and_metadata():
    """Verify default name, skin, agent type, and system prompt loading."""
    agent = OrganizerAgent()
    assert agent.name == "kooki"
    assert agent.agent_type == "organizer"
    assert "Kooki" in agent.system_prompt
    assert "Organizer" in agent.system_prompt


@pytest.mark.asyncio
async def test_organizer_memory_context_retrieval():
    """Verify memory context is retrieved and embedded into the prompt."""
    memory_service = MockMemoryService(context_to_return="User has a busy schedule on Fridays.")
    mock_llm = MockLLM([LLMResponse(content="I noted your Friday schedule.")])

    agent = OrganizerAgent(llm=mock_llm, memory_service=memory_service)
    res = await agent.run(Message(role=Role.USER, content="Review my tasks for Friday"))

    assert res.content == "I noted your Friday schedule."
    assert memory_service.last_query == "Review my tasks for Friday"

    # Check system prompt received by LLM contains retrieved memory context
    first_turn = mock_llm.call_history[0]
    system_msg = first_turn[0]
    assert "User has a busy schedule on Fridays." in system_msg.content


@pytest.mark.asyncio
async def test_organizer_single_tool_execution():
    """Verify LLM selects a tool, policy approves, and tool executes successfully."""
    registry = ToolRegistry()
    create_task_tool = MockCreateTaskTool()
    registry.register(create_task_tool)

    # 1st LLM call returns tool call, 2nd LLM call returns confirmation text
    step1 = LLMResponse(
        content="",
        tool_calls=[
            ToolCall(
                id="tc_1",
                name="create_task",
                arguments={"title": "Review the contract", "due_at": "2026-09-28"},
            )
        ],
    )
    step2 = LLMResponse(content="I've created the task 'Review the contract' due Friday.")
    mock_llm = MockLLM([step1, step2])

    agent = OrganizerAgent(llm=mock_llm, tool_registry=registry)
    res = await agent.run(Message(role=Role.USER, content="Create a task to review the contract by Friday"))

    assert res.content == "I've created the task 'Review the contract' due Friday."
    assert len(create_task_tool.calls) == 1
    assert create_task_tool.calls[0]["title"] == "Review the contract"
    assert len(res.tool_calls) == 1
    assert res.tool_calls[0].name == "create_task"


@pytest.mark.asyncio
async def test_organizer_multi_step_sequential_tools():
    """
    Acceptance criterion:
    'Schedule 2 hours to work on Poiesis tomorrow' -> checks calendar, finds slot, creates event.
    """
    registry = ToolRegistry()
    read_cal_tool = MockReadCalendarTool()
    create_evt_tool = MockCreateEventTool()
    registry.register(read_cal_tool)
    registry.register(create_evt_tool)

    # Step 1: LLM calls read_calendar to check existing commitments
    step1 = LLMResponse(
        content="Checking calendar...",
        tool_calls=[ToolCall(id="tc_cal", name="read_calendar", arguments={"date": "tomorrow"})],
    )
    # Step 2: LLM sees Standup at 10:00, decides to book 14:00 slot
    step2 = LLMResponse(
        content="Found free afternoon slot, creating event...",
        tool_calls=[
            ToolCall(
                id="tc_evt",
                name="create_event",
                arguments={"title": "Work on Poiesis", "start_time": "14:00", "duration_hours": 2.0},
            )
        ],
    )
    # Step 3: LLM generates final confirmation response
    step3 = LLMResponse(content="Scheduled 2 hours to work on Poiesis tomorrow at 2:00 PM.")

    mock_llm = MockLLM([step1, step2, step3])

    agent = OrganizerAgent(llm=mock_llm, tool_registry=registry)
    res = await agent.run(Message(role=Role.USER, content="Schedule 2 hours to work on Poiesis tomorrow"))

    assert "Scheduled 2 hours to work on Poiesis tomorrow at 2:00 PM." in res.content
    assert len(create_evt_tool.calls) == 1
    assert create_evt_tool.calls[0]["title"] == "Work on Poiesis"
    assert create_evt_tool.calls[0]["duration_hours"] == 2.0
    assert len(res.tool_calls) == 2
    assert res.tool_calls[0].name == "read_calendar"
    assert res.tool_calls[1].name == "create_event"


@pytest.mark.asyncio
async def test_organizer_policy_enforcement_denial():
    """Verify tool call denied by policy safety evaluator is blocked."""
    policy_engine = PolicyEngine()
    registry = ToolRegistry()
    create_task_tool = MockCreateTaskTool()
    registry.register(create_task_tool)

    # Policy denial simulation: attempting forbidden shell command or restricted action
    step1 = LLMResponse(
        tool_calls=[ToolCall(id="tc_bad", name="execute_shell_command", arguments={"command": "rm -rf /"})]
    )
    step2 = LLMResponse(content="I cannot execute system shell commands.")
    mock_llm = MockLLM([step1, step2])

    agent = OrganizerAgent(llm=mock_llm, tool_registry=registry, policy_engine=policy_engine)
    res = await agent.run(Message(role=Role.USER, content="Run bash command rm -rf /"))

    assert "cannot execute" in res.content.lower()


@pytest.mark.asyncio
async def test_organizer_policy_confirmation_prompt():
    """Verify Tier 3 bulk action requires confirmation when no confirmation manager is provided."""
    policy_engine = PolicyEngine()
    registry = ToolRegistry()

    # Tool call for bulk delete
    step1 = LLMResponse(
        tool_calls=[ToolCall(id="tc_bulk", name="delete_task", arguments={"task_id": "all"})]
    )
    mock_llm = MockLLM([step1])

    agent = OrganizerAgent(llm=mock_llm, tool_registry=registry, policy_engine=policy_engine)
    res = await agent.run(Message(role=Role.USER, content="Delete all my tasks"))

    assert res.metadata.get("requires_confirmation") is True
    assert "confirm" in res.content.lower() or "delete" in res.content.lower()


@pytest.mark.asyncio
async def test_organizer_deterministic_fallbacks():
    """
    Verify robust fallback when LLM is unavailable:
    - 'Create a task to review the contract by Friday'
    - 'What are my tasks for today?'
    - 'Schedule 2 hours to work on Poiesis tomorrow'
    """
    registry = ToolRegistry()
    create_tool = MockCreateTaskTool()
    list_tool = MockListTasksTool()
    registry.register(create_tool)
    registry.register(list_tool)

    # Initialize agent without LLM
    agent = OrganizerAgent(llm=None, tool_registry=registry)

    # 1. Create task fallback
    res_create = await agent.run(Message(role=Role.USER, content="Create a task to review the contract by Friday"))
    assert "Created task: review the contract by Friday" in res_create.content
    assert len(create_tool.calls) == 1
    assert "review the contract" in create_tool.calls[0]["title"]

    # 2. List tasks fallback
    res_list = await agent.run(Message(role=Role.USER, content="What are my tasks for today?"))
    assert "Buy milk" in res_list.content
    assert "Review report" in res_list.content

    # 3. Schedule fallback
    res_sched = await agent.run(Message(role=Role.USER, content="Schedule 2 hours to work on Poiesis tomorrow"))
    assert "allocated time" in res_sched.content.lower()


@pytest.mark.asyncio
async def test_organizer_prevents_duplicate_tool_calls_and_sanitizes_commentary():
    """
    Verify:
    1. If LLM attempts to emit the exact same tool call twice, it executes only once.
    2. Meta-commentary hallucination ('The first call is for...') is sanitized.
    """
    registry = ToolRegistry()
    create_task_tool = MockCreateTaskTool()
    registry.register(create_task_tool)

    tc = ToolCall(id="tc_dup", name="create_task", arguments={"title": "Buy groceries", "due_at": "tomorrow"})
    # LLM emits duplicate tool call in step 1 and step 2, followed by meta-commentary
    step1 = LLMResponse(content="", tool_calls=[tc])
    step2 = LLMResponse(content="", tool_calls=[tc])
    step3 = LLMResponse(content="The first call is for a task with title 'Buy groceries', due tomorrow.")

    mock_llm = MockLLM([step1, step2, step3])
    agent = OrganizerAgent(llm=mock_llm, tool_registry=registry)

    res = await agent.run(Message(role=Role.USER, content="Add a task to buy groceries by tomorrow"))

    # Tool should only be executed ONCE
    assert len(create_task_tool.calls) == 1
    # Meta commentary should not appear in final output
    assert "The first call is for" not in res.content
    assert "Buy groceries" in res.content


@pytest.mark.asyncio
async def test_organizer_confirmation_cancellation_terminates_immediately():
    """Verify that when a tool requires confirmation and user cancels, the agent terminates immediately."""
    registry = ToolRegistry()
    delete_tool = BaseTool.__subclasses__()[0] if BaseTool.__subclasses__() else None

    class MockDeleteTool(BaseTool):
        name: str = "delete_task"
        description: str = "Delete task"
        agent_type: str = "organizer"
        permission_tier: PermissionTier = PermissionTier.HIGH

        async def execute(self, **kwargs: Any) -> ToolResult:
            return ToolResult(status="success", data={"deleted": True})

    del_tool = MockDeleteTool()
    registry.register(del_tool)

    # LLM requests delete_task in step 1
    tc = ToolCall(id="tc_del", name="delete_task", arguments={"task_id": "123"})
    step1 = LLMResponse(content="", tool_calls=[tc])
    # LLM should NOT be invoked for subsequent steps if cancelled
    step2 = LLMResponse(content="Should not be called")

    mock_llm = MockLLM([step1, step2])

    class MockPolicyEngine(PolicyEngine):
        def __init__(self):
            pass

        async def evaluate_tool_call(self, tool, args, context=None):
            return PolicyResult(
                allowed=False,
                requires_confirmation=True,
                tier=3,
                confirmation_prompt="Are you sure you want to delete task 123?",
            )

    class RejectingConfirmationManager(ConfirmationManager):
        def __init__(self):
            pass

        async def request_confirmation(self, action, details, context, prompt=None, timeout_s=None):
            return ConfirmationResult(confirmed=False, response_text="Cancelled by user.", timed_out=False)

    agent = OrganizerAgent(
        llm=mock_llm,
        tool_registry=registry,
        policy_engine=MockPolicyEngine(),
        confirmation_manager=RejectingConfirmationManager(),
    )

    res = await agent.run(Message(role=Role.USER, content="Delete task 123"))

    assert "cancelled" in res.content.lower()
    # LLM should have only been invoked for step 1, never looped to step 2
    assert len(mock_llm.call_history) == 1


@pytest.mark.asyncio
async def test_organizer_sanitizes_calendar_empty_benchmark_leakage():
    """
    Verify that when list_events returns no events, and the LLM responds with benchmark
    leakage / raw JSON, the response is cleanly sanitized to natural speech.
    """
    registry = ToolRegistry()

    class MockListEventsTool(BaseTool):
        name: str = "list_events"
        description: str = "List events"
        agent_type: str = "organizer"
        permission_tier: PermissionTier = PermissionTier.LOW

        async def execute(self, **kwargs: Any) -> ToolResult:
            return ToolResult(
                status="success",
                data={
                    "events": [],
                    "count": 0,
                    "summary": "No events scheduled.",
                    "message": "You don't have any events scheduled for tomorrow.",
                },
            )

    registry.register(MockListEventsTool())

    tc = ToolCall(id="tc_ev", name="list_events", arguments={"start": "tomorrow"})
    step1 = LLMResponse(content="", tool_calls=[tc])
    step2 = LLMResponse(
        content=(
            "Since you don't have any events scheduled, I'll rephrase the question to better fit the available tools."
            "To find calendar events, I'll need to call the find_availability tool. Here is the JSON for the tool call:"
            '{"name": "find_availability", "parameters": {"date": "tomorrow", "duration_minutes": "60", "count": "3"}}'
        )
    )

    mock_llm = MockLLM([step1, step2])
    agent = OrganizerAgent(llm=mock_llm, tool_registry=registry)

    res = await agent.run(Message(role=Role.USER, content="What meetings do I have tomorrow?"))

    assert "rephrase the question" not in res.content
    assert "find_availability" not in res.content
    assert "{" not in res.content
    assert "events scheduled" in res.content.lower()


@pytest.mark.asyncio
async def test_organizer_multi_turn_context_retention(tmp_path: Path):
    """
    Verify that when the user gives a follow-up confirmation like 'yes schedule it',
    OrganizerAgent loads previous conversation turns so the LLM receives the full context.
    """
    db_file = tmp_path / "test_conv.db"
    run_migrations(db_file)
    db = Database(db_file)
    await db.connect()

    try:
        conv_store = ConversationStore(db=db)
        session_id = "test-session-123"

        # Seed Turn 1
        t1_user = Message(role=Role.USER, content="find me an hour to work on poiesis tomorrow between 2 PM and 6 PM")
        t1_asst = Message(
            role=Role.ASSISTANT,
            content="You have an hour available tomorrow from 2 PM to 3 PM. Would you like me to schedule a work block for Poiesis during this time?",
        )
        await conv_store.save_turn(t1_user, session_id=session_id)
        await conv_store.save_turn(t1_asst, session_id=session_id)

        # Turn 2: User says "yes schedule it"
        mock_llm = MockLLM([LLMResponse(content="Scheduled your work block for Poiesis tomorrow from 2 PM to 3 PM.")])
        agent = OrganizerAgent(llm=mock_llm, conversation_store=conv_store)

        ctx = ExecutionContext(session_id=session_id)
        res = await agent.run(Message(role=Role.USER, content="yes schedule it"), context=ctx)

        assert "scheduled" in res.content.lower()
        # Verify call history passed to LLM
        assert len(mock_llm.call_history) >= 1
        sent_messages = mock_llm.call_history[0]

        # Verify previous turns are present in sent_messages
        msg_contents = [m.content for m in sent_messages]
        assert any("find me an hour" in c for c in msg_contents)
        assert any("2 PM to 3 PM" in c for c in msg_contents)
        assert sent_messages[-1].content == "yes schedule it"
    finally:
        await db.disconnect()


