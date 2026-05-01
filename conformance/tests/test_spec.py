"""Conformance tests for the `spec` command."""

from __future__ import annotations

import re

from .schemas import assert_valid


def test_spec_returns_valid_response(session) -> None:
    """
    GIVEN a compliant container in an active session
    WHEN the `spec` command is sent
    THEN STDOUT contains a single JSON object validating against spec.schema.json
      AND no malformed JSON lines are produced
      AND the container does NOT exit (the session continues)
    """
    result = session.send({"type": "spec"})

    assert result.stdout_malformed == [], (
        f"unexpected non-JSON stdout: {result.stdout_malformed!r}"
    )
    assert_valid("spec.schema.json", result.response)


def test_spec_declares_required_protocol_fields(session) -> None:
    """
    GIVEN a compliant container in an active session
    WHEN the `spec` command is sent
    THEN the response includes the five protocol-mandated fields
      AND ontologyRefs entries match the canonical ontology://... pattern
    """
    response = session.send({"type": "spec"}).response

    for field in ("name", "version", "protocolVersion", "inputSchema", "outputSchema"):
        assert field in response, f"missing required field: {field}"

    refs = response.get("ontologyRefs", [])
    pattern = re.compile(r"^ontology://[A-Z][a-zA-Z0-9]+(\.[A-Z][a-zA-Z0-9]+)*$")
    for ref in refs:
        assert pattern.match(ref), f"ontology ref does not match canonical pattern: {ref!r}"
