"""
Custom exception hierarchy for Poiesis.
"""


class PoiesisError(Exception):
    """Base exception for all Poiesis application errors."""
    pass


class PolicyViolation(PoiesisError):
    """Raised when a request or tool execution violates security or privacy policy."""
    pass


class ToolError(PoiesisError):
    """Raised when a deterministic tool fails during execution."""
    pass


class LLMError(PoiesisError):
    """Raised when an LLM provider request fails or times out."""
    pass


class LLMTimeoutError(LLMError):
    """Raised when an LLM generation exceeds timeout threshold (>10s)."""
    pass


class NetworkError(LLMError):
    """Raised when a network connection failure or disconnect occurs."""
    pass


class VoiceError(PoiesisError):
    """Raised during audio, VAD, STT, or TTS pipeline failures."""
    pass


class STTError(VoiceError):
    """Raised when speech-to-text recognition fails or disconnects."""
    pass


class AgentNotFoundError(PoiesisError):
    """Raised when an agent type is not found in the AgentRegistry."""
    pass


class CalendarConflictError(ToolError):
    """Raised when a calendar event conflicts with an existing event."""
    pass


class OperationCancelled(PoiesisError):
    """Raised when an ongoing pipeline or tool operation is cancelled (e.g. on barge-in)."""
    pass