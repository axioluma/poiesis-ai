"""
Multi-Tier Speech-to-Text (STT) Router (TASK-3.7).

Selects and manages STT providers across 4 tiers:
- Tier 1 (Cloud Primary): Deepgram Nova-3 (lowest cloud streaming latency)
- Tier 2 (Local Primary): Moonshine Small V2 (200ms CPU, 580MB RAM, causal streaming winner)
- Tier 3 (Local Secondary): SenseVoice-Small (emotion / tone) or Whisper Turbo (accuracy ceiling)
- Tier 4 (Edge Fallback): Cactus Whistle (<300MB RAM, pure edge fallback)

Provides:
- Automatic health check verification and fallback routing.
- Unified forwarding of streaming frames (`send_audio`, `finalize`, `transcripts`)
  and chunked frames (`transcribe_chunk`).
- Dynamic routing mode configuration ('cloud', 'local', 'edge', 'auto').
"""
import asyncio
from collections.abc import AsyncIterator
import time
from typing import Any, Dict, List, Literal, Optional

from poiesis.config import settings
from poiesis.core.event_bus import EventBus
from poiesis.core.exceptions import VoiceError
from poiesis.observability.logging import get_logger
from poiesis.voice.stt.base import BaseSTTProvider, STTMode, STTResult
from poiesis.voice.stt.cactus import CactusSTTProvider
from poiesis.voice.stt.deepgram import DeepgramStreamingSTT
from poiesis.voice.stt.moonshine import MoonshineSTTProvider
from poiesis.voice.stt.sensevoice import SenseVoiceSTTProvider
from poiesis.voice.stt.whisper import WhisperSTTProvider

logger = get_logger("voice.stt.router")


class STTRouter(BaseSTTProvider):
    """
    Multi-tier router that manages STT provider selection and fallback.
    Implements BaseSTTProvider, dynamically matching the active provider's mode and contract.
    """

    name: str = "stt_router"

    def __init__(
        self,
        mode: Optional[Literal["cloud", "local", "edge", "auto"]] = None,
        local_primary: Optional[Literal["moonshine", "sensevoice", "whisper"]] = None,
        device: Optional[Literal["cpu", "cuda", "auto"]] = None,
        event_bus: Optional[EventBus] = None,
        providers: Optional[Dict[str, BaseSTTProvider]] = None,
        primary_local: Optional[Literal["moonshine", "sensevoice", "whisper"]] = None,
    ) -> None:
        self.routing_mode: Literal["cloud", "local", "edge", "auto"] = (
            mode or getattr(settings, "STT_MODE", "auto")  # type: ignore[assignment]
        )
        self.local_primary_choice: Literal["moonshine", "sensevoice", "whisper"] = (
            local_primary
            or primary_local
            or getattr(settings, "STT_LOCAL_PRIMARY", "moonshine")  # type: ignore[assignment]
        )
        self.device = device or getattr(settings, "STT_DEVICE", "cpu")  # type: ignore[assignment]
        self.event_bus = event_bus

        # Registry of instantiated provider instances
        self._providers: Dict[str, BaseSTTProvider] = providers or {}
        self._active_provider: Optional[BaseSTTProvider] = None
        self._active_tier: str = "none"
        self._lock = asyncio.Lock()

    def _get_or_create_provider(self, key: str) -> BaseSTTProvider:
        """Instantiate a provider lazily if not already present."""
        if key in self._providers:
            return self._providers[key]

        if key == "deepgram":
            instance = DeepgramStreamingSTT(event_bus=self.event_bus)
        elif key == "moonshine":
            instance = MoonshineSTTProvider(device=self.device, event_bus=self.event_bus)
        elif key == "sensevoice":
            instance = SenseVoiceSTTProvider(device=self.device, event_bus=self.event_bus)
        elif key == "whisper":
            instance = WhisperSTTProvider(device=self.device, event_bus=self.event_bus)
        elif key == "cactus":
            instance = CactusSTTProvider(device=self.device, event_bus=self.event_bus)
        else:
            raise ValueError(f"Unknown STT provider key: '{key}'")

        self._providers[key] = instance
        return instance

    def _build_tier_hierarchy(self) -> List[tuple[str, str]]:
        """
        Build priority order of (tier_name, provider_key) based on current routing_mode:
        - 'cloud': [('tier1_cloud', 'deepgram')]
        - 'local': [('tier2_local', self.local_primary_choice), ('tier3_local_alt', ...)]
        - 'edge':  [('tier4_edge', 'cactus')]
        - 'auto':  [Tier 1 Cloud -> Tier 2 Local Primary -> Tier 3 Secondary -> Tier 4 Edge]
        """
        cloud_entry = ("tier1_cloud", "deepgram")
        local_primary_entry = ("tier2_local_primary", self.local_primary_choice)

        # Pick secondary local alternative
        if self.local_primary_choice == "moonshine":
            secondary_key = "sensevoice"
        elif self.local_primary_choice == "sensevoice":
            secondary_key = "whisper"
        else:
            secondary_key = "moonshine"
        local_secondary_entry = ("tier3_local_secondary", secondary_key)

        edge_entry = ("tier4_edge", "cactus")

        if self.routing_mode == "cloud":
            return [cloud_entry]
        elif self.routing_mode == "local":
            return [local_primary_entry, local_secondary_entry, edge_entry]
        elif self.routing_mode == "edge":
            return [edge_entry]
        else:  # "auto"
            # Prioritize cloud if configured, otherwise smooth local fallback
            return [cloud_entry, local_primary_entry, local_secondary_entry, edge_entry]

    async def resolve_active_provider(self, force_refresh: bool = False) -> BaseSTTProvider:
        """
        Probe candidate tiers sequentially and select the first responsive provider.
        """
        if self._active_provider is not None and not force_refresh:
            return self._active_provider

        async with self._lock:
            if self._active_provider is not None and not force_refresh:
                return self._active_provider

            tiers = self._build_tier_hierarchy()
            for tier_name, p_key in tiers:
                try:
                    provider = self._get_or_create_provider(p_key)
                    is_healthy = await provider.health_check()
                    if is_healthy:
                        self._active_provider = provider
                        self._active_tier = tier_name
                        logger.info(
                            "STTRouter resolved active provider",
                            provider=provider.name,
                            tier=tier_name,
                            mode=provider.mode.value,
                        )
                        return provider
                    else:
                        logger.debug(
                            "STT candidate skipped (unhealthy / unconfigured)",
                            candidate=p_key,
                            tier=tier_name,
                        )
                except Exception as exc:
                    logger.debug(
                        "Error checking STT candidate health",
                        candidate=p_key,
                        error=str(exc),
                    )

            # If no provider passed health_check, default to local primary or edge as emergency
            fallback_key = self.local_primary_choice if self.routing_mode != "edge" else "cactus"
            logger.warning(
                "No STT provider passed health check! Defaulting to fallback",
                fallback=fallback_key,
            )
            fallback_p = self._get_or_create_provider(fallback_key)
            self._active_provider = fallback_p
            self._active_tier = "emergency_fallback"
            return fallback_p

    @property
    def active_provider(self) -> Optional[BaseSTTProvider]:
        """Return currently active provider if resolved."""
        return self._active_provider

    @property
    def active_tier(self) -> str:
        """Return the tier name of the currently active provider."""
        return self._active_tier

    @property
    def mode(self) -> STTMode:
        """Dynamically mirrors active provider mode."""
        if self._active_provider:
            return self._active_provider.mode
        return STTMode.STREAMING if self.routing_mode in ("cloud", "auto") else STTMode.VAD_CHUNKED

    @property
    def supports_emotion(self) -> bool:
        """Dynamically mirrors active provider emotion support."""
        if self._active_provider:
            return self._active_provider.supports_emotion
        return False

    # --- BaseSTTProvider Protocol Forwarding ---

    async def connect(self) -> None:
        """Connect active streaming provider."""
        provider = await self.resolve_active_provider()
        await provider.connect()

    async def disconnect(self) -> None:
        """Disconnect active streaming provider."""
        if self._active_provider:
            await self._active_provider.disconnect()

    async def send_audio(self, chunk: bytes) -> None:
        """Forward audio chunk into active streaming provider."""
        provider = await self.resolve_active_provider()
        await provider.send_audio(chunk)

    async def finalize(self) -> Optional[STTResult]:
        """Finalize utterance on active provider if supported."""
        provider = await self.resolve_active_provider()
        if hasattr(provider, "finalize"):
            return await provider.finalize()  # type: ignore[misc]
        return None

    def reset_utterance(self) -> None:
        """Reset current utterance buffer on fresh speech onset."""
        if self._active_provider and hasattr(self._active_provider, "reset_utterance"):
            self._active_provider.reset_utterance()

    async def flush_utterance(self) -> None:
        """Flush accumulated buffer immediately into TranscriptFinal."""
        if self._active_provider and hasattr(self._active_provider, "flush_utterance"):
            await self._active_provider.flush_utterance()

    async def transcripts(self) -> AsyncIterator[STTResult]:
        """Forward asynchronous streaming results from active provider."""
        provider = await self.resolve_active_provider()
        async for result in provider.transcripts():
            yield result

    async def transcribe_chunk(self, audio_chunk: bytes) -> STTResult:
        """Forward complete audio buffer for VAD-chunked transcription."""
        provider = await self.resolve_active_provider()
        return await provider.transcribe_chunk(audio_chunk)

    async def health_check(self) -> bool:
        """Verify at least one tier is available and responsive."""
        provider = await self.resolve_active_provider()
        return await provider.health_check()

    @property
    def resource_footprint(self) -> Dict[str, Any]:
        """Return resource footprint of the active provider."""
        if self._active_provider:
            footprint = dict(self._active_provider.resource_footprint)
            footprint["router_mode"] = self.routing_mode
            footprint["router_tier"] = self._active_tier
            return footprint
        return {"vram_mb": 0, "ram_mb": 0, "runs_on": "unresolved"}

    @property
    def last_transcript(self) -> str:
        """Return last finalized transcript string from active provider."""
        if self._active_provider:
            return self._active_provider.last_transcript
        return ""

    async def teardown(self) -> None:
        """Teardown all instantiated providers and free resources."""
        for p in self._providers.values():
            if hasattr(p, "teardown"):
                await p.teardown()
            elif hasattr(p, "disconnect"):
                await p.disconnect()
        self._active_provider = None
        self._providers.clear()
