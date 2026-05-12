"""Conformance manifest loader.

Reads a per-model ``conformance.yaml`` file, validates it against
``conformance.schema.json``, resolves ``$input_file`` references relative to
the manifest's directory, and returns a list of :class:`ParityCase` records
ready for pytest parametrization.

Pure module: no Docker, no pytest fixtures, no protocol container — importable
and unit-testable on its own.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from .tolerance import Tolerance


_SCHEMA_PATH = Path(__file__).resolve().parent / "conformance.schema.json"
_SUPPORTED_VERSION = "1"


class ManifestError(Exception):
    """Raised when a manifest fails to load (missing file, invalid YAML, schema
    violation, unknown version, or unresolvable ``$input_file`` reference). The
    message names the offending JSON pointer when produced from a schema error.
    """


@dataclass(frozen=True)
class ParityCase:
    """One parity case parsed from the manifest.

    ``input`` is the materialized JSON-ready dict (after ``$input_file``
    resolution). ``expected`` is the partial expected output tree.
    ``default_tolerance`` is inherited from the manifest top level;
    ``overrides`` is the per-leaf override map keyed by JSON pointer.
    """

    id: str
    description: str
    command: str
    input: dict[str, Any]
    expected: dict[str, Any]
    default_tolerance: Tolerance
    overrides: dict[str, Tolerance]


@lru_cache(maxsize=1)
def _schema_validator() -> Draft202012Validator:
    schema = json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))
    return Draft202012Validator(schema)


def load_manifest(path: Path) -> list[ParityCase]:
    """Load a manifest from ``path`` and return the list of cases.

    Raises :class:`ManifestError` for any load-time problem: missing file,
    YAML parse error, schema violation, unsupported manifest version, missing
    or unreadable ``$input_file`` reference.
    """
    path = Path(path)
    if not path.is_file():
        raise ManifestError(f"manifest file not found: {path}")

    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ManifestError(f"YAML parse error in {path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ManifestError(f"manifest root must be a mapping (got {type(raw).__name__})")

    version = raw.get("version")
    if version != _SUPPORTED_VERSION:
        raise ManifestError(
            f"unsupported manifest version {version!r}; this harness supports {_SUPPORTED_VERSION!r}"
        )

    validator = _schema_validator()
    errors = sorted(validator.iter_errors(raw), key=lambda e: list(e.absolute_path))
    if errors:
        bullets = "\n".join(f"  - /{'/'.join(str(p) for p in err.absolute_path)}: {err.message}" for err in errors)
        raise ManifestError(f"manifest schema validation failed:\n{bullets}")

    default_tolerance = _parse_tolerance(raw["default_tolerance"])
    manifest_dir = path.parent

    cases: list[ParityCase] = []
    seen_ids: set[str] = set()
    for index, raw_case in enumerate(raw["cases"]):
        case = _parse_case(raw_case, manifest_dir, default_tolerance, index)
        if case.id in seen_ids:
            raise ManifestError(f"duplicate case id {case.id!r} (case index {index})")
        seen_ids.add(case.id)
        cases.append(case)
    return cases


def _parse_case(
    raw_case: dict[str, Any],
    manifest_dir: Path,
    default_tolerance: Tolerance,
    index: int,
) -> ParityCase:
    case_input = _resolve_input(raw_case["input"], manifest_dir, index)
    overrides_raw: dict[str, dict[str, float]] = raw_case.get("tolerance", {}) or {}
    overrides: dict[str, Tolerance] = {
        pointer: _parse_tolerance(spec) for pointer, spec in overrides_raw.items()
    }
    return ParityCase(
        id=raw_case["id"],
        description=raw_case.get("description", ""),
        command=raw_case["command"],
        input=case_input,
        expected=raw_case["expected"],
        default_tolerance=default_tolerance,
        overrides=overrides,
    )


def _resolve_input(raw_input: dict[str, Any], manifest_dir: Path, index: int) -> dict[str, Any]:
    # Schema's `oneOf` enforces that `$input_file` is the only key in this
    # branch; the Python check is defensive belt-and-braces.
    if "$input_file" in raw_input:
        rel = raw_input["$input_file"]
        manifest_root = manifest_dir.resolve()
        ref_path = (manifest_root / rel).resolve()
        # Reject path-traversal: the resolved file must live inside the manifest
        # directory tree. This matters for public-ready / open-source use, where
        # third-party-authored manifests should not be able to read arbitrary
        # files on the CI runner.
        try:
            ref_path.relative_to(manifest_root)
        except ValueError as exc:
            raise ManifestError(
                f"case index {index}: $input_file path {rel!r} escapes the manifest "
                f"directory ({manifest_root}); only paths within the manifest tree are allowed"
            ) from exc
        if not ref_path.is_file():
            raise ManifestError(
                f"case index {index}: $input_file references missing file {ref_path}"
            )
        try:
            return json.loads(ref_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ManifestError(
                f"case index {index}: $input_file {ref_path} is not valid JSON: {exc}"
            ) from exc
    return raw_input


def _parse_tolerance(raw: dict[str, Any]) -> Tolerance:
    return Tolerance(abs=raw.get("abs"), rel=raw.get("rel"))
