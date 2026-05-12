"""Constants and enums for the Apilize Protocol v1 SDK."""

from __future__ import annotations

from enum import Enum


class Kind(str, Enum):
    """Container-class discriminator declared in the `spec` response.

    Defaults to :attr:`VALUATION` when omitted from a spec response (per the
    ``model-metadata`` capability). :attr:`SOURCE` and :attr:`TRANSFORM` are
    reserved in the v1 schema but their command surfaces are not specified
    until future additive changes.
    """

    VALUATION = "valuation"
    SOURCE = "source"
    TRANSFORM = "transform"


#: Default semver range a spec response is interpreted as having declared
#: when its ``engines.apilize-protocol`` field is omitted.
DEFAULT_PROTOCOL_RANGE: str = "^1.0"


# Canonical error codes — SCREAMING_SNAKE per the per-message error envelope
# convention. Matches the pattern ^[A-Z][A-Z0-9_]*$ asserted by the
# conformance harness.

ERROR_CODE_UNKNOWN_COMMAND: str = "UNKNOWN_COMMAND"
ERROR_CODE_UNSUPPORTED_LOCALE: str = "UNSUPPORTED_LOCALE"
ERROR_CODE_UNSUPPORTED_FORMAT: str = "UNSUPPORTED_FORMAT"
ERROR_CODE_VALIDATION_ERROR: str = "VALIDATION_ERROR"
ERROR_CODE_RUNTIME_ERROR: str = "RUNTIME_ERROR"
ERROR_CODE_INPUT_ERROR: str = "INPUT_ERROR"
