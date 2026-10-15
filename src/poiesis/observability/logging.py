"""
Structured logging configuration using structlog for Poiesis.
Provides JSON formatting for production and colored console output for development.
"""
import logging
import sys
from typing import Any, Dict
import structlog
from structlog.types import EventDict, WrappedLogger


# Keys that should never be logged in plain text
SENSITIVE_KEYS = {
    "api_key",
    "token",
    "secret",
    "password",
    "deepgram_api_key",
    "cloudflare_api_token",
    "authorization",
}


def redact_sensitive_data(
    logger: WrappedLogger, method_name: str, event_dict: EventDict
) -> EventDict:
    """Processor that redacts values for keys known to hold sensitive credentials."""
    for key in list(event_dict.keys()):
        lower_key = key.lower()
        if any(sensitive in lower_key for sensitive in SENSITIVE_KEYS):
            event_dict[key] = "**********"
    return event_dict


def setup_logging(level: str = "INFO", json_format: bool = False) -> None:
    """
    Configure global structlog and standard logging.
    
    Args:
        level: Logging verbosity (DEBUG, INFO, WARNING, ERROR).
        json_format: If True, logs as single-line JSON. If False, pretty colored output.
    """
    log_level = getattr(logging, level.upper(), logging.INFO)

    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        redact_sensitive_data,
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    if json_format:
        # Production: JSON output
        renderer = structlog.processors.JSONRenderer()
    else:
        # Development: Human-friendly colored terminal output
        renderer = structlog.dev.ConsoleRenderer(colors=True)

    structlog.configure(
        processors=shared_processors + [
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared_processors,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(log_level)

    # Silence verbose third-party loggers from polluting stdout
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("apscheduler").setLevel(logging.WARNING)


def get_logger(component: str) -> structlog.stdlib.BoundLogger:
    """
    Get a structured logger tagged with the component name.
    
    Example:
        logger = get_logger("voice.vad")
        logger.info("Speech detected", confidence=0.95)
    """
    logger: structlog.stdlib.BoundLogger = structlog.get_logger(component)
    return logger.bind(component=component)
