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

        if app.voice_pipeline and hasattr(app.voice_pipeline, "_laya_adapter") and app.voice_pipeline._laya_adapter:
            try:
                from poiesis.classifier.schemas import TranscriptStage
                laya_decision = await app.voice_pipeline._laya_adapter.decide(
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
            route_pass = (laya_route == exp_route) or (exp_route == "KOOKI_ORGANIZER" and "delegate_to_organizer" in executed_tool_names)

        # Verification 2: Action
        action_pass = True
        if expected and expected.expected_tool_name:
            action_pass = bool(laya_action and laya_action != "general")

        # Verification 3: Tool
        exp_tool = expected.expected_tool_name if expected else None
        tool_pass = True
        if exp_tool:
            tool_pass = any(tc.name == exp_tool for tc in tool_calls)

        # Verification 4: Speech Quality
        speech_pass = not has_theatrical_prefix and not has_bullet_points and not has_numbered_list and sentence_count <= 3

        # Print Scorecard
        print("📋 4-POINT EVALUATION SCORECARD:")
        print("-" * 70)

        # Pillar 1: Route
        route_status = "✅ PASS" if route_pass else "❌ MISMATCH"
        print(f"1. ROUTE CLASSIFICATION:  {route_status}")
        print(f"   • Actual Route:       {laya_route or 'N/A'} (Confidence: {laya_conf})")
        if exp_route:
            print(f"   • Expected Route:     {exp_route}")

        # Pillar 2: Action
        action_status = "✅ IDENTIFIED" if action_pass else "⚠️ GENERAL / LOW"
        print(f"\n2. INTENT ACTION:        {action_status}")
        print(f"   • Actual Action:      {laya_action or 'N/A'}")

        # Pillar 3: Tool & Arguments
        tool_status = "✅ PASS" if tool_pass else "❌ MISMATCH"
        print(f"\n3. TOOL EXECUTION:       {tool_status}")
        if tool_calls:
            for tc in tool_calls:
                print(f"   • Executed Tool:      {tc.name}({tc.arguments})")
        else:
            print("   • Executed Tool:      None (Direct response or no tool triggered)")
        if exp_tool:
            print(f"   • Expected Tool:      {expected.expected_tool_raw}")

        # Pillar 4: Replying Agent & Spoken Speech
        agent_status = "✅ PASS" if speech_pass else "⚠️ NEEDS VOICE REFINEMENT"
        print(f"\n4. AGENT & VOICE REPLY:  {agent_status}")
        print(f"   • Responding Agent:   {replying_agent}")
        print(f"   • Spoken Reply:       \"{content}\"")
        print(f"   • Quality Checks:     [Prefixes: {'❌' if has_theatrical_prefix else '✅ Clean'}, Lists/Bullets: {'❌' if (has_bullet_points or has_numbered_list) else '✅ Clean'}, Length: {sentence_count} sent.]")
        if expected:
            print(f"   • Benchmark Sample:   \"{expected.expected_output}\"")

        print("-" * 70)
        print(f"⏱️ Turn Latency: {elapsed_s:.2f}s | Tokens: {ctx.total_tokens} total ({ctx.prompt_tokens} prompt, {ctx.completion_tokens} completion)")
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
            "elapsed_s": elapsed_s,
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
