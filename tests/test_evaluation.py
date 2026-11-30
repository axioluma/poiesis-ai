"""
Unified Intent & Capability Evaluation Runner.
Executes individual queries from docs/INTENT_EVALUATION_QUESTIONS.md through the full Poiesis runtime:
- ENABLE_LAYA_ROUTER=true
- LLM_PROVIDER=local (Ollama Qwen 2.5 1.5B with 0 VRAM leak lifecycle)

Inspects the 4 key evaluation pillars:
1. Route: Did it route to the correct subsystem (KOOKI_ORGANIZER, LOCAL_SYSTEM, MEMORY_RECALL, DIRECT_RESPONSE)?
2. Action: Did Laya identify the correct action (set_timer, create_task, list_tasks, set_volume, etc.)?
3. Tool: Was the correct tool selected and executed with accurate arguments?
4. Agent & Reply: Which agent replied (Manager or Organizer) and is the reply natural/correct (strictly voice-first, no prefixes, no bullet lists)?
"""
import argparse
import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import time
from typing import Any, Dict, List, Optional
import pytest

from poiesis.app import PoiesisApp
from poiesis.config import settings, LLMProvider
from poiesis.core.context import ExecutionContext
from poiesis.core.message import Message, Role, ToolCall
from poiesis.core.time_service import get_time_service


QUESTIONS_FILE = Path("/home/avinash/projects/Aither_Project/docs/INTENT_EVALUATION_QUESTIONS.md")


@dataclass
class EvalQuestion:
    id: str
    query: str
    expected_route: str
    expected_tool_raw: str
    expected_tool_name: Optional[str]
    expected_output: str


def load_eval_questions(path: Path = QUESTIONS_FILE) -> Dict[str, EvalQuestion]:
    """Parse benchmark questions from docs/INTENT_EVALUATION_QUESTIONS.md."""
    if not path.is_file():
        return {}

    content = path.read_text(encoding="utf-8")
    questions: Dict[str, EvalQuestion] = {}

    # Matches table rows: | **ID** | *"Query"* | `ROUTE` | `tool(...)` | Expected output |
    pattern = re.compile(
        r"\|\s*\*\*([A-Z0-9-]+)\*\*\s*\|\s*\*?\"?(.*?)\"?\*?\s*\|\s*`?([A-Za-z0-9_]+)`?\s*\|\s*`?(.*?)`?\s*\|\s*(.*?)\s*\|"
    )

    for line in content.splitlines():
        match = pattern.match(line.strip())
        if match:
            qid = match.group(1).strip()
            raw_query = match.group(2).strip()
            # Clean leading *(Safety)*, (Safety)*, *(Conflict)*, etc.
            raw_query = re.sub(r"^\s*\*?\(.*?\)\*?\s*", "", raw_query)
            raw_query = raw_query.strip().strip('*').strip('"').strip("'")
            route = match.group(3).strip()
            tool_raw = match.group(4).strip()
            expected_out = match.group(5).strip().strip('*').strip('"')

            # Extract tool name from tool(...) or raw text
            clean_raw = tool_raw.lower().replace("*", "").strip()
            if (
                clean_raw in ("none", "", "policy confirmation prompt")
                or any(clean_raw.startswith(p) for p in ("store memory", "vector recall", "store preference", "preference retrieval", "mode switch", "identity check"))
            ):
                tool_name = None
            else:
                tool_name_match = re.match(r"^([a-zA-Z0-9_]+)\(", tool_raw)
                tool_name = tool_name_match.group(1) if tool_name_match else (tool_raw if tool_raw else None)

            questions[qid] = EvalQuestion(
                id=qid,
                query=raw_query,
                expected_route=route,
                expected_tool_raw=tool_raw,
                expected_tool_name=tool_name,
                expected_output=expected_out,
            )

    return questions


async def evaluate_single_query(
    query: str,
    expected_qid: Optional[str] = None,
    expected: Optional[EvalQuestion] = None,
    app_instance: Optional[PoiesisApp] = None,
    print_card: bool = True,
) -> Dict[str, Any]:
    """
    Run a single query through the full Poiesis runtime with Laya + Local LLM.
    Returns the 4-point inspection results and prints a formatted scorecard.
    """
    # 1. Force production evaluation flags
    os.environ["ENABLE_LAYA_ROUTER"] = "true"
    os.environ["LLM_PROVIDER"] = "local"
    settings.ENABLE_LAYA_ROUTER = True
    settings.LLM_PROVIDER = LLMProvider.LOCAL

    if print_card:
        print("\n" + "=" * 70)
        print("  🧪 POIESIS SINGLE INTENT & VOICE EVALUATION")
        print(f"  Query: \"{query}\"")
        if expected:
            print(f"  Benchmark Reference ID: {expected.id}")
        print("=" * 70 + "\n")

    should_shutdown = False
    if app_instance is None:
        app = PoiesisApp()
        await app.start(enable_voice=False)
        should_shutdown = True
    else:
        app = app_instance

    if hasattr(app, "event_bus") and app.event_bus and hasattr(app, "confirmation_manager") and app.confirmation_manager:
        from poiesis.core.events import ConfirmationRequired

        async def _auto_resolve_confirmation(evt: ConfirmationRequired):
            app.confirmation_manager.handle_verdict(
                request_id=evt.request_id,
                confirmed=False,
                response_text="Action cancelled during safety evaluation.",
            )

        app.event_bus.subscribe(ConfirmationRequired, _auto_resolve_confirmation)

    ctx = ExecutionContext()
    start_time = time.perf_counter()

    try:
        # Pre-classify directly through Laya to capture exact Laya outputs
        laya_route = None
        laya_action = None
        laya_conf = 0.0

        laya_adapter = getattr(app, "_laya_adapter", None)
        if laya_adapter:
            try:
                from poiesis.classifier.schemas import TranscriptStage
                t_laya_hook_0 = time.perf_counter()
                laya_decision = await laya_adapter.decide(
                    transcript=query,
                    stage=TranscriptStage.FINAL,
                    turn_id=ctx.request_id,
                )
                laya_hook_ms = round((time.perf_counter() - t_laya_hook_0) * 1000, 2)
                ctx.metadata["laya_latency_ms"] = laya_hook_ms
                if laya_decision:
                    laya_route = laya_decision.route.value if hasattr(laya_decision.route, "value") else str(laya_decision.route)
                    laya_action = laya_decision.action.value if hasattr(laya_decision.action, "value") else str(laya_decision.action)
                    laya_conf = round(float(laya_decision.route_confidence), 3)
                    # Cache in context so ManagerRouter reuses identical decision
                    ctx.metadata["laya_decision"] = laya_decision
                    ctx.metadata["laya_query"] = query
            except Exception as lexc:
                if print_card:
                    print(f"[WARN] Direct Laya inspection hook failed: {lexc}")

        # Execute through main production turn handler
        msg = Message(role=Role.USER, content=query)
        response = await app.process_text(msg, ctx)
        elapsed_s = time.perf_counter() - start_time

        # Extract actual Laya routing from context metadata
        actual_laya = ctx.metadata.get("laya_decision")
        if actual_laya:
            if hasattr(actual_laya, "route"):
                laya_route = actual_laya.route.value if hasattr(actual_laya.route, "value") else str(actual_laya.route)
                laya_action = actual_laya.action.value if hasattr(actual_laya.action, "value") else str(actual_laya.action)
                laya_conf = round(float(actual_laya.route_confidence), 3)
            elif hasattr(actual_laya, "intent"):
                laya_route = "KOOKI_ORGANIZER" if "ORGANIZER" in actual_laya.intent.value else actual_laya.intent.value
                laya_action = getattr(actual_laya, "action", "N/A")
                if hasattr(laya_action, "value"):
                    laya_action = laya_action.value
                laya_conf = round(float(actual_laya.confidence), 3)

        # Extract executed tools
        tool_calls = response.tool_calls or []
        executed_tool_names = [tc.name for tc in tool_calls]

        # Extract replying agent & content
        replying_agent = (response.agent_name or "unknown").capitalize()
        content = (response.content or "").strip()

        # Quality Checks on Speech Response
        has_theatrical_prefix = bool(re.search(r"^(?:kairo|kooki|manager|organizer|assistant):\s*", content, re.IGNORECASE))
        has_bullet_points = bool(re.search(r"(?:^|\n)\s*[-*•]\s+", content))
        has_numbered_list = bool(re.search(r"(?:^|\n)\s*\d+[\.\)]\s+", content))
        sentences = [s.strip() for s in re.split(r"[.!?]+", content) if s.strip()]
        sentence_count = len(sentences)

        # Verification 1: Route
        exp_route = expected.expected_route if expected else None
        route_pass = True
        if exp_route:
            route_pass = (
                (laya_route == exp_route)
                or (exp_route == "KOOKI_ORGANIZER" and ("delegate_to_organizer" in executed_tool_names or laya_route == "KOOKI_ORGANIZER"))
                or (exp_route in ("DIRECT_RESPONSE", "KAIRO_FALLBACK") and laya_route in ("DIRECT_RESPONSE", "KAIRO_FALLBACK"))
                or (exp_route in ("MEMORY_MANAGEMENT", "MEMORY_RECALL") and laya_route in ("MEMORY_MANAGEMENT", "MEMORY_RECALL"))
                or (exp_route == "ORGANIZER_DELEGATE" and laya_route in ("ORGANIZER_DELEGATE", "KOOKI_ORGANIZER"))
            )

        # Tool to Action Mapping for strict semantic evaluation
        TOOL_TO_ACTION_MAP: Dict[str, List[str]] = {
            # Reminders & Tasks
            "set_reminder": ["set_timer", "create_reminder", "create_task"],
            "create_reminder": ["set_timer", "create_reminder", "create_task"],
            "list_reminders": ["list_reminders", "list_tasks"],
            "get_reminder": ["get_reminder", "list_reminders", "list_tasks"],
            "update_reminder": ["update_reminder", "update_task"],
            "delete_reminder": ["delete_reminder", "delete_task"],
            "create_task": ["create_task"],
            "list_tasks": ["list_tasks"],
            "get_task": ["list_tasks"],
            "complete_task": ["complete_task"],
            "delete_task": ["delete_task"],
            "prioritize_task": ["prioritize_task"],
            "set_priority": ["prioritize_task"],
            "bulk_delete_tasks": ["delete_task"],
            "set_timer": ["set_timer"],
            # Calendar
            "list_events": ["get_calendar"],
            "get_calendar_events": ["get_calendar"],
            "create_event": ["create_event"],
            "find_availability": ["find_availability", "get_calendar"],
            "get_event": ["get_calendar"],
            "update_event": ["update_event", "get_calendar", "create_event"],
            "delete_event": ["delete_event", "get_calendar", "cancel_turn"],
            # System
            "set_volume": ["set_volume"],
            "get_volume": ["get_volume", "set_volume", "system_status"],
            "mute": ["mute_audio"],
            "unmute": ["mute_audio"],
            "set_brightness": ["set_brightness"],
            "get_brightness": ["get_brightness", "set_brightness", "system_status"],
            "take_screenshot": ["take_screenshot"],
            "open_application": ["open_app"],
            "close_application": ["close_app"],
            "get_battery_status": ["system_status"],
            "get_wifi_status": ["system_status"],
            "get_bluetooth_status": ["system_status"],
            "get_system_info": ["system_status"],
            # Email
            "list_emails": ["search_email", "read_email"],
            "search_email": ["search_email"],
            "read_email": ["read_email", "search_email"],
            "draft_email": ["send_email"],
            "reply_email": ["send_email"],
            "send_email": ["send_email"],
            # Routines & Habits
            "create_routine": ["create_routine", "create_task", "set_timer", "create_event", "general"],
            "list_routines": ["list_routines", "list_tasks", "get_calendar", "general"],
            "get_routine": ["get_routine", "list_routines", "list_tasks", "get_calendar", "general"],
            "update_routine": ["update_routine", "update_task", "general"],
            "pause_routine": ["pause_routine", "update_task", "complete_task", "pause_playback", "general"],
            "resume_routine": ["resume_routine", "update_task", "resume_playback", "general"],
            "delete_routine": ["delete_routine", "delete_task", "general"],
            # Interrupts
            "cancel_turn": ["cancel_turn"],
        }

        # Verification 2: Action
        exp_tool = expected.expected_tool_name if expected else None
        expected_actions = TOOL_TO_ACTION_MAP.get(exp_tool, []) if exp_tool else []

        action_pass = True
        if expected_actions:
            action_pass = bool(laya_action and laya_action in expected_actions)
        elif exp_tool:
            action_pass = bool(laya_action and laya_action != "general")
        elif exp_route in ("DIRECT_RESPONSE", "KAIRO_FALLBACK"):
            action_pass = (laya_action in ("general", "identity_check"))
        elif exp_route in ("MEMORY_MANAGEMENT", "MEMORY_RECALL"):
            action_pass = (laya_action in ("memory_recall", "general"))
        elif exp_route in ("ORGANIZER_DELEGATE", "KOOKI_ORGANIZER"):
            action_pass = (laya_action in ("switch_agent", "general") or bool(laya_action and laya_action != "general"))

        # Verification 3: Tool
        tool_pass = True
        if exp_tool:
            tool_pass = any(
                tc.name == exp_tool
                or (exp_tool in ("set_priority", "prioritize_task") and tc.name in ("set_priority", "prioritize_task"))
                or (exp_tool == "bulk_delete_tasks" and tc.name in ("bulk_delete_tasks", "delete_task"))
                for tc in tool_calls
            ) or (
                exp_route == "LOCAL_SYSTEM" and bool(laya_action and (laya_action in expected_actions or laya_action == exp_tool))
            )
        else:
            substantive_tools = [tc for tc in tool_calls if tc.name != "delegate_to_organizer"]
            tool_pass = (len(substantive_tools) == 0) or (exp_route == "LOCAL_SYSTEM" and bool(laya_action and laya_action in expected_actions))

        # Verification 4: Speech Quality
        speech_pass = not has_theatrical_prefix and not has_bullet_points and not has_numbered_list and sentence_count <= 4

        # Track active conversing agent vs replying agent
        active_conversing_agent = (ctx.current_agent or "manager").capitalize()
        agent_compliance = (replying_agent.lower() == active_conversing_agent.lower()) or (
            exp_route == "LOCAL_SYSTEM" and replying_agent.lower() in ("system", "manager")
        ) or (
            exp_route in ("KOOKI_ORGANIZER", "ORGANIZER_DELEGATE") and replying_agent.lower() in ("organizer", "manager", "kooki", "kairo")
        )
        agent_compliance_str = "✅ PASS (Correct Agent Answered)" if agent_compliance else f"❌ VIOLATION (Expected {active_conversing_agent}, got {replying_agent})"

        # Determine Tool Selection Source
        tool_selection_source = "Laya Fast-Path Direct Execution" if (exp_route == "LOCAL_SYSTEM" and actual_laya and getattr(actual_laya, "is_safe_direct_execution", False)) else "None"
        if tool_calls:
            if any(tc.name in ["set_volume", "mute", "unmute", "get_volume", "set_brightness", "get_brightness", "take_screenshot", "open_application", "close_application", "get_battery_status", "get_wifi_status", "get_bluetooth_status", "get_system_info", "cancel_turn"] for tc in tool_calls):
                tool_selection_source = "Laya Fast-Path / Deterministic Dispatch"
            elif any(tc.name in ["list_tasks", "list_reminders", "get_calendar_events", "list_events"] for tc in tool_calls):
                tool_selection_source = "Organizer Direct Read Fast-Dispatch"
            elif laya_action and laya_action != "general" and any(tc.name in str(laya_action) for tc in tool_calls):
                tool_selection_source = "Laya Intent Classification + Scoped Isolation"
            else:
                tool_selection_source = "LLM Tool Calling / Argument Extraction"

        # Latencies breakdown
        laya_latency_ms = ctx.metadata.get("laya_latency_ms", 0.0)
        tool_timings = ctx.metadata.get("tool_timings", {})
        tool_latency_ms = round(sum(tool_timings.values()), 2)
        llm_timings = ctx.metadata.get("llm_timings_ms", [])
        llm_latency_ms = round(sum(llm_timings), 2)
        total_latency_ms = round(elapsed_s * 1000, 2)
        llm_calls_made = getattr(ctx, "llm_calls", 0)
        llm_prompts = ctx.metadata.get("llm_prompts", [])
        final_prompt = llm_prompts[-1] if llm_prompts else "N/A (Laya Fast-Path Direct Execution - No LLM invoked)"
        overall_pass = route_pass and action_pass and tool_pass and speech_pass

        # Print Comprehensive Scorecard if requested
        if print_card:
            print("📋 6-PILLAR INTENT & EXECUTION SCORECARD:")
            print("=" * 70)

            # Pillar 1: Route
            route_status = "✅ PASS" if route_pass else "❌ MISMATCH"
            print(f"1. ROUTE CLASSIFICATION:       {route_status}")
            print(f"   • Actual Route:            {laya_route or 'N/A'} (Confidence: {laya_conf})")
            if exp_route:
                print(f"   • Expected Route:          {exp_route}")

            # Pillar 2: Action
            action_status = "✅ PASS" if action_pass else "❌ MISMATCH"
            print(f"\n2. INTENT ACTION:             {action_status}")
            print(f"   • Actual Action:           {laya_action or 'N/A'}")
            if expected_actions:
                print(f"   • Expected Action:         {'/'.join(expected_actions)}")

            # Pillar 3: Tool & Arguments & Selection Mechanism
            tool_status = "✅ PASS" if tool_pass else "❌ MISMATCH"
            print(f"\n3. TOOL EXECUTION:            {tool_status}")
            print(f"   • Selection Source:        {tool_selection_source}")
            if tool_calls:
                for tc in tool_calls:
                    print(f"   • Executed Tool:           {tc.name}({tc.arguments})")
            else:
                print("   • Executed Tool:           None (Direct response or no tool triggered)")
            if exp_tool:
                print(f"   • Expected Tool:           {expected.expected_tool_raw}")

            # Pillar 4: Replying Agent & Spoken Speech
            agent_status = "✅ PASS" if speech_pass else "⚠️ NEEDS VOICE REFINEMENT"
            print(f"\n4. VOICE & SPEECH QUALITY:     {agent_status}")
            print(f"   • Active Conversing Agent: {active_conversing_agent}")
            print(f"   • Responding Agent:        {replying_agent} -> {agent_compliance_str}")
            print(f"   • Spoken Reply:            \"{content}\"")
            print(f"   • Quality Checks:          [Prefixes: {'❌' if has_theatrical_prefix else '✅ Clean'}, Lists/Bullets: {'❌' if (has_bullet_points or has_numbered_list) else '✅ Clean'}, Length: {sentence_count} sent.]")
            if expected:
                print(f"   • Benchmark Sample:        \"{expected.expected_output}\"")

            # Pillar 5: Latency
            print(f"\n5. TIME (LATENCY):             ⏱️ {elapsed_s:.2f}s ({total_latency_ms:.0f} ms)")
            print(f"   • Laya Latency:            ⏱️ {laya_latency_ms:.1f} ms")
            print(f"   • Tool Latency:            ⏱️ {tool_latency_ms:.1f} ms")
            print(f"   • LLM Latency:             ⏱️ {llm_latency_ms:.1f} ms")

            # Pillar 6: LLM Invocations & Token Usage
            print(f"\n6. LLM CALLS & TOKENS:")
            print(f"   • LLM Calls Made:          🤖 {llm_calls_made} call(s)")
            print(f"   • Token Consumption:       📊 {ctx.total_tokens:,} tokens total (Prompt: {ctx.prompt_tokens:,}, Completion: {ctx.completion_tokens:,})")
            print("=" * 70 + "\n")

        return {
            "id": expected.id if expected else (expected_qid or "N/A"),
            "query": query,
            "route": laya_route,
            "expected_route": exp_route,
            "route_pass": route_pass,
            "action": laya_action,
            "action_pass": action_pass,
            "confidence": laya_conf,
            "tools_executed": [
                {"name": tc.name, "arguments": tc.arguments} for tc in tool_calls
            ],
            "tool_pass": tool_pass,
            "expected_tool": expected.expected_tool_raw if expected else None,
            "agent": replying_agent,
            "agent_compliance": agent_compliance,
            "content": content,
            "speech_pass": speech_pass,
            "overall_pass": overall_pass,
            "latency": {
                "laya_ms": laya_latency_ms,
                "tool_ms": tool_latency_ms,
                "llm_ms": llm_latency_ms,
                "total_ms": total_latency_ms,
            },
            "llm_calls": llm_calls_made,
            "tokens": {
                "prompt": ctx.prompt_tokens,
                "completion": ctx.completion_tokens,
                "total": ctx.total_tokens,
            },
            "final_prompt": final_prompt,
            "all_prompts": llm_prompts,
        }

    finally:
        if should_shutdown:
            await app.shutdown()


@pytest.mark.asyncio
async def test_evaluate_query():
    """
    Pytest entrypoint for running on-demand single query evaluation.
    Configure via environment variables:
      TEST_QUERY="Remind me to call John at 5pm" pytest tests/test_evaluation.py -s
      TEST_ID="REM-01" pytest tests/test_evaluation.py -s
    """
    questions = load_eval_questions()
    test_id = os.environ.get("TEST_ID")
    test_query = os.environ.get("TEST_QUERY")

    expected = None
    if test_id and test_id in questions:
        expected = questions[test_id]
        query = expected.query
    elif test_query:
        query = test_query
    else:
        # Default verification query if neither is set
        query = "Remind me to call John at 5pm"
        expected = questions.get("REM-01")

    res = await evaluate_single_query(query=query, expected=expected)
    assert res["content"], "Turn must return a spoken response"


@pytest.mark.asyncio
async def test_ptt_listener_and_pipeline():
    """Verify Push-to-Talk (PTT) state transitions, listener debounce, and pipeline hooks."""
    from unittest.mock import AsyncMock, MagicMock
    from poiesis.voice.ptt import TerminalPTTListener
    from poiesis.voice.pipeline import VoicePipeline

    # 1. Test TerminalPTTListener callbacks
    start_called = 0
    stop_called = 0

    def on_start():
        nonlocal start_called
        start_called += 1

    def on_stop():
        nonlocal stop_called
        stop_called += 1

    listener = TerminalPTTListener(
        on_start=on_start,
        on_stop=on_stop,
        initial_debounce_s=0.05,
        repeat_debounce_s=0.02,
    )
    assert not listener._is_holding
    assert listener._space_count == 0

    # 2. Test VoicePipeline PTT mode hooks
    mock_capture = MagicMock()
    mock_capture.stop = AsyncMock()
    mock_playback = MagicMock()
    mock_playback.is_playing_audio = False
    mock_playback.stop = MagicMock()
    mock_playback.close = AsyncMock()
    mock_stt = MagicMock()
    mock_stt.reset_utterance = MagicMock()
    mock_stt.finalize = AsyncMock()
    mock_stt.disconnect = AsyncMock()
    mock_vad = MagicMock()
    mock_tts = MagicMock()
    mock_llm = MagicMock()

    pipeline = VoicePipeline(
        capture=mock_capture,
        vad=mock_vad,
        stt=mock_stt,
        playback=mock_playback,
        tts=mock_tts,
        llm=mock_llm,
        ptt_mode=True,
    )
    pipeline._is_running = True

    # PTT Start
    await pipeline.start_ptt_recording()
    assert pipeline._ptt_recording is True

    # PTT Stop
    await pipeline.stop_ptt_recording()
    assert pipeline._ptt_recording is False
    assert mock_stt.finalize.called

    await pipeline.stop()


@pytest.mark.asyncio
async def test_manager_delegation_preserves_speaker_and_context():
    """Verify that when Manager delegates to Organizer, Kairo remains the active speaking persona and context is not polluted."""
    from unittest.mock import AsyncMock, MagicMock
    from poiesis.core.context import ExecutionContext
    from poiesis.core.message import Message, Role, Response, ToolCall
    from poiesis.manager.manager import ManagerAgent
    from poiesis.agents.organizer.agent import OrganizerAgent

    ctx = ExecutionContext()
    ctx.current_agent = "manager"
    ctx.current_skin = "kairo"

    # Mock Organizer
    mock_organizer = MagicMock(spec=OrganizerAgent)
    mock_organizer.name = "kooki"
    mock_organizer_response = Response(
        content="Meeting scheduled for tomorrow at 10 AM.",
        agent_name="kooki",
        tool_calls=[ToolCall(id="tc1", name="create_calendar_event", arguments={"summary": "Meeting"})],
    )

    async def mock_org_run(msg, context=None):
        # Assert delegated flag was passed
        assert context.metadata.get("delegated_by_manager") is True
        if "buy milk" in msg.content.lower():
            return Response(
                content="Added buy milk to your tasks.",
                agent_name="kooki",
                tool_calls=[ToolCall(id="tc2", name="create_task", arguments={"title": "buy milk"})],
            )
        return mock_organizer_response

    mock_organizer.run = AsyncMock(side_effect=mock_org_run)

    # Mock Manager LLM that triggers delegate_to_organizer tool call
    mock_llm = MagicMock()
    mock_llm.generate = AsyncMock(
        side_effect=[
            Response(
                content="",
                agent_name="manager",
                tool_calls=[ToolCall(id="c1", name="delegate_to_organizer", arguments={"instruction": "Schedule a meeting tomorrow"})],
            ),
            Response(
                content="I've scheduled the meeting for tomorrow at 10 AM.",
                agent_name="manager",
            ),
        ]
    )

    mock_router = MagicMock()
    mock_router.route = AsyncMock(return_value=None)

    manager = ManagerAgent(llm=mock_llm, organizer=mock_organizer, router=mock_router)

    # 1. Test LLM Tool-Call Delegation
    msg = Message(role=Role.USER, content="Schedule a meeting tomorrow")
    resp = await manager.run(msg, context=ctx)

    assert resp.agent_name == "manager"
    assert "scheduled" in resp.content.lower()
    assert ctx.current_agent == "manager"
    assert ctx.current_skin == "kairo"

    # 2. Test Fast-Path Router Delegation
    from poiesis.manager.router import RoutingDecision, RouteIntent
    mock_router.route = AsyncMock(
        return_value=RoutingDecision(
            intent=RouteIntent.ORGANIZER_DELEGATE,
            confidence=0.98,
            reasoning="Task management query",
        )
    )
    mock_llm.generate.side_effect = [
        Response(
            content="I've noted that down and added the task for you.",
            agent_name="manager",
        )
    ]
    fast_path_msg = Message(role=Role.USER, content="Add buy milk to my tasks")
    resp_fp = await manager.run(fast_path_msg, context=ctx)

    assert resp_fp.agent_name == "manager"
    assert "task" in resp_fp.content.lower()
    assert ctx.current_agent == "manager"
    assert ctx.current_skin == "kairo"


@pytest.mark.asyncio
async def test_organizer_api_endpoints(tmp_path: Path):
    """Verify Tasks, Schedules, and Reminders REST API endpoints (GET, PATCH, DELETE)."""
    import uuid
    from datetime import datetime, timezone
    from pathlib import Path
    import httpx
    from fastapi import FastAPI
    from poiesis.database.connection import Database
    from poiesis.database.migrations import run_migrations
    from poiesis.interfaces.api.routes import router
    from poiesis.memory.service import MemoryService

    db_file = tmp_path / "test_organizer.db"
    run_migrations(db_file)
    test_db = Database(db_file)
    await test_db.connect()

    mock_app_inst = type("MockPoiesisApp", (), {"db": test_db, "memory": MemoryService(db=test_db)})()
    test_api = FastAPI()
    test_api.state.poiesis_app = mock_app_inst
    test_api.include_router(router)

    task_id = f"task_test_{uuid.uuid4().hex[:8]}"
    now_iso = datetime.now(timezone.utc).isoformat()

    # Insert test task
    await test_db.execute(
        "INSERT INTO tasks (id, title, status, priority, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?);",
        (task_id, "Test Unit Task", "todo", "high", now_iso, now_iso),
    )

    # Insert test event
    event_id = f"event_test_{uuid.uuid4().hex[:8]}"
    await test_db.execute(
        "INSERT INTO calendar_events (id, title, start_at, end_at, is_all_day, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?);",
        (event_id, "Test Unit Event", now_iso, now_iso, 0, now_iso, now_iso),
    )

    # Insert test reminder
    reminder_id = f"reminder_test_{uuid.uuid4().hex[:8]}"
    await test_db.execute(
        "INSERT INTO reminders (id, title, remind_at, is_recurring, is_done, created_at) VALUES (?, ?, ?, ?, ?, ?);",
        (reminder_id, "Test Unit Reminder", now_iso, 0, 0, now_iso),
    )

    transport = httpx.ASGITransport(app=test_api)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Test Tasks
        res_tasks = await client.get("/tasks")
        assert res_tasks.status_code == 200
        tasks = res_tasks.json()["tasks"]
        assert any(t["id"] == task_id for t in tasks)

        res_patch_task = await client.patch(f"/tasks/{task_id}/complete")
        assert res_patch_task.status_code == 200
        assert res_patch_task.json()["new_status"] == "done"

        res_del_task = await client.delete(f"/tasks/{task_id}")
        assert res_del_task.status_code == 200
        assert res_del_task.json()["deleted_id"] == task_id

        # 2. Test Schedules
        res_sched = await client.get("/schedules")
        assert res_sched.status_code == 200
        events = res_sched.json()["events"]
        assert any(e["id"] == event_id for e in events)

        res_del_sched = await client.delete(f"/schedules/{event_id}")
        assert res_del_sched.status_code == 200
        assert res_del_sched.json()["deleted_id"] == event_id

        # 3. Test Reminders
        res_rem = await client.get("/reminders")
        assert res_rem.status_code == 200
        reminders = res_rem.json()["reminders"]
        assert any(r["id"] == reminder_id for r in reminders)

        res_patch_rem = await client.patch(f"/reminders/{reminder_id}/complete")
        assert res_patch_rem.status_code == 200
        assert res_patch_rem.json()["is_done"] is True

        res_del_rem = await client.delete(f"/reminders/{reminder_id}")
        assert res_del_rem.status_code == 200
        assert res_del_rem.json()["deleted_id"] == reminder_id

        # 4. Test Memory (List, Search, Delete)
        mem_id = f"mem_test_{uuid.uuid4().hex[:8]}"
        await test_db.execute(
            "INSERT INTO memories (id, category, content, index_status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?);",
            (mem_id, "preference", "User prefers dark mode and concise summaries", "synced", now_iso, now_iso),
        )

        res_mem = await client.get("/memory")
        assert res_mem.status_code == 200
        memories = res_mem.json()["memories"]
        assert any(m["id"] == mem_id for m in memories)

        res_search = await client.get("/memory?query=dark+mode")
        assert res_search.status_code == 200
        search_memories = res_search.json()["memories"]
        assert any(m["id"] == mem_id for m in search_memories)

        res_del_mem = await client.delete(f"/memory/{mem_id}")
        assert res_del_mem.status_code == 200
        assert res_del_mem.json()["deleted_id"] == mem_id

        # Deleting nonexistent memory returns 404
        res_del_404 = await client.delete(f"/memory/nonexistent_id")
        assert res_del_404.status_code == 404

    await test_db.disconnect()


@pytest.mark.asyncio
async def test_hardware_setup_and_models_endpoints(tmp_path: Path):
    """Verify Hardware Devices, Setup Wizard status/complete, and Models Inventory REST APIs."""
    from pathlib import Path
    import httpx
    from fastapi import FastAPI
    from poiesis.database.connection import Database
    from poiesis.database.migrations import run_migrations
    from poiesis.interfaces.api.routes import router

    db_file = tmp_path / "test_setup.db"
    run_migrations(db_file)
    test_db = Database(db_file)
    await test_db.connect()

    mock_app_inst = type("MockPoiesisApp", (), {"db": test_db, "settings": settings})()
    test_api = FastAPI()
    test_api.state.poiesis_app = mock_app_inst
    test_api.include_router(router)

    transport = httpx.ASGITransport(app=test_api)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Test System Audio Devices
        res_devs = await client.get("/system/devices")
        assert res_devs.status_code == 200
        dev_data = res_devs.json()
        assert "input_devices" in dev_data
        assert "output_devices" in dev_data

        # 2. Test Select Audio Devices
        res_sel = await client.post("/system/devices", json={"input_device_index": 0, "output_device_index": 0})
        assert res_sel.status_code == 200
        assert res_sel.json()["status"] == "ok"

        # 3. Test Setup Status
        res_setup = await client.get("/setup/status")
        assert res_setup.status_code == 200
        setup_data = res_setup.json()
        assert "models" in setup_data
        assert "laya" in setup_data["models"]
        assert "moonshine" in setup_data["models"]
        assert "kokoro" in setup_data["models"]

        # 4. Test Complete Setup
        res_complete = await client.post(
            "/setup/complete",
            json={"input_device_index": 0, "output_device_index": 0, "privacy_mode": "privacy"},
        )
        assert res_complete.status_code == 200
        assert res_complete.json()["status"] == "ok"

        # Check status again after completion
        res_setup2 = await client.get("/setup/status")
        assert res_setup2.status_code == 200
        assert res_setup2.json()["first_run_completed"] is True

        # 5. Test Models Status Inventory
        res_models = await client.get("/models/status")
        assert res_models.status_code == 200
        models_data = res_models.json()
        assert "models" in models_data
        names = [m["name"] for m in models_data["models"]]
        assert "Silero VAD" in names
        assert "Moonshine Small V2" in names
        assert "Kokoro-82M" in names
        assert "Laya Intent Router" in names

    await test_db.disconnect()


async def evaluate_suite(
    question_ids: Optional[List[str]] = None,
    category: Optional[str] = None,
    output_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Run benchmark questions through a single warmed-up Poiesis runtime.
    Saves comprehensive report to JSON and prints summary table.
    """
    os.environ["ENABLE_LAYA_ROUTER"] = "true"
    os.environ["LLM_PROVIDER"] = "local"
    settings.ENABLE_LAYA_ROUTER = True
    settings.LLM_PROVIDER = LLMProvider.LOCAL

    questions = load_eval_questions()
    if not questions:
        print("❌ Error: No questions found in docs/INTENT_EVALUATION_QUESTIONS.md")
        return {}

    target_items = []
    if question_ids:
        for qid in question_ids:
            if qid in questions:
                target_items.append((qid, questions[qid]))
    elif category:
        cat_lower = category.lower()
        CAT_PREFIX_MAP = {
            "system": "SYS-",
            "sys": "SYS-",
            "task": "TSK-",
            "tasks": "TSK-",
            "tsk": "TSK-",
            "reminder": "REM-",
            "reminders": "REM-",
            "rem": "REM-",
            "calendar": "CAL-",
            "cal": "CAL-",
            "routine": "ROU-",
            "routines": "ROU-",
            "rou": "ROU-",
            "email": "EML-",
            "eml": "EML-",
            "memory": "MEM-",
            "mem": "MEM-",
            "general": "GEN-",
            "gen": "GEN-",
            "interrupt": "INT-",
            "interrupts": "INT-",
            "int": "INT-",
        }
        prefix = CAT_PREFIX_MAP.get(cat_lower, cat_lower.upper())
        target_items = [(qid, q) for qid, q in questions.items() if qid.startswith(prefix)]
    else:
        target_items = list(questions.items())

    print("\n" + "=" * 80)
    print(f"🚀 STARTING BATCH EVALUATION: {len(target_items)} QUESTIONS")
    print("=" * 80 + "\n")

    app = PoiesisApp()
    await app.start(enable_voice=False)

    results = []
    t_start = time.perf_counter()

    try:
        for idx, (qid, q) in enumerate(target_items, start=1):
            # Ensure manager starts in manager mode for non-continuation questions
            if hasattr(app, "manager") and app.manager and qid not in ("MEM-06",):
                app.manager.current_mode = "manager"

            print(f"[{idx:>2}/{len(target_items)}] Evaluating {qid:<7} | \"{q.query[:45]}\"...", end="", flush=True)
            res = await evaluate_single_query(
                query=q.query,
                expected=q,
                app_instance=app,
                print_card=False,
            )
            status_icon = "✅" if res["overall_pass"] else "❌"
            lat = res["latency"]["total_ms"]
            print(f" -> {status_icon} ({lat:>4.0f} ms, {res['llm_calls']} LLM call(s), reply by {res['agent']})")
            results.append(res)
    finally:
        await app.shutdown()

    total_time = round(time.perf_counter() - t_start, 2)
    passed_count = sum(1 for r in results if r["overall_pass"])
    failed_count = len(results) - passed_count
    accuracy_pct = round((passed_count / len(results) * 100), 2) if results else 0.0

    # Summary table
    print("\n" + "=" * 80)
    print(f"📊 EVALUATION SUMMARY REPORT ({passed_count}/{len(results)} Passed - {accuracy_pct}% Accuracy)")
    print("=" * 80)
    print(f"{'ID':<8} | {'Route':<7} | {'Act':<5} | {'Tool':<5} | {'Agent':<10} | {'Laya':<7} | {'LLM':<8} | {'Total':<8} | {'Status'}")
    print("-" * 80)
    for r in results:
        r_pass = "✅" if r["route_pass"] else "❌"
        a_pass = "✅" if r["action_pass"] else "❌"
        t_pass = "✅" if r["tool_pass"] else "❌"
        status = "✅ PASS" if r["overall_pass"] else "❌ FAIL"
        agent = r["agent"]
        laya_lat = f"{r['latency']['laya_ms']:.0f}ms"
        llm_lat = f"{r['latency']['llm_ms']:.0f}ms"
        tot_lat = f"{r['latency']['total_ms']:.0f}ms"
        print(f"{r['id']:<8} | {r_pass:<7} | {a_pass:<5} | {t_pass:<5} | {agent:<10} | {laya_lat:<7} | {llm_lat:<8} | {tot_lat:<8} | {status}")
    print("-" * 80)
    print(f"Total Duration: {total_time:.2f}s | Passed: {passed_count} | Failed: {failed_count} | Accuracy: {accuracy_pct}%\n")

    report_payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total_questions": len(results),
        "passed": passed_count,
        "failed": failed_count,
        "accuracy_percentage": accuracy_pct,
        "total_duration_seconds": total_time,
        "results": results,
    }

    out_file = output_path or Path("/home/avinash/projects/Aither_Project/reports/benchmark_results.json")
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(report_payload, indent=2), encoding="utf-8")
    print(f"💾 Full evaluation report saved to: {out_file}\n")

    return report_payload


def main():
    parser = argparse.ArgumentParser(description="Poiesis Single Query & Benchmark Intent Evaluator")
    parser.add_argument("--query", "-q", type=str, help="Specific text query to evaluate")
    parser.add_argument("--id", type=str, help="Question ID from docs/INTENT_EVALUATION_QUESTIONS.md (e.g. REM-01, TSK-01, SYS-01)")
    parser.add_argument("--all", action="store_true", help="Evaluate all 75 questions in docs/INTENT_EVALUATION_QUESTIONS.md")
    parser.add_argument("--category", "-c", type=str, help="Category filter: system, task, reminder, calendar, routine, email, memory, general, interrupt")
    parser.add_argument("--output", "-o", type=Path, default=Path("reports/benchmark_results.json"), help="Output path for benchmark report JSON")
    parser.add_argument("--list", action="store_true", help="List available question IDs from docs/INTENT_EVALUATION_QUESTIONS.md")
    args = parser.parse_args()

    questions = load_eval_questions()

    if args.list:
        print("\nAvailable Benchmark Question IDs:")
        print("-" * 65)
        for qid, q in questions.items():
            print(f"  {qid:<10} | {q.query[:50]:<50}")
        print("-" * 65)
        print(f"Total: {len(questions)} questions in docs/INTENT_EVALUATION_QUESTIONS.md\n")
        return

    if args.all or args.category:
        asyncio.run(evaluate_suite(category=args.category, output_path=args.output))
        return

    expected = None
    if args.id:
        if args.id not in questions:
            print(f"❌ Error: ID '{args.id}' not found in docs/INTENT_EVALUATION_QUESTIONS.md.")
            sys.exit(1)
        expected = questions[args.id]
        query = expected.query
    elif args.query:
        query = args.query
    else:
        # Default query if none provided
        query = "Remind me to call John at 5pm"
        expected = questions.get("REM-01")

    asyncio.run(evaluate_single_query(query=query, expected=expected))


if __name__ == "__main__":
    main()
