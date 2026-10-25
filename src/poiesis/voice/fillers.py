"""
Laya-Driven Contextual Fillers & Thinking Cues (TASK-7.3).
Dynamically triggers instant vocal acknowledgments or domain-specific thinking phrases
driven by Laya's ClassificationDecision.filler_action (FillerChoice).
"""
import asyncio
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
        self._phrase_pcm_cache: Dict[str, bytes] = {}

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
            selected_phrase = random.choice(phrases)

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
            pcm_bytes = self._phrase_pcm_cache.get(cache_key)

            if pcm_bytes is None:
                pcm_bytes = await self.tts.synthesize(phrase, voice_id=voice_id)
                if pcm_bytes:
                    self._phrase_pcm_cache[cache_key] = pcm_bytes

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
