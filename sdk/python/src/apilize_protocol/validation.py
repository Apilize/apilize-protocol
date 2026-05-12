"""JSON-Schema validation against the bundled v1 schemas.

Uses ``jsonschema.Draft202012Validator`` with a :class:`referencing.Registry`
that loads all v1 schemas from the SDK's bundled package data. Mirrors the
loader pattern in ``conformance/tests/schemas.py`` so SDK-side validation
behaves identically to harness-side validation.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from importlib import resources
from typing import Any, Iterable

from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012


_SCHEMAS_PACKAGE = "apilize_protocol.schemas.v1"


@lru_cache(maxsize=1)
def _registry() -> Registry:
    """Build a referencing.Registry covering every bundled v1 schema."""
    registry: Registry = Registry()
    schemas_root = resources.files(_SCHEMAS_PACKAGE)
    for entry in schemas_root.iterdir():
        if not entry.name.endswith(".schema.json"):
            continue
        schema = json.loads(entry.read_text(encoding="utf-8"))
        resource = Resource(contents=schema, specification=DRAFT202012)
        # Register both by canonical $id (if present) and by bare filename, so
        # cross-file refs like "defs.schema.json#/$defs/Locale" resolve.
        if "$id" in schema:
            registry = registry.with_resource(uri=schema["$id"], resource=resource)
        registry = registry.with_resource(uri=entry.name, resource=resource)
    return registry


@lru_cache(maxsize=16)
def load_validator(schema_name: str) -> Draft202012Validator:
    """Return a registry-aware validator for the named v1 schema.

    :param schema_name: bare filename such as ``"spec.schema.json"``.
    """
    schemas_root = resources.files(_SCHEMAS_PACKAGE)
    schema_text = (schemas_root / schema_name).read_text(encoding="utf-8")
    schema = json.loads(schema_text)
    return Draft202012Validator(schema, registry=_registry())


def assert_valid(schema_name: str, instance: Any) -> None:
    """Validate ``instance`` against the named v1 schema; raise ``AssertionError`` with detail."""
    validator = load_validator(schema_name)
    errors = sorted(validator.iter_errors(instance), key=lambda e: list(e.absolute_path))
    if errors:
        bullets = "\n".join(f"  - {list(err.absolute_path)}: {err.message}" for err in errors)
        raise AssertionError(f"{schema_name} validation failed:\n{bullets}")


class SchemaValidator:
    """Validate input payloads against an inline JSON Schema.

    Used by :meth:`Model.handle_validate` and by the SDK's auto-validation
    of ``run``/``export`` input. Wraps a Draft 2020-12 validator built from
    the inline schema (typically ``spec.inputSchema``).
    """

    def __init__(self, schema: dict[str, Any]) -> None:
        self._validator = Draft202012Validator(schema, registry=_registry())

    def iter_errors(self, payload: Any) -> Iterable[Any]:
        return self._validator.iter_errors(payload)

    def validate(self, payload: Any) -> list[dict[str, Any]]:
        """Return a list of structured validation errors. Empty list = valid."""
        errors = sorted(self.iter_errors(payload), key=lambda e: list(e.absolute_path))
        return [_format_error(err) for err in errors]


def _format_error(err: Any) -> dict[str, Any]:
    """Format a jsonschema error into the wire-level ValidationError shape."""
    path_parts = list(err.absolute_path)
    if path_parts:
        path = "$." + ".".join(str(p) for p in path_parts)
    else:
        path = "$"
    return {
        "path": path,
        "code": _error_code_for(err),
        "message": err.message,
        "severity": "error",
    }


_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z])(?=[A-Z])")


def _error_code_for(err: Any) -> str:
    """Map a jsonschema validator failure to a SCREAMING_SNAKE error code.

    jsonschema validators are camelCase (``maxItems``, ``minLength``,
    ``additionalProperties``); split on camel boundaries before upper-casing
    so ``maxItems`` becomes ``MAX_ITEMS``, not ``MAXITEMS``.
    """
    validator = getattr(err, "validator", None) or "VALIDATION_ERROR"
    snake = _CAMEL_BOUNDARY.sub("_", str(validator))
    return snake.upper().replace("-", "_")
