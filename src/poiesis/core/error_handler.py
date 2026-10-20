"""
Centralized failure handling and natural language error synthesis (TASK-048).
Guarantees that user-facing voice and text channels always receive natural language
without exposing technical stack traces, while preserving developer-mode tracebacks in the terminal.
"""
import asyncio
import logging
import re
from typing import Any, Optional
import httpx

from poiesis.config import settings
from poiesis.core.exceptions import (
    CalendarConflictError,
    LLMError,
    LLMTimeoutError,
    NetworkError,
    STTError,
    ToolError,
)
from poiesis.observability.logging import get_logger

logger = get_logger("core.error_handler")

# Standard Canonical Error Phrases required by TASK-048
MSG_STT_FAILURE = "I didn't catch that, could you repeat?"
MSG_LLM_TIMEOUT_FILLER = "I'm taking longer than usual. Still thinking..."
MSG_LLM_PROVIDER_FAILURE = "I'm having trouble connecting right now."
MSG_LOCAL_LLM_OFFLINE = "My local language model is not reachable. Please make sure Ollama is running on your machine."
MSG_NETWORK_FAILURE = "It looks like I'm offline. Let me try using a local model."
MSG_PERMISSION_DENIAL_PREFIX = "I need your confirmation to do that."


def is_local_llm_error(exc: Exception) -> bool:
    """Determine whether an exception stems specifically from local Ollama connection failure."""
    err_str = (str(exc) + " " + str(getattr(exc, "__cause__", ""))).lower()
    return "local llm" in err_str or "ollama" in err_str or "11434" in err_str


def is_network_error(exc: Exception) -> bool:
    """Determine whether an exception stems from a network dropout or connection failure."""
    if isinstance(exc, NetworkError):
        return True
    if isinstance(exc, (httpx.ConnectError, httpx.NetworkError, httpx.ConnectTimeout)):
        return True
    if isinstance(exc, (ConnectionRefusedError, ConnectionResetError, OSError)):
        # Check for socket/DNS errors
        return True

    err_str = str(exc).lower()
    network_signatures = [
        "network is unreachable",
        "connection refused",
        "nodename nor servname provided",
        "getaddrinfo failed",
        "temporary failure in name resolution",
        "failed to establish a new connection",
        "connecterror",
        "connection error",
        "offline",
    ]
    return any(sig in err_str for sig in network_signatures)


def is_timeout_error(exc: Exception) -> bool:
    """Determine whether an exception stems from an LLM or network timeout."""
    if isinstance(exc, (LLMTimeoutError, asyncio.TimeoutError, httpx.TimeoutException)):
        return True
    err_str = str(exc).lower()
    return "timed out" in err_str or "timeout" in err_str


def format_stt_failure_message() -> str:
    """STT failure response: 'I didn't catch that, could you repeat?'"""
    return MSG_STT_FAILURE


def format_llm_timeout_filler() -> str:
    """LLM timeout (>10s) filler phrase: 'I'm taking longer than usual. Still thinking...'"""
    return MSG_LLM_TIMEOUT_FILLER


def format_network_failure_message() -> str:
    """Network failure response: 'It looks like I'm offline. Let me try using a local model.'"""
    return MSG_NETWORK_FAILURE


def format_llm_provider_failure_message(exc: Optional[Exception] = None) -> str:
    """LLM provider failure response: returns natural diagnostic phrase."""
    if exc and is_local_llm_error(exc):
        return MSG_LOCAL_LLM_OFFLINE
    return MSG_LLM_PROVIDER_FAILURE


def format_tool_failure_message(action: str, reason: Any) -> str:
    """
    Format a tool failure naturally: 'I wasn't able to [action] — [brief reason].'
    Never exposes stack traces or technical dump to the user.
    """
    # Clean action name (e.g. 'create_event' -> 'create event')
    clean_action = str(action).replace("_", " ").strip()
    
    # Strip any technical error class prefixes or multi-line tracebacks
    reason_str = str(reason).strip()
    if ":" in reason_str:
        reason_str = reason_str.split(":", 1)[-1].strip()
    # Take first sentence or up to first newline
    reason_str = reason_str.split("\n")[0].strip()
    # Strip trailing punctuation
    reason_str = reason_str.rstrip(".!")
    if not reason_str:
        reason_str = "something went wrong"

    return f"I wasn't able to {clean_action} — {reason_str}."


def format_calendar_conflict_message(conflict_title: str) -> str:
    """Calendar conflict response: 'That time is already taken by [event name]. Want me to find another slot?'"""
    title = str(conflict_title).strip().strip("'\"")
    return f"That time is already taken by {title}. Want me to find another slot?"


def format_permission_denial_message(prompt: Optional[str] = None) -> str:
    """Permission denial response: 'I need your confirmation to do that.' + prompt."""
    if prompt:
        clean_prompt = prompt.strip()
        if clean_prompt.startswith(MSG_PERMISSION_DENIAL_PREFIX):
            return clean_prompt
        return f"{MSG_PERMISSION_DENIAL_PREFIX} {clean_prompt}"
    return MSG_PERMISSION_DENIAL_PREFIX


def log_failure(
    failure_logger: Any,
    event_description: str,
    exc: Optional[Exception] = None,
    dev_mode: Optional[bool] = None,
    **kwargs: Any,
) -> None:
    """
    Log failure details with full stack trace in terminal when developer mode is active,
    while keeping logs clean in production.
    """
    show_trace = dev_mode if dev_mode is not None else settings.DEV_MODE
    if exc:
        kwargs["error"] = str(exc)
        kwargs["error_type"] = exc.__class__.__name__

    if show_trace and exc:
        failure_logger.error(event_description, exc_info=exc, **kwargs)
    else:
        failure_logger.error(event_description, **kwargs)
