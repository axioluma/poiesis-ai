"""
Fast Interrupt Detector.

Zero-latency (<1ms) exact phrase detector for immediate turn cancellation.
Bypasses Laya and LLM completely for instantaneous acoustic interruption.
"""

from __future__ import annotations


class FastInterruptDetector:
    """
    Zero-latency exact phrase detector for immediate turn cancellation.
    Bypasses Laya and LLM completely for instantaneous stopping.
    """

    EXACT_INTERRUPTS = {
        "stop",
        "cancel",
        "never mind",
        "nevermind",
        "shut up",
        "pause",
        "be quiet",
        "abort",
    }

    def check_interrupt(self, transcript: str) -> bool:
        """
        Check if transcript is an exact interrupt trigger.
        Returns True if matched, False otherwise.
        """
        clean = transcript.strip().lower().rstrip(".!,?")
        return clean in self.EXACT_INTERRUPTS
