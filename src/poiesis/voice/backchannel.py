"""
Human Vocal Backchannel Manager (TASK-7.2).
Plays ultra-short, natural human vocalizations ("Mm-hmm", "Yeah", "Uh-huh", "Right")
using pre-rendered raw PCM clips matching the active TTS timbre.
Completely replaces artificial electronic chimes and beeps.
"""
from pathlib import Path
import random
from typing import Dict, List, Optional

from poiesis.observability.logging import get_logger
from poiesis.voice.audio import AudioPlayback

logger = get_logger("voice.backchannel")

DEFAULT_ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets" / "audio" / "backchannels"


class BackchannelManager:
    """
    Manages zero-latency human vocal acknowledgments.
    Preloads PCM audio clips into memory for sub-5ms playback upon turn onset.
    """

    def __init__(
        self,
        audio_playback: AudioPlayback,
        enabled: bool = True,
        assets_dir: Optional[Path] = None,
    ) -> None:
        self.audio = audio_playback
        self.enabled = enabled
        self.assets_dir = assets_dir or DEFAULT_ASSETS_DIR
        self._clips: Dict[str, bytes] = {}
        self._clip_names: List[str] = []
        self._last_selected: Optional[str] = None

        self._load_clips()

    def _load_clips(self) -> None:
        """Preload all available .pcm backchannel clips from disk into memory."""
        if not self.assets_dir.is_dir():
            logger.warning("Backchannel assets directory not found", path=str(self.assets_dir))
            return

        for pcm_file in self.assets_dir.glob("*.pcm"):
            try:
                data = pcm_file.read_bytes()
                if data:
                    name = pcm_file.stem
                    self._clips[name] = data
                    self._clip_names.append(name)
            except Exception as exc:
                logger.warning("Failed to load backchannel clip", file=str(pcm_file), error=str(exc))

        logger.info(
            "Backchannel audio clips preloaded into memory",
            count=len(self._clips),
            clips=self._clip_names,
            enabled=self.enabled,
        )

    def select_random_backchannel(self) -> Optional[bytes]:
        """Select a random backchannel clip, avoiding consecutive repetition if possible."""
        if not self._clips:
            return None

        if len(self._clip_names) == 1:
            choice = self._clip_names[0]
        else:
            candidates = [name for name in self._clip_names if name != self._last_selected]
            choice = random.choice(candidates if candidates else self._clip_names)

        self._last_selected = choice
        return self._clips.get(choice)

    async def acknowledge_turn(self) -> bool:
        """
        Play an instantaneous vocal acknowledgment over the physical audio output.
        Executes in < 5ms without invoking LLM or TTS generation pipelines.
        """
        if not self.enabled:
            return False

        clip = self.select_random_backchannel()
        if not clip:
            logger.debug("No backchannel clips available to play")
            return False

        try:
            logger.debug("Playing vocal backchannel", clip=self._last_selected)
            await self.audio.play_raw_pcm(clip)
            return True
        except Exception as exc:
            logger.warning("Failed to play vocal backchannel", error=str(exc))
            return False
