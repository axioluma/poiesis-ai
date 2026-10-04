"""
Unit tests for TASK-026: Manager agent core (Kairo).
Verifies:
1. Direct response handling without delegation ("What's 2+2?")
2. Silent delegation to Organizer specialist ("Create a task to review the report")
3. Memory command handling via MemoryService ("What do you remember about my work?")
4. System-level tool execution directly ("Lower the volume")
5. Manager prompt loading from manager.txt
6. Conversation store turn auditing
"""
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List, Optional
import pytest

from poiesis.agents.organizer.agent import OrganizerAgent
from poiesis.core.agent import BaseAgent
from poiesis.core.agent_registry import AgentRegistry
from poiesis.core.context import ExecutionContext
from poiesis.core.message import Message, Response, Role, ToolCall
from poiesis.core.tool import BaseTool, PermissionTier, ToolResult
from poiesis.core.tool_registry import ToolRegistry, ToolSchema
from poiesis.database.connection import Database
from poiesis.database.migrations import run_migrations
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.models import LLMResponse
from poiesis.manager.manager import ManagerAgent
from poiesis.manager.router import RouteIntent, RoutingDecision
from poiesis.memory.conversation.store import ConversationStore
from poiesis.memory.service import MemoryService
from poiesis.memory.vector.chroma import ChromaVectorStore


class MockLLMClient(BaseLLMClient):
    """Configurable mock LLM client for testing Manager decision routing."""

    def __init__(self, fixed_response: Optional[LLMResponse] = None) -> None:
        self.fixed_response = fixed_response
        self.received_messages: List[Message] = []
        self.received_tools: Optional[List[ToolSchema]] = None

    async def generate(
        self,
        messages: List[Message],
        tools: Optional[List[ToolSchema]] = None,
        context: Optional[ExecutionContext] = None,
    ) -> LLMResponse:
        self.received_messages = messages
        self.received_tools = tools
        if self.fixed_response:
            return self.fixed_response
        return LLMResponse(content="Default mock direct response")

    async def stream(self, messages: List[Message], context: Optional[ExecutionContext] = None) -> AsyncIterator[str]:
        yield "mock "
        yield "stream"

    async def generate_structured(self, messages: List[Message], schema: Any, context: Optional[ExecutionContext] = None):
        return schema()


class MockVolumeTool(BaseTool):
    name = "set_volume"
    description = "Set system audio volume"
    agent_type = "manager"
    permission_tier = PermissionTier.MEDIUM

    async def execute(self, **kwargs: Any) -> ToolResult:
        level = kwargs.get("level", 50)
        return ToolResult(status="success", data={"level": level})


async def setup_manager_env(tmp_path: Path):
    """Setup test database, vector store, registries, and memory services."""
    db_file = tmp_path / "manager_test.db"
    run_migrations(db_file)
    db = Database(db_file)
    await db.connect()

    chroma_dir = tmp_path / "manager_chroma"
    vector_store = ChromaVectorStore(persist_directory=chroma_dir)
    memory_service = MemoryService(db=db, vector_store=vector_store)
    conversation_store = ConversationStore(db=db)

    agent_registry = AgentRegistry()
    tool_registry = ToolRegistry()

    # Register MockVolumeTool
    tool_registry.register(MockVolumeTool())

    return db, memory_service, conversation_store, agent_registry, tool_registry


@pytest.mark.asyncio
async def test_manager_direct_response_without_delegation(tmp_path: Path):
    """
    Acceptance Criterion:
    - "What's 2+2?" -> answered directly by Manager (no delegation)
    """
    db, memory_service, conversation_store, agent_registry, tool_registry = await setup_manager_env(tmp_path)
    try:
        mock_llm = MockLLMClient(fixed_response=LLMResponse(content="2 + 2 is 4."))
        manager = ManagerAgent(
            llm=mock_llm,
            memory_service=memory_service,
            conversation_store=conversation_store,
            agent_registry=agent_registry,
            tool_registry=tool_registry,
        )

        ctx = ExecutionContext(session_id="test_session_1")
        msg = Message(role=Role.USER, content="What's 2+2?")
        resp = await manager.run(msg, context=ctx)

        assert resp.agent_name == "manager"
        assert resp.content == "2 + 2 is 4."
        # Verify no tool calls occurred
        assert not resp.tool_calls

        # Verify turns saved to conversation store
        turns = await conversation_store.get_recent_turns(session_id="test_session_1")
        assert len(turns) == 2
        assert turns[0].content == "What's 2+2?"
        assert turns[1].content == "2 + 2 is 4."
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_manager_delegates_to_organizer_silently(tmp_path: Path):
    """
    Acceptance Criterion:
    - "Create a task to review the report" -> delegated to Organizer silently
    """
    db, memory_service, conversation_store, agent_registry, tool_registry = await setup_manager_env(tmp_path)
    try:
        # Register Organizer agent
        organizer = OrganizerAgent()
        agent_registry.register(organizer)

        # Mock LLM decision: LLM emits tool call to delegate_to_organizer
        delegation_call = ToolCall(
            id="call_del_1",
            name="delegate_to_organizer",
            arguments={"instruction": "review the report"},
        )
        mock_llm = MockLLMClient(fixed_response=LLMResponse(tool_calls=[delegation_call]))

        manager = ManagerAgent(
            llm=mock_llm,
            memory_service=memory_service,
            conversation_store=conversation_store,
            agent_registry=agent_registry,
            tool_registry=tool_registry,
        )

        ctx = ExecutionContext(session_id="test_session_2")
        msg = Message(role=Role.USER, content="Create a task to review the report")
        resp = await manager.run(msg, context=ctx)

        # Silent delegation: Response returned seamlessly under Kairo's persona
        assert resp.agent_name == "manager"
        assert "review the report" in resp.content.lower()
        assert resp.tool_calls is not None
        assert any(tc.name == "delegate_to_organizer" for tc in resp.tool_calls)

        # Verify conversation turns saved with delegated result
        turns = await conversation_store.get_recent_turns(session_id="test_session_2")
        assert len(turns) == 2
        assert turns[0].content == "Create a task to review the report"
        assert "review the report" in turns[1].content.lower()
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_manager_handles_memory_query_via_memory_service(tmp_path: Path):
    """
    Acceptance Criterion:
    - "What do you remember about my work?" -> Manager handles via MemoryService directly
    """
    db, memory_service, conversation_store, agent_registry, tool_registry = await setup_manager_env(tmp_path)
    try:
        # Store user work memory
        await memory_service.store("User works as Lead Systems Architect at Axiom Labs.", category="fact")

        mock_llm = MockLLMClient()
        manager = ManagerAgent(
            llm=mock_llm,
            memory_service=memory_service,
            conversation_store=conversation_store,
            agent_registry=agent_registry,
            tool_registry=tool_registry,
        )

        msg = Message(role=Role.USER, content="What do you remember about my work?")
        resp = await manager.run(msg)

        assert resp.agent_name == "manager"
        assert "Axiom Labs" in resp.content
        assert "Lead Systems Architect" in resp.content
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_manager_calls_system_tool_directly(tmp_path: Path):
    """
    Acceptance Criterion:
    - "Lower the volume" -> Manager calls system tool directly
    """
    db, memory_service, conversation_store, agent_registry, tool_registry = await setup_manager_env(tmp_path)
    try:
        # Mock LLM calls the system tool set_volume directly
        volume_call = ToolCall(
            id="call_vol_1",
            name="set_volume",
            arguments={"level": 30},
        )
        mock_llm = MockLLMClient(fixed_response=LLMResponse(tool_calls=[volume_call]))

        manager = ManagerAgent(
            llm=mock_llm,
            memory_service=memory_service,
            conversation_store=conversation_store,
            agent_registry=agent_registry,
            tool_registry=tool_registry,
        )

        msg = Message(role=Role.USER, content="Lower the volume to 30%")
        resp = await manager.run(msg)

        assert resp.agent_name == "manager"
        assert "Volume set to 30%." in resp.content
        assert resp.tool_calls is not None
        assert resp.tool_calls[0].name == "set_volume"
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_manager_loads_system_prompt_from_file(tmp_path: Path):
    """
    Acceptance Criterion:
    - Manager loads system prompt from src/poiesis/manager/prompts/manager.txt
    """
    db, memory_service, conversation_store, agent_registry, tool_registry = await setup_manager_env(tmp_path)
    try:
        mock_llm = MockLLMClient(fixed_response=LLMResponse(content="Hello."))
        manager = ManagerAgent(
            llm=mock_llm,
            memory_service=memory_service,
            conversation_store=conversation_store,
            agent_registry=agent_registry,
            tool_registry=tool_registry,
        )

        assert "You are Kairo, the voice-first Manager Agent of Poiesis." in manager.system_prompt
        assert "delegate_to_organizer" in manager.system_prompt

        await manager.run(Message(role=Role.USER, content="Hi"))
        # Verify the system prompt was sent to the LLM
        assert len(mock_llm.received_messages) > 0
        assert mock_llm.received_messages[0].role == Role.SYSTEM
        assert "Kairo" in mock_llm.received_messages[0].content
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_specialist_mode_switch_and_direct_conversation(tmp_path: Path):
    """
    Acceptance Criteria (TASK-027):
    - "Switch to Organizer" -> subsequent messages handled by Organizer directly
    - While in Organizer mode, the Organizer's skin name (Kooki) is reflected
    """
    db, memory_service, conversation_store, agent_registry, tool_registry = await setup_manager_env(tmp_path)
    try:
        organizer = OrganizerAgent()
        agent_registry.register(organizer)

        mock_llm = MockLLMClient()
        manager = ManagerAgent(
            llm=mock_llm,
            memory_service=memory_service,
            conversation_store=conversation_store,
            agent_registry=agent_registry,
            tool_registry=tool_registry,
        )

        ctx = ExecutionContext(session_id="specialist_sess_1")

        # 1. Switch to Organizer
        res1 = await manager.run(Message(role=Role.USER, content="Switch to Organizer"), context=ctx)
        assert manager.current_mode == "organizer"
        assert res1.agent_name == "kooki"
        assert "Switched to Organizer" in res1.content
        assert ctx.current_agent == "organizer"
        assert ctx.current_skin == "kooki"

        # 2. Subsequent message is handled directly by Organizer
        res2 = await manager.run(Message(role=Role.USER, content="Create a task to review contracts"), context=ctx)
        assert res2.agent_name == "kooki"
        assert "review contracts" in res2.content.lower()
        assert ctx.current_agent == "organizer"
        assert ctx.current_skin == "kooki"

        # 3. Third message still in Organizer mode
        res3 = await manager.run(Message(role=Role.USER, content="Create a task to call Alex"), context=ctx)
        assert res3.agent_name == "kooki"
        assert "call alex" in res3.content.lower()
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_specialist_mode_exit_via_thanks_and_back_to_manager(tmp_path: Path):
    """
    Acceptance Criteria (TASK-027):
    - "Thanks" -> returns to Manager
    - Subsequent messages handled by Manager directly
    """
    db, memory_service, conversation_store, agent_registry, tool_registry = await setup_manager_env(tmp_path)
    try:
        organizer = OrganizerAgent()
        agent_registry.register(organizer)

        mock_llm = MockLLMClient(fixed_response=LLMResponse(content="2 + 2 is 4."))
        manager = ManagerAgent(
            llm=mock_llm,
            memory_service=memory_service,
            conversation_store=conversation_store,
            agent_registry=agent_registry,
            tool_registry=tool_registry,
        )

        ctx = ExecutionContext(session_id="specialist_sess_2")

        # Pre-set into organizer specialist mode
        manager.current_mode = "organizer"
        ctx.current_agent = "organizer"
        ctx.current_skin = "kooki"

        # User says "Thanks"
        res_exit = await manager.run(Message(role=Role.USER, content="Thanks"), context=ctx)

        # Mode switches back to Manager
        assert manager.current_mode == "manager"
        assert res_exit.agent_name == "manager"
        assert "Switched back to Manager" in res_exit.content
        assert ctx.current_agent == "manager"
        assert ctx.current_skin == "kairo"

        # Subsequent message goes directly to Manager
        res_direct = await manager.run(Message(role=Role.USER, content="What's 2+2?"), context=ctx)
        assert res_direct.agent_name == "manager"
        assert res_direct.content == "2 + 2 is 4."
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_specialist_mode_exit_detection_via_llm(tmp_path: Path):
    """
    Verify exit detection using LLM classification for non-exact phrases.
    """
    db, memory_service, conversation_store, agent_registry, tool_registry = await setup_manager_env(tmp_path)
    try:
        organizer = OrganizerAgent()
        agent_registry.register(organizer)

        # 1. LLM classifies as exit: YES
        mock_llm_yes = MockLLMClient(fixed_response=LLMResponse(content="YES"))
        manager = ManagerAgent(
            llm=mock_llm_yes,
            memory_service=memory_service,
            conversation_store=conversation_store,
            agent_registry=agent_registry,
            tool_registry=tool_registry,
        )
        manager.current_mode = "organizer"

        is_exit = await manager.is_specialist_exit(Message(role=Role.USER, content="I'm all set for now, wrap up."))
        assert is_exit is True

        # 2. LLM classifies as continuing: NO
        mock_llm_no = MockLLMClient(fixed_response=LLMResponse(content="NO"))
        manager.llm = mock_llm_no

        is_exit_no = await manager.is_specialist_exit(Message(role=Role.USER, content="Also schedule a meeting for Friday."))
        assert is_exit_no is False
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_manager_identity_inquiry(tmp_path: Path):
    """Verify that Manager introduces Kairo when asked 'Who am I speaking with right now?'."""
    db, memory_service, conversation_store, agent_registry, tool_registry = await setup_manager_env(tmp_path)
    try:
        mock_llm = MockLLMClient()
        manager = ManagerAgent(
            llm=mock_llm,
            memory_service=memory_service,
            conversation_store=conversation_store,
            agent_registry=agent_registry,
            tool_registry=tool_registry,
        )

        resp = await manager.run(Message(role=Role.USER, content="Who am I speaking with right now?"))
        assert resp.agent_name == "manager"
        assert "Kairo" in resp.content
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_manager_system_status_fallback_and_task_queries(tmp_path: Path):
    """
    Verify:
    1. 'What is the current system status?' executes system_info fallback instead of hallucinating.
    2. 'Add a task to buy groceries by tomorrow' delegates to organizer without plain text code.
    3. 'What are my tasks?' is not intercepted as a memory query.
    """
    db, memory_service, conversation_store, agent_registry, tool_registry = await setup_manager_env(tmp_path)
    try:
        from poiesis.tools.system.system_info import SystemInfoTool
        tool_registry.register(SystemInfoTool())

        organizer = OrganizerAgent()
        agent_registry.register(organizer)

        mock_llm = MockLLMClient(fixed_response=LLMResponse(content="I think battery is 85%."))
        manager = ManagerAgent(
            llm=mock_llm,
            memory_service=memory_service,
            conversation_store=conversation_store,
            agent_registry=agent_registry,
            tool_registry=tool_registry,
        )

        # 1. System status
        resp_status = await manager.run(Message(role=Role.USER, content="What is the current system status?"))
        assert resp_status.agent_name == "manager"
        assert resp_status.tool_calls is not None
        assert any(tc.name == "get_system_info" for tc in resp_status.tool_calls)
        assert "System:" in resp_status.content or "Battery:" in resp_status.content

        # 2. Add task delegation
        resp_task = await manager.run(Message(role=Role.USER, content="Add a task to buy groceries by tomorrow"))
        assert resp_task.agent_name == "manager"
        assert "delegate_to_organizer" not in resp_task.content  # No raw code string in content!
        assert any(tc.name == "delegate_to_organizer" for tc in resp_task.tool_calls)

        # 3. What are my tasks should not be treated as a memory query
        assert not manager.memory_handler.is_memory_command("What are my tasks?")
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_time_and_date_inquiry_deterministic_fast_path(tmp_path: Path):
    """
    Verify Fix #2:
    - Time and date inquiries respond deterministically from TimeService.
    - Zero LLM calls are made, 0 ms latency, no memory hallucination.
    - Supported across both Manager and Organizer agents.
    """
    db, memory_service, conversation_store, agent_registry, tool_registry = await setup_manager_env(tmp_path)
    try:
        mock_llm = MockLLMClient()
        manager = ManagerAgent(
            llm=mock_llm,
            memory_service=memory_service,
            conversation_store=conversation_store,
            agent_registry=agent_registry,
            tool_registry=tool_registry,
        )

        # 1. Ask Manager for time
        resp_time = await manager.run(Message(role=Role.USER, content="what time is it?"))
        assert resp_time.content.startswith("It is ")
        assert "AM" in resp_time.content or "PM" in resp_time.content
        assert len(mock_llm.received_messages) == 0  # 0 LLM calls!

        # 2. Ask Manager for date
        resp_date = await manager.run(Message(role=Role.USER, content="what day is today"))
        assert resp_date.content.startswith("Today is ")
        assert "2026" in resp_date.content or "20" in resp_date.content
        assert len(mock_llm.received_messages) == 0  # Still 0 LLM calls!

        # 3. Ask Manager for date and time
        resp_both = await manager.run(Message(role=Role.USER, content="what is the date and time"))
        assert "Today is " in resp_both.content
        assert "and it is " in resp_both.content
        assert len(mock_llm.received_messages) == 0

        # 4. Ask Organizer directly for time
        organizer = OrganizerAgent(llm=mock_llm)
        resp_org_time = await organizer.run(Message(role=Role.USER, content="what's the time"))
        assert resp_org_time.content.startswith("It is ")
        assert len(mock_llm.received_messages) == 0

        # 5. Ask Organizer directly for date
        resp_org_date = await organizer.run(Message(role=Role.USER, content="what's today's date?"))
        assert resp_org_date.content.startswith("Today is ")
        assert len(mock_llm.received_messages) == 0
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_manager_natural_switching_phrases():
    """
    Verify natural phrasing for switching to organizer and back to manager:
    - 'change to kooki', 'change agent to kooki', 'switch to kooki' all match
    - 'change to cookie' DOES NOT match (cookie excluded from regex, handled via Deepgram keywords)
    - 'change to manager', 'switch to manager', 'change to kairo', 'back to kairo' all match exit
    """
    from poiesis.manager.manager import RE_SWITCH_TO_ORGANIZER, RE_SWITCH_TO_MANAGER

    # Organizer switches
    assert RE_SWITCH_TO_ORGANIZER.search("change to kooki") is not None
    assert RE_SWITCH_TO_ORGANIZER.search("change agent to kooki") is not None
    assert RE_SWITCH_TO_ORGANIZER.search("switch to kooki") is not None
    assert RE_SWITCH_TO_ORGANIZER.search("swap to kooki") is not None
    assert RE_SWITCH_TO_ORGANIZER.search("talk to kooki") is not None
    assert RE_SWITCH_TO_ORGANIZER.search("change to the organizer") is not None

    # Crucial user requirement: cookie must NOT match regex
    assert RE_SWITCH_TO_ORGANIZER.search("change to cookie") is None
    assert RE_SWITCH_TO_ORGANIZER.search("switch to cookie") is None

    # Manager switches (exit specialist mode)
    assert RE_SWITCH_TO_MANAGER.search("change to manager") is not None
    assert RE_SWITCH_TO_MANAGER.search("switch to manager") is not None
    assert RE_SWITCH_TO_MANAGER.search("change to kairo") is not None
    assert RE_SWITCH_TO_MANAGER.search("switch to kairo") is not None
    assert RE_SWITCH_TO_MANAGER.search("back to manager") is not None
    assert RE_SWITCH_TO_MANAGER.search("back to kairo") is not None


@pytest.mark.asyncio
async def test_manager_publishes_agent_and_skin_changed_on_switch(tmp_path: Path):
    """
    Verify that switching to Organizer and back to Manager publishes AgentChanged and SkinChanged events to EventBus.
    """
    from poiesis.core.event_bus import EventBus
    from poiesis.core.events import AgentChanged, SkinChanged

    db, memory_service, conversation_store, agent_registry, tool_registry = await setup_manager_env(tmp_path)
    try:
        bus = EventBus()
        agent_events: list[AgentChanged] = []
        skin_events: list[SkinChanged] = []

        bus.subscribe(AgentChanged, lambda e: agent_events.append(e))
        bus.subscribe(SkinChanged, lambda e: skin_events.append(e))

        organizer = OrganizerAgent()
        agent_registry.register(organizer)

        manager = ManagerAgent(
            llm=MockLLMClient(),
            memory_service=memory_service,
            conversation_store=conversation_store,
            agent_registry=agent_registry,
            tool_registry=tool_registry,
            event_bus=bus,
        )

        ctx = ExecutionContext(session_id="test_switch_events")

        # 1. Switch to Kooki
        await manager.run(Message(role=Role.USER, content="Change to Kooki"), context=ctx)
        assert len(agent_events) == 1
        assert agent_events[0].from_agent == "manager"
        assert agent_events[0].to_agent == "organizer"
        assert agent_events[0].skin_id == "kooki"
        assert len(skin_events) == 1
        assert skin_events[0].skin_id == "kooki"

        # 2. Switch back to Manager
        await manager.run(Message(role=Role.USER, content="Back to Manager"), context=ctx)
        assert len(agent_events) == 2
        assert agent_events[1].from_agent == "organizer"
        assert agent_events[1].to_agent == "manager"
        assert agent_events[1].skin_id == "kairo"
        assert len(skin_events) == 2
        assert skin_events[1].skin_id == "kairo"
    finally:
        await db.disconnect()


@pytest.mark.asyncio
async def test_manager_routing_all_benchmark_commands_section_54(tmp_path: Path):
    """
    Acceptance Criterion (TASK-049):
    Manager routing tests cover all 10 benchmark commands from PRD section 54:
    1. "Remind me to buy milk at 10 AM." -> delegated to Organizer / task
    2. "Add cycling at 6 PM every day starting tomorrow." -> delegated to Organizer / routine
    3. "Move my report task to Friday." -> delegated to Organizer / task update
    4. "Mark the database task as done." -> delegated to Organizer / task complete
    5. "What meetings do I have tomorrow?" -> delegated to Organizer / calendar
    6. "Find me an hour to work on Poiesis tomorrow." -> delegated to Organizer / availability
    7. "Find the email from Rahul about the project." -> delegated to Organizer / email
    8. "Draft an email to my professor asking for an extension." -> delegated to Organizer / email draft
    9. "Lower the volume." -> system tool executed
    10. "I want to talk to my Organizer." -> specialist mode activated (switch to organizer)
    11. "Back to Manager." -> manager mode restored
    """
    db, memory_service, conversation_store, agent_registry, tool_registry = await setup_manager_env(tmp_path)
    try:
        class BenchmarkLLM(BaseLLMClient):
            async def generate(self, messages, tools=None, context=None):
                user_text = messages[-1].content
                if "volume" in user_text.lower():
                    return LLMResponse(
                        content="Lowering the volume for you.",
                        tool_calls=[ToolCall(id="tc_vol", name="set_volume", arguments={"level": 30})],
                    )
                return LLMResponse(
                    content=f"Processed: {user_text}",
                    tool_calls=[ToolCall(id="tc_del", name="delegate_to_organizer", arguments={"instruction": user_text})],
                )

            async def stream(self, messages, context=None):
                yield "mock"

            async def generate_structured(self, messages, schema, context=None):
                user_text = messages[-1].content.lower()
                if "volume" in user_text:
                    return RoutingDecision(intent=RouteIntent.SYSTEM_TOOL, confidence=1.0)
                return RoutingDecision(intent=RouteIntent.ORGANIZER_DELEGATE, confidence=1.0)

        organizer = OrganizerAgent()
        agent_registry.register(organizer)

        manager = ManagerAgent(
            llm=BenchmarkLLM(),
            memory_service=memory_service,
            conversation_store=conversation_store,
            agent_registry=agent_registry,
            tool_registry=tool_registry,
        )

        ctx = ExecutionContext(session_id="benchmark_suite")

        # 1-8: Organizer delegation commands
        organizer_commands = [
            "Remind me to buy milk at 10 AM.",
            "Add cycling at 6 PM every day starting tomorrow.",
            "Move my report task to Friday.",
            "Mark the database task as done.",
            "What meetings do I have tomorrow?",
            "Find me an hour to work on Poiesis tomorrow.",
            "Find the email from Rahul about the project.",
            "Draft an email to my professor asking for an extension.",
        ]

        for cmd in organizer_commands:
            resp = await manager.run(Message(role=Role.USER, content=cmd), context=ctx)
            assert resp.agent_name == "manager", f"Failed on command: {cmd}"
            assert resp.tool_calls is not None
            assert any(tc.name == "delegate_to_organizer" for tc in resp.tool_calls), f"Expected delegation on: {cmd}"

        # 9: System control command
        resp_sys = await manager.run(Message(role=Role.USER, content="Lower the volume."), context=ctx)
        assert resp_sys.tool_calls is not None
        assert any("volume" in tc.name.lower() for tc in resp_sys.tool_calls)

        # 10: Specialist switch command
        resp_switch = await manager.run(Message(role=Role.USER, content="I want to talk to my Organizer."), context=ctx)
        assert manager.current_mode == "organizer"
        assert resp_switch.agent_name == "kooki"
        assert "Switched to Organizer" in resp_switch.content

        # 11: Switch back to Manager command
        resp_back = await manager.run(Message(role=Role.USER, content="Back to Manager."), context=ctx)
        assert manager.current_mode == "manager"
        assert resp_back.agent_name == "manager"
        assert "Switched back to Manager" in resp_back.content
    finally:
        await db.disconnect()


