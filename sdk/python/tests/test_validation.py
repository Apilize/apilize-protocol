"""Unit tests for SchemaValidator."""

from __future__ import annotations

from apilize_protocol.validation import SchemaValidator


def test_validator_accepts_valid_payload() -> None:
    """
    GIVEN an inline JSON Schema and a valid payload
    WHEN validate() is called
    THEN no errors are returned
    """
    schema = {"type": "object", "required": ["x"], "properties": {"x": {"type": "integer"}}}
    errors = SchemaValidator(schema).validate({"x": 42})
    assert errors == []


def test_validator_reports_missing_required_field() -> None:
    """
    GIVEN a schema requiring 'x'
    WHEN validate() is called against {}
    THEN one error is returned
      AND it identifies the missing field
    """
    schema = {"type": "object", "required": ["x"], "properties": {"x": {"type": "integer"}}}
    errors = SchemaValidator(schema).validate({})
    assert len(errors) == 1
    assert "x" in errors[0]["message"]
    assert errors[0]["code"] == "REQUIRED"
    assert errors[0]["severity"] == "error"


def test_validator_reports_wrong_type() -> None:
    """
    GIVEN a schema requiring x to be an integer
    WHEN validate() is called with x as a string
    THEN one error is returned
      AND its path is '$.x'
    """
    schema = {"type": "object", "properties": {"x": {"type": "integer"}}}
    errors = SchemaValidator(schema).validate({"x": "not an int"})
    assert len(errors) == 1
    assert errors[0]["path"] == "$.x"


def test_validator_camelcase_validator_renders_as_screaming_snake() -> None:
    """
    GIVEN a schema constraint that fires a camelCase jsonschema validator (maxItems)
    WHEN validate() processes the failure
    THEN the resulting error code is SCREAMING_SNAKE_CASE (MAX_ITEMS)
      AND matches the pattern ^[A-Z][A-Z0-9_]*$
    """
    import re

    schema = {"type": "array", "maxItems": 2}
    errors = SchemaValidator(schema).validate([1, 2, 3])
    assert len(errors) == 1
    assert errors[0]["code"] == "MAX_ITEMS"
    assert re.match(r"^[A-Z][A-Z0-9_]*$", errors[0]["code"])


def test_validator_additionalproperties_renders_correctly() -> None:
    """
    GIVEN a schema with additionalProperties:false
    WHEN a payload has an unknown property
    THEN the error code is ADDITIONAL_PROPERTIES (not ADDITIONALPROPERTIES)
    """
    schema = {"type": "object", "additionalProperties": False, "properties": {"a": {"type": "integer"}}}
    errors = SchemaValidator(schema).validate({"unknown": 1})
    assert len(errors) == 1
    assert errors[0]["code"] == "ADDITIONAL_PROPERTIES"


def test_validator_path_format_uses_dollar_prefix() -> None:
    """
    GIVEN a deeply nested schema with a violation in a nested field
    WHEN validate() is called
    THEN the error path starts with $ and uses dot notation
    """
    schema = {
        "type": "object",
        "properties": {"nested": {"type": "object", "properties": {"y": {"type": "integer"}}}},
    }
    errors = SchemaValidator(schema).validate({"nested": {"y": "wrong"}})
    assert len(errors) == 1
    assert errors[0]["path"] == "$.nested.y"
