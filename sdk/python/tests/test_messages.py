"""Unit tests for response dataclasses."""

from __future__ import annotations

from apilize_protocol import (
    ExportResponse,
    FieldGroup,
    I18nResponse,
    ProtocolError,
    RunProgress,
    RunResult,
    SpecResponse,
    UiResponse,
    ValidateResponse,
    ValidationError,
)
from apilize_protocol.validation import assert_valid


def test_spec_response_validates_against_schema() -> None:
    """
    GIVEN a SpecResponse with the five required fields plus optional kind and engines
    WHEN its to_dict() output is validated against spec.schema.json
    THEN validation succeeds
    """
    spec = SpecResponse(
        name="fixture",
        version="1.0.0",
        protocolVersion="1.1.0",
        inputSchema={"type": "object"},
        outputSchema={"type": "object"},
        kind="valuation",
        engines={"apilize-protocol": "^1.0"},
    )
    assert_valid("spec.schema.json", spec.to_dict())


def test_spec_response_strips_none_optional_fields() -> None:
    """
    GIVEN a SpecResponse with no optional fields populated
    WHEN to_dict() is called
    THEN the serialized dict contains only the five required keys
    """
    spec = SpecResponse(
        name="fixture",
        version="1.0.0",
        protocolVersion="1.1.0",
        inputSchema={"type": "object"},
        outputSchema={"type": "object"},
    )
    assert set(spec.to_dict().keys()) == {
        "name", "version", "protocolVersion", "inputSchema", "outputSchema",
    }


def test_ui_response_validates() -> None:
    """
    GIVEN a UiResponse with one FieldGroup
    WHEN to_dict() output is validated against ui.schema.json
    THEN validation succeeds
    """
    ui = UiResponse(groups=[FieldGroup(key="main", label="Main", fields=[".x"])])
    assert_valid("ui.schema.json", ui.to_dict())


def test_i18n_response_validates() -> None:
    """
    GIVEN an I18nResponse with locale and strings
    WHEN to_dict() output is validated against i18n.schema.json
    THEN validation succeeds
    """
    i18n = I18nResponse(locale="en", strings={"hello": "Hello"})
    assert_valid("i18n.schema.json", i18n.to_dict())


def test_validate_response_with_errors_validates() -> None:
    """
    GIVEN a ValidateResponse with one ValidationError
    WHEN to_dict() output is validated against validate.schema.json
    THEN validation succeeds
    """
    response = ValidateResponse(
        valid=False,
        errors=[ValidationError(path="$.x", code="VALIDATION_ERROR", message="missing")],
    )
    assert_valid("validate.schema.json", response.to_dict())


def test_run_progress_validates() -> None:
    """
    GIVEN a RunProgress with percent and stage
    WHEN to_dict() output is validated against run-progress.schema.json
    THEN validation succeeds
      AND the type discriminator is "progress"
    """
    progress = RunProgress(percent=50, stage="warmup", message="warming up")
    d = progress.to_dict()
    assert d["type"] == "progress"
    assert_valid("run-progress.schema.json", d)


def test_run_result_validates() -> None:
    """
    GIVEN a RunResult with arbitrary data
    WHEN to_dict() output is validated against run-result.schema.json
    THEN validation succeeds
      AND the type discriminator is "result"
    """
    result = RunResult(data={"x": 1, "y": [1, 2, 3]})
    d = result.to_dict()
    assert d["type"] == "result"
    assert_valid("run-result.schema.json", d)


def test_export_response_validates() -> None:
    """
    GIVEN an ExportResponse with format, outputPath, and byteSize
    WHEN to_dict() output is validated against export.schema.json
    THEN validation succeeds
    """
    response = ExportResponse(format="json", outputPath="/out/result.json", byteSize=42)
    assert_valid("export.schema.json", response.to_dict())


def test_protocol_error_carries_type_discriminator() -> None:
    """
    GIVEN a ProtocolError with code and details
    WHEN to_dict() is called
    THEN the result has type="error" and validates the error envelope (sans discriminator)
    """
    error = ProtocolError(code="UNSUPPORTED_LOCALE", message="nope", details={"locale": "fr"})
    d = error.to_dict()
    assert d["type"] == "error"
    # error.schema.json doesn't include the type discriminator — validate the rest.
    assert_valid("error.schema.json", {k: v for k, v in d.items() if k != "type"})
