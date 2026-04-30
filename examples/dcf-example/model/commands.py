"""Command handlers and dispatch registry.

One function per protocol command, returning a plain ``dict`` (or, for
``run``, a generator yielding JSON-serializable progress + result lines). The
``REGISTRY`` dict at the bottom of the module is the single dispatch table —
adding a seventh command is a one-line change visible to any reader.

Handlers raise ``UnsupportedLocaleError`` or ``UnsupportedFormatError`` to
signal protocol-level input errors. The ``__main__`` entry point catches them
and converts to exit code 3 with a structured stderr error.
"""

from __future__ import annotations

from collections.abc import Generator, Iterable
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from . import validate as validate_module
from .dcf import (
    Assumptions,
    PropertyInput,
    Unit,
    compute,
)

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


class UnsupportedLocaleError(Exception):
    """Raised by handle_i18n when the requested locale has no translation file."""


class UnsupportedFormatError(Exception):
    """Raised by handle_export when the requested format is not supported."""


class RunValidationError(Exception):
    """Raised by handle_run when the input fails JSON Schema validation.

    Carries the same response payload that the ``validate`` command would have
    produced; the entry point emits it on STDOUT and exits with code 1.
    """

    def __init__(self, response: dict[str, Any]) -> None:
        super().__init__("input failed validation")
        self.response = response


@lru_cache(maxsize=1)
def _spec_yaml() -> dict[str, Any]:
    return yaml.safe_load((_DATA_DIR / "spec.yaml").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _ui_yaml() -> dict[str, Any]:
    return yaml.safe_load((_DATA_DIR / "ui.yaml").read_text(encoding="utf-8"))


@lru_cache(maxsize=8)
def _i18n_yaml(locale: str) -> dict[str, Any]:
    path = _DATA_DIR / "i18n" / f"{locale}.yaml"
    if not path.is_file():
        raise UnsupportedLocaleError(locale)
    return yaml.safe_load(path.read_text(encoding="utf-8"))


# --- Handlers --------------------------------------------------------------


def handle_spec(_msg: dict[str, Any]) -> dict[str, Any]:
    return _spec_yaml()


def handle_ui(_msg: dict[str, Any]) -> dict[str, Any]:
    return _ui_yaml()


def handle_i18n(msg: dict[str, Any]) -> dict[str, Any]:
    locale = msg.get("locale")
    if not isinstance(locale, str):
        raise UnsupportedLocaleError(locale)
    return _i18n_yaml(locale)


def handle_validate(msg: dict[str, Any]) -> dict[str, Any]:
    return validate_module.validate(msg.get("input"))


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
    return PropertyInput(
        property_name=payload["property_name"],
        units=units,
        assumptions=Assumptions(
            holding_period_years=int(a["holding_period_years"]),
            discount_rate=float(a["discount_rate"]),
            op_ex_ratio=float(a["op_ex_ratio"]),
            exit_cap_rate=float(a["exit_cap_rate"]),
        ),
    )


def _result_dict(prop: PropertyInput) -> dict[str, Any]:
    res = compute(prop)
    return {
        "npv": res.npv,
        "irr": res.irr,
        "terminal_value": res.terminal_value,
        "cash_flows": [asdict(cf) for cf in res.cash_flows],
    }


def handle_run(msg: dict[str, Any]) -> Generator[dict[str, Any], None, None]:
    """Streaming handler: yields progress lines + a final result line.

    Runs schema validation before the calculation; on failure raises
    :class:`RunValidationError` carrying the ValidateResponse-shaped payload.
    """
    payload = msg.get("input")
    validate_response = validate_module.validate(payload)
    if not validate_response["valid"]:
        raise RunValidationError(validate_response)

    yield {"type": "progress", "percent": 0, "message": "Loading input", "stage": "loading"}
    prop = _to_property_input(payload)

    yield {"type": "progress", "percent": 50, "message": "Computing DCF", "stage": "calculating"}
    data = _result_dict(prop)

    yield {"type": "progress", "percent": 95, "message": "Finalizing", "stage": "finalizing"}
    yield {"type": "result", "data": data}


def handle_export(msg: dict[str, Any]) -> dict[str, Any]:
    fmt = msg.get("format")
    output_path = msg.get("outputPath")
    payload = msg.get("input")
    if not isinstance(fmt, str) or not isinstance(output_path, str):
        raise UnsupportedFormatError(fmt)

    # Lazy import keeps openpyxl off the import path for non-export commands.
    from . import export_json, export_xlsx

    writers: dict[str, Any] = {
        "json": export_json.write,
        "xlsx": export_xlsx.write,
    }
    writer = writers.get(fmt)
    if writer is None:
        raise UnsupportedFormatError(fmt)

    prop = _to_property_input(payload)
    byte_size = writer(prop, output_path)
    return {"format": fmt, "outputPath": output_path, "byteSize": byte_size}


# --- Dispatch registry -----------------------------------------------------

REGISTRY: dict[str, Any] = {
    "spec": handle_spec,
    "ui": handle_ui,
    "i18n": handle_i18n,
    "validate": handle_validate,
    "run": handle_run,
    "export": handle_export,
}


def dispatch(msg: dict[str, Any]) -> dict[str, Any] | Iterable[dict[str, Any]]:
    msg_type = msg.get("type")
    handler = REGISTRY.get(msg_type)
    if handler is None:
        raise KeyError(msg_type)
    return handler(msg)
