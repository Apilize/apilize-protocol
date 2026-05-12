"""Unit tests for I/O primitives."""

from __future__ import annotations

import io
import json

from apilize_protocol.io import emit_error_response, emit_line


def test_emit_line_writes_single_json_line() -> None:
    """
    GIVEN a dict
    WHEN emit_line is called writing to a buffer
    THEN exactly one newline-terminated JSON object is produced
      AND it parses back to the same dict
    """
    buf = io.StringIO()
    emit_line({"a": 1, "b": "two"}, stream=buf)
    text = buf.getvalue()
    assert text.endswith("\n")
    assert text.count("\n") == 1
    parsed = json.loads(text.strip())
    assert parsed == {"a": 1, "b": "two"}


def test_emit_line_no_trailing_whitespace() -> None:
    """
    GIVEN a dict
    WHEN emit_line writes it
    THEN the line ends with exactly one '\\n' and no other whitespace
    """
    buf = io.StringIO()
    emit_line({"k": "v"}, stream=buf)
    text = buf.getvalue()
    assert text[-1] == "\n"
    assert text[-2] != " " and text[-2] != "\t"


def test_emit_error_response_produces_error_envelope() -> None:
    """
    GIVEN a per-message error condition
    WHEN emit_error_response is called with code, message, details
    THEN the line carries type="error" and the canonical fields
    """
    buf = io.StringIO()
    emit_error_response("UNSUPPORTED_LOCALE", "fr not supported", {"locale": "fr"}, stream=buf)
    parsed = json.loads(buf.getvalue().strip())
    assert parsed["type"] == "error"
    assert parsed["code"] == "UNSUPPORTED_LOCALE"
    assert parsed["message"] == "fr not supported"
    assert parsed["details"] == {"locale": "fr"}


def test_emit_error_response_without_details() -> None:
    """
    GIVEN a per-message error with no details
    WHEN emit_error_response is called
    THEN the line carries type, code, message — no details key
    """
    buf = io.StringIO()
    emit_error_response("RUNTIME_ERROR", "boom", stream=buf)
    parsed = json.loads(buf.getvalue().strip())
    assert "details" not in parsed
