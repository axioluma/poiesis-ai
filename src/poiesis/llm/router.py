"""
Multi-Provider LLM Router with Graceful Degradation (Task 5.5).

Routes completion and streaming requests dynamically across:
1. Tier 1: Local Ollama (zero cost, private, low-latency)
2. Tier 2: BYOK (Bring Your Own Key via Cloudflare AI Gateway or direct APIs)
3. Tier 3: Managed Cloud Subscription Gateway

Features:
- Dynamic Health Checking & Fallback: Automatically degrades to BYOK if local Ollama daemon is offline or OOM.
- Adapts to BaseLLMClient interface so it drops directly into ManagerAgent, OrganizerAgent, and VoicePipeline.
"""

from __future__ import annotations

import json
import logging
from typing import AsyncIterator, List, Optional, Type, TypeVar

from pydantic import BaseModel

from poiesis.core.context import ExecutionContext
from poiesis.core.message import Message, Role
from poiesis.core.tool_registry import ToolSchema
from poiesis.llm.base import BaseLLMProvider
from poiesis.llm.client import BaseLLMClient
from poiesis.llm.config import LLMConfig
from poiesis.llm.models import LLMResponse, TokenUsage
from poiesis.llm.providers.openai_compat import OpenAICompatibleProvider

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class LLMRouter(BaseLLMClient):
    """
    Multi-provider LLM router that selects and delegates to the appropriate
    underlying LLM backend based on health, mode, and latency thresholds.
    Implements BaseLLMClient for drop-in compatibility across Poiesis.
    """

    def __init__(
        self,
        config: LLMConfig,
        local: Optional[BaseLLMProvider] = None,
        byok: Optional[BaseLLMProvider] = None,
        subscription: Optional[BaseLLMProvider] = None,
    ) -> None:
        self.config = config

        def _make_provider(tier_config) -> OpenAICompatibleProvider:
            data = tier_config.model_dump()
            data.pop("provider_type", None)
            return OpenAICompatibleProvider(**data)

        self.local: BaseLLMProvider = local or _make_provider(config.local)
        self.byok: Optional[BaseLLMProvider] = (
            byok or (_make_provider(config.byok) if config.byok else None)
        )
        self.subscription: Optional[BaseLLMProvider] = (
            subscription
            or (_make_provider(config.cloud_subscription) if config.cloud_subscription else None)
        )
        self._active_provider_name: str = "none"

    async def get_provider(self) -> BaseLLMProvider:
        """
        Resolve the active provider with dynamic health checking and fallback degradation.
        """
        mode = self.config.mode

        if mode == "local":
            if await self.local.health_check():
                self._active_provider_name = "local"
                return self.local

            # Local daemon offline / unhealthy: fallback if configured
            if self.config.fallback.enabled and self.byok:
                logger.warning(
                    "Local LLM daemon health check failed. Degrading gracefully to BYOK fallback."
                )
                self._active_provider_name = "byok_fallback"
                return self.byok
            elif self.config.fallback.enabled and self.subscription:
                logger.warning(
                    "Local LLM daemon health check failed. Degrading gracefully to subscription fallback."
                )
                self._active_provider_name = "subscription_fallback"
                return self.subscription

            # No fallback available, return local anyway
            self._active_provider_name = "local_unhealthy"
            return self.local

        if mode == "cloud_subscription" and self.subscription:
            if await self.subscription.health_check():
                self._active_provider_name = "cloud_subscription"
                return self.subscription
            if self.config.fallback.enabled and self.byok:
                self._active_provider_name = "byok_fallback"
                return self.byok

        if mode == "byok" and self.byok:
            self._active_provider_name = "byok"
            return self.byok

        self._active_provider_name = "local"
        return self.local

    def _convert_messages(self, messages: List[Message]) -> List[dict]:
        """Convert internal Message schemas to OpenAI wire protocol dictionaries."""
        wire_messages = []
        for msg in messages:
            entry = {"role": msg.role.value if hasattr(msg.role, "value") else str(msg.role), "content": msg.content}
            if msg.tool_calls:
                entry["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.name,
                            "arguments": json.dumps(tc.arguments) if isinstance(tc.arguments, dict) else str(tc.arguments),
                        },
                    }
                    for tc in msg.tool_calls
                ]
            if msg.tool_call_id:
                entry["tool_call_id"] = msg.tool_call_id
            wire_messages.append(entry)
        return wire_messages

    def _convert_tools(self, tools: Optional[List[ToolSchema]]) -> Optional[List[dict]]:
        """Convert ToolSchema instances to OpenAI wire protocol function tools."""
        if not tools:
            return None
        wire_tools = []
        for t in tools:
            wire_tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.parameters,
                    },
                }
            )
        return wire_tools

    async def generate(
        self,
        messages: List[Message],
        tools: Optional[List[ToolSchema]] = None,
        context: Optional[ExecutionContext] = None,
    ) -> LLMResponse:
        """Execute one-shot generation using active resolved provider."""
        provider = await self.get_provider()
        wire_msgs = self._convert_messages(messages)
        wire_tools = self._convert_tools(tools)

        resp = await provider.complete(wire_msgs, tools=wire_tools)

        return LLMResponse(
            content=resp.content,
            tool_calls=resp.tool_calls,
            usage=TokenUsage(
                prompt_tokens=resp.prompt_tokens,
                completion_tokens=resp.completion_tokens,
                total_tokens=resp.prompt_tokens + resp.completion_tokens,
            ),
            model=resp.model,
        )

    async def stream(
        self,
        messages: List[Message],
        context: Optional[ExecutionContext] = None,
    ) -> AsyncIterator[str]:
        """Stream text tokens using active resolved provider."""
        provider = await self.get_provider()
        wire_msgs = self._convert_messages(messages)

        async for chunk in provider.stream(wire_msgs):
            if context and context.cancellation_token and context.cancellation_token.is_cancelled:
                break
            if chunk.text:
                yield chunk.text

    async def generate_structured(
        self,
        messages: List[Message],
        schema: Type[T],
        context: Optional[ExecutionContext] = None,
    ) -> T:
        """
        Generate structured output adhering to a Pydantic schema.
        Appends schema instructions to system prompt and parses JSON response.
        """
        provider = await self.get_provider()
        schema_json = json.dumps(schema.model_json_schema(), indent=2)
        system_instruction = Message(
            role=Role.SYSTEM,
            content=(
                f"You must respond with ONLY valid JSON adhering to this JSON Schema:\n{schema_json}\n"
                "Do NOT wrap in markdown formatting or code fences."
            ),
        )
        augmented_messages = [system_instruction, *messages]
        wire_msgs = self._convert_messages(augmented_messages)

        resp = await provider.complete(wire_msgs)
        content = resp.content.strip()
        # Clean potential markdown fences
        if content.startswith("```"):
            lines = content.splitlines()
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].startswith("```"):
                lines = lines[:-1]
            content = "\n".join(lines).strip()

        data = json.loads(content)
        return schema.model_validate(data)
