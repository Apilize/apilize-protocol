"""apilize-protocol — Python SDK for the Apilize Protocol v1.

Subclass :class:`Model` to author a conformant model. The SDK takes care of
the session loop, JSON-Lines framing, error envelopes, and exit-code
semantics. See the package README for a worked example.
"""

from apilize_protocol.constants import (
    DEFAULT_PROTOCOL_RANGE,
    ERROR_CODE_INPUT_ERROR,
    ERROR_CODE_RUNTIME_ERROR,
    ERROR_CODE_UNKNOWN_COMMAND,
    ERROR_CODE_UNSUPPORTED_FORMAT,
    ERROR_CODE_UNSUPPORTED_LOCALE,
    ERROR_CODE_VALIDATION_ERROR,
    Kind,
)
from apilize_protocol.exceptions import (
    ApilizeProtocolError,
    InputValidationError,
    MissingFieldError,
    UnsupportedFormatError,
    UnsupportedLocaleError,
)
from apilize_protocol.messages import (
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
from apilize_protocol.model import Model

__all__ = [
    # Authoring surface
    "Model",
    # Constants
    "Kind",
    "DEFAULT_PROTOCOL_RANGE",
    "ERROR_CODE_INPUT_ERROR",
    "ERROR_CODE_RUNTIME_ERROR",
    "ERROR_CODE_UNKNOWN_COMMAND",
    "ERROR_CODE_UNSUPPORTED_FORMAT",
    "ERROR_CODE_UNSUPPORTED_LOCALE",
    "ERROR_CODE_VALIDATION_ERROR",
    # Response dataclasses
    "SpecResponse",
    "UiResponse",
    "FieldGroup",
    "I18nResponse",
    "ValidateResponse",
    "ValidationError",
    "RunProgress",
    "RunResult",
    "ExportResponse",
    "ProtocolError",
    # Exceptions
    "ApilizeProtocolError",
    "InputValidationError",
    "MissingFieldError",
    "UnsupportedFormatError",
    "UnsupportedLocaleError",
]

__version__ = "1.1.0"
