"""Exception hierarchy for the Apilize Protocol SDK.

Handlers raise these exceptions to signal known protocol-level error
conditions. The session loop translates each into a per-message error
response on STDOUT with the canonical error code, then continues the
session.
"""

from __future__ import annotations

from typing import Any


class ApilizeProtocolError(Exception):
    """Base class for protocol-level error conditions.

    Subclasses carry a canonical error ``code`` (SCREAMING_SNAKE_CASE) and
    optional ``details`` dict that surface in the per-message error
    envelope.
    """

    code: str = "RUNTIME_ERROR"

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class UnsupportedLocaleError(ApilizeProtocolError):
    """The requested ``i18n`` locale is not provided by this model."""

    code = "UNSUPPORTED_LOCALE"

    def __init__(self, locale: str) -> None:
        super().__init__(
            f"locale {locale!r} is not supported by this model",
            details={"locale": locale},
        )
        self.locale = locale


class UnsupportedFormatError(ApilizeProtocolError):
    """The requested ``export`` format is not provided by this model."""

    code = "UNSUPPORTED_FORMAT"

    def __init__(self, format: str) -> None:
        super().__init__(
            f"export format {format!r} is not supported by this model",
            details={"format": format},
        )
        self.format = format


class InputValidationError(ApilizeProtocolError):
    """Input payload failed JSON Schema validation against ``spec.inputSchema``.

    The carried ``errors`` list mirrors the wire format expected by the
    ``validate`` command response.
    """

    code = "VALIDATION_ERROR"

    def __init__(self, errors: list[dict[str, Any]]) -> None:
        super().__init__(
            f"input failed validation against spec.inputSchema ({len(errors)} error(s))",
            details={"errors": errors},
        )
        self.errors = errors


class MissingFieldError(ApilizeProtocolError):
    """A required field is missing from a message payload.

    Distinct from :class:`InputValidationError` which is JSON-Schema-driven;
    :class:`MissingFieldError` is for protocol-level missing fields like
    ``outputPath`` in an ``export`` message.
    """

    code = "INPUT_ERROR"

    def __init__(self, field: str) -> None:
        super().__init__(
            f"required field {field!r} is missing from the message",
            details={"field": field},
        )
        self.field = field
