"""JSON export: serialize DCFResult to a file at outputPath."""

from __future__ import annotations

import json
from pathlib import Path

from .dcf import PropertyInput, compute, dcf_result_to_dict


def write(prop: PropertyInput, output_path: str) -> int:
    """Run the DCF calc and write the result as JSON; return byte size on disk.

    Uses :func:`model.dcf.dcf_result_to_dict` so the JSON shape stays in lock-step
    with the ``run`` command's result payload — they are the same serialization.
    """
    payload = dcf_result_to_dict(compute(prop))
    p = Path(output_path)
    p.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return p.stat().st_size
