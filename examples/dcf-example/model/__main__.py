"""Entry point for the DCF example container.

Reads exactly one JSON message from STDIN, dispatches via :mod:`commands`,
writes the response to STDOUT, and exits with the protocol-defined exit code.
For the streaming ``run`` command the response is JSON Lines (zero or more
progress lines followed by exactly one result line). Errors are written to
STDERR as a single JSON object conforming to ``error.schema.json``.

Exit codes (per ``apilize-protocol/spec/v1/protocol.yaml``):
  0 — success
  1 — validate failed (validate command, or run with invalid input)
  2 — runtime error during model execution
  3 — input error (unknown command, malformed message, unsupported locale,
      unsupported export format)
"""

from __future__ import annotations

import json
import sys
import traceback
from typing import Any

from .commands import (
    InputValidationError,
    MissingFieldError,
    UnsupportedFormatError,
    UnsupportedLocaleError,
    dispatch,
)


def _emit_error(code: str, message: str, details: dict[str, Any] | None = None) -> None:
    payload: dict[str, Any] = {"code": code, "message": message}
    if details:
        payload["details"] = details
    sys.stderr.write(json.dumps(payload) + "\n")
    sys.stderr.flush()


def _emit_line(obj: Any) -> None:
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def main() -> int:
    raw = sys.stdin.read()
    try:
        msg = json.loads(raw)
    except json.JSONDecodeError as exc:
        _emit_error("INPUT_ERROR", "Could not parse STDIN as JSON.", {"reason": str(exc)})
        return 3

    if not isinstance(msg, dict) or not isinstance(msg.get("type"), str):
        _emit_error(
            "INPUT_ERROR",
            "Message must be a JSON object with a non-empty string 'type' field.",
        )
        return 3

    try:
        response = dispatch(msg)

        # Streaming response (run command): the generator runs validation
        # lazily on first iteration, so iteration MUST happen inside this
        # try-block for the exception handlers below to fire.
        if msg["type"] == "run":
            for line in response:  # type: ignore[union-attr]
                _emit_line(line)
            return 0

        _emit_line(response)
        # The validate command exits 1 when valid is false.
        if msg["type"] == "validate" and isinstance(response, dict) and response.get("valid") is False:
            return 1
        return 0

    except KeyError as exc:
        _emit_error(
            "UNKNOWN_COMMAND",
            f"Unknown command type: {exc.args[0]!r}",
            {"type": msg.get("type")},
        )
        return 3
    except UnsupportedLocaleError as exc:
        _emit_error(
            "UNSUPPORTED_LOCALE",
            f"Locale {exc.args[0]!r} is not supported by this model.",
            {"locale": exc.args[0]},
        )
        return 3
    except UnsupportedFormatError as exc:
        _emit_error(
            "UNSUPPORTED_FORMAT",
            f"Export format {exc.args[0]!r} is not supported by this model.",
            {"format": exc.args[0]},
        )
        return 3
    except MissingFieldError as exc:
        _emit_error(
            "INPUT_ERROR",
            f"Required field {exc.args[0]!r} is missing or has an invalid type.",
            {"field": exc.args[0]},
        )
        return 3
    except InputValidationError as exc:
        # validate-on-run / validate-on-export failure: emit the
        # ValidateResponse on stdout (so the platform can read structured
        # errors) and exit 1.
        _emit_line(exc.response)
        return 1
    except Exception as exc:  # noqa: BLE001 — top-level safety net
        _emit_error(
            "RUNTIME_ERROR",
            f"Unhandled exception during command execution: {exc}",
            {"traceback": traceback.format_exc()},
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
