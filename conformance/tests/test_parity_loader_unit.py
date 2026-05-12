"""Unit tests for the conformance-manifest loader (no Docker required)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from .parity import ManifestError, ParityCase, load_manifest
from .tolerance import Tolerance


def _write_manifest(tmp_path: Path, body: str, name: str = "conformance.yaml") -> Path:
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    return path


def test_valid_manifest_loads(tmp_path: Path) -> None:
    """
    GIVEN a manifest conforming to conformance.schema.json
    WHEN load_manifest is called
    THEN a list of ParityCase records is returned
    """
    path = _write_manifest(
        tmp_path,
        """
version: "1"
default_tolerance: {abs: 0.01}
cases:
  - id: case_a
    description: "Simple case"
    command: run
    input: {x: 1}
    expected: {y: 2.0}
""",
    )
    cases = load_manifest(path)
    assert len(cases) == 1
    assert cases[0].id == "case_a"
    assert cases[0].command == "run"
    assert cases[0].input == {"x": 1}
    assert cases[0].expected == {"y": 2.0}
    assert cases[0].default_tolerance == Tolerance(abs=0.01)
    assert cases[0].overrides == {}


def test_missing_version_rejected(tmp_path: Path) -> None:
    """
    GIVEN a manifest without a version field
    WHEN load_manifest is called
    THEN ManifestError is raised mentioning the unsupported version
    """
    path = _write_manifest(
        tmp_path,
        """
default_tolerance: {abs: 0.01}
cases: []
""",
    )
    with pytest.raises(ManifestError) as exc:
        load_manifest(path)
    assert "unsupported manifest version" in str(exc.value)


def test_unknown_version_rejected(tmp_path: Path) -> None:
    """
    GIVEN a manifest with version "2"
    WHEN load_manifest is called
    THEN ManifestError is raised identifying the unsupported version
    """
    path = _write_manifest(
        tmp_path,
        """
version: "2"
default_tolerance: {abs: 0.01}
cases: []
""",
    )
    with pytest.raises(ManifestError) as exc:
        load_manifest(path)
    assert "'2'" in str(exc.value) or '"2"' in str(exc.value)


def test_missing_required_case_field_rejected(tmp_path: Path) -> None:
    """
    GIVEN a manifest whose case is missing the `input` field
    WHEN load_manifest is called
    THEN ManifestError is raised with a JSON pointer identifying the missing field
    """
    path = _write_manifest(
        tmp_path,
        """
version: "1"
default_tolerance: {abs: 0.01}
cases:
  - id: case_a
    command: run
    expected: {x: 1.0}
""",
    )
    with pytest.raises(ManifestError) as exc:
        load_manifest(path)
    assert "input" in str(exc.value)


def test_input_file_reference_resolved(tmp_path: Path) -> None:
    """
    GIVEN a manifest with `input: {$input_file: relative/path.json}`
    WHEN load_manifest is called
    THEN the file content is loaded and inlined into the case's input field
    """
    input_path = tmp_path / "fixtures" / "x.json"
    input_path.parent.mkdir()
    input_path.write_text(json.dumps({"hello": "world", "n": 42}), encoding="utf-8")
    path = _write_manifest(
        tmp_path,
        """
version: "1"
default_tolerance: {abs: 0.01}
cases:
  - id: case_a
    command: run
    input: {$input_file: fixtures/x.json}
    expected: {ok: true}
""",
    )
    cases = load_manifest(path)
    assert cases[0].input == {"hello": "world", "n": 42}


def test_input_file_missing_rejected(tmp_path: Path) -> None:
    """
    GIVEN a manifest with `input: {$input_file: nonexistent.json}`
    WHEN load_manifest is called
    THEN ManifestError is raised identifying the missing file
    """
    path = _write_manifest(
        tmp_path,
        """
version: "1"
default_tolerance: {abs: 0.01}
cases:
  - id: case_a
    command: run
    input: {$input_file: nonexistent.json}
    expected: {ok: true}
""",
    )
    with pytest.raises(ManifestError) as exc:
        load_manifest(path)
    assert "nonexistent.json" in str(exc.value)


def test_inline_input_passthrough(tmp_path: Path) -> None:
    """
    GIVEN a manifest with an inline JSON object as input
    WHEN load_manifest is called
    THEN the input dict is preserved verbatim
    """
    path = _write_manifest(
        tmp_path,
        """
version: "1"
default_tolerance: {abs: 0.01}
cases:
  - id: case_a
    command: run
    input:
      property_name: "Inline"
      units: [{name: "A", monthly_rent_eur: 1000}]
    expected: {ok: true}
""",
    )
    cases = load_manifest(path)
    assert cases[0].input == {
        "property_name": "Inline",
        "units": [{"name": "A", "monthly_rent_eur": 1000}],
    }


def test_unknown_command_rejected(tmp_path: Path) -> None:
    """
    GIVEN a manifest with command: "render" (not in supported enum)
    WHEN load_manifest is called
    THEN ManifestError is raised identifying the invalid command
    """
    path = _write_manifest(
        tmp_path,
        """
version: "1"
default_tolerance: {abs: 0.01}
cases:
  - id: case_a
    command: render
    input: {x: 1}
    expected: {ok: true}
""",
    )
    with pytest.raises(ManifestError) as exc:
        load_manifest(path)
    assert "render" in str(exc.value)


def test_duplicate_case_ids_rejected(tmp_path: Path) -> None:
    """
    GIVEN a manifest with two cases sharing the same id
    WHEN load_manifest is called
    THEN ManifestError is raised identifying the duplicate id
    """
    path = _write_manifest(
        tmp_path,
        """
version: "1"
default_tolerance: {abs: 0.01}
cases:
  - id: case_a
    command: run
    input: {x: 1}
    expected: {ok: true}
  - id: case_a
    command: run
    input: {x: 2}
    expected: {ok: true}
""",
    )
    with pytest.raises(ManifestError) as exc:
        load_manifest(path)
    assert "duplicate" in str(exc.value).lower()


def test_per_leaf_tolerance_override_parsed(tmp_path: Path) -> None:
    """
    GIVEN a case with a per-leaf tolerance override
    WHEN load_manifest is called
    THEN the override is parsed into the case's overrides map
    """
    path = _write_manifest(
        tmp_path,
        """
version: "1"
default_tolerance: {abs: 0.01}
cases:
  - id: case_a
    command: run
    input: {x: 1}
    expected: {y: 2.0}
    tolerance:
      "/y": {rel: 0.001}
""",
    )
    cases = load_manifest(path)
    assert cases[0].overrides == {"/y": Tolerance(rel=0.001)}


def test_missing_file_raises(tmp_path: Path) -> None:
    """
    GIVEN a manifest path that does not exist
    WHEN load_manifest is called
    THEN ManifestError is raised identifying the missing path
    """
    with pytest.raises(ManifestError) as exc:
        load_manifest(tmp_path / "nonexistent.yaml")
    assert "not found" in str(exc.value)


def test_missing_top_level_cases_field_rejected(tmp_path: Path) -> None:
    """
    GIVEN a manifest without the required top-level `cases` field
    WHEN load_manifest is called
    THEN ManifestError is raised mentioning `cases`
    """
    path = _write_manifest(
        tmp_path,
        """
version: "1"
default_tolerance: {abs: 0.01}
""",
    )
    with pytest.raises(ManifestError) as exc:
        load_manifest(path)
    assert "cases" in str(exc.value)


def test_input_file_path_traversal_rejected(tmp_path: Path) -> None:
    """
    GIVEN a manifest with `$input_file: ../../etc/passwd` (or similar)
    WHEN load_manifest is called
    THEN ManifestError is raised identifying the traversal attempt
      AND no file outside the manifest tree is read
    """
    path = _write_manifest(
        tmp_path,
        """
version: "1"
default_tolerance: {abs: 0.01}
cases:
  - id: case_a
    command: run
    input: {$input_file: ../outside.json}
    expected: {ok: true}
""",
    )
    with pytest.raises(ManifestError) as exc:
        load_manifest(path)
    assert "escape" in str(exc.value)


def test_tolerance_with_both_none_rejected() -> None:
    """
    GIVEN a Tolerance is constructed with both abs=None and rel=None
    WHEN __post_init__ runs
    THEN ValueError is raised — the empty policy is not a valid configuration
    """
    with pytest.raises(ValueError) as exc:
        Tolerance()
    assert "at least one" in str(exc.value)


def test_tolerance_with_unknown_key_in_yaml_silently_dropped(tmp_path: Path) -> None:
    """
    GIVEN a manifest with a typoed tolerance key (e.g. `absolute` instead of `abs`)
    WHEN load_manifest is called
    THEN ManifestError is raised via schema validation (additionalProperties: false)
      OR ValueError surfaces from __post_init__ — either way the developer error is loud
    """
    path = _write_manifest(
        tmp_path,
        """
version: "1"
default_tolerance: {absolute: 0.01}
cases:
  - id: case_a
    command: run
    input: {x: 1}
    expected: {ok: true}
""",
    )
    with pytest.raises((ManifestError, ValueError)):
        load_manifest(path)
