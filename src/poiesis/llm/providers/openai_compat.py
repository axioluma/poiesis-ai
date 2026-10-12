"""
Universal OpenAI Compatible LLM Provider (Phase 5).

Connects to:
- Local Ollama (http://localhost:11434/v1)
- Cloudflare AI Gateway (https://gateway.ai.cloudflare.com/v1/{account}/{slug})
- Cloudflare Workers AI
- Any standard OpenAI-compatible API (Groq, vLLM, DeepSeek, etc.)
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, AsyncIterator, Dict, List, Optional

import httpx

from poiesis.core.message import ToolCall
from poiesis.llm.base import BaseLLMProvider, LLMProviderResponse, LLMTokenChunk

logger = logging.getLogger(__name__)


class OpenAICompatibleProvider(BaseLLMProvider):
    """
    Universal workhorse provider supporting streaming, tool calling,
    and TTFT performance tracking over the OpenAI wire protocol.
    """

    name: str = "openai_compat"

    def __init__(
        self,
        base_url: str = "http://localhost:11434/v1",
        api_key: str = "ollama",
        model: str = "qwen2.5:3b",
        timeout: float = 30.0,
        client: Optional[httpx.AsyncClient] = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key or "no-key"
        self.model = model
        self.timeout = timeout
        self._client = client
        self._latencies: List[float] = []

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is not None:
            return self._client
        self._client = httpx.AsyncClient(timeout=self.timeout)
        return self._client

    def _headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key and self.api_key != "no-key":
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    async def complete(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
    ) -> LLMProviderResponse:
        """Non-streaming completion with normalized tool calling extraction."""
        t0 = time.perf_counter()
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
        }
        if tools:
            payload["tools"] = tools

        client = self._get_client()
        resp = await client.post(
            f"{self.base_url}/chat/completions",
            headers=self._headers(),
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
        total_ms = (time.perf_counter() - t0) * 1000.0

        choices = data.get("choices", [])
        if not choices:
            return LLMProviderResponse(
                content="",
                total_latency_ms=total_ms,
                model=self.model,
                provider=self.name,
            )

        msg_obj = choices[0].get("message", {})
        content = msg_obj.get("content") or ""

        # Extract normalized tool calls
        tool_calls: List[ToolCall] = []
        raw_tool_calls = msg_obj.get("tool_calls") or []
        for tc in raw_tool_calls:
            call_id = tc.get("id", "call_unknown")
            func = tc.get("function", {})
            name = func.get("name", "")
            raw_args = func.get("arguments", "{}")
            if isinstance(raw_args, str):
                try:
                    arguments = json.loads(raw_args)
                except Exception:
                    arguments = {"raw": raw_args}
            else:
                arguments = raw_args or {}

            tool_calls.append(ToolCall(id=call_id, name=name, arguments=arguments))

        usage = data.get("usage", {})
        prompt_tokens = usage.get("prompt_tokens", 0)
        completion_tokens = usage.get("completion_tokens", 0)

        return LLMProviderResponse(
            content=content,
            tool_calls=tool_calls,
            ttft_ms=total_ms,  # For complete, TTFT is total completion time
            total_latency_ms=total_ms,
            model=self.model,
            provider=self.name,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )

    async def stream(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
    ) -> AsyncIterator[LLMTokenChunk]:
        """
        Streaming token-by-token generation. Emits TTFT on the first token chunk.
        """
        t0 = time.perf_counter()
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": True,
        }
        if tools:
            payload["tools"] = tools

        client = self._get_client()
        first_token = True

        async with client.stream(
            "POST",
            f"{self.base_url}/chat/completions",
            headers=self._headers(),
            json=payload,
        ) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                line = line.strip()
                if not line or not line.startswith("data: "):
                    continue
                data_str = line[6:].strip()
                if data_str == "[DONE]":
                    break

                try:
                    chunk_data = json.loads(data_str)
                    choices = chunk_data.get("choices", [])
                    if not choices:
                        continue

                    delta = choices[0].get("delta", {})
                    finish_reason = choices[0].get("finish_reason")
                    text = delta.get("content") or ""

                    if text or finish_reason:
                        ttft = (time.perf_counter() - t0) * 1000.0 if first_token else None
                        if first_token and ttft is not None:
                            self._latencies.append(ttft)
                            first_token = False

                        yield LLMTokenChunk(
                            text=text,
                            is_first_token=(ttft is not None),
                            finish_reason=finish_reason,
                            ttft_ms=ttft,
                        )
                except Exception as parse_err:
                    logger.debug("Failed parsing SSE chunk: %s", parse_err)

    async def health_check(self) -> bool:
        """Verify endpoint connectivity and liveness."""
        try:
            client = self._get_client()
            r = await client.get(
                f"{self.base_url}/models",
                headers=self._headers(),
                timeout=5.0,
            )
            return r.status_code == 200
        except Exception:
            return False

    async def close(self) -> None:
        """Close underlying HTTP client."""
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()

    @property
    def avg_ttft_ms(self) -> float:
        """Moving average TTFT over last 10 requests."""
        if not self._latencies:
            return 0.0
        recent = self._latencies[-10:]
        return sum(recent) / len(recent)
