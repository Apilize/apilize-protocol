"""Conformance tests for the `validate` command."""

from __future__ import annotations

from .conftest import load_fixture
from .schemas import assert_valid


def test_validate_passes_for_valid_input(session) -> None:
    """
    GIVEN a known-valid input fixture
    WHEN the `validate` command is sent
    THEN the response is `{valid: true, errors: []}`
      AND the response validates against validate.schema.json
      AND the container does NOT exit
    """
    response = session.send(
        {"type": "validate", "input": load_fixture("valid_input.json")}
    ).response
    assert_valid("validate.schema.json", response)
    assert response == {"valid": True, "errors": []}


def test_validate_reports_errors_for_invalid_input(session) -> None:
    """
    GIVEN a known-invalid input fixture missing required fields
    WHEN the `validate` command is sent
    THEN the response has `valid: false` with non-empty `errors`
      AND each error has the protocol-required keys (path, code, message, severity)
      AND the response validates against validate.schema.json
      AND the container does NOT exit (the session continues)
    """
    response = session.send(
        {"type": "validate", "input": load_fixture("invalid_input.json")}
    ).response
    assert_valid("validate.schema.json", response)
    assert response["valid"] is False
    assert response["errors"], "expected non-empty errors list for invalid input"
    for err in response["errors"]:
        assert {"path", "code", "message", "severity"} <= err.keys()


def test_validate_session_continues_after_invalid_input(session) -> None:
    """
    GIVEN a session that has just received an invalid validate input
    WHEN the orchestrator immediately sends a valid validate input on the same session
    THEN the second response is `{valid: true, errors: []}`
      AND the container did not exit between the two messages
    """
    session.send({"type": "validate", "input": load_fixture("invalid_input.json")})
    follow_up = session.send(
        {"type": "validate", "input": load_fixture("valid_input.json")}
    ).response
    assert follow_up == {"valid": True, "errors": []}
