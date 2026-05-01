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
    dcf_result_to_dict,
)

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


class UnsupportedLocaleError(Exception):
    """Raised by handle_i18n when the requested locale has no translation file."""


class UnsupportedFormatError(Exception):
    """Raised by handle_export when the requested format is not supported."""


class MissingFieldError(Exception):
    """Raised when a top-level message field is missing or has the wrong type.

    Distinct from KeyError on `dispatch` (which signals an unknown command);
    used inside handlers when a required parameter is absent or null.
    """


class InputValidationError(Exception):
    """Raised by handle_run / handle_export when the input fails JSON Schema validation.

    Carries the same response payload that the ``validate`` command would have
    produced; the entry point emits it on STDOUT and exits with code 1.
    """

    def __init__(self, response: dict[str, Any]) -> None:
        super().__init__("input failed validation")
        self.response = response


# Backwards-compat alias retained while older imports are migrated.
RunValidationError = InputValidationError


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


def _validate_or_raise(payload: Any) -> None:
    """Run schema validation; raise InputValidationError on failure.

    Shared by handle_run and handle_export so both protocol commands fail with
    a structured ValidateResponse rather than a runtime exception when the
    caller passes malformed input.
    """
    response = validate_module.validate(payload)
    if not response["valid"]:
        raise InputValidationError(response)


def handle_run(msg: dict[str, Any]) -> Generator[dict[str, Any], None, None]:
    """Streaming handler: yields progress lines + a final result line.

    Runs schema validation before the calculation; on failure raises
    :class:`InputValidationError` carrying the ValidateResponse-shaped payload.
    """
    payload = msg.get("input")
    _validate_or_raise(payload)

    yield {"type": "progress", "percent": 0, "message": "Loading input", "stage": "loading"}
    prop = _to_property_input(payload)

    yield {"type": "progress", "percent": 50, "message": "Computing DCF", "stage": "calculating"}
    data = dcf_result_to_dict(compute(prop))

    yield {"type": "progress", "percent": 95, "message": "Finalizing", "stage": "finalizing"}
    yield {"type": "result", "data": data}


def handle_export(msg: dict[str, Any]) -> dict[str, Any]:
    """Export the DCF result to a file at outputPath in the requested format.

    Like ``run``, validates ``input`` first and raises ``InputValidationError``
    on failure (entry point converts to exit 1 with structured stdout response).
    Distinguishes between unsupported format (raises ``UnsupportedFormatError``
    → exit 3 with code ``UNSUPPORTED_FORMAT``) and missing/malformed
    ``outputPath`` (raises ``MissingFieldError`` → exit 3 with code
    ``INPUT_ERROR``) so the platform can react differently to each.
    """
    fmt = msg.get("format")
    output_path = msg.get("outputPath")
    payload = msg.get("input")

    if not isinstance(fmt, str):
        raise UnsupportedFormatError(fmt)
    if not isinstance(output_path, str) or not output_path:
        raise MissingFieldError("outputPath")

    _validate_or_raise(payload)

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
