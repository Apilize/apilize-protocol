"""Conformance test for unknown-command handling — per-message error response."""

from __future__ import annotations

import re


def test_unknown_command_returns_per_message_error_response(session) -> None:
    """
    GIVEN a compliant container in an active session
    WHEN a message with an unknown `type` is sent
    THEN the response is a per-message error envelope on STDOUT with type:"error",
      a `code` matching ^[A-Z][A-Z0-9_]*$, and a non-empty `message`
      AND the container does NOT exit
      AND a subsequent valid command is processed normally
    """
    result = session.send({"type": "this-command-does-not-exist"})
    response = result.response

    assert response.get("type") == "error", f"expected type:error envelope, got {response!r}"
    assert "code" in response and re.match(r"^[A-Z][A-Z0-9_]*$", response["code"])
    assert response.get("message"), "error envelope must have a non-empty message"

    # Session continues — a follow-up valid command must succeed.
    follow_up = session.send({"type": "spec"}).response
    assert follow_up.get("name") == "dcf-example", (
        f"expected session to continue and process spec normally, got {follow_up!r}"
    )
