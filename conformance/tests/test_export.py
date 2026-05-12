"""Conformance tests for the `export` command (file output)."""

from __future__ import annotations

import json
from pathlib import Path

from .conftest import CONTAINER_EXPORT_DIR, load_fixture
from .schemas import assert_valid


def test_export_json_writes_parseable_file(session, host_export_dir: Path) -> None:
    """
    GIVEN a known-valid input
    WHEN the `export` command is sent with format=json and a host-mounted
      output path
    THEN the file at outputPath exists and is parseable as JSON
      AND the response validates against export.schema.json
      AND response.byteSize matches the actual file size on disk
    """
    container_out = f"{CONTAINER_EXPORT_DIR}/result.json"
    host_out = host_export_dir / "result.json"
    response = session.send(
        {
            "type": "export",
            "input": load_fixture("valid_input.json"),
            "outputPath": container_out,
            "format": "json",
        }
    ).response
    assert_valid("export.schema.json", response)
    assert host_out.is_file(), f"expected output file at {host_out}"
    assert response["byteSize"] == host_out.stat().st_size

    payload = json.loads(host_out.read_text(encoding="utf-8"))
    assert {"npv", "irr", "terminal_value", "cash_flows"} <= payload.keys()


def test_export_xlsx_writes_workbook_with_formulas(session, host_export_dir: Path) -> None:
    """
    GIVEN a model that declares xlsx in supportedExportFormats AND a known-valid input
    WHEN the `export` command is sent with format=xlsx and a host-mounted output path
    THEN the file at outputPath is a valid xlsx workbook containing Inputs and DCF sheets
      AND at least one DCF-sheet cell contains a formula string starting with `=`
      AND the workbook contains an NPV cell whose formula references the NPV() Excel function

    Skipped when the model does not declare xlsx support — this test asserts
    DCF-example-specific worksheet structure (Inputs/DCF/NPV formula) that
    not every conformant model emits.
    """
    import pytest as _pytest
    from openpyxl import load_workbook

    spec_response = session.send({"type": "spec"}).response
    if "xlsx" not in (spec_response.get("supportedExportFormats") or []):
        _pytest.skip("model does not declare xlsx in supportedExportFormats")

    container_out = f"{CONTAINER_EXPORT_DIR}/report.xlsx"
    host_out = host_export_dir / "report.xlsx"
    response = session.send(
        {
            "type": "export",
            "input": load_fixture("valid_input.json"),
            "outputPath": container_out,
            "format": "xlsx",
        }
    ).response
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


def test_export_unknown_format_returns_per_message_error(session) -> None:
    """
    GIVEN a known-valid input
    WHEN the `export` command is sent with format=pdf (not supported)
    THEN the response is a per-message error envelope with type:"error",
      code:"UNSUPPORTED_FORMAT", and details.format:"pdf"
      AND the container does NOT exit
    """
    response = session.send(
        {
            "type": "export",
            "input": load_fixture("valid_input.json"),
            "outputPath": f"{CONTAINER_EXPORT_DIR}/unused.pdf",
            "format": "pdf",
        }
    ).response
    assert response.get("type") == "error"
    assert response["code"] == "UNSUPPORTED_FORMAT"
    assert response.get("details", {}).get("format") == "pdf"
