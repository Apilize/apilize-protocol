"""Conformance tests for the `spec` command."""

from __future__ import annotations

import re

from .schemas import assert_valid


def test_spec_returns_valid_response(run_command) -> None:
    """
    GIVEN a compliant container
    WHEN the `spec` command is invoked
    THEN STDOUT contains a single JSON object validating against spec.schema.json
      AND the process exits with code 0
      AND STDERR is empty
    """
    result = run_command({"type": "spec"})

    assert result.exit_code == 0, f"unexpected exit {result.exit_code}; stderr={result.stderr!r}"
    assert result.stderr == "", f"expected empty stderr, got: {result.stderr!r}"
    assert len(result.stdout_lines) == 1, f"expected single response line, got {len(result.stdout_lines)}"

    response = result.stdout_lines[0]
    assert_valid("spec.schema.json", response)


def test_spec_declares_required_protocol_fields(run_command) -> None:
    """
    GIVEN a compliant container
    WHEN the `spec` command is invoked
    THEN the response includes the five protocol-mandated fields
      AND ontologyRefs entries match the canonical ontology://... pattern
    """
    response = run_command({"type": "spec"}).last_stdout()

    for field in ("name", "version", "protocolVersion", "inputSchema", "outputSchema"):
        assert field in response, f"missing required field: {field}"

    refs = response.get("ontologyRefs", [])
    pattern = re.compile(r"^ontology://[A-Z][a-zA-Z0-9]+(\.[A-Z][a-zA-Z0-9]+)*$")
    for ref in refs:
        assert pattern.match(ref), f"ontology ref does not match canonical pattern: {ref!r}"
