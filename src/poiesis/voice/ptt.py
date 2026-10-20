"""
Push-to-Talk (PTT) Controller and Terminal Spacebar Listener (TASK-7.4).
Enables tactile speech input: press and hold Spacebar to speak, release to send immediately.
Bypasses VAD silence delay, saving ~600ms TTFA and eliminating acoustic echo feedback.
"""
import asyncio
import os
import select
import signal
import sys
import threading
import time
from typing import Callable, Optional

from poiesis.observability.logging import get_logger

logger = get_logger("voice.ptt")

# Linux desktop default auto-repeat delay is 500ms (repeat rate 33Hz = ~30ms).
# Initial press needs to tolerate up to 650ms before repeating begins.
# Once repeating, key release is detected within 200ms.
DEFAULT_INITIAL_DEBOUNCE_S = 0.65
DEFAULT_REPEAT_DEBOUNCE_S = 0.20


class TerminalPTTListener:
    """
    Console keyboard listener that captures Spacebar hold and release events.
    Uses pure Python standard library (termios/tty/select) with zero C dependencies.
    """

    def __init__(
        self,
        on_start: Callable[[], None],
        on_stop: Callable[[], None],
        initial_debounce_s: float = DEFAULT_INITIAL_DEBOUNCE_S,
        repeat_debounce_s: float = DEFAULT_REPEAT_DEBOUNCE_S,
    ) -> None:
        self.on_start = on_start
        self.on_stop = on_stop
        self.initial_debounce_s = initial_debounce_s
        self.repeat_debounce_s = repeat_debounce_s

        self._is_running = False
        self._is_holding = False
        self._space_count = 0
        self._last_space_time: float = 0.0
        self._thread: Optional[threading.Thread] = None
        self._orig_termios = None

    def start(self) -> None:
        """Start listening for Spacebar press/release in a background daemon thread."""
        if not sys.stdin.isatty():
            logger.warning("stdin is not a TTY; Terminal PTT listener skipped.")
            return

        self._is_running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="TerminalPTT")
        self._thread.start()
        logger.info("Terminal PTT listener started: Hold SPACE to talk, release to send.")

    def stop(self) -> None:
        """Stop listening and restore original terminal settings."""
        self._is_running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=0.5)
        self._restore_terminal()

    def _restore_terminal(self) -> None:
        """Restore original terminal termios attributes."""
        if self._orig_termios is not None and sys.stdin.isatty():
            try:
                import termios

                termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, self._orig_termios)
            except Exception:
                pass
            self._orig_termios = None

    def _run_loop(self) -> None:
        """Raw terminal I/O polling loop."""
        import termios
        import tty

        fd = sys.stdin.fileno()
        try:
            self._orig_termios = termios.tcgetattr(fd)
            # Set to cbreak mode (unbuffered characters, preserve signals)
            tty.setcbreak(fd)
        except Exception as exc:
            logger.warning("Failed to configure terminal for PTT", error=str(exc))
            return

        try:
            while self._is_running:
                # Poll stdin with a short 40ms timeout
                rlist, _, _ = select.select([sys.stdin], [], [], 0.04)
                now = time.perf_counter()

                if rlist:
                    try:
                        char = sys.stdin.read(1)
                    except Exception:
                        break

                    if char == " ":
                        self._space_count += 1
                        self._last_space_time = now
                        if not self._is_holding:
                            self._is_holding = True
                            try:
                                self.on_start()
                            except Exception as err:
                                logger.error("Error in PTT start callback", error=str(err))
                    elif char == "\x03":  # Ctrl+C
                        os.kill(os.getpid(), signal.SIGINT)
                        break
                    elif char == "\x04":  # Ctrl+D
                        break

                # Check if Spacebar was released
                if self._is_holding:
                    threshold = self.repeat_debounce_s if self._space_count > 1 else self.initial_debounce_s
                    if now - self._last_space_time > threshold:
                        self._is_holding = False
                        self._space_count = 0
                        try:
                            self.on_stop()
                        except Exception as err:
                            logger.error("Error in PTT stop callback", error=str(err))

        finally:
            self._restore_terminal()
