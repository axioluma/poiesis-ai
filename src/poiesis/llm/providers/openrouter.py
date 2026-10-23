"""
OpenRouter LLM provider implementation of BaseLLMClient.
Connects to OpenRouter's OpenAI-compatible routing endpoint (https://openrouter.ai/api/v1/chat/completions)
with support for full generation, streaming tokens, tool calling, and PII scrubbing.
"""
import asyncio
import json
import time
from typing import Any, AsyncIterator, Dict, List, Optional, Type, TypeVar
import httpx
from pydantic import BaseModel

from poiesis.config import settings
from poiesis.core.context import ExecutionContext
from poiesis.core.credentials import CredentialStore, get_credential_store
from poiesis.core.exceptions import (
    LLMError,
    NetworkError,
    OperationCancelled,
)
from poiesis.core.message import Message, Role, ToolCall
from poiesis.core.tool_registry import ToolSchema
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.models import LLMResponse, TokenUsage
from poiesis.memory.budget import estimate_tokens
from poiesis.observability.logging import get_logger
from poiesis.policy.privacy import PrivacyEvaluator

logger = get_logger("llm.openrouter")
T = TypeVar("T", bound=BaseModel)


class OpenRouterLLMClient(BaseLLMClient):
    """Client for OpenRouter universal AI gateway."""

    BASE_URL = "https://openrouter.ai/api/v1/chat/completions"

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        credential_store: Optional[CredentialStore] = None,
        timeout: float = 60.0,
        max_retries: int = 3,
        transport: Optional[httpx.AsyncBaseTransport] = None,
        privacy_evaluator: Optional[PrivacyEvaluator] = None,
    ) -> None:
        self._explicit_key = api_key
        self.model = model or getattr(settings, "OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct")
        self.credential_store = credential_store or get_credential_store()
        self.timeout = timeout
        self.max_retries = max_retries
        self.transport = transport
        self.privacy_evaluator = privacy_evaluator or PrivacyEvaluator()

    async def _get_api_key(self) -> str:
        """Resolve OpenRouter API key from parameter, credential store, or settings."""
        if self._explicit_key:
            return self._explicit_key

        key = await self.credential_store.get("OPENROUTER_API_KEY")
        if key:
            return key

        if getattr(settings, "OPENROUTER_API_KEY", None):
            return settings.OPENROUTER_API_KEY.get_secret_value()

        raise LLMError(
            "OpenRouter API key not configured. Set OPENROUTER_API_KEY in .env or via Settings."
        )

    def _headers(self, api_key: str) -> Dict[str, str]:
        """Construct request headers including OpenRouter ranking & attribution metadata."""
        return {
            "Authorization": f"Bearer {api_key}",
            "HTTP-Referer": "https://aither.local",
            "X-Title": "Aither",
            "Content-Type": "application/json",
        }

    def _format_messages(self, messages: List[Message]) -> List[Dict[str, Any]]:
        """Format internal Message models into OpenAI chat completion messages after scrubbing PII."""
        scrubbed = self.privacy_evaluator.scrub_messages(messages)
        formatted: List[Dict[str, Any]] = []
        for msg in scrubbed:
            item: Dict[str, Any] = {"role": msg.role.value, "content": msg.content or ""}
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
        """Format ToolSchema models into standard OpenAI function definitions."""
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

    async def _send_request_with_retry(
        self,
        payload: Dict[str, Any],
        stream: bool = False,
    ) -> httpx.Response:
        """Execute HTTP request with exponential backoff for transient errors."""
        api_key = await self._get_api_key()
        headers = self._headers(api_key)

        async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as client:
            last_exception: Optional[Exception] = None
            for attempt in range(self.max_retries):
                try:
                    req = client.build_request("POST", self.BASE_URL, headers=headers, json=payload)
                    response = await client.send(req, stream=stream)
                    response.raise_for_status()
                    return response
                except httpx.HTTPStatusError as exc:
                    status_code = exc.response.status_code
                    error_detail = exc.response.text
                    if status_code in (401, 403):
                        logger.error("OpenRouter authentication failed", status=status_code, error=error_detail)
                        raise LLMError(f"OpenRouter authentication failed ({status_code}): Invalid API key.") from exc
                    if status_code == 402:
                        logger.error("OpenRouter insufficient credits", error=error_detail)
                        raise LLMError("OpenRouter balance insufficient. Please top up your OpenRouter account credits.") from exc
                    if status_code == 429:
                        retry_after = float(exc.response.headers.get("Retry-After", 2 ** attempt))
                        logger.warning("OpenRouter rate limited, backing off", retry_after=retry_after, attempt=attempt)
                        await asyncio.sleep(retry_after)
                        last_exception = exc
                        continue
                    if status_code >= 500:
                        logger.warning("OpenRouter transient server error", status=status_code, attempt=attempt)
                        await asyncio.sleep(2 ** attempt)
                        last_exception = exc
                        continue
                    raise LLMError(f"OpenRouter error ({status_code}): {error_detail}") from exc
                except httpx.NetworkError as exc:
                    logger.warning("OpenRouter network error", error=str(exc), attempt=attempt)
                    await asyncio.sleep(2 ** attempt)
                    last_exception = exc
                except Exception as exc:
                    raise LLMError(f"OpenRouter request failed: {exc}") from exc

            if isinstance(last_exception, httpx.NetworkError):
                raise NetworkError("OpenRouter network connection failed after retries.") from last_exception
            raise LLMError(f"OpenRouter request failed after {self.max_retries} retries: {last_exception}")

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
        }
        tools_payload = self._format_tools(tools)
        if tools_payload:
            payload["tools"] = tools_payload

        t_start = time.perf_counter()
        response = await self._send_request_with_retry(payload, stream=False)
        duration_ms = round((time.perf_counter() - t_start) * 1000, 2)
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
            context.metadata.setdefault("llm_timings_ms", []).append(duration_ms)
            context.metadata.setdefault("llm_prompts", []).append({
                "messages": self._format_messages(messages),
                "tools": [t.name for t in tools] if tools else None,
                "response": content,
                "tool_calls": [tc.model_dump() for tc in tool_calls],
                "duration_ms": duration_ms,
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
        """Stream response tokens using SSE from OpenRouter."""
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": self._format_messages(messages),
            "stream": True,
        }

        api_key = await self._get_api_key()
        headers = self._headers(api_key)

        async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as client:
            try:
                async with client.stream("POST", self.BASE_URL, headers=headers, json=payload) as response:
                    response.raise_for_status()

                    try:
                        async for line in response.aiter_lines():
                            if context and context.cancellation_token.is_cancelled:
                                logger.info("OpenRouter streaming halted on cancellation")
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
            except httpx.HTTPStatusError as exc:
                status_code = exc.response.status_code
                error_detail = exc.response.text
                if status_code in (401, 403):
                    raise LLMError("OpenRouter authentication failed: Invalid API key.") from exc
                if status_code == 402:
                    raise LLMError("OpenRouter balance insufficient. Top up your OpenRouter account.") from exc
                raise LLMError(f"OpenRouter streaming error ({status_code}): {error_detail}") from exc
            except httpx.NetworkError as exc:
                raise NetworkError(f"OpenRouter streaming connection failed: {exc}") from exc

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

        if raw_text.startswith("```json"):
            raw_text = raw_text[7:]
        if raw_text.startswith("```"):
            raw_text = raw_text[3:]
        if raw_text.endswith("```"):
            raw_text = raw_text[:-3]

        try:
            return schema.model_validate_json(raw_text.strip())
        except Exception as exc:
            raise LLMError(f"Failed to parse structured output from OpenRouter: {exc}. Raw: {raw_text}") from exc
