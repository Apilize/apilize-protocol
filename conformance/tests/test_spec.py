"""Conformance tests for the `spec` command."""

from __future__ import annotations

import re

import pytest

from .schemas import assert_valid, load_schema


@pytest.fixture(scope="module")
def minimal_spec() -> dict:
    """A minimum-required-fields-only SpecResponse, suitable for schema-level validation tests.

    Tests that need to vary a single field (e.g. add `kind`, swap `engines`) should
    do so via `{**minimal_spec, "field": value}` to avoid mutating the fixture.
    """
    return {
        "name": "schema-fixture-only",
        "version": "1.0.0",
        "protocolVersion": "1.1.0",
        "inputSchema": {"type": "object"},
        "outputSchema": {"type": "object"},
    }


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


# v1.1: kind and engines.apilize-protocol fields (schema-level validation).
# These tests do not require a running container session — they exercise the
# schema directly against synthetic payloads built from the `minimal_spec` fixture.


def test_spec_without_kind_or_engines_still_validates(minimal_spec) -> None:
    """
    GIVEN a spec response that omits the new v1.1 fields (kind, engines)
    WHEN the response is validated against spec.schema.json
    THEN validation succeeds (backward compatibility with v1.0 models)
    """
    assert_valid("spec.schema.json", minimal_spec)


def test_spec_with_kind_valuation_validates(minimal_spec) -> None:
    """
    GIVEN a spec response declaring kind: valuation
    WHEN the response is validated against spec.schema.json
    THEN validation succeeds
    """
    response = {**minimal_spec, "kind": "valuation"}
    assert_valid("spec.schema.json", response)


def test_spec_with_kind_source_accepted_by_schema(minimal_spec) -> None:
    """
    GIVEN a spec response declaring the reserved kind: source
    WHEN the response is validated against spec.schema.json
    THEN validation succeeds (schema reserves the value; command-surface contract is out of scope for v1.1)
    """
    response = {**minimal_spec, "kind": "source"}
    assert_valid("spec.schema.json", response)


def test_spec_with_unknown_kind_value_rejected(minimal_spec) -> None:
    """
    GIVEN a spec response declaring kind with a value outside the closed enum
    WHEN the response is validated against spec.schema.json
    THEN validation fails with exactly one error
      AND the error path is ['kind']
    """
    response = {**minimal_spec, "kind": "unknown-kind"}
    validator = load_schema("spec.schema.json")
    errors = list(validator.iter_errors(response))

    assert len(errors) == 1, (
        f"expected exactly 1 validation error, got {len(errors)}: "
        f"{[e.message for e in errors]}"
    )
    assert list(errors[0].absolute_path) == ["kind"], (
        f"expected error path ['kind'], got: {list(errors[0].absolute_path)}"
    )


def test_spec_with_kind_transform_accepted_by_schema(minimal_spec) -> None:
    """
    GIVEN a spec response declaring the reserved kind: transform
    WHEN the response is validated against spec.schema.json
    THEN validation succeeds (schema reserves the value; command-surface contract is out of scope for v1.1)
    """
    response = {**minimal_spec, "kind": "transform"}
    assert_valid("spec.schema.json", response)


def test_spec_with_engines_apilize_protocol_caret_range_validates(minimal_spec) -> None:
    """
    GIVEN a spec response declaring engines.apilize-protocol with a caret range
    WHEN the response is validated against spec.schema.json
    THEN validation succeeds
    """
    response = {**minimal_spec, "engines": {"apilize-protocol": "^1.0"}}
    assert_valid("spec.schema.json", response)


def test_spec_with_engines_apilize_protocol_comparator_range_validates(minimal_spec) -> None:
    """
    GIVEN a spec response declaring engines.apilize-protocol with a comparator range
    WHEN the response is validated against spec.schema.json
    THEN validation succeeds
    """
    response = {**minimal_spec, "engines": {"apilize-protocol": ">=1.2.3 <2.0.0"}}
    assert_valid("spec.schema.json", response)


def test_spec_with_engines_apilize_protocol_x_range_validates(minimal_spec) -> None:
    """
    GIVEN a spec response declaring engines.apilize-protocol with an X-range (1.2.x)
    WHEN the response is validated against spec.schema.json
    THEN validation succeeds
    """
    response = {**minimal_spec, "engines": {"apilize-protocol": "1.2.x"}}
    assert_valid("spec.schema.json", response)


def test_spec_with_engines_apilize_protocol_invalid_string_rejected(minimal_spec) -> None:
    """
    GIVEN a spec response declaring engines.apilize-protocol with a non-semver string
    WHEN the response is validated against spec.schema.json
    THEN validation fails with exactly one error
      AND the error path is ['engines', 'apilize-protocol']
    """
    response = {**minimal_spec, "engines": {"apilize-protocol": "not-a-range"}}
    validator = load_schema("spec.schema.json")
    errors = list(validator.iter_errors(response))

    assert len(errors) == 1, (
        f"expected exactly 1 validation error, got {len(errors)}: "
        f"{[e.message for e in errors]}"
    )
    assert list(errors[0].absolute_path) == ["engines", "apilize-protocol"], (
        f"expected error path ['engines', 'apilize-protocol'], "
        f"got: {list(errors[0].absolute_path)}"
    )


def test_spec_with_unknown_top_level_property_rejected(minimal_spec) -> None:
    """
    GIVEN a spec response containing a top-level property not declared in the schema
    WHEN the response is validated against spec.schema.json
    THEN validation fails because SpecResponse has additionalProperties: false
      AND the error indicates the unknown property
    """
    response = {**minimal_spec, "arbitraryField": "anything"}
    validator = load_schema("spec.schema.json")
    errors = list(validator.iter_errors(response))

    assert errors, "expected validation to fail for unknown top-level property"
    # additionalProperties errors carry the property name in the message; absolute_path is the parent.
    assert any("arbitraryField" in err.message for err in errors), (
        f"expected error message to mention 'arbitraryField', "
        f"got: {[e.message for e in errors]}"
    )
