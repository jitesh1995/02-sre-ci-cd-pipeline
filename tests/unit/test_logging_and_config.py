import json
import logging
import sys

import pytest

from app.config import Settings
from app.logging_config import JsonFormatter, configure_logging, request_id_var


def _record(msg: str = "hello", **extra: object) -> logging.LogRecord:
    record = logging.LogRecord("test", logging.INFO, __file__, 1, msg, None, None)
    record.__dict__.update(extra)
    return record


def test_json_formatter_emits_core_fields_and_extras() -> None:
    line = JsonFormatter("incident-api").format(_record(status=201))
    payload = json.loads(line)
    assert payload["message"] == "hello"
    assert payload["level"] == "INFO"
    assert payload["service"] == "incident-api"
    assert payload["status"] == 201
    assert "request_id" not in payload


def test_json_formatter_includes_request_id_from_context() -> None:
    token = request_id_var.set("abc123")
    try:
        payload = json.loads(JsonFormatter("svc").format(_record()))
    finally:
        request_id_var.reset(token)
    assert payload["request_id"] == "abc123"


def test_json_formatter_includes_exception() -> None:
    try:
        raise ValueError("boom")
    except ValueError:
        record = _record()
        record.exc_info = sys.exc_info()
    payload = json.loads(JsonFormatter("svc").format(record))
    assert "ValueError: boom" in payload["exception"]


def test_configure_logging_plain_text_mode() -> None:
    configure_logging("DEBUG", json_logs=False, service_name="svc")
    root = logging.getLogger()
    assert root.level == logging.DEBUG
    assert not isinstance(root.handlers[0].formatter, JsonFormatter)


def test_settings_read_from_prefixed_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENVIRONMENT", "prod")
    monkeypatch.setenv("APP_LOG_LEVEL", "WARNING")
    monkeypatch.setenv("APP_METRICS_ENABLED", "false")
    settings = Settings()
    assert settings.environment == "prod"
    assert settings.log_level == "WARNING"
    assert settings.metrics_enabled is False


def test_settings_reject_invalid_log_level(monkeypatch: pytest.MonkeyPatch) -> None:
    # Fail fast at startup on a typo rather than silently logging at the
    # wrong level.
    monkeypatch.setenv("APP_LOG_LEVEL", "VERBOSE")
    with pytest.raises(ValueError, match="log_level"):
        Settings()
