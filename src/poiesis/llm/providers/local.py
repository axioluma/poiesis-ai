"""
Local LLM provider implementation of BaseLLMClient.
Connects to local OpenAI-compatible endpoints (e.g. Ollama, LM Studio, vLLM)
without requiring external API keys.
"""
import asyncio
import atexit
import json
import time
from typing import Any, AsyncIterator, Dict, List, Optional, Type, TypeVar
import urllib.request
import httpx
from pydantic import BaseModel
from poiesis.config import settings
from poiesis.core.context import ExecutionContext
from poiesis.core.exceptions import LLMError, OperationCancelled
from poiesis.core.message import Message, Role, ToolCall
from poiesis.core.tool_registry import ToolSchema
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.models import LLMResponse, TokenUsage
from poiesis.memory.budget import estimate_tokens
from poiesis.observability.logging import get_logger

logger = get_logger("llm.local")
T = TypeVar("T", bound=BaseModel)


class LocalLLMClient(BaseLLMClient):
    """Client for local OpenAI-compatible LLM servers (e.g. Ollama, vLLM)."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: float = 60.0,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ) -> None:
        raw_url = base_url or settings.LOCAL_LLM_URL
        # Normalize endpoint to OpenAI v1 standard
        self.base_url = raw_url.rstrip("/")
        if not self.base_url.endswith("/v1"):
            self.endpoint_url = f"{self.base_url}/v1/chat/completions"
        else:
            self.endpoint_url = f"{self.base_url}/chat/completions"

        if model and not model.startswith("@cf/"):
            self.model = model
        else:
            try:
                from poiesis.llm.config import load_llm_config
                cfg = load_llm_config()
                cand = cfg.local.model if cfg and cfg.local else None
                self.model = cand if cand and not cand.startswith("@cf/") else "qwen2.5:1.5b"
            except Exception:
                self.model = "qwen2.5:1.5b"
        self.timeout = timeout
        self.transport = transport
        self.context_size = getattr(settings, "LOCAL_LLM_CONTEXT_SIZE", 2048)
        atexit.register(self.unload_sync)

    def _format_messages(self, messages: List[Message]) -> List[Dict[str, Any]]:
        """Format internal Message models into OpenAI chat completion messages."""
        formatted = []
        for msg in messages:
            item: Dict[str, Any] = {"role": msg.role.value, "content": msg.content}
            if msg.tool_calls:
                item["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
                    }
                    for tc in msg.tool_calls
                ]
            if msg.tool_call_id:
                item["tool_call_id"] = msg.tool_call_id
            formatted.append(item)
        return formatted

    def _format_tools(self, tools: Optional[List[ToolSchema]]) -> Optional[List[Dict[str, Any]]]:
        """Format ToolSchema models into OpenAI function calling format."""
        if not tools:
            return None
        return [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.parameters,
                },
            }
            for t in tools
        ]

    async def _send_request(self, payload: Dict[str, Any], stream: bool = False) -> httpx.Response:
        """Send HTTP POST to the local completions endpoint with clear error handling."""
        async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as client:
            try:
                req = client.build_request("POST", self.endpoint_url, json=payload)
                response = await client.send(req, stream=stream)
                response.raise_for_status()
                return response
            except httpx.ConnectError as exc:
                msg = (
                    f"Local LLM server is not reachable at {self.base_url}. "
                    "Ensure Ollama or your local model runner is running (e.g. `ollama serve`)."
                )
                logger.error("Local LLM connection failed", base_url=self.base_url)
                raise LLMError(msg) from exc
            except httpx.HTTPStatusError as exc:
                msg = f"Local LLM returned HTTP error {exc.response.status_code}: {exc.response.text}"
                logger.error("Local LLM HTTP error", status_code=exc.response.status_code)
                raise LLMError(msg) from exc
            except Exception as exc:
                msg = f"Local LLM request failed: {exc}"
                logger.error("Local LLM unexpected error", error=str(exc))
                raise LLMError(msg) from exc

    async def generate(
        self,
        messages: List[Message],
        tools: Optional[List[ToolSchema]] = None,
        context: Optional[ExecutionContext] = None,
    ) -> LLMResponse:
        """Generate one-shot completion with optional tool calling."""
        if context and context.cancellation_token.is_cancelled:
            raise OperationCancelled()

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": self._format_messages(messages),
            "stream": False,
            "options": {"num_ctx": self.context_size},
        }
        if not tools:
            # Voice conversational generation: cap at 120 tokens to guarantee low latency and concise cadence
            payload["max_tokens"] = 120
            payload["options"]["num_predict"] = 120
        tools_payload = self._format_tools(tools)
        if tools_payload:
            payload["tools"] = tools_payload

        t_llm_start = time.perf_counter()
        response = await self._send_request(payload, stream=False)
        llm_ms = round((time.perf_counter() - t_llm_start) * 1000, 2)
        data = response.json()

        choices = data.get("choices", [])
        choice = choices[0] if choices else {}
        message_data = choice.get("message", {})

        content: Optional[str] = message_data.get("content")
        tool_calls: List[ToolCall] = []

        raw_tool_calls = message_data.get("tool_calls", [])
        for tc in raw_tool_calls:
            func = tc.get("function", {})
            args = func.get("arguments", {})
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            tool_calls.append(
                ToolCall(
                    id=tc.get("id", f"call_{func.get('name')}"),
                    name=func.get("name", ""),
                    arguments=args,
                )
            )

        usage_data = data.get("usage", {})
        prompt_toks = usage_data.get("prompt_tokens", 0)
        completion_toks = usage_data.get("completion_tokens", 0)
        total_toks = usage_data.get("total_tokens", 0)

        # Fallback estimation if provider API does not return usage metrics
        if total_toks == 0:
            prompt_text = " ".join(m.content or "" for m in messages)
            if tools:
                prompt_text += " " + json.dumps([t.model_dump() for t in tools])
            prompt_toks = estimate_tokens(prompt_text)
            completion_text = content or ""
            if tool_calls:
                completion_text += " " + json.dumps([tc.model_dump() for tc in tool_calls])
            completion_toks = estimate_tokens(completion_text)
            total_toks = prompt_toks + completion_toks

        usage = TokenUsage(
            prompt_tokens=prompt_toks,
            completion_tokens=completion_toks,
            total_tokens=total_toks,
        )

        if context is not None and hasattr(context, "record_tokens"):
            context.record_tokens(prompt=prompt_toks, completion=completion_toks, total=total_toks)

        if context is not None and hasattr(context, "metadata"):
            context.metadata.setdefault("llm_timings_ms", []).append(llm_ms)
            context.metadata.setdefault("llm_prompts", []).append({
                "messages": self._format_messages(messages),
                "tools": [t.name for t in tools] if tools else None,
                "response": content,
                "tool_calls": [tc.model_dump() for tc in tool_calls],
                "duration_ms": llm_ms,
            })

        return LLMResponse(
            content=content,
            tool_calls=tool_calls,
            usage=usage,
            model=data.get("model", self.model),
            finish_reason=choice.get("finish_reason", "stop"),
        )

    async def stream(
        self,
        messages: List[Message],
        context: Optional[ExecutionContext] = None,
    ) -> AsyncIterator[str]:
        """
        Stream partial token chunks using Server-Sent Events.
        Halts immediately on context cancellation.
        """
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": self._format_messages(messages),
            "stream": True,
            "options": {"num_ctx": self.context_size},
        }

        async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as client:
            try:
                async with client.stream("POST", self.endpoint_url, json=payload) as response:
                    response.raise_for_status()

                    try:
                        async for line in response.aiter_lines():
                            if context and context.cancellation_token.is_cancelled:
                                logger.info("Local LLM streaming halted on cancellation")
                                break

                            if not line or not line.startswith("data:"):
                                continue

                            data_str = line[len("data:"):].strip()
                            if data_str == "[DONE]":
                                break

                            try:
                                chunk = json.loads(data_str)
                                choices = chunk.get("choices", [])
                                if choices:
                                    delta = choices[0].get("delta", {})
                                    token_text = delta.get("content")
                                    if token_text:
                                        yield token_text
                            except json.JSONDecodeError:
                                continue
                    except (GeneratorExit, asyncio.CancelledError):
                        return

            except httpx.ConnectError as exc:
                raise LLMError(f"Local LLM server not reachable: {exc}") from exc

    async def preload(self) -> None:
        """Preload model into GPU VRAM for the duration of the application session."""
        try:
            # Check if this endpoint is Ollama (supports /api/generate)
            ollama_url = f"{self.base_url.replace('/v1', '')}/api/generate"
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    ollama_url,
                    json={
                        "model": self.model,
                        "keep_alive": -1,
                        "options": {"num_ctx": self.context_size},
                    },
                )
                if resp.status_code == 200:
                    logger.info("Local model preloaded into GPU VRAM for session", model=self.model)
        except Exception as exc:
            logger.debug("Could not preload local model", error=str(exc))

    async def warmup(
        self,
        system_prompt: Optional[str] = None,
        tools: Optional[List[ToolSchema]] = None,
    ) -> None:
        """
        Pre-warm the local Ollama KV-cache by ingesting the system prompt and tools.
        Eliminates the prompt prefill latency on the user's first conversation turn.
        """
        try:
            # Ensure model is preloaded with configured context window (e.g. 2048) and keep-alive
            await self.preload()

            messages: List[Message] = []
            if system_prompt:
                messages.append(Message(role=Role.SYSTEM, content=system_prompt))
            messages.append(Message(role=Role.USER, content="hello"))

            payload: Dict[str, Any] = {
                "model": self.model,
                "messages": self._format_messages(messages),
                "stream": False,
                "options": {
                    "num_ctx": self.context_size,
                    "num_predict": 1,
                },
            }
            tools_payload = self._format_tools(tools)
            if tools_payload:
                payload["tools"] = tools_payload

            await self._send_request(payload, stream=False)
            logger.info("Local LLM KV-cache pre-warmed successfully", model=self.model)
        except Exception as exc:
            logger.debug("Could not pre-warm local LLM KV-cache", error=str(exc))

    def unload_sync(self) -> None:
        """Synchronously unload model from GPU VRAM for process exit/atexit."""
        try:
            ollama_url = f"{self.base_url.replace('/v1', '')}/api/generate"
            payload = json.dumps({"model": self.model, "keep_alive": 0}).encode("utf-8")
            req = urllib.request.Request(
                ollama_url,
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=3.0):
                pass
            logger.info("Local model synchronously unloaded from GPU VRAM", model=self.model)
        except Exception:
            pass

    async def unload(self) -> None:
        """Unload model from GPU VRAM immediately on shutdown."""
        try:
            ollama_url = f"{self.base_url.replace('/v1', '')}/api/generate"
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.post(
                    ollama_url,
                    json={"model": self.model, "keep_alive": 0},
                )
                logger.info("Local model unloaded from GPU VRAM", model=self.model)
        except Exception as exc:
            logger.debug("Could not asynchronously unload local model, using sync fallback", error=str(exc))
            self.unload_sync()

    async def generate_structured(
        self,
        messages: List[Message],
        schema: Type[T],
        context: Optional[ExecutionContext] = None,
    ) -> T:
        """Generate structured JSON conforming strictly to a target Pydantic schema."""
        schema_json = json.dumps(schema.model_json_schema(), indent=2)
        system_instruction = (
            f"You are a structured data generator. You must respond with valid JSON ONLY conforming strictly "
            f"to this JSON Schema:\n{schema_json}\n"
            f"Do not include markdown codeblocks (```json), commentary, or extra text."
        )

        augmented_messages = [
            Message(role="system", content=system_instruction)
        ] + messages

        response = await self.generate(augmented_messages, context=context)
        raw_text = (response.content or "").strip()

        # Clean potential markdown wrappers
        if raw_text.startswith("```json"):
            raw_text = raw_text[7:]
        if raw_text.startswith("```"):
            raw_text = raw_text[3:]
        if raw_text.endswith("```"):
            raw_text = raw_text[:-3]

        try:
            return schema.model_validate_json(raw_text.strip())
        except Exception as exc:
            raise LLMError(f"Failed to parse structured output from local model: {exc}. Raw: {raw_text}") from exc
