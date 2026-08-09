"""Structured logging unit tests."""

import json
import logging

from app.core.logging import JsonFormatter
from app.core.request_context import request_id_context


def test_json_formatter_adds_request_context() -> None:
    token = request_id_context.set("request-123")
    try:
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="test_event",
            args=(),
            exc_info=None,
        )
        record.duration_ms = 1.5

        payload = json.loads(JsonFormatter().format(record))
    finally:
        request_id_context.reset(token)

    assert payload["event"] == "test_event"
    assert payload["request_id"] == "request-123"
    assert payload["duration_ms"] == 1.5
