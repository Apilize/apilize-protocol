"""JSON export: serialize DCFResult to a file at outputPath."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .dcf import PropertyInput, compute


def write(prop: PropertyInput, output_path: str) -> int:
    """Run the DCF calc and write the result as JSON; return byte size on disk."""
    result = compute(prop)
    payload = {
        "npv": result.npv,
        "irr": result.irr,
        "terminal_value": result.terminal_value,
        "cash_flows": [asdict(cf) for cf in result.cash_flows],
    }
    p = Path(output_path)
    p.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return p.stat().st_size
