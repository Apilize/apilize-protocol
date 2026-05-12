"""DCF reference model — SDK-based handlers.

Built on top of :mod:`apilize_protocol`. The base class handles the
session loop, framing, JSON-Lines emission, exit codes, and the metadata
commands (``spec``/``ui``/``i18n``/``validate``). This file holds only
the DCF-specific calculation glue.
"""

from __future__ import annotations

from typing import Any

from apilize_protocol import Model
from apilize_protocol.exceptions import MissingFieldError

from .dcf import Assumptions, PropertyInput, Unit, compute, dcf_result_to_dict


def _to_property_input(payload: dict[str, Any]) -> PropertyInput:
    units = tuple(
        Unit(
            name=u["name"],
            monthly_rent_eur=float(u["monthly_rent_eur"]),
            area_sqm=float(u["area_sqm"]) if u.get("area_sqm") is not None else None,
        )
        for u in payload["units"]
    )
    a = payload["assumptions"]
    purchase_price = a.get("purchase_price_eur")
    return PropertyInput(
        property_name=payload["property_name"],
        units=units,
        assumptions=Assumptions(
            holding_period_years=int(a["holding_period_years"]),
            discount_rate=float(a["discount_rate"]),
            op_ex_ratio=float(a["op_ex_ratio"]),
            exit_cap_rate=float(a["exit_cap_rate"]),
            purchase_price_eur=float(purchase_price) if purchase_price is not None else None,
        ),
    )


class DCFModel(Model):
    """Property DCF reference model.

    The SDK auto-validates ``msg["input"]`` against ``spec.inputSchema``
    before invoking ``handle_run`` or ``handle_export``, so handler
    bodies are free to assume the input is well-formed.
    """

    def handle_run(self, msg):
        yield {"type": "progress", "percent": 0, "message": "Loading input", "stage": "loading"}
        prop = _to_property_input(msg["input"])

        yield {"type": "progress", "percent": 50, "message": "Computing DCF", "stage": "calculating"}
        data = dcf_result_to_dict(compute(prop))

        yield {"type": "progress", "percent": 95, "message": "Finalizing", "stage": "finalizing"}
        yield {"type": "result", "data": data}

    def handle_export(self, msg):
        output_path = msg.get("outputPath")
        if not isinstance(output_path, str) or not output_path:
            raise MissingFieldError("outputPath")

        fmt = msg["format"]  # already validated by SDK against supportedExportFormats

        # Lazy import keeps openpyxl off the import path for non-export commands.
        from . import export_json, export_xlsx

        writers = {"json": export_json.write, "xlsx": export_xlsx.write}
        writer = writers[fmt]
        prop = _to_property_input(msg["input"])
        byte_size = writer(prop, output_path)
        return {"format": fmt, "outputPath": output_path, "byteSize": byte_size}
