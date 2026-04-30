"""Entry point for the DCF example container — long-running session.

Reads JSON messages from STDIN one per newline-terminated line (JSONL),
dispatches each via :mod:`commands`, writes the response to STDOUT, and
loops until STDIN reaches EOF or SIGTERM is received. For the streaming
``run`` command the response is JSON Lines (zero or more progress lines
followed by exactly one result line); for all other commands the response
is exactly one line.

Per-message errors (unknown command, unsupported locale/format, validation
failure, handler exceptions) are reported as response payloads on STDOUT —
the session continues. Only session-fatal conditions terminate the process
with a non-zero exit code.

Exit codes (per ``openspec/specs/protocol-transport/spec.md``):
  0 — clean session termination (EOF on STDIN, or SIGTERM during idle)
  2 — fatal mid-session runtime error that bypassed per-message reporting
  3 — fatal session-init error (STDIN unreadable before any message)
"""

from __future__ import annotations

import json
import signal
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


# Mutable flag toggled by the SIGTERM handler. The session loop checks it
# between messages and exits cleanly with code 0 when set.
_shutdown_requested = False


def _on_sigterm(_signum: int, _frame: Any) -> None:
    global _shutdown_requested
    _shutdown_requested = True


def _emit_stderr_error(code: str, message: str, details: dict[str, Any] | None = None) -> None:
    """Write a session-fatal structured error to STDERR.

    Used only for conditions that terminate the process. Per-message errors
    use :func:`_emit_error_response` instead and stay on STDOUT.
    """
    payload: dict[str, Any] = {"code": code, "message": message}
    if details:
        payload["details"] = details
    sys.stderr.write(json.dumps(payload) + "\n")
    sys.stderr.flush()


def _emit_error_response(code: str, message: str, details: dict[str, Any] | None = None) -> None:
    """Write a per-message error response to STDOUT.

    Carries the ``type: "error"`` discriminator so an orchestrator can tell
    an error envelope apart from a successful command response. Conforms to
    ``error.schema.json`` plus the discriminator (which the schema does not
    constrain).
    """
    payload: dict[str, Any] = {"type": "error", "code": code, "message": message}
    if details:
        payload["details"] = details
    sys.stdout.write(json.dumps(payload) + "\n")
    sys.stdout.flush()


def _emit_line(obj: Any) -> None:
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def _process_message(msg: dict[str, Any]) -> None:
    """Dispatch one parsed JSON message; emit exactly one logical response.

    Catches every per-message-error exception class and converts to the
    matching STDOUT envelope. Re-raises only :class:`SystemExit` and other
    BaseException subclasses (and the catch-all ``Exception`` is converted
    to a per-message ``RUNTIME_ERROR`` rather than a session-fatal exit).
    """
    try:
        response = dispatch(msg)

        # Streaming response (run command): validation runs lazily on first
        # iteration of the generator, so iteration MUST happen inside this
        # try-block for the exception handlers below to fire.
        if msg["type"] == "run":
            for line in response:  # type: ignore[union-attr]
                _emit_line(line)
            return

        _emit_line(response)
        return

    except KeyError as exc:
        _emit_error_response(
            "UNKNOWN_COMMAND",
            f"Unknown command type: {exc.args[0]!r}",
            {"type": msg.get("type")},
        )
    except UnsupportedLocaleError as exc:
        _emit_error_response(
            "UNSUPPORTED_LOCALE",
            f"Locale {exc.args[0]!r} is not supported by this model.",
            {"locale": exc.args[0]},
        )
    except UnsupportedFormatError as exc:
        _emit_error_response(
            "UNSUPPORTED_FORMAT",
            f"Export format {exc.args[0]!r} is not supported by this model.",
            {"format": exc.args[0]},
        )
    except MissingFieldError as exc:
        _emit_error_response(
            "INPUT_ERROR",
            f"Required field {exc.args[0]!r} is missing or has an invalid type.",
            {"field": exc.args[0]},
        )
    except InputValidationError as exc:
        # validate-on-run / validate-on-export failure: the ValidateResponse
        # IS the protocol-defined response shape for this case (not an error
        # envelope). Emit it as the command's response and continue.
        _emit_line(exc.response)
    except Exception as exc:  # noqa: BLE001 — per-message safety net
        _emit_error_response(
            "RUNTIME_ERROR",
            f"Unhandled exception during command execution: {exc}",
            {"traceback": traceback.format_exc()},
        )


def main() -> int:
    signal.signal(signal.SIGTERM, _on_sigterm)

    # Session-init guard: if STDIN is not readable at all (e.g. closed before
    # we attached), exit 3 with a session-fatal stderr error rather than
    # silently completing with code 0.
    try:
        line_iter = iter(sys.stdin.readline, "")
    except Exception as exc:  # noqa: BLE001 — defensive
        _emit_stderr_error("INPUT_ERROR", f"STDIN unreadable: {exc}")
        return 3

    saw_any_message = False

    for raw_line in line_iter:
        if _shutdown_requested:
            break

        stripped = raw_line.strip()
        if not stripped:
            # Empty/whitespace-only lines are ignored (heartbeat-friendly).
            continue

        try:
            msg = json.loads(stripped)
        except json.JSONDecodeError as exc:
            if not saw_any_message:
                # First-byte malformed framing → session-init failure.
                _emit_stderr_error(
                    "INPUT_ERROR",
                    "First STDIN line is not valid JSON; session cannot start.",
                    {"reason": str(exc)},
                )
                return 3
            # Mid-session malformed framing → per-message error, session continues.
            _emit_error_response(
                "INPUT_ERROR",
                "Message line is not valid JSON.",
                {"reason": str(exc)},
            )
            continue

        if not isinstance(msg, dict) or not isinstance(msg.get("type"), str):
            _emit_error_response(
                "INPUT_ERROR",
                "Message must be a JSON object with a non-empty string 'type' field.",
            )
            saw_any_message = True
            continue

        saw_any_message = True

        try:
            _process_message(msg)
        except BaseException as exc:  # noqa: BLE001 — session-fatal safety net
            _emit_stderr_error(
                "RUNTIME_ERROR",
                f"Session-fatal exception during message processing: {exc}",
                {"traceback": traceback.format_exc()},
            )
            return 2

        if _shutdown_requested:
            break

    # Clean session termination (EOF on STDIN or graceful SIGTERM).
    return 0


if __name__ == "__main__":
    sys.exit(main())
