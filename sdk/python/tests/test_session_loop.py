"""Unit tests for session lifecycle — handled by test_model.py for most cases.

This file covers edge cases that don't fit the per-handler test files:
exit code semantics for the few paths that don't run through a normal
dispatch.
"""

from __future__ import annotations

import io
import json
from pathlib import Path

from apilize_protocol import Model


class _SilentModel(Model):
    """A model that overrides nothing — all defaults."""

    def __init__(self, data_dir: Path) -> None:
        super().__init__(data_dir=data_dir)


def test_session_returns_zero_on_clean_eof(fixture_data_dir: Path) -> None:
    """
    GIVEN a model serving an empty STDIN
    WHEN the loop reads until EOF
    THEN it returns exit code 0
      AND STDOUT is empty
    """
    stdin = io.StringIO("")
    stdout = io.StringIO()
    exit_code = _SilentModel(fixture_data_dir).serve(stdin=stdin, stdout=stdout)
    assert exit_code == 0
    assert stdout.getvalue() == ""


def test_session_returns_zero_after_processing_messages(fixture_data_dir: Path) -> None:
    """
    GIVEN a session that processes one valid message
    WHEN STDIN is closed
    THEN exit code is 0
    """
    stdin = io.StringIO(json.dumps({"type": "spec"}) + "\n")
    stdout = io.StringIO()
    exit_code = _SilentModel(fixture_data_dir).serve(stdin=stdin, stdout=stdout)
    assert exit_code == 0


def test_session_exits_zero_when_shutdown_flag_set(fixture_data_dir: Path) -> None:
    """
    GIVEN a session in which the SIGTERM-equivalent flag has been set
    WHEN the serve loop reaches the top-of-iteration shutdown check
    THEN it breaks out and returns exit code 0 without processing further input

    This emulates the SIGTERM-during-idle scenario from the protocol-transport
    spec without requiring a real signal — the SDK's _shutdown_requested flag
    is the contract surface that the signal handler sets.
    """
    model = _SilentModel(fixture_data_dir)
    model._shutdown_requested = True
    stdin = io.StringIO(json.dumps({"type": "spec"}) + "\n" + json.dumps({"type": "spec"}) + "\n")
    stdout = io.StringIO()
    exit_code = model.serve(stdin=stdin, stdout=stdout)
    assert exit_code == 0
    # Verify the loop exited before processing the queued message.
    assert stdout.getvalue() == ""


def test_session_returns_zero_on_broken_pipe(fixture_data_dir: Path) -> None:
    """
    GIVEN a session whose STDOUT writes raise BrokenPipeError (orchestrator closed early)
    WHEN serve catches the BrokenPipeError
    THEN it returns exit code 0 (clean termination), not 2 (fatal)
    """
    class _BrokenStdout(io.StringIO):
        def write(self, data):
            raise BrokenPipeError("orchestrator closed read end")

    stdin = io.StringIO(json.dumps({"type": "spec"}) + "\n")
    exit_code = _SilentModel(fixture_data_dir).serve(stdin=stdin, stdout=_BrokenStdout())
    assert exit_code == 0
