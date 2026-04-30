"""Conformance tests for the `validate` command."""

from __future__ import annotations

import json
from pathlib import Path

from .schemas import assert_valid

_FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _load(name: str) -> dict:
    return json.loads((_FIXTURES / name).read_text(encoding="utf-8"))


def test_validate_passes_for_valid_input(run_command) -> None:
    """
    GIVEN a known-valid input fixture
    WHEN the `validate` command is invoked
    THEN the response is `{valid: true, errors: []}`
      AND the response validates against validate.schema.json
      AND the process exits with code 0
    """
    result = run_command({"type": "validate", "input": _load("valid_input.json")})
    assert result.exit_code == 0
    response = result.last_stdout()
    assert_valid("validate.schema.json", response)
    assert response == {"valid": True, "errors": []}


def test_validate_reports_errors_for_invalid_input(run_command) -> None:
    """
    GIVEN a known-invalid input fixture missing required fields
    WHEN the `validate` command is invoked
    THEN the response has `valid: false` with non-empty `errors`
      AND each error has the protocol-required keys (path, code, message, severity)
      AND the response validates against validate.schema.json
      AND the process exits with code 1
    """
    result = run_command({"type": "validate", "input": _load("invalid_input.json")})
    assert result.exit_code == 1
    response = result.last_stdout()
    assert_valid("validate.schema.json", response)
    assert response["valid"] is False
    assert response["errors"], "expected non-empty errors list for invalid input"
    for err in response["errors"]:
        assert {"path", "code", "message", "severity"} <= err.keys()
