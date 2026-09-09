"""
Unit tests for structured logging and privacy redaction.
"""
import io
import json
import logging
from poiesis.observability.logging import setup_logging, get_logger, redact_sensitive_data


def test_redact_sensitive_data():
    """Verify processor masks sensitive credentials."""
    event = {
        "event": "User login",
        "api_key": "secret_key_12345",
        "deepgram_api_key": "dg_9876",
        "normal_field": "public_info",
    }
    redacted = redact_sensitive_data(None, "info", event)

    assert redacted["api_key"] == "**********"
    assert redacted["deepgram_api_key"] == "**********"
    assert redacted["normal_field"] == "public_info"


def test_json_logging_format(monkeypatch):
    """Verify production mode emits valid JSON containing standard fields."""
    stream = io.StringIO()
    setup_logging(level="DEBUG", json_format=True)

    # Attach string stream to root handler to capture output
    root_logger = logging.getLogger()
    handler = logging.StreamHandler(stream)
    formatter = root_logger.handlers[0].formatter
    handler.setFormatter(formatter)
    root_logger.handlers = [handler]

    logger = get_logger("test.component").bind(request_id="req-12345")
    logger.info("Task initiated", task_name="create_reminder")

    output = stream.getvalue().strip()
    log_record = json.loads(output)

    assert log_record["event"] == "Task initiated"
    assert log_record["component"] == "test.component"
    assert log_record["request_id"] == "req-12345"
    assert log_record["task_name"] == "create_reminder"
    assert "timestamp" in log_record
    assert log_record["level"] == "info"


def test_context_binding():
    """Verify bound context variables persist across logger calls."""
    logger = get_logger("manager")
    bound_logger = logger.bind(session_id="sess-999")

    # Assert context is stored in the bound logger's contextvars
    assert bound_logger._context.get("session_id") == "sess-999"
    assert bound_logger._context.get("component") == "manager"
