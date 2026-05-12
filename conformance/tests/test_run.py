"""Conformance tests for the `run` command (JSONL streaming)."""

from __future__ import annotations

from .conftest import load_fixture
from .schemas import assert_valid


def test_run_streams_progress_then_result(session) -> None:
    """
    GIVEN a known-valid input
    WHEN the `run` command is sent (streaming response)
    THEN STDOUT yields zero or more progress lines followed by exactly one
      final line of type "result"
      AND every progress line validates against run-progress.schema.json
      AND the final result line validates against run-result.schema.json
    """
    result = session.send(
        {"type": "run", "input": load_fixture("valid_input.json")},
        streaming=True,
    )
    lines = result.stdout_lines
    assert lines, "expected at least one stdout line for run"
    final = lines[-1]
    assert final["type"] == "result", f"final line must be type=result, got {final.get('type')!r}"
    assert_valid("run-result.schema.json", final)
    for line in lines[:-1]:
        assert line["type"] == "progress", f"non-final line must be progress, got {line.get('type')!r}"
        assert_valid("run-progress.schema.json", line)


def test_run_result_cash_flow_count_matches_holding_period(session) -> None:
    """
    GIVEN a known-valid input with holding_period_years = 5
    WHEN the `run` command is sent (streaming)
    THEN the result data contains exactly 5 cash-flow entries
      AND each cash flow has a year, NOI, and discounted-cash-flow value
    """
    payload = load_fixture("valid_input.json")
    holding = payload["assumptions"]["holding_period_years"]
    result = session.send({"type": "run", "input": payload}, streaming=True)
    final = result.stdout_lines[-1]
    cash_flows = final["data"]["cash_flows"]
    assert len(cash_flows) == holding
    for cf in cash_flows:
        assert {"year", "noi", "dcf"} <= cf.keys()


def test_run_invalid_input_returns_validate_response(session) -> None:
    """
    GIVEN a known-invalid input missing required fields
    WHEN the `run` command is sent
    THEN the response is a SINGLE line conforming to validate.schema.json with
      valid:false (NOT a streaming progress/result response)
      AND the container does NOT exit
      AND a subsequent valid command on the same session is processed normally
    """
    # streaming=False because the server replies with a single validate
    # response, not a stream, when input fails schema validation.
    result = session.send(
        {"type": "run", "input": load_fixture("invalid_input.json")},
        streaming=False,
    )
    assert_valid("validate.schema.json", result.response)
    assert result.response["valid"] is False

    # Session continues.
    follow_up = session.send({"type": "spec"}).response
    assert "name" in follow_up, f"expected spec response with name field, got {follow_up!r}"
