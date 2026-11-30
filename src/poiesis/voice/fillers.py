"""
Laya-Driven Contextual Fillers & Thinking Cues (TASK-7.3).
Dynamically triggers instant vocal acknowledgments or domain-specific thinking phrases
driven by Laya's ClassificationDecision.filler_action (FillerChoice).
"""
import asyncio
from collections import OrderedDict
import random
from typing import Callable, Dict, List, Optional

from poiesis.classifier.schemas import FillerChoice
from poiesis.observability.logging import get_logger
from poiesis.voice.audio import AudioPlayback
from poiesis.voice.backchannel import BackchannelManager
from poiesis.voice.tts.base import BaseTTSProvider

logger = get_logger("voice.fillers")

TOOL_FILLERS: Dict[str, List[str]] = {
    "search_email": ["Looking through your inbox...", "Checking your emails..."],
    "read_email": ["Fetching that email...", "Checking your messages..."],
    "send_email": ["Preparing the draft..."],
    "get_calendar": ["Checking your schedule...", "Looking at your calendar..."],
    "create_event": ["Checking your schedule for that time..."],
    "update_event": ["Rescheduling that event..."],
    "find_availability": ["Looking for open time slots..."],
    "list_tasks": ["Checking your tasks...", "Looking at your to-do list..."],
    "create_task": ["Adding that to your list..."],
    "complete_task": ["Marking that done..."],
    "create_reminder": ["Setting that reminder..."],
    "list_reminders": ["Checking your active reminders..."],
    "create_routine": ["Setting up that routine..."],
    "list_routines": ["Checking your daily routines..."],
    "system_status": ["Checking system status..."],
    "default": ["One moment...", "Looking into that...", "Let's see..."],
}


class ContextualFillerManager:
    """
    Manages conversational thinking cues and vocal fillers.
    Driven dynamically by Laya classifier's FillerChoice prediction.
    """

    def __init__(
        self,
        playback: AudioPlayback,
        backchannel: Optional[BackchannelManager] = None,
        tts: Optional[BaseTTSProvider] = None,
        enabled: bool = True,
        on_phrase_spoken: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.playback = playback
        self.backchannel = backchannel
        self.tts = tts
        self.enabled = enabled
        self._on_phrase_spoken = on_phrase_spoken
        self._active_filler_task: Optional[asyncio.Task] = None
        self._phrase_pcm_cache: OrderedDict[str, bytes] = OrderedDict()
        self._max_cache_entries: int = 10

    def _cache_put(self, key: str, pcm: bytes) -> None:
        """Insert PCM into cache and enforce strict LRU bounds."""
        self._phrase_pcm_cache[key] = pcm
        self._phrase_pcm_cache.move_to_end(key)
        while len(self._phrase_pcm_cache) > self._max_cache_entries:
            self._phrase_pcm_cache.popitem(last=False)

    async def prewarm_fillers(self, tts: Optional[BaseTTSProvider] = None, voice_id: Optional[str] = None) -> int:
        """
        Pre-synthesize primary contextual thinking fillers into bounded RAM cache on boot.
        Bounds boot-time synthesis and prevents memory ballooning.
        """
        active_tts = tts or self.tts
        if not active_tts:
            return 0

        # Prewarm only 2 primary generic phrases to keep boot time instant and memory bounded
        phrases_to_prewarm = TOOL_FILLERS.get("default", ["One moment...", "Looking into that..."])[:2]

        prewarmed_count = 0
        vid = voice_id or "default"
        for phrase in phrases_to_prewarm:
            cache_key = f"{vid}:{phrase}"
            if cache_key not in self._phrase_pcm_cache:
                try:
                    res = active_tts.synthesize(phrase, voice_id=voice_id)
                    if hasattr(res, "__aiter__"):
                        pcm_chunks = []
                        async for c in res:
                            pcm_chunks.append(c)
                        pcm = b"".join(pcm_chunks)
                    elif asyncio.iscoroutine(res) or hasattr(res, "__await__"):
                        pcm = await res
                    else:
                        pcm = res

                    if pcm:
                        self._cache_put(cache_key, pcm)
                        prewarmed_count += 1
                except Exception as exc:
                    logger.debug("Failed pre-warming filler phrase", phrase=phrase, error=str(exc))

        logger.info("Contextual fillers pre-warmed in RAM", count=prewarmed_count, voice_id=vid)
        return prewarmed_count

    async def handle_laya_filler(
        self,
        filler_action: FillerChoice,
        action_name: Optional[str] = None,
        turn_id: Optional[str] = None,
        voice_id: Optional[str] = None,
    ) -> None:
        """
        Process Laya's filler recommendation for the active turn.
        - FillerChoice.NONE: Immediate fast path, no filler.
        - FillerChoice.VOCAL_ACK: Instant human vocal nod (<50ms).
        - FillerChoice.THINKING_FILLER: Contextual domain phrase for tasks taking >800ms.
        """
        if not self.enabled or filler_action == FillerChoice.NONE:
            return

        if filler_action == FillerChoice.VOCAL_ACK:
            if self.backchannel:
                await self.backchannel.acknowledge_turn()
            return

        if filler_action == FillerChoice.THINKING_FILLER:
            action_key = action_name or "default"
            phrases = TOOL_FILLERS.get(action_key, TOOL_FILLERS["default"])
            # Prefer a pre-cached phrase if available for instant <2ms playback
            vid = voice_id or "default"
            cached_phrase = next((p for p in phrases if f"{vid}:{p}" in self._phrase_pcm_cache), None)
            selected_phrase = cached_phrase or random.choice(phrases)

            self.cancel_filler()
            self._active_filler_task = asyncio.create_task(
                self._speak_cancellable(selected_phrase, turn_id=turn_id, voice_id=voice_id),
                name=f"FillerTask-{turn_id or 'anon'}",
            )

    async def _speak_cancellable(
        self,
        phrase: str,
        turn_id: Optional[str] = None,
        voice_id: Optional[str] = None,
    ) -> None:
        """Synthesize (or retrieve from cache) and play a filler phrase with instant cancellation support."""
        if not self.tts:
            return

        try:
            cache_key = f"{voice_id or 'default'}:{phrase}"
            if cache_key in self._phrase_pcm_cache:
                self._phrase_pcm_cache.move_to_end(cache_key)
                pcm_bytes = self._phrase_pcm_cache[cache_key]
            else:
                pcm_bytes = None

            if pcm_bytes is None:
                res = self.tts.synthesize(phrase, voice_id=voice_id)
                if hasattr(res, "__aiter__"):
                    pcm_chunks = []
                    async for c in res:
                        pcm_chunks.append(c)
                    pcm_bytes = b"".join(pcm_chunks)
                elif asyncio.iscoroutine(res) or hasattr(res, "__await__"):
                    pcm_bytes = await res
                else:
                    pcm_bytes = res
                if pcm_bytes:
                    self._cache_put(cache_key, pcm_bytes)

            if pcm_bytes and not asyncio.current_task().cancelled():
                if self._on_phrase_spoken:
                    try:
                        self._on_phrase_spoken(phrase)
                    except Exception:
                        pass
                logger.debug("Playing contextual thinking filler", phrase=phrase, turn_id=turn_id)
                await self.playback.play_raw_pcm(pcm_bytes)
        except asyncio.CancelledError:
            logger.debug("Thinking filler cancelled by speech/tool onset", phrase=phrase)
        except Exception as exc:
            logger.warning("Error playing thinking filler", error=str(exc))

    def cancel_filler(self) -> None:
        """Cancel any in-flight thinking filler immediately (e.g. when LLM first token arrives)."""
        if self._active_filler_task and not self._active_filler_task.done():
            self._active_filler_task.cancel()
            self._active_filler_task = None
            logger.debug("Active thinking filler halted")
