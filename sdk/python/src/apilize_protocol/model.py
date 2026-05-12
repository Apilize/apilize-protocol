"""The :class:`Model` base class — Apilize Protocol v1 authoring surface.

Subclass :class:`Model`, override :meth:`handle_run` and :meth:`handle_export`,
and invoke :meth:`Model.main` from your ``__main__.py``. The base class
ships default implementations of ``handle_spec``, ``handle_ui``,
``handle_i18n``, and ``handle_validate`` that read from a sibling ``data/``
directory; override them only when defaults don't fit.

The session loop is :meth:`serve`, invoked transitively by :meth:`main`.
It implements the lifecycle, framing, exit-code, and per-message error
semantics specified by the ``protocol-transport`` capability.
"""

from __future__ import annotations

import inspect
import json
import signal
import sys
from functools import cached_property
from pathlib import Path
from typing import Any, Iterable, TextIO

from apilize_protocol.constants import (
    ERROR_CODE_INPUT_ERROR,
    ERROR_CODE_RUNTIME_ERROR,
    ERROR_CODE_UNKNOWN_COMMAND,
    ERROR_CODE_VALIDATION_ERROR,
)
from apilize_protocol.data_loader import load_i18n, load_spec, load_ui
from apilize_protocol.exceptions import (
    ApilizeProtocolError,
    InputValidationError,
    MissingFieldError,
    UnsupportedFormatError,
    UnsupportedLocaleError,
)
from apilize_protocol.io import emit_error_response, emit_line, emit_stderr_fatal
from apilize_protocol.validation import SchemaValidator


# Exit codes match the ``protocol-transport`` capability:
#   0 — clean session termination (STDIN EOF or SIGTERM during idle).
#   2 — fatal runtime error that aborted the session mid-flight.
#   3 — session-init failure (STDIN unreadable before any message).
EXIT_CLEAN = 0
EXIT_FATAL_RUNTIME = 2
EXIT_FATAL_INIT = 3


class Model:
    """Base class for Apilize Protocol v1 models.

    Override :meth:`handle_run` and :meth:`handle_export` for model-specific
    behavior. Defaults for the metadata commands (``spec``, ``ui``, ``i18n``)
    read from ``self.data_dir`` (auto-resolved relative to the subclass
    file). Default ``handle_validate`` runs the input through
    ``spec.inputSchema``.
    """

    # --- public lifecycle ----------------------------------------------------

    @classmethod
    def main(cls, *, data_dir: Path | str | None = None) -> int:
        """Instantiate the model and run its session loop.

        Intended as the one-line entry point from a model's ``__main__.py``::

            if __name__ == "__main__":
                sys.exit(MyModel.main())
        """
        return cls(data_dir=data_dir).serve()

    def serve(
        self,
        stdin: TextIO | None = None,
        stdout: TextIO | None = None,
    ) -> int:
        """Run the session loop until STDIN EOF or SIGTERM.

        Returns the process exit code (0/2/3 per ``protocol-transport``).
        Per-message handler exceptions are converted into structured error
        responses on STDOUT and do NOT terminate the session.
        """
        stdin = stdin if stdin is not None else sys.stdin
        stdout = stdout if stdout is not None else sys.stdout

        self._install_sigterm_handler()

        try:
            for line in stdin:
                if self._shutdown_requested:
                    break
                stripped = line.strip()
                if not stripped:
                    # Spec: empty/whitespace-only lines are ignored (keep-alive padding).
                    continue
                try:
                    msg = json.loads(stripped)
                except json.JSONDecodeError:
                    # Per protocol-transport: unparseable input is an init-time
                    # condition only if it's the first byte. Mid-session we treat
                    # it as a per-message error and continue.
                    emit_error_response(
                        ERROR_CODE_INPUT_ERROR,
                        f"could not parse JSON input: {stripped[:120]!r}",
                        stream=stdout,
                    )
                    continue
                self._dispatch(msg, stdout)
        except (KeyboardInterrupt, BrokenPipeError):
            # Pipe closed by the orchestrator is a clean termination — the
            # session is over, exit 0 not 2.
            pass
        except Exception as exc:  # pragma: no cover  — defensive net
            emit_stderr_fatal(
                ERROR_CODE_RUNTIME_ERROR,
                f"unhandled fatal error: {exc!r}",
            )
            return EXIT_FATAL_RUNTIME

        return EXIT_CLEAN

    # --- handlers (override these) -------------------------------------------

    def handle_spec(self, msg: dict[str, Any]) -> dict[str, Any]:
        """Default: return the contents of ``data/spec.yaml`` verbatim."""
        return load_spec(self.data_dir)

    def handle_ui(self, msg: dict[str, Any]) -> dict[str, Any]:
        """Default: return the contents of ``data/ui.yaml`` verbatim."""
        return load_ui(self.data_dir)

    def handle_i18n(self, msg: dict[str, Any]) -> dict[str, Any]:
        """Default: return the contents of ``data/i18n/<locale>.yaml``.

        Raises :class:`UnsupportedLocaleError` if the locale file is absent.
        """
        locale = msg.get("locale")
        if not locale:
            raise MissingFieldError("locale")
        return load_i18n(self.data_dir, locale)

    def handle_validate(self, msg: dict[str, Any]) -> dict[str, Any]:
        """Default: validate ``msg["input"]`` against ``spec.inputSchema``."""
        errors = self._input_validator.validate(msg.get("input", {}))
        return {"valid": not errors, "errors": errors}

    def handle_run(self, msg: dict[str, Any]) -> Iterable[dict[str, Any]] | dict[str, Any]:
        """Run the model. Override in subclasses.

        Yields dicts (progress lines) then a final ``{"type": "result", ...}``
        line. Or returns a single ``result`` dict for synchronous models.
        """
        raise NotImplementedError(
            f"{type(self).__name__} must override handle_run()"
        )

    def handle_export(self, msg: dict[str, Any]) -> dict[str, Any]:
        """Generate an export file. Override in subclasses.

        Should write to ``msg["outputPath"]`` and return an
        :class:`apilize_protocol.ExportResponse`-shaped dict
        ``{"format": ..., "outputPath": ..., "byteSize": ...}``.
        """
        raise NotImplementedError(
            f"{type(self).__name__} must override handle_export()"
        )

    # --- properties ----------------------------------------------------------

    @cached_property
    def data_dir(self) -> Path:
        """Path to the model's ``data/`` directory.

        By convention, models live at ``<repo>/model/`` and data at
        ``<repo>/data/``. The SDK resolves this automatically relative to
        the subclass's file. Override by passing ``data_dir=...`` to
        ``__init__`` (or to ``main(data_dir=...)``).
        """
        if self._data_dir_override is not None:
            return Path(self._data_dir_override)
        cls_file = Path(inspect.getfile(type(self)))
        return cls_file.parent.parent / "data"

    @cached_property
    def _spec(self) -> dict[str, Any]:
        return load_spec(self.data_dir)

    @cached_property
    def _input_validator(self) -> SchemaValidator:
        input_schema = self._spec.get("inputSchema") or {}
        return SchemaValidator(input_schema)

    @cached_property
    def _supported_export_formats(self) -> frozenset[str]:
        return frozenset(self._spec.get("supportedExportFormats") or [])

    # --- internals -----------------------------------------------------------

    def __init__(self, *, data_dir: Path | str | None = None) -> None:
        """:param data_dir: explicit override for the model's ``data/`` directory.
            When ``None`` (default), :attr:`data_dir` resolves relative to the
            subclass's source file.
        """
        self._shutdown_requested = False
        self._data_dir_override = data_dir

    def _install_sigterm_handler(self) -> None:
        def _handler(_signum: int, _frame: Any) -> None:
            self._shutdown_requested = True

        try:
            signal.signal(signal.SIGTERM, _handler)
        except ValueError:
            # Raised when serve() is called off the main thread (e.g. from tests).
            pass

    def _dispatch(self, msg: dict[str, Any], stdout: TextIO) -> None:
        msg_type = msg.get("type")
        if msg_type == "spec":
            self._handle_simple(self.handle_spec, msg, stdout)
        elif msg_type == "ui":
            self._handle_simple(self.handle_ui, msg, stdout)
        elif msg_type == "i18n":
            self._handle_simple(self.handle_i18n, msg, stdout)
        elif msg_type == "validate":
            self._handle_validate(msg, stdout)
        elif msg_type == "run":
            self._handle_run(msg, stdout)
        elif msg_type == "export":
            self._handle_export(msg, stdout)
        else:
            emit_error_response(
                ERROR_CODE_UNKNOWN_COMMAND,
                f"unknown command type: {msg_type!r}",
                stream=stdout,
            )

    def _handle_simple(
        self,
        handler: Any,
        msg: dict[str, Any],
        stdout: TextIO,
    ) -> None:
        """Dispatch path for synchronous, single-response commands."""
        try:
            response = handler(msg)
        except ApilizeProtocolError as exc:
            emit_error_response(exc.code, exc.message, exc.details, stream=stdout)
        except Exception as exc:
            emit_error_response(
                ERROR_CODE_RUNTIME_ERROR,
                f"unhandled error in {handler.__name__}: {exc!r}",
                stream=stdout,
            )
        else:
            emit_line(response, stream=stdout)

    def _handle_validate(self, msg: dict[str, Any], stdout: TextIO) -> None:
        """``validate`` returns a structured response even when input is invalid —
        unlike other commands where invalid input becomes an error envelope."""
        try:
            response = self.handle_validate(msg)
        except Exception as exc:
            emit_error_response(
                ERROR_CODE_RUNTIME_ERROR,
                f"unhandled error in handle_validate: {exc!r}",
                stream=stdout,
            )
            return
        emit_line(response, stream=stdout)

    def _handle_run(self, msg: dict[str, Any], stdout: TextIO) -> None:
        """``run`` auto-validates input. On invalid input, emit a single
        ValidateResponse and skip the handler. On valid input, drive the
        handler — either a single result dict (synchronous) or an iterable
        of JSON-Lines messages (streaming progress + result).

        If the handler raises mid-stream after some progress lines, the SDK
        emits BOTH a ``{"type": "error", ...}`` envelope AND a terminal
        ``{"type": "result", "data": {}}`` line so a streaming client that
        waits for ``type == "result"`` doesn't hang. The session continues.
        """
        if not self._validate_input_or_emit(msg, stdout):
            return
        streaming_started = False
        try:
            response = self.handle_run(msg)
            if isinstance(response, dict):
                emit_line(response, stream=stdout)
            else:
                # Any iterable (generator, list, custom iterator) is streamed.
                for line in response:
                    streaming_started = True
                    emit_line(line, stream=stdout)
        except ApilizeProtocolError as exc:
            emit_error_response(exc.code, exc.message, exc.details, stream=stdout)
            if streaming_started:
                # Ensure the streaming client's terminal-result wait completes.
                emit_line({"type": "result", "data": {}}, stream=stdout)
        except Exception as exc:
            emit_error_response(
                ERROR_CODE_RUNTIME_ERROR,
                f"unhandled error in handle_run: {exc!r}",
                stream=stdout,
            )
            if streaming_started:
                emit_line({"type": "result", "data": {}}, stream=stdout)

    def _handle_export(self, msg: dict[str, Any], stdout: TextIO) -> None:
        """``export`` auto-validates input AND format. On invalid input emit
        ValidateResponse. On unsupported format emit per-message error."""
        if not self._validate_input_or_emit(msg, stdout):
            return
        fmt = msg.get("format")
        if not fmt:
            emit_error_response(
                ERROR_CODE_INPUT_ERROR,
                "required field 'format' is missing from the message",
                details={"field": "format"},
                stream=stdout,
            )
            return
        if self._supported_export_formats and fmt not in self._supported_export_formats:
            raise_format = UnsupportedFormatError(fmt)
            emit_error_response(
                raise_format.code,
                raise_format.message,
                raise_format.details,
                stream=stdout,
            )
            return
        try:
            response = self.handle_export(msg)
        except ApilizeProtocolError as exc:
            emit_error_response(exc.code, exc.message, exc.details, stream=stdout)
        except Exception as exc:
            emit_error_response(
                ERROR_CODE_RUNTIME_ERROR,
                f"unhandled error in handle_export: {exc!r}",
                stream=stdout,
            )
        else:
            emit_line(response, stream=stdout)

    def _validate_input_or_emit(self, msg: dict[str, Any], stdout: TextIO) -> bool:
        """Return ``True`` if msg.input is valid; otherwise emit ValidateResponse
        on stdout and return ``False`` so the caller can skip the handler.

        Per ``protocol-transport``, invalid ``run``/``export`` input becomes a
        single-line ``{"valid": false, "errors": [...]}`` response — NOT a
        streaming ``progress``/``result`` and NOT a ``{"type": "error", ...}``
        envelope.
        """
        if "input" not in msg:
            raise_input = InputValidationError(
                errors=[
                    {
                        "path": "$.input",
                        "code": ERROR_CODE_VALIDATION_ERROR,
                        "message": "required field 'input' is missing from the message",
                        "severity": "error",
                    }
                ]
            )
            emit_line(
                {"valid": False, "errors": raise_input.errors},
                stream=stdout,
            )
            return False
        errors = self._input_validator.validate(msg["input"])
        if errors:
            emit_line({"valid": False, "errors": errors}, stream=stdout)
            return False
        return True
