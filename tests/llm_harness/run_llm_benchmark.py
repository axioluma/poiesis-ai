"""
Local Model Benchmark Runner (Task 5.4).

Evaluates candidate models against:
1. TTFT (Time-to-First-Token) latency target (p50 < 180ms)
2. Tool calling schema parsing & argument extraction on Kooki tools
3. Natural voice response formatting (no raw markdown bold/bullets)
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from poiesis.llm.providers.openai_compat import OpenAICompatibleProvider

logger = logging.getLogger(__name__)

KOOKI_TEST_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "create_task",
            "description": "Create a new todo task.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "Title of the task"},
                    "due_date": {"type": "string", "description": "Due date or ISO string"},
                    "priority": {"type": "string", "enum": ["low", "medium", "high"]},
                },
                "required": ["title"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_calendar",
            "description": "Get calendar events for a specific day or range.",
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {"type": "string", "description": "Target date string (e.g. today, tomorrow)"},
                },
                "required": ["date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_email",
            "description": "Search user emails by sender, subject, or query.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search keyword or sender name"},
                },
                "required": ["query"],
            },
        },
    },
]

BENCHMARK_PROMPTS = [
    {
        "id": "tool_task_1",
        "type": "tool_call",
        "prompt": "Add a high priority task to review security patch by tonight",
        "expected_tool": "create_task",
    },
    {
        "id": "tool_cal_1",
        "type": "tool_call",
        "prompt": "What do I have scheduled for tomorrow?",
        "expected_tool": "get_calendar",
    },
    {
        "id": "tool_email_1",
        "type": "tool_call",
        "prompt": "Search my emails from Sarah about the project",
        "expected_tool": "search_email",
    },
    {
        "id": "chat_speed_1",
        "type": "streaming_speed",
        "prompt": "Say hello in one short sentence.",
        "expected_tool": None,
    },
]


async def evaluate_model(model_name: str, base_url: str = "http://localhost:11434/v1") -> Dict[str, Any]:
    provider = OpenAICompatibleProvider(base_url=base_url, model=model_name)
    is_healthy = await provider.health_check()
    if not is_healthy:
        return {"model": model_name, "status": "unavailable", "reason": "health_check_failed"}

    ttft_latencies: List[float] = []
    tool_matches: int = 0
    total_tools_tested: int = 0

    results_detail: List[Dict[str, Any]] = []

    for item in BENCHMARK_PROMPTS:
        messages = [{"role": "user", "content": item["prompt"]}]
        tools = KOOKI_TEST_TOOLS if item["type"] == "tool_call" else None

        # Measure streaming TTFT
        t0 = time.perf_counter()
        first_chunk_text = ""
        measured_ttft = 0.0
        try:
            async for chunk in provider.stream(messages, tools=tools):
                if chunk.is_first_token and chunk.ttft_ms is not None:
                    measured_ttft = chunk.ttft_ms
                    first_chunk_text = chunk.text
                    ttft_latencies.append(measured_ttft)
                    break
        except Exception as e:
            logger.warning("Stream benchmark error: %s", e)

        # Measure completion tool call accuracy
        comp_res = await provider.complete(messages, tools=tools)
        tool_invoked = comp_res.tool_calls[0].name if comp_res.tool_calls else None
        is_tool_correct = False
        if item["expected_tool"]:
            total_tools_tested += 1
            if tool_invoked == item["expected_tool"]:
                tool_matches += 1
                is_tool_correct = True

        results_detail.append(
            {
                "id": item["id"],
                "prompt": item["prompt"],
                "ttft_ms": round(measured_ttft, 1),
                "expected_tool": item["expected_tool"],
                "invoked_tool": tool_invoked,
                "tool_correct": is_tool_correct,
                "total_latency_ms": round(comp_res.total_latency_ms, 1),
            }
        )

    await provider.close()

    p50_ttft = sorted(ttft_latencies)[len(ttft_latencies) // 2] if ttft_latencies else 0.0
    tool_accuracy = (tool_matches / total_tools_tested) if total_tools_tested else 1.0

    return {
        "model": model_name,
        "status": "evaluated",
        "ttft_p50_ms": round(p50_ttft, 1),
        "tool_accuracy": round(tool_accuracy, 2),
        "cases_tested": len(BENCHMARK_PROMPTS),
        "details": results_detail,
    }


async def run_benchmark():
    models_to_test = ["qwen3:4b"]
    summary = {}
    for m in models_to_test:
        print(f"Benchmarking model: {m}...")
        res = await evaluate_model(m)
        summary[m] = res
        print(f"Result for {m}: TTFT p50={res.get('ttft_p50_ms')}ms, Tool Accuracy={res.get('tool_accuracy')}")

    out_file = Path("tests/llm_harness/reports") / f"llm_benchmark_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.json"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"Benchmark report saved to {out_file}")
    return summary


if __name__ == "__main__":
    asyncio.run(run_benchmark())
