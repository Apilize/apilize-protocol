"""Conformance tests for the `export` command (file output)."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import pytest

from .schemas import assert_valid

_FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _load(name: str) -> dict:
    return json.loads((_FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture
def host_tmpdir():  # noqa: ANN201 — pytest fixture
    """Provide a host directory mounted into the container at /export."""
    with tempfile.TemporaryDirectory() as td:
        # Make the directory world-writable so a non-root container user can
        # write to it on systems with strict umasks.
        os.chmod(td, 0o777)
        yield Path(td)


def test_export_json_writes_parseable_file(run_command, host_tmpdir: Path) -> None:
    """
    GIVEN a known-valid input
    WHEN the `export` command is invoked with format=json and a host-mounted
      output path
    THEN the file at outputPath exists, is parseable as JSON, and has the
      same NPV/IRR/terminal_value/cash_flows shape produced by run
      AND the response validates against export.schema.json
      AND response.byteSize matches the actual file size on disk
      AND the process exits with code 0
    """
    container_out = "/export/result.json"
    host_out = host_tmpdir / "result.json"
    result = run_command(
        {
            "type": "export",
            "input": _load("valid_input.json"),
            "outputPath": container_out,
            "format": "json",
        },
        mounts={str(host_tmpdir): "/export"},
    )
    assert result.exit_code == 0
    response = result.last_stdout()
    assert_valid("export.schema.json", response)
    assert host_out.is_file(), f"expected output file at {host_out}"
    assert response["byteSize"] == host_out.stat().st_size

    payload = json.loads(host_out.read_text(encoding="utf-8"))
    assert {"npv", "irr", "terminal_value", "cash_flows"} <= payload.keys()


def test_export_xlsx_writes_workbook_with_formulas(run_command, host_tmpdir: Path) -> None:
    """
    GIVEN a known-valid input
    WHEN the `export` command is invoked with format=xlsx and a host-mounted
      output path
    THEN the file at outputPath is a valid xlsx workbook containing an Inputs
      sheet and a DCF sheet
      AND at least one DCF-sheet cell contains a formula string starting with `=`
      AND the workbook contains an NPV cell whose formula references the NPV()
      Excel function
      AND the process exits with code 0
    """
    from openpyxl import load_workbook

    container_out = "/export/report.xlsx"
    host_out = host_tmpdir / "report.xlsx"
    result = run_command(
        {
            "type": "export",
            "input": _load("valid_input.json"),
            "outputPath": container_out,
            "format": "xlsx",
        },
        mounts={str(host_tmpdir): "/export"},
    )
    assert result.exit_code == 0
    response = result.last_stdout()
    assert_valid("export.schema.json", response)
    assert host_out.is_file()

    wb = load_workbook(host_out)
    assert "Inputs" in wb.sheetnames
    assert "DCF" in wb.sheetnames

    dcf = wb["DCF"]
    formulas = [
        c.value
        for row in dcf.iter_rows()
        for c in row
        if isinstance(c.value, str) and c.value.startswith("=")
    ]
    assert formulas, "DCF sheet contains no formula strings"
    assert any("NPV(" in f for f in formulas), "no NPV( formula found on DCF sheet"


def test_export_unknown_format_exits_three(run_command, host_tmpdir: Path) -> None:
    """
    GIVEN a known-valid input
    WHEN the `export` command is invoked with format=pdf (not supported)
    THEN the process exits with code 3
      AND STDERR contains a structured error validating against error.schema.json
    """
    result = run_command(
        {
            "type": "export",
            "input": _load("valid_input.json"),
            "outputPath": "/export/x.pdf",
            "format": "pdf",
        },
        mounts={str(host_tmpdir): "/export"},
    )
    assert result.exit_code == 3
    err = json.loads(result.stderr.strip().splitlines()[-1])
    assert_valid("error.schema.json", err)
