"""Conformance tests for the `run` command (JSONL streaming)."""

from __future__ import annotations

import json
from pathlib import Path

from .schemas import assert_valid

_FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _load(name: str) -> dict:
    return json.loads((_FIXTURES / name).read_text(encoding="utf-8"))


def test_run_streams_progress_then_result(run_command) -> None:
    """
    GIVEN a known-valid input
    WHEN the `run` command is invoked
    THEN STDOUT is JSONL with zero or more progress lines followed by exactly
      one final line of type "result"
      AND every progress line validates against run-progress.schema.json
      AND the final result line validates against run-result.schema.json
      AND the process exits with code 0
    """
    result = run_command({"type": "run", "input": _load("valid_input.json")})
    assert result.exit_code == 0
    lines = result.stdout_lines
    assert lines, "expected at least one stdout line for run"
    final = lines[-1]
    assert final["type"] == "result", f"final line must be type=result, got {final.get('type')!r}"
    assert_valid("run-result.schema.json", final)
    for line in lines[:-1]:
        assert line["type"] == "progress", f"non-final line must be progress, got {line.get('type')!r}"
        assert_valid("run-progress.schema.json", line)


def test_run_result_cash_flow_count_matches_holding_period(run_command) -> None:
    """
    GIVEN a known-valid input with holding_period_years = 5
    WHEN the `run` command is invoked
    THEN the result data contains exactly 5 cash-flow entries
      AND each cash flow has a year, NOI, and discounted-cash-flow value
    """
    payload = _load("valid_input.json")
    holding = payload["assumptions"]["holding_period_years"]
    result = run_command({"type": "run", "input": payload})
    final = result.stdout_lines[-1]
    cash_flows = final["data"]["cash_flows"]
    assert len(cash_flows) == holding
    for cf in cash_flows:
        assert {"year", "noi", "dcf"} <= cf.keys()


def test_run_invalid_input_exits_one(run_command) -> None:
    """
    GIVEN a known-invalid input missing required fields
    WHEN the `run` command is invoked
    THEN the process exits with code 1
      AND STDOUT contains a ValidateResponse with valid=false
    """
    result = run_command({"type": "run", "input": _load("invalid_input.json")})
    assert result.exit_code == 1
    response = result.last_stdout()
    assert_valid("validate.schema.json", response)
    assert response["valid"] is False
