"""Unit tests for the numeric-tolerance diff engine (no Docker required)."""

from __future__ import annotations

import json

import pytest

from .tolerance import (
    MISSING,
    DiffEntry,
    Tolerance,
    assert_within_tolerance,
    numeric_diff,
)


def _by_pointer(entries: list[DiffEntry]) -> dict[str, DiffEntry]:
    return {e.pointer: e for e in entries}


def test_numeric_leaf_within_abs_tolerance_passes() -> None:
    """
    GIVEN an expected numeric leaf with abs tolerance 0.01
    WHEN the actual differs by less than 0.01
    THEN the entry passes with abs_delta computed
    """
    entries = numeric_diff(
        actual={"x": 3421847.318},
        expected={"x": 3421847.32},
        default=Tolerance(abs=0.01),
    )
    entry = _by_pointer(entries)["/x"]
    assert entry.passed is True
    assert entry.abs_delta == pytest.approx(0.002, abs=1e-6)


def test_numeric_leaf_outside_abs_tolerance_fails() -> None:
    """
    GIVEN an expected numeric leaf with abs tolerance 0.01
    WHEN the actual differs by 0.5 (outside tolerance)
    THEN the entry fails with abs_delta=0.5
    """
    entries = numeric_diff(
        actual={"x": 100.5},
        expected={"x": 100.0},
        default=Tolerance(abs=0.01),
    )
    entry = _by_pointer(entries)["/x"]
    assert entry.passed is False
    assert entry.abs_delta == pytest.approx(0.5)


def test_per_leaf_rel_override_supersedes_default_abs() -> None:
    """
    GIVEN default abs=0.01 and per-leaf override rel=0.001 at "/data/irr"
    WHEN actual differs by ~0.1% of expected
    THEN the rel branch is used and the leaf passes
    """
    entries = numeric_diff(
        actual={"data": {"irr": 0.08128}},
        expected={"data": {"irr": 0.0812}},
        default=Tolerance(abs=0.01),
        overrides={"/data/irr": Tolerance(rel=0.001)},
    )
    entry = _by_pointer(entries)["/data/irr"]
    assert entry.passed is True
    assert entry.tolerance_used == Tolerance(rel=0.001)


def test_none_in_expected_requires_none_in_actual() -> None:
    """
    GIVEN an expected leaf of None
    WHEN actual is a number (0.0)
    THEN the leaf fails (None-match requires exact None)
    """
    entries = numeric_diff(
        actual={"irr": 0.0},
        expected={"irr": None},
        default=Tolerance(abs=0.01),
    )
    entry = _by_pointer(entries)["/irr"]
    assert entry.passed is False


def test_none_matches_none() -> None:
    """
    GIVEN an expected leaf of None
    WHEN actual is also None
    THEN the leaf passes
    """
    entries = numeric_diff(
        actual={"irr": None},
        expected={"irr": None},
        default=Tolerance(abs=0.01),
    )
    entry = _by_pointer(entries)["/irr"]
    assert entry.passed is True


def test_bool_requires_exact_match() -> None:
    """
    GIVEN an expected boolean True
    WHEN actual is False
    THEN the leaf fails (tolerance does not apply to booleans)
    """
    entries = numeric_diff(
        actual={"ok": False},
        expected={"ok": True},
        default=Tolerance(abs=1.0),
    )
    entry = _by_pointer(entries)["/ok"]
    assert entry.passed is False


def test_string_requires_exact_match() -> None:
    """
    GIVEN an expected string "Plaza"
    WHEN actual is "Plaza " (extra trailing space)
    THEN the leaf fails
    """
    entries = numeric_diff(
        actual={"name": "Plaza "},
        expected={"name": "Plaza"},
        default=Tolerance(abs=1.0),
    )
    entry = _by_pointer(entries)["/name"]
    assert entry.passed is False


def test_missing_key_in_actual_reported_as_missing() -> None:
    """
    GIVEN an expected key absent from actual
    WHEN the harness diffs the trees
    THEN the entry at the missing pointer has actual=MISSING and fails
    """
    entries = numeric_diff(
        actual={},
        expected={"npv": 100.0},
        default=Tolerance(abs=0.01),
    )
    entry = _by_pointer(entries)["/npv"]
    assert entry.actual is MISSING
    assert entry.passed is False


def test_extra_key_in_actual_silently_ignored() -> None:
    """
    GIVEN an actual dict with a key not present in expected
    WHEN the harness diffs the trees
    THEN no entry is produced for the extra key
    """
    entries = numeric_diff(
        actual={"npv": 100.0, "debug_info": "ok"},
        expected={"npv": 100.0},
        default=Tolerance(abs=0.01),
    )
    pointers = {e.pointer for e in entries}
    assert pointers == {"/npv"}


def test_array_length_mismatch_reported_at_parent_pointer() -> None:
    """
    GIVEN an expected array of length 5 and an actual array of length 4
    WHEN the harness diffs the trees
    THEN a single failure entry is reported at the parent pointer
      AND no per-element comparisons are attempted
    """
    entries = numeric_diff(
        actual={"cash_flows": [1, 2, 3, 4]},
        expected={"cash_flows": [1, 2, 3, 4, 5]},
        default=Tolerance(abs=0.01),
    )
    entry_map = _by_pointer(entries)
    assert "/cash_flows" in entry_map
    assert entry_map["/cash_flows"].passed is False
    # No per-index entries when length mismatches.
    assert "/cash_flows/0" not in entry_map


def test_nested_dict_walks_recursively() -> None:
    """
    GIVEN a nested expected dict
    WHEN the harness diffs the trees
    THEN each leaf appears at its full JSON pointer path
    """
    entries = numeric_diff(
        actual={"data": {"cash_flows": [{"year": 1, "dcf": 210000.0}]}},
        expected={"data": {"cash_flows": [{"year": 1, "dcf": 210000.0}]}},
        default=Tolerance(abs=0.01),
    )
    pointers = {e.pointer for e in entries}
    assert "/data/cash_flows/0/year" in pointers
    assert "/data/cash_flows/0/dcf" in pointers


def test_zero_expected_falls_back_to_abs() -> None:
    """
    GIVEN an expected value of 0 with rel-only tolerance
    WHEN actual is 0.005
    THEN rel cannot apply (division by zero) and abs fallback is used
    """
    entries = numeric_diff(
        actual={"x": 0.005},
        expected={"x": 0.0},
        default=Tolerance(abs=0.01),
    )
    entry = _by_pointer(entries)["/x"]
    assert entry.passed is True
    assert entry.rel_delta is None


def test_assert_within_tolerance_raises_on_failure() -> None:
    """
    GIVEN a diff list containing one failed entry
    WHEN assert_within_tolerance is called
    THEN AssertionError is raised with a JSON-formatted message listing the failure
    """
    entries = numeric_diff(
        actual={"x": 100.5},
        expected={"x": 100.0},
        default=Tolerance(abs=0.01),
    )
    with pytest.raises(AssertionError) as exc:
        assert_within_tolerance(entries)
    msg = str(exc.value)
    assert "parity failure" in msg
    # Message should contain a JSON block with the pointer.
    payload = msg.split("\n", 1)[1]
    parsed = json.loads(payload)
    assert isinstance(parsed, list)
    assert parsed[0]["pointer"] == "/x"
    assert parsed[0]["abs_delta"] == pytest.approx(0.5)


def test_assert_within_tolerance_passes_when_all_pass() -> None:
    """
    GIVEN a diff list with no failures
    WHEN assert_within_tolerance is called
    THEN no exception is raised
    """
    entries = numeric_diff(
        actual={"x": 100.0},
        expected={"x": 100.0},
        default=Tolerance(abs=0.01),
    )
    assert_within_tolerance(entries)  # no raise


def test_pointer_tokens_with_slashes_are_escaped() -> None:
    """
    GIVEN a key containing '/' character
    WHEN the harness builds JSON pointers
    THEN the slash is escaped as '~1' per RFC 6901
    """
    entries = numeric_diff(
        actual={"a/b": 1.0},
        expected={"a/b": 1.0},
        default=Tolerance(abs=0.01),
    )
    pointers = {e.pointer for e in entries}
    assert "/a~1b" in pointers


def test_nan_in_actual_fails_loudly() -> None:
    """
    GIVEN an actual leaf that is NaN
    WHEN compared to a finite expected value
    THEN the leaf fails (NaN is never within tolerance)
    """
    nan = float("nan")
    entries = numeric_diff(
        actual={"x": nan},
        expected={"x": 1.0},
        default=Tolerance(abs=10.0),
    )
    entry = _by_pointer(entries)["/x"]
    assert entry.passed is False


def test_inf_actual_vs_inf_expected_fails() -> None:
    """
    GIVEN expected = +inf and actual = +inf
    WHEN compared
    THEN the leaf fails (inf - inf = NaN; non-finite values are never within tolerance)
    """
    inf = float("inf")
    entries = numeric_diff(
        actual={"x": inf},
        expected={"x": inf},
        default=Tolerance(abs=1.0),
    )
    entry = _by_pointer(entries)["/x"]
    assert entry.passed is False


def test_expected_zero_with_rel_only_tolerance_fails_loudly() -> None:
    """
    GIVEN expected = 0 and tolerance is rel-only (no abs)
    WHEN actual is 0.001
    THEN the leaf fails (rel cannot apply to expected=0; this is a manifest
      configuration error worth surfacing rather than silently passing)
    """
    entries = numeric_diff(
        actual={"x": 0.001},
        expected={"x": 0.0},
        default=Tolerance(rel=0.001),
    )
    entry = _by_pointer(entries)["/x"]
    assert entry.passed is False


def test_tolerance_with_both_none_raises() -> None:
    """
    GIVEN a Tolerance constructed with both abs=None and rel=None
    WHEN the constructor runs
    THEN ValueError is raised — the empty policy is invalid
    """
    with pytest.raises(ValueError):
        Tolerance()


def test_array_of_objects_uses_index_in_pointer() -> None:
    """
    GIVEN an expected list of objects
    WHEN one element has a failing leaf
    THEN the pointer includes the array index
    """
    entries = numeric_diff(
        actual={"items": [{"v": 1.0}, {"v": 99.0}]},
        expected={"items": [{"v": 1.0}, {"v": 2.0}]},
        default=Tolerance(abs=0.01),
    )
    entry_map = _by_pointer(entries)
    assert entry_map["/items/0/v"].passed is True
    assert entry_map["/items/1/v"].passed is False
    assert entry_map["/items/1/v"].abs_delta == pytest.approx(97.0)
