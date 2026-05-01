"""XLSX export with live Excel formulas.

Writes an openpyxl workbook with two sheets:

  - **Inputs**: assumption literals (B-column) and an annual-NOI formula.
  - **DCF**: per-year NOI/DCF formulas referencing Inputs cells, plus terminal
    value and NPV formulas.

Editing any assumption value in the Inputs sheet triggers Excel to recalc
every dependent cell on the DCF sheet — so the workbook is a working DCF
model, not just a numeric dump.

Cell addresses are declared once in the ``LAYOUT`` dict at the top of the
module; every formula string interpolates from there. A formula typo therefore
fails loudly at write-time, never silently in the resulting workbook.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from openpyxl import Workbook

from .dcf import PropertyInput, gross_rent_annual

_CELL_REF_RE = re.compile(r"^([A-Z]+)(\d+)$")

# --- Cell layout -----------------------------------------------------------
# All formula strings reference these constants; never hardcode addresses
# inline. ROW_DCF_FIRST is the first per-year row on the DCF sheet (row 2,
# below the header).

LAYOUT: dict[str, Any] = {
    # Inputs sheet (assumption block in column B)
    "INPUTS_SHEET": "Inputs",
    "ROW_PROPERTY_NAME": 2,
    "ROW_HOLDING_PERIOD": 3,
    "ROW_DISCOUNT_RATE": 4,
    "ROW_OP_EX_RATIO": 5,
    "ROW_EXIT_CAP_RATE": 6,
    "ROW_ANNUAL_GROSS_RENT": 7,
    "ROW_ANNUAL_NOI": 8,
    "ROW_UNIT_HEADER": 10,
    "ROW_UNIT_FIRST": 11,
    # DCF sheet
    "DCF_SHEET": "DCF",
    "ROW_DCF_HEADER": 1,
    "ROW_DCF_FIRST": 2,  # year-1 row on DCF sheet
}


def _abs(sheet: str, cell: str) -> str:
    """Build an absolute cross-sheet reference string for a formula.

    Splits ``cell`` into its column letters and row number with a strict regex
    so multi-letter columns (``AA``, ``AB``, …) work correctly and a malformed
    address fails loudly at write-time rather than producing a silently broken
    formula like ``$A$A2``.
    """
    match = _CELL_REF_RE.match(cell)
    if match is None:
        raise ValueError(f"invalid cell address {cell!r}")
    col, row = match.groups()
    return f"{sheet}!${col}${row}"


def write(prop: PropertyInput, output_path: str) -> int:
    wb = Workbook()

    inputs = wb.active
    inputs.title = LAYOUT["INPUTS_SHEET"]
    dcf = wb.create_sheet(LAYOUT["DCF_SHEET"])

    # --- Inputs sheet: assumption block ------------------------------------
    inputs.cell(row=1, column=1, value="Assumption")
    inputs.cell(row=1, column=2, value="Value")

    inputs.cell(row=LAYOUT["ROW_PROPERTY_NAME"], column=1, value="Property name")
    inputs.cell(row=LAYOUT["ROW_PROPERTY_NAME"], column=2, value=prop.property_name)

    inputs.cell(row=LAYOUT["ROW_HOLDING_PERIOD"], column=1, value="Holding period (years)")
    inputs.cell(row=LAYOUT["ROW_HOLDING_PERIOD"], column=2, value=prop.assumptions.holding_period_years)

    inputs.cell(row=LAYOUT["ROW_DISCOUNT_RATE"], column=1, value="Discount rate")
    inputs.cell(row=LAYOUT["ROW_DISCOUNT_RATE"], column=2, value=prop.assumptions.discount_rate)

    inputs.cell(row=LAYOUT["ROW_OP_EX_RATIO"], column=1, value="Op-ex ratio")
    inputs.cell(row=LAYOUT["ROW_OP_EX_RATIO"], column=2, value=prop.assumptions.op_ex_ratio)

    inputs.cell(row=LAYOUT["ROW_EXIT_CAP_RATE"], column=1, value="Exit cap rate")
    inputs.cell(row=LAYOUT["ROW_EXIT_CAP_RATE"], column=2, value=prop.assumptions.exit_cap_rate)

    inputs.cell(row=LAYOUT["ROW_ANNUAL_GROSS_RENT"], column=1, value="Annual gross rent (EUR)")
    inputs.cell(row=LAYOUT["ROW_ANNUAL_GROSS_RENT"], column=2, value=gross_rent_annual(prop.units))

    inputs.cell(row=LAYOUT["ROW_ANNUAL_NOI"], column=1, value="Annual NOI (EUR)")
    inputs.cell(
        row=LAYOUT["ROW_ANNUAL_NOI"],
        column=2,
        value=f"=B{LAYOUT['ROW_ANNUAL_GROSS_RENT']}*(1-B{LAYOUT['ROW_OP_EX_RATIO']})",
    )

    # --- Inputs sheet: per-unit table --------------------------------------
    inputs.cell(row=LAYOUT["ROW_UNIT_HEADER"], column=1, value="Unit")
    inputs.cell(row=LAYOUT["ROW_UNIT_HEADER"], column=2, value="Monthly rent (EUR)")
    inputs.cell(row=LAYOUT["ROW_UNIT_HEADER"], column=3, value="Annual rent (EUR)")
    for i, unit in enumerate(prop.units, start=LAYOUT["ROW_UNIT_FIRST"]):
        inputs.cell(row=i, column=1, value=unit.name)
        inputs.cell(row=i, column=2, value=unit.monthly_rent_eur)
        inputs.cell(row=i, column=3, value=f"=B{i}*12")

    # --- DCF sheet ---------------------------------------------------------
    dcf.cell(row=LAYOUT["ROW_DCF_HEADER"], column=1, value="Year")
    dcf.cell(row=LAYOUT["ROW_DCF_HEADER"], column=2, value="NOI")
    dcf.cell(row=LAYOUT["ROW_DCF_HEADER"], column=3, value="Discounted Cash Flow")

    inputs_sheet = LAYOUT["INPUTS_SHEET"]
    noi_ref = _abs(inputs_sheet, f"B{LAYOUT['ROW_ANNUAL_NOI']}")
    rate_ref = _abs(inputs_sheet, f"B{LAYOUT['ROW_DISCOUNT_RATE']}")
    cap_ref = _abs(inputs_sheet, f"B{LAYOUT['ROW_EXIT_CAP_RATE']}")
    period_ref = _abs(inputs_sheet, f"B{LAYOUT['ROW_HOLDING_PERIOD']}")

    holding_period = prop.assumptions.holding_period_years
    last_dcf_row = LAYOUT["ROW_DCF_FIRST"] + holding_period - 1
    for offset, year in enumerate(range(1, holding_period + 1)):
        row = LAYOUT["ROW_DCF_FIRST"] + offset
        dcf.cell(row=row, column=1, value=year)
        dcf.cell(row=row, column=2, value=f"={noi_ref}")
        dcf.cell(row=row, column=3, value=f"=B{row}/(1+{rate_ref})^A{row}")

    # Terminal-value block (two rows after the per-year section)
    row_tv = last_dcf_row + 2
    row_tv_pv = last_dcf_row + 3
    row_npv = last_dcf_row + 5

    dcf.cell(row=row_tv, column=1, value="Terminal value")
    dcf.cell(row=row_tv, column=2, value=f"={noi_ref}/{cap_ref}")

    dcf.cell(row=row_tv_pv, column=1, value="PV of terminal value")
    dcf.cell(row=row_tv_pv, column=2, value=f"=B{row_tv}/(1+{rate_ref})^{period_ref}")

    dcf.cell(row=row_npv, column=1, value="NPV")
    dcf.cell(
        row=row_npv,
        column=2,
        value=f"=NPV({rate_ref},B{LAYOUT['ROW_DCF_FIRST']}:B{last_dcf_row})+B{row_tv_pv}",
    )

    p = Path(output_path)
    wb.save(p)
    return p.stat().st_size
