"""Parity tests parametrized over a ``conformance.yaml`` manifest.

Each parametrized invocation sends the case's ``command`` with the case's
``input`` on the shared session, captures the response, and asserts that the
actual output matches the declared ``expected`` within tolerance. Per the
manifest-loader contract, ``expected`` is partial — fields not declared are
ignored.

Discovery happens via the ``parity_cases`` fixture in ``conftest.py``: it
reads ``CONFORMANCE_YAML`` if set, otherwise the bundled fixture.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from .parity import ManifestError, ParityCase, load_manifest
from .tolerance import assert_within_tolerance, numeric_diff


def _collect_cases() -> list[ParityCase]:
    """Eagerly load cases at collection time so each becomes its own pytest id.

    Mirrors the resolution logic of the ``parity_cases`` fixture but runs at
    module import; this is what lets ``@pytest.mark.parametrize`` show
    one-id-per-case in the test output. The fixture exists too so other tests
    (or interactive use) can reuse the same logic.
    """
    env_path = os.environ.get("CONFORMANCE_YAML")
    if env_path:
        manifest_path = Path(env_path)
        if not manifest_path.is_file():
            pytest.fail(
                f"CONFORMANCE_YAML={env_path!r} but file does not exist; "
                "either unset the variable or point it at a real manifest"
            )
    else:
        manifest_path = (
            Path(__file__).resolve().parent
            / "fixtures"
            / "dcf_parity.conformance.yaml"
        )

    try:
        return load_manifest(manifest_path)
    except ManifestError as exc:
        pytest.fail(f"failed to load parity manifest {manifest_path}: {exc}")


_CASES = _collect_cases()

# Empty manifest must not produce a silently green CI run. Inject a single
# always-skipping placeholder so the test module reports something instead of
# vanishing from the report.
if _CASES:
    _PARAMETRIZE_CASES = _CASES
    _PARAMETRIZE_IDS = [c.id for c in _CASES]
else:
    _PARAMETRIZE_CASES = [None]
    _PARAMETRIZE_IDS = ["no-cases-declared"]


@pytest.mark.parametrize("case", _PARAMETRIZE_CASES, ids=_PARAMETRIZE_IDS)
def test_parity(session, case: ParityCase | None) -> None:
    """
    GIVEN a parity case declaring an input and a partial expected output
    WHEN the case's command is sent on the shared session
    THEN the actual response matches the expected tree within tolerance
      AND any leaf failure is reported with its JSON-pointer path
    """
    if case is None:
        pytest.skip("no parity cases declared in the active conformance manifest")

    streaming = case.command == "run"
    result = session.send({"type": case.command, "input": case.input}, streaming=streaming)
    actual = result.response

    diffs = numeric_diff(
        actual=actual,
        expected=case.expected,
        default=case.default_tolerance,
        overrides=case.overrides,
    )
    assert_within_tolerance(diffs)
