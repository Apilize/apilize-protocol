"""Numeric-tolerance diff engine for conformance parity tests.

Pure functions only: this module has no imports from Docker, pytest, or the
protocol container, and is unit-testable in isolation. It walks an `expected`
JSON tree depth-first and emits one :class:`DiffEntry` per leaf, then raises an
`AssertionError` carrying a JSON-pointer-keyed failure report when any leaf
exceeds its tolerance.

Semantics (see `conformance-suite` spec, "Numeric tolerance with per-leaf
overrides"):

* `None` in expected — leaf passes iff actual is `None`.
* `bool` / `str` in expected — exact equality required; tolerance does not apply.
* `int` / `float` in expected — leaf passes iff
  `abs(actual - expected) <= eps.abs` (or, when `eps.rel` is set and expected
  is non-zero, `abs(actual - expected) / abs(expected) <= eps.rel`).
  When both `abs` and `rel` are set, `rel` is preferred.
* `dict` / `list` in expected — recurse; arrays zip by index.
* missing key in actual — failure with `actual = MISSING`.
* extra key in actual — silently ignored (partial-expected semantics).
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import Any


# Sentinel object representing "key missing from actual at this pointer". It is
# distinct from ``None`` which is a legitimate expected value.
class _Missing:
    def __repr__(self) -> str:
        return "<MISSING>"


MISSING = _Missing()


@dataclass(frozen=True)
class Tolerance:
    """Tolerance policy for a single leaf or for the manifest default.

    When ``rel`` is set and the expected value is non-zero, the relative branch
    is preferred. When ``rel`` is ``None`` or expected is zero, only ``abs`` is
    applied. Both ``None`` (the empty policy) is rejected by ``__post_init__``
    so instances always have at least one of the two set — relying on schema
    validation alone is fragile because ``Tolerance`` is part of the module's
    public API and may be constructed programmatically.
    """

    abs: float | None = None
    rel: float | None = None

    def __post_init__(self) -> None:
        if self.abs is None and self.rel is None:
            raise ValueError(
                "Tolerance requires at least one of `abs` or `rel` to be set"
            )


@dataclass(frozen=True)
class DiffEntry:
    """One comparison result against the expected tree, keyed by JSON pointer.

    ``actual`` is ``MISSING`` when the key was absent from the actual value;
    ``rel_delta`` is ``None`` when expected is zero (or when the leaf is not
    numeric).
    """

    pointer: str
    expected: Any
    actual: Any
    abs_delta: float | None
    rel_delta: float | None
    tolerance_used: Tolerance | None
    passed: bool

    def to_report(self) -> dict[str, Any]:
        return {
            "pointer": self.pointer,
            "expected": _report_value(self.expected),
            "actual": _report_value(self.actual),
            "abs_delta": self.abs_delta,
            "rel_delta": self.rel_delta,
            "tolerance_used": (
                None
                if self.tolerance_used is None
                else {"abs": self.tolerance_used.abs, "rel": self.tolerance_used.rel}
            ),
        }


def _report_value(value: Any) -> Any:
    if value is MISSING:
        return "<MISSING>"
    return value


def numeric_diff(
    actual: Any,
    expected: Any,
    default: Tolerance,
    overrides: dict[str, Tolerance] | None = None,
) -> list[DiffEntry]:
    """Recursively diff ``actual`` against ``expected``, returning per-leaf entries.

    The walk is keyed by JSON Pointer (RFC 6901). Per-leaf overrides keyed by
    full pointer take precedence over the manifest default.
    """
    overrides = overrides or {}
    entries: list[DiffEntry] = []
    _walk(actual, expected, "", default, overrides, entries)
    return entries


def _walk(
    actual: Any,
    expected: Any,
    pointer: str,
    default: Tolerance,
    overrides: dict[str, Tolerance],
    entries: list[DiffEntry],
) -> None:
    # MISSING propagates one level — when a parent dict has the key absent, we
    # record one entry at the missing pointer rather than recursing into a
    # phantom tree.
    if actual is MISSING:
        entries.append(
            DiffEntry(
                pointer=pointer,
                expected=expected,
                actual=MISSING,
                abs_delta=None,
                rel_delta=None,
                tolerance_used=None,
                passed=False,
            )
        )
        return

    if expected is None:
        entries.append(
            DiffEntry(
                pointer=pointer,
                expected=None,
                actual=actual,
                abs_delta=None,
                rel_delta=None,
                tolerance_used=None,
                passed=(actual is None),
            )
        )
        return

    if isinstance(expected, bool):
        # bool is a subclass of int — check first.
        entries.append(
            DiffEntry(
                pointer=pointer,
                expected=expected,
                actual=actual,
                abs_delta=None,
                rel_delta=None,
                tolerance_used=None,
                passed=(actual == expected and isinstance(actual, bool)),
            )
        )
        return

    if isinstance(expected, (int, float)):
        _walk_numeric(actual, expected, pointer, default, overrides, entries)
        return

    if isinstance(expected, str):
        entries.append(
            DiffEntry(
                pointer=pointer,
                expected=expected,
                actual=actual,
                abs_delta=None,
                rel_delta=None,
                tolerance_used=None,
                passed=(actual == expected),
            )
        )
        return

    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            entries.append(
                DiffEntry(
                    pointer=pointer,
                    expected=expected,
                    actual=actual,
                    abs_delta=None,
                    rel_delta=None,
                    tolerance_used=None,
                    passed=False,
                )
            )
            return
        for key, sub_expected in expected.items():
            sub_actual = actual.get(key, MISSING)
            _walk(
                sub_actual,
                sub_expected,
                f"{pointer}/{_escape_pointer_token(key)}",
                default,
                overrides,
                entries,
            )
        return

    if isinstance(expected, list):
        if not isinstance(actual, list):
            entries.append(
                DiffEntry(
                    pointer=pointer,
                    expected=expected,
                    actual=actual,
                    abs_delta=None,
                    rel_delta=None,
                    tolerance_used=None,
                    passed=False,
                )
            )
            return
        if len(actual) != len(expected):
            entries.append(
                DiffEntry(
                    pointer=pointer,
                    expected={"length": len(expected)},
                    actual={"length": len(actual)},
                    abs_delta=None,
                    rel_delta=None,
                    tolerance_used=None,
                    passed=False,
                )
            )
            return
        for index, (sub_actual, sub_expected) in enumerate(zip(actual, expected)):
            _walk(
                sub_actual,
                sub_expected,
                f"{pointer}/{index}",
                default,
                overrides,
                entries,
            )
        return

    # Fallback for any other Python type (custom objects, etc.): exact equality.
    entries.append(
        DiffEntry(
            pointer=pointer,
            expected=expected,
            actual=actual,
            abs_delta=None,
            rel_delta=None,
            tolerance_used=None,
            passed=(actual == expected),
        )
    )


def _walk_numeric(
    actual: Any,
    expected: int | float,
    pointer: str,
    default: Tolerance,
    overrides: dict[str, Tolerance],
    entries: list[DiffEntry],
) -> None:
    eps = overrides.get(pointer, default)

    if not isinstance(actual, (int, float)) or isinstance(actual, bool):
        entries.append(
            DiffEntry(
                pointer=pointer,
                expected=expected,
                actual=actual,
                abs_delta=None,
                rel_delta=None,
                tolerance_used=eps,
                passed=False,
            )
        )
        return

    # NaN/Inf are never within tolerance — even Inf vs Inf (Inf - Inf = NaN).
    # Financial models should not produce non-finite outputs; treat as failure
    # with a clear pointer in the report rather than letting `NaN <= eps` (always
    # False) propagate silently.
    if not math.isfinite(float(actual)) or not math.isfinite(float(expected)):
        entries.append(
            DiffEntry(
                pointer=pointer,
                expected=expected,
                actual=actual,
                abs_delta=None,
                rel_delta=None,
                tolerance_used=eps,
                passed=False,
            )
        )
        return

    abs_delta = abs(float(actual) - float(expected))
    rel_delta: float | None
    if expected != 0:
        rel_delta = abs_delta / abs(float(expected))
    else:
        rel_delta = None

    # When `rel` is set and the relative delta is computable, prefer it (more
    # sensitive). When `expected == 0` and only `rel` is set in the policy,
    # fall through to `abs` if present; otherwise the leaf can never pass and
    # the Tolerance.__post_init__ guard ensures at least one branch fires.
    if eps.rel is not None and rel_delta is not None:
        passed = rel_delta <= eps.rel
    elif eps.abs is not None:
        passed = abs_delta <= eps.abs
    elif eps.rel is not None:
        # rel-only policy and expected == 0: rel cannot apply. Fail loudly
        # rather than silently fall through — this is a configuration error
        # (the manifest author should add an `abs` to handle zero-crossing
        # leaves).
        passed = False
    else:
        # Unreachable: Tolerance.__post_init__ rejects both-None.
        passed = math.isclose(float(actual), float(expected))

    entries.append(
        DiffEntry(
            pointer=pointer,
            expected=expected,
            actual=actual,
            abs_delta=abs_delta,
            rel_delta=rel_delta,
            tolerance_used=eps,
            passed=passed,
        )
    )


def _escape_pointer_token(token: str) -> str:
    """RFC 6901 escape: '~' -> '~0', '/' -> '~1'."""
    return token.replace("~", "~0").replace("/", "~1")


def assert_within_tolerance(entries: list[DiffEntry]) -> None:
    """Raise AssertionError with a JSON-pointer failure report if any leaf failed."""
    failures = [e for e in entries if not e.passed]
    if not failures:
        return
    report = [entry.to_report() for entry in failures]
    raise AssertionError(
        f"{len(failures)} parity failure(s):\n{json.dumps(report, indent=2, default=str)}"
    )
