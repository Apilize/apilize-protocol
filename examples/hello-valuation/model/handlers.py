"""Hello-valuation: the minimal Apilize Protocol v1 model.

Demonstrates the SDK with a trivial calculation — sum of monthly rents
projected over the holding horizon. NOT a real-estate valuation model;
the math is intentionally placeholder so the file stays focused on the
SDK glue. The input/output schema mirrors the DCF example so that the
standard conformance fixtures (``valid_input.json``, ``invalid_input.json``)
apply unchanged.
"""

from __future__ import annotations

import json
from pathlib import Path

from apilize_protocol import Model


class HelloValuation(Model):
    """Sum-of-rents reference model on the SDK."""

    @staticmethod
    def _compute(inputs):
        """Pure calculation — shared by handle_run and handle_export."""
        years: int = inputs["assumptions"]["holding_period_years"]
        units = inputs["units"]
        annual = sum(u["monthly_rent_eur"] for u in units) * 12
        cash_flows = [{"year": y, "noi": annual, "dcf": annual} for y in range(1, years + 1)]
        return {
            "npv": float(annual * years),
            "irr": None,
            "terminal_value": float(annual),
            "cash_flows": cash_flows,
        }

    def handle_run(self, msg):
        yield {"type": "progress", "stage": "compute", "percent": 50}
        yield {"type": "result", "data": self._compute(msg["input"])}

    def handle_export(self, msg):
        out_path = Path(msg["outputPath"])
        out_path.write_text(json.dumps(self._compute(msg["input"]), indent=2))
        return {
            "format": msg["format"],
            "outputPath": str(out_path),
            "byteSize": out_path.stat().st_size,
        }
