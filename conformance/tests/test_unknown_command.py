"""Conformance test for unknown-command handling."""

from __future__ import annotations

import json

from .schemas import assert_valid


def test_unknown_command_exits_three_with_structured_error(run_command) -> None:
    """
    GIVEN a compliant container
    WHEN a message with an unknown `type` is sent
    THEN the process exits with code 3
      AND STDERR contains a JSON object validating against error.schema.json
      AND the error code matches ^[A-Z][A-Z0-9_]*$
    """
    result = run_command({"type": "this-command-does-not-exist"})
    assert result.exit_code == 3
    err = json.loads(result.stderr.strip().splitlines()[-1])
    assert_valid("error.schema.json", err)
    import re

    assert re.match(r"^[A-Z][A-Z0-9_]*$", err["code"])
