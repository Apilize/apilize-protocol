"""Schema loader for the conformance suite.

Loads JSON Schemas from the canonical location ``spec/v1/schemas/`` (relative
to the repo root). A registry-aware ``Draft202012Validator`` is constructed so
that ``$ref: "defs.schema.json#/$defs/..."`` references inside the message,
spec, validate, and error schemas resolve correctly.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

_SPEC_SCHEMAS_DIR = Path(__file__).resolve().parents[2] / "spec" / "v1" / "schemas"


@lru_cache(maxsize=1)
def _registry() -> Registry:
    """Build a referencing.Registry covering every *.schema.json in spec/v1/schemas/."""
    registry: Registry = Registry()
    for path in sorted(_SPEC_SCHEMAS_DIR.glob("*.schema.json")):
        schema = json.loads(path.read_text(encoding="utf-8"))
        # Register both by the schema's canonical $id and by its bare filename
        # so $ref strings like "defs.schema.json#/$defs/Locale" resolve.
        resource = Resource(contents=schema, specification=DRAFT202012)
        if "$id" in schema:
            registry = registry.with_resource(uri=schema["$id"], resource=resource)
        registry = registry.with_resource(uri=path.name, resource=resource)
    return registry


@lru_cache(maxsize=16)
def load_schema(name: str) -> Draft202012Validator:
    """Return a validator for the named schema (e.g. ``"spec.schema.json"``)."""
    path = _SPEC_SCHEMAS_DIR / name
    schema = json.loads(path.read_text(encoding="utf-8"))
    return Draft202012Validator(schema, registry=_registry())


def assert_valid(schema_name: str, instance: object) -> None:
    """Validate ``instance`` against the named schema; raise AssertionError with detail."""
    validator = load_schema(schema_name)
    errors = sorted(validator.iter_errors(instance), key=lambda e: list(e.absolute_path))
    if errors:
        bullets = "\n".join(f"  - {list(err.absolute_path)}: {err.message}" for err in errors)
        raise AssertionError(f"{schema_name} validation failed:\n{bullets}")
