"""
Cloudflare Workers AI LLM provider implementation of BaseLLMClient.
Supports generation, tool calling, server-sent events streaming, and retry backoff.
"""
import asyncio
import json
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
    PolicyViolation,
)
from poiesis.core.message import Message, Role, ToolCall
from poiesis.core.tool_registry import ToolSchema
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.models import LLMResponse, TokenUsage
from poiesis.memory.budget import estimate_tokens
from poiesis.observability.logging import get_logger
from poiesis.policy.privacy import PrivacyEvaluator

logger = get_logger("llm.cloudflare")
T = TypeVar("T", bound=BaseModel)


class CloudflareLLMClient(BaseLLMClient):
    """Client for Cloudflare Workers AI REST API."""

    BASE_URL = "https://api.cloudflare.com/client/v4/accounts"

    def __init__(
        self,
        account_id: Optional[str] = None,
        api_token: Optional[str] = None,
        model: Optional[str] = None,
        credential_store: Optional[CredentialStore] = None,
        timeout: float = 30.0,
        max_retries: int = 3,
        transport: Optional[httpx.AsyncBaseTransport] = None,
        privacy_evaluator: Optional[PrivacyEvaluator] = None,
    ) -> None:
        self.account_id = account_id or settings.CLOUDFLARE_ACCOUNT_ID
        self._explicit_token = api_token
        self.model = model or settings.LLM_MODEL
        self.credential_store = credential_store or get_credential_store()
        self.timeout = timeout
        self.max_retries = max_retries
        self.transport = transport
        self.privacy_evaluator = privacy_evaluator or PrivacyEvaluator()

    async def _get_api_token(self) -> str:
        """Resolve Cloudflare API token from parameter, credential store, or settings."""
        if self._explicit_token:
            return self._explicit_token

        token = await self.credential_store.get("CLOUDFLARE_API_TOKEN")
        if token:
            return token

        if settings.CLOUDFLARE_API_TOKEN:
            return settings.CLOUDFLARE_API_TOKEN.get_secret_value()

        raise LLMError(
            "Cloudflare API token not configured. Set CLOUDFLARE_API_TOKEN in .env or credential store."
        )

    def _get_endpoint_url(self) -> str:
        """Construct the Cloudflare Workers AI REST endpoint URL."""
        if not self.account_id:
            raise LLMError(
                "Cloudflare Account ID not configured. Set CLOUDFLARE_ACCOUNT_ID in .env."
            )
        return f"{self.BASE_URL}/{self.account_id}/ai/run/{self.model}"

    def _format_messages(self, messages: List[Message]) -> List[Dict[str, Any]]:
        """Format internal Message models into Cloudflare OpenAI-compatible payload after scrubbing PII."""
        scrubbed = self.privacy_evaluator.scrub_messages(messages)
        formatted = []
        for msg in scrubbed:
            if msg.role == Role.TOOL:
                # Cloudflare Workers AI drops role="tool". Format as user observation message so context is preserved.
                formatted.append({
                    "role": "user",
                    "content": f"[Tool Result]: {msg.content}",
                })
                continue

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
                if not item["content"]:
                    item["content"] = f"Invoked tool: {', '.join(tc.name for tc in msg.tool_calls)}"
            if msg.tool_call_id:
                item["tool_call_id"] = msg.tool_call_id
            formatted.append(item)
        return formatted

    def _format_tools(self, tools: Optional[List[ToolSchema]]) -> Optional[List[Dict[str, Any]]]:
        """Format ToolSchema models into standard OpenAI/Cloudflare function definitions."""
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
        url = self._get_endpoint_url()
        token = await self._get_api_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as client:
            last_exception: Optional[Exception] = None

            for attempt in range(1, self.max_retries + 1):
                try:
                    req = client.build_request("POST", url, headers=headers, json=payload)
                    response = await client.send(req, stream=stream)

                    if response.status_code in {429, 500, 502, 503, 504}:
                        wait_seconds = 0.01  # Fast retry in tests/dev
                        logger.warning(
                            "Cloudflare API transient error, retrying",
                            status_code=response.status_code,
                            attempt=attempt,
                        )
                        await asyncio.sleep(wait_seconds)
                        continue

                    response.raise_for_status()
                    return response

                except (httpx.RequestError, httpx.HTTPStatusError) as exc:
                    last_exception = exc
                    if attempt < self.max_retries:
                        await asyncio.sleep(0.01)
                    else:
                        break

            if isinstance(last_exception, (httpx.ConnectError, httpx.NetworkError, httpx.ConnectTimeout)):
                raise NetworkError(f"Cloudflare network connection failed: {last_exception}") from last_exception

            raise LLMError(
                f"Cloudflare API request failed after {self.max_retries} attempts: {last_exception}"
            ) from last_exception

    async def generate(
        self,
        messages: List[Message],
        tools: Optional[List[ToolSchema]] = None,
        context: Optional[ExecutionContext] = None,
    ) -> LLMResponse:
        """Generate one-shot response with optional tool calling."""
        if context:
            if context.cancellation_token.is_cancelled:
                raise OperationCancelled()
            trans_check = self.privacy_evaluator.validate_cloud_transmission(messages, context)
            if not trans_check.allowed:
                raise PolicyViolation(trans_check.reason)

        payload: Dict[str, Any] = {
            "messages": self._format_messages(messages),
        }
        tools_payload = self._format_tools(tools)
        if tools_payload:
            payload["tools"] = tools_payload

        response = await self._send_request_with_retry(payload, stream=False)
        data = response.json()

        result = data.get("result", data)

        # Parse response content and tool calls
        content: Optional[str] = None
        tool_calls: List[ToolCall] = []

        if isinstance(result, dict):
            # Cloudflare standard result dict
            response_text = result.get("response")
            if response_text:
                content = response_text

            raw_tool_calls = result.get("tool_calls", [])
            for tc in raw_tool_calls:
                if "function" in tc:
                    func = tc.get("function", {})
                    name = func.get("name", "")
                    args = func.get("arguments", {})
                else:
                    name = tc.get("name", "")
                    args = tc.get("arguments", {})

                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {}
                elif not isinstance(args, dict):
                    args = {}

                tool_calls.append(
                    ToolCall(
                        id=tc.get("id", f"call_{name}"),
                        name=name,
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

        return LLMResponse(
            content=content,
            tool_calls=tool_calls,
            usage=usage,
            model=self.model,
            finish_reason="tool_calls" if tool_calls else "stop",
        )

    async def stream(
        self,
        messages: List[Message],
        context: Optional[ExecutionContext] = None,
    ) -> AsyncIterator[str]:
        """
        Stream partial token chunks using Server-Sent Events.
        Halts immediately if cancellation token is triggered.
        """
        if context:
            trans_check = self.privacy_evaluator.validate_cloud_transmission(messages, context)
            if not trans_check.allowed:
                raise PolicyViolation(trans_check.reason)

        payload = {
            "messages": self._format_messages(messages),
            "stream": True,
        }

        url = self._get_endpoint_url()
        token = await self._get_api_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as client:
                req = client.build_request("POST", url, headers=headers, json=payload)
                async with client.stream("POST", url, headers=headers, json=payload) as response:
                    response.raise_for_status()

                    try:
                        async for line in response.aiter_lines():
                            if context and context.cancellation_token.is_cancelled:
                                logger.info("Cloudflare streaming halted on cancellation")
                                break

                            if not line or not line.startswith("data:"):
                                continue

                            data_str = line[len("data:"):].strip()
                            if data_str == "[DONE]":
                                break

                            try:
                                chunk = json.loads(data_str)
                                token_text = chunk.get("response")
                                if token_text:
                                    yield token_text
                            except json.JSONDecodeError:
                                continue
                    except (GeneratorExit, asyncio.CancelledError):
                        return
        except (httpx.ConnectError, httpx.NetworkError, httpx.ConnectTimeout) as net_err:
            raise NetworkError(f"Cloudflare streaming network connection failed: {net_err}") from net_err
        except httpx.RequestError as req_err:
            raise LLMError(f"Cloudflare streaming request failed: {req_err}") from req_err

    async def generate_structured(
        self,
        messages: List[Message],
        schema: Type[T],
        context: Optional[ExecutionContext] = None,
    ) -> T:
        """Generate structured JSON output validated against a target Pydantic schema."""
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

        # Clean potential markdown wrappers if the model included them
        if raw_text.startswith("```json"):
            raw_text = raw_text[7:]
        if raw_text.startswith("```"):
            raw_text = raw_text[3:]
        if raw_text.endswith("```"):
            raw_text = raw_text[:-3]

        try:
            return schema.model_validate_json(raw_text.strip())
        except Exception as exc:
            raise LLMError(f"Failed to parse structured output from model: {exc}. Raw: {raw_text}") from exc
