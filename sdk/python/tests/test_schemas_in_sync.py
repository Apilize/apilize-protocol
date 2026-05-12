"""Verify that bundled SDK schemas are byte-identical to the canonical source.

This test runs only when the SDK source tree is alongside the canonical
``spec/v1/schemas/`` directory (i.e. inside the repo). When the SDK is
installed from PyPI in isolation, this test is skipped — the schemas in
the installed wheel are the resolved file contents, with no canonical
source to compare against.
"""

from __future__ import annotations

from importlib import resources
from pathlib import Path

import pytest


def _canonical_schemas_dir() -> Path | None:
    """Return path to canonical spec/v1/schemas/ if reachable from this test file."""
    # tests/ lives at sdk/python/tests/, so the canonical schemas are at
    # ../../../spec/v1/schemas/ relative to this file.
    candidate = Path(__file__).resolve().parents[3] / "spec" / "v1" / "schemas"
    return candidate if candidate.is_dir() else None


def test_bundled_schemas_match_canonical() -> None:
    """
    GIVEN the canonical spec/v1/schemas/ directory
    WHEN compared with the SDK's bundled apilize_protocol.schemas.v1 package data
    THEN every schema file is byte-identical between the two locations
    """
    canonical = _canonical_schemas_dir()
    if canonical is None:
        pytest.skip("canonical spec/v1/schemas/ not reachable — SDK is likely installed in isolation")

    bundled_root = resources.files("apilize_protocol.schemas.v1")
    canonical_files = {p.name: p.read_bytes() for p in canonical.glob("*.schema.json")}
    bundled_files = {
        e.name: e.read_bytes()
        for e in bundled_root.iterdir()
        if e.name.endswith(".schema.json")
    }

    assert set(canonical_files) == set(bundled_files), (
        f"file sets differ — canonical only: {set(canonical_files) - set(bundled_files)}, "
        f"bundled only: {set(bundled_files) - set(canonical_files)}"
    )
    for name in sorted(canonical_files):
        assert canonical_files[name] == bundled_files[name], f"contents differ for {name}"
