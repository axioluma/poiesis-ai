"""
Fast Interrupt Detector and Acoustic Echo Reflection Filter.

Zero-latency (<1ms) phrase detector for immediate turn cancellation.
Bypasses Laya and LLM completely for instantaneous acoustic interruption.
Filters out acoustic speaker reflections to prevent false self-barge-in.
"""

from __future__ import annotations
import re
from typing import Optional, Set


class FastInterruptDetector:
    """
    Zero-latency exact and imperative phrase detector for immediate turn cancellation.
    Bypasses Laya and LLM completely for instantaneous stopping (<32ms).
    """

    EXACT_INTERRUPTS: Set[str] = {
        "stop",
        "cancel",
        "never mind",
        "nevermind",
        "shut up",
        "pause",
        "be quiet",
        "quiet",
        "abort",
        "wait",
        "hold on",
        "hang on",
        "shh",
        "stop it",
        "please stop",
        "stop talking",
    }

    INTERRUPT_PREFIXES = (
        "stop ",
        "wait ",
        "cancel ",
        "hold on ",
        "pause ",
        "quiet ",
        "be quiet ",
    )

    def check_interrupt(self, transcript: str) -> bool:
        """
        Check if transcript is an interrupt trigger.
        Matches exact phrases or imperative interruption prefixes.
        Returns True if matched, False otherwise.
        """
        if not transcript:
            return False

        clean = transcript.strip().lower().rstrip(".!,? ")
        if clean in self.EXACT_INTERRUPTS:
            return True

        # Check imperative interruption prefixes (e.g. "stop please", "wait a second")
        for prefix in self.INTERRUPT_PREFIXES:
            if clean.startswith(prefix):
                return True

        return False

    @staticmethod
    def is_echo_reflection(candidate: str, active_spoken_text: Optional[str]) -> bool:
        """
        Determine if candidate transcript is an acoustic reflection of assistant speech.
        Returns True if candidate words heavily overlap with the currently spoken sentence.
        """
        if not candidate or not active_spoken_text:
            return False

        cand_clean = re.sub(r"[^\w\s]", "", candidate.lower()).strip()
        active_clean = re.sub(r"[^\w\s]", "", active_spoken_text.lower()).strip()

        if not cand_clean or not active_clean:
            return False

        # Exact substring match (e.g. mic picked up a fragment of the active sentence)
        if cand_clean in active_clean:
            return True

        # Word overlap analysis
        cand_words = cand_clean.split()
        if not cand_words:
            return False

        active_words = set(active_clean.split())
        matched_words = sum(1 for w in cand_words if w in active_words)
        overlap_ratio = matched_words / len(cand_words)

        # If > 70% of words in the candidate appear in the active sentence, it's echo
        return overlap_ratio >= 0.70
