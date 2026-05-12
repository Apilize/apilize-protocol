"""I/O primitives for the session-mode wire protocol.

All STDOUT writes go through :func:`emit_line` so the SDK can centrally
enforce JSON-Lines framing and (defensively) flush after each line. Models
should never write to STDOUT directly — anything emitted outside this
module risks corrupting the framing the conformance harness depends on.

STDERR is reserved for session-fatal conditions (see
:func:`emit_stderr_fatal`).
"""

from __future__ import annotations

import json
import sys
from typing import Any, TextIO

from apilize_protocol.messages import ProtocolError


def emit_line(obj: dict[str, Any], stream: TextIO | None = None) -> None:
    """Write a single JSON object as a newline-terminated line.

    Flushes immediately so the orchestrator's blocking ``readline()`` sees
    the line without depending on Python's stdio buffering policy. Pair
    with ``ENV PYTHONUNBUFFERED=1`` in the model's Dockerfile for full
    safety.
    """
    out = stream if stream is not None else sys.stdout
    out.write(json.dumps(obj, separators=(",", ":")) + "\n")
    out.flush()


def emit_error_response(
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
    stream: TextIO | None = None,
) -> None:
    """Emit a per-message error envelope on STDOUT.

    Per the ``protocol-transport`` capability, per-message errors do NOT
    terminate the session: they are a normal response, just with a
    ``type: "error"`` discriminator. The session continues with the next
    message.
    """
    error = ProtocolError(code=code, message=message, details=details)
    emit_line(error.to_dict(), stream=stream)


def emit_stderr_fatal(
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> None:
    """Write a structured session-fatal error to STDERR.

    Reserved for conditions that abort the session mid-flight (e.g.,
    out-of-memory, init-time framing errors). Caller is responsible for
    exiting the process with the appropriate code (2 mid-session, 3
    session-init).
    """
    payload: dict[str, Any] = {"code": code, "message": message}
    if details:
        payload["details"] = dict(details)
    sys.stderr.write(json.dumps(payload, separators=(",", ":")) + "\n")
    sys.stderr.flush()
