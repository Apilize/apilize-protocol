"""JSON Schema validation for protocol input data.

Loads ``inputSchema`` from ``data/spec.yaml`` once and validates incoming
``run``/``validate`` payloads against it. Validation errors are mapped to the
protocol-defined ``ValidationError`` shape (path / code / message / severity)
declared in ``spec/v1/schemas/validate.schema.json``.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as JSONSchemaError

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


@lru_cache(maxsize=1)
def _input_schema() -> dict[str, Any]:
    spec = yaml.safe_load((_DATA_DIR / "spec.yaml").read_text(encoding="utf-8"))
    return spec["inputSchema"]


def _to_jsonpath(absolute_path: list[str | int]) -> str:
    """Convert jsonschema's deque of keys/indices into a JSONPath expression."""
    parts: list[str] = ["$"]
    for token in absolute_path:
        parts.append(f"[{token}]" if isinstance(token, int) else f".{token}")
    return "".join(parts)


def _error_code(err: JSONSchemaError) -> str:
    """Map a jsonschema validator name to a protocol error code."""
    mapping = {
        "required": "REQUIRED",
        "type": "TYPE_MISMATCH",
        "minimum": "OUT_OF_RANGE",
        "maximum": "OUT_OF_RANGE",
        "minLength": "OUT_OF_RANGE",
        "minItems": "OUT_OF_RANGE",
        "additionalProperties": "UNKNOWN_FIELD",
        "enum": "INVALID_VALUE",
    }
    return mapping.get(err.validator, "VALIDATION_ERROR")


def validate(payload: Any) -> dict[str, Any]:
    """Run JSON Schema validation; return a ValidateResponse-shaped dict.

    The response always conforms to ``validate.schema.json``: an object with
    ``valid: bool`` and ``errors: list``. The caller decides which exit code
    to use based on ``valid``.
    """
    validator = Draft202012Validator(_input_schema())
    errors: list[dict[str, Any]] = []
    for err in sorted(validator.iter_errors(payload), key=lambda e: list(e.absolute_path)):
        errors.append(
            {
                "path": _to_jsonpath(list(err.absolute_path)),
                "code": _error_code(err),
                "message": err.message,
                "severity": "error",
            }
        )
    return {"valid": not errors, "errors": errors}
