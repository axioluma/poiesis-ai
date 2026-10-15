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
            raw_query = match.group(2).strip().strip('*').strip('"').strip("'")
            route = match.group(3).strip()
            tool_raw = match.group(4).strip()
            expected_out = match.group(5).strip().strip('*').strip('"')

            # Extract tool name from tool(...) or raw text
            clean_raw = tool_raw.lower().replace("*", "").strip()
            if clean_raw in ("none", ""):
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

    print("\n" + "=" * 70)
    print("  🧪 POIESIS SINGLE INTENT & VOICE EVALUATION")
    print(f"  Query: \"{query}\"")
    if expected:
        print(f"  Benchmark Reference ID: {expected.id}")
    print("=" * 70 + "\n")

    app = PoiesisApp()
    await app.start(enable_voice=False)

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
                laya_decision = await laya_adapter.decide(
                    transcript=query,
                    stage=TranscriptStage.FINAL,
                    turn_id=ctx.request_id,
                )
                if laya_decision:
                    laya_route = laya_decision.route.value if hasattr(laya_decision.route, "value") else str(laya_decision.route)
                    laya_action = laya_decision.action.value if hasattr(laya_decision.action, "value") else str(laya_decision.action)
                    laya_conf = round(float(laya_decision.route_confidence), 3)
                    # Cache in context so ManagerRouter reuses identical decision
                    ctx.metadata["laya_decision"] = laya_decision
                    ctx.metadata["laya_query"] = query
            except Exception as lexc:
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
                or (exp_route == "KOOKI_ORGANIZER" and "delegate_to_organizer" in executed_tool_names)
                or (exp_route in ("DIRECT_RESPONSE", "KAIRO_FALLBACK") and laya_route in ("DIRECT_RESPONSE", "KAIRO_FALLBACK"))
            )

        # Tool to Action Mapping for strict semantic evaluation
        TOOL_TO_ACTION_MAP: Dict[str, List[str]] = {
            # Reminders & Tasks
            "set_reminder": ["set_timer", "create_task"],
            "list_reminders": ["list_tasks"],
            "get_reminder": ["list_tasks"],
            "update_reminder": ["update_task"],
            "delete_reminder": ["delete_task"],
            "create_task": ["create_task"],
            "list_tasks": ["list_tasks"],
            "complete_task": ["complete_task"],
            "delete_task": ["delete_task"],
            "prioritize_task": ["prioritize_task"],
            "set_timer": ["set_timer"],
            # Calendar
            "list_events": ["get_calendar"],
            "get_calendar_events": ["get_calendar"],
            "create_event": ["create_event"],
            "find_availability": ["find_availability", "get_calendar"],
            "get_event": ["get_calendar"],
            "update_event": ["get_calendar", "create_event"],
            "delete_event": ["get_calendar", "cancel_turn"],
            # System
            "set_volume": ["set_volume"],
            "get_volume": ["set_volume", "system_status"],
            "mute": ["mute_audio"],
            "unmute": ["mute_audio"],
            "set_brightness": ["set_brightness"],
            "get_brightness": ["set_brightness", "system_status"],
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
            "create_routine": ["create_task", "set_timer", "create_event", "general"],
            "list_routines": ["list_tasks", "get_calendar", "general"],
            "get_routine": ["list_tasks", "get_calendar", "general"],
            "update_routine": ["update_task", "general"],
            "pause_routine": ["update_task", "complete_task", "pause_playback", "general"],
            "resume_routine": ["update_task", "resume_playback", "general"],
            "delete_routine": ["delete_task", "general"],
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
            action_pass = (laya_action == "general")

        # Verification 3: Tool
        tool_pass = True
        if exp_tool:
            tool_pass = any(tc.name == exp_tool for tc in tool_calls) or (
                exp_route == "LOCAL_SYSTEM" and bool(laya_action and (laya_action in expected_actions or laya_action == exp_tool))
            )
        else:
            tool_pass = (len(tool_calls) == 0)

        # Verification 4: Speech Quality
        speech_pass = not has_theatrical_prefix and not has_bullet_points and not has_numbered_list and sentence_count <= 3

        # Track active conversing agent vs replying agent
        active_conversing_agent = (ctx.current_agent or "manager").capitalize()
        agent_compliance = (replying_agent.lower() == active_conversing_agent.lower()) or (
            exp_route == "LOCAL_SYSTEM" and replying_agent.lower() in ("system", "manager")
        )
        agent_compliance_str = "✅ PASS (Correct Agent Answered)" if agent_compliance else f"❌ VIOLATION (Expected {active_conversing_agent}, got {replying_agent})"

        # Determine Tool Selection Source: Laya fast-path direct, Organizer isolated tool, or LLM selection
        tool_selection_source = "Laya Fast-Path Direct Execution" if (exp_route == "LOCAL_SYSTEM" and actual_laya and getattr(actual_laya, "is_safe_direct_execution", False)) else "None"
        if tool_calls:
            if any(tc.name in ["set_volume", "mute", "unmute", "get_volume", "set_brightness", "get_brightness", "take_screenshot", "open_application", "close_application", "get_battery_status", "get_wifi_status", "get_bluetooth_status", "get_system_info"] for tc in tool_calls):
                tool_selection_source = "Laya Fast-Path / Deterministic Dispatch"
            elif any(tc.name in ["list_tasks", "list_reminders", "get_calendar_events", "list_events"] for tc in tool_calls):
                tool_selection_source = "Organizer Direct Read Fast-Dispatch"
            elif laya_action and laya_action != "general" and any(tc.name in str(laya_action) for tc in tool_calls):
                tool_selection_source = "Laya Intent Classification + Scoped Isolation"
            else:
                tool_selection_source = "LLM Tool Calling / Argument Extraction"

        # Print Comprehensive Scorecard
        print("📋 6-PILLAR INTENT & EXECUTION SCORECARD:")
        print("=" * 70)

        # Pillar 1: Route
        route_status = "✅ PASS" if route_pass else "❌ MISMATCH"
        print(f"1. ROUTE CLASSIFICATION:       {route_status}")
        print(f"   • Actual Route:            {laya_route or 'N/A'} (Confidence: {laya_conf})")
        if exp_route:
            print(f"   • Expected Route:          {exp_route}")

        # Pillar 2: Action
        action_status = "✅ PASS" if action_pass else f"❌ MISMATCH"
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
        print(f"\n5. TIME (LATENCY):             ⏱️ {elapsed_s:.2f}s ({elapsed_s * 1000:.0f} ms)")

        # Pillar 6: LLM Invocations & Token Usage
        print(f"\n6. LLM CALLS & TOKENS:")
        print(f"   • LLM Calls Made:          🤖 {getattr(ctx, 'llm_calls', 1)} call(s)")
        print(f"   • Token Consumption:       📊 {ctx.total_tokens:,} tokens total (Prompt: {ctx.prompt_tokens:,}, Completion: {ctx.completion_tokens:,})")
        print("=" * 70 + "\n")

        return {
            "query": query,
            "route": laya_route,
            "action": laya_action,
            "confidence": laya_conf,
            "tools": tool_calls,
            "agent": replying_agent,
            "content": content,
            "route_pass": route_pass,
            "tool_pass": tool_pass,
            "speech_pass": speech_pass,
            "latency_s": elapsed_s,
            "tokens": {
                "prompt": ctx.prompt_tokens,
                "completion": ctx.completion_tokens,
                "total": ctx.total_tokens,
            },
        }

    finally:
        # Mandatory 0-VRAM leak teardown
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


def main():
    parser = argparse.ArgumentParser(description="Poiesis Single Query Intent & Voice Evaluator")
    parser.add_argument("--query", "-q", type=str, help="Specific text query to evaluate")
    parser.add_argument("--id", type=str, help="Question ID from docs/INTENT_EVALUATION_QUESTIONS.md (e.g. REM-01, TSK-01, SYS-01)")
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
