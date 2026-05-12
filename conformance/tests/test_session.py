"""Session-lifecycle conformance tests.

Verify that a compliant container handles the long-running session contract
defined in ``openspec/specs/protocol-transport/spec.md``: multi-message
sequences in input order, graceful shutdown on STDIN EOF, and per-message
errors that do not affect the session's final exit code.

These tests use their own short-lived sessions (separate from the suite-wide
session fixture) because they exercise teardown semantics directly.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import pytest

from .conftest import CONTAINER_EXPORT_DIR, DEFAULT_IMAGE_TAG


def _spawn_container(image: str, mount: Path) -> subprocess.Popen[str]:
    return subprocess.Popen(  # noqa: S603 — controlled invocation
        [
            "docker",
            "run",
            "--rm",
            "-i",
            "-v",
            f"{mount}:{CONTAINER_EXPORT_DIR}",
            image,
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def _readline_json(proc: subprocess.Popen[str]) -> dict[str, Any]:
    assert proc.stdout is not None
    while True:
        line = proc.stdout.readline()
        if line == "":
            raise RuntimeError("container closed STDOUT before responding")
        stripped = line.strip()
        if not stripped:
            continue
        return json.loads(stripped)


def test_session_handles_multiple_messages_in_input_order(docker_image: str) -> None:
    """
    GIVEN a freshly launched container
    WHEN three valid messages are piped to STDIN on separate lines
    THEN the container emits three responses on STDOUT, in input order
      AND the container does not exit between responses
      AND closing STDIN at the end yields exit code 0
    """
    with tempfile.TemporaryDirectory() as td:
        os.chmod(td, 0o777)
        proc = _spawn_container(docker_image, Path(td))
        try:
            assert proc.stdin is not None
            for msg in (
                {"type": "spec"},
                {"type": "i18n", "locale": "en"},
                {"type": "ui"},
            ):
                proc.stdin.write(json.dumps(msg) + "\n")
            proc.stdin.flush()

            r1 = _readline_json(proc)
            assert "name" in r1, f"expected spec response with name field, got {r1!r}"
            r2 = _readline_json(proc)
            assert r2.get("locale") == "en"
            r3 = _readline_json(proc)
            assert "groups" in r3

            proc.stdin.close()
            assert proc.wait(timeout=10.0) == 0
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5.0)


def test_session_exits_zero_on_stdin_eof(docker_image: str) -> None:
    """
    GIVEN a freshly launched container that has processed at least one message
    WHEN STDIN is closed
    THEN the container exits with code 0 within Docker's grace period
      AND STDERR is empty (no fatal-error diagnostic was emitted)
    """
    with tempfile.TemporaryDirectory() as td:
        os.chmod(td, 0o777)
        proc = _spawn_container(docker_image, Path(td))
        try:
            assert proc.stdin is not None
            proc.stdin.write(json.dumps({"type": "spec"}) + "\n")
            proc.stdin.flush()
            _readline_json(proc)  # drain the response

            proc.stdin.close()
            exit_code = proc.wait(timeout=10.0)
            assert exit_code == 0

            stderr_text = proc.stderr.read() if proc.stderr is not None else ""
            assert stderr_text == "", f"expected empty stderr, got: {stderr_text!r}"
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5.0)


def test_per_message_errors_do_not_affect_session_exit_code(docker_image: str) -> None:
    """
    GIVEN a freshly launched container
    WHEN the orchestrator sends a sequence including invalid validate input,
      an unknown command, an unsupported locale, then a valid spec — and closes STDIN
    THEN every per-message error appears on STDOUT (NOT STDERR)
      AND the final valid message still receives a normal response
      AND the container exits with code 0
    """
    with tempfile.TemporaryDirectory() as td:
        os.chmod(td, 0o777)
        proc = _spawn_container(docker_image, Path(td))
        try:
            assert proc.stdin is not None
            messages = [
                {"type": "validate", "input": {"missing": "fields"}},
                {"type": "this-is-not-a-command"},
                {"type": "i18n", "locale": "fr"},
                {"type": "spec"},
            ]
            for msg in messages:
                proc.stdin.write(json.dumps(msg) + "\n")
            proc.stdin.flush()

            r_validate = _readline_json(proc)
            assert r_validate.get("valid") is False

            r_unknown = _readline_json(proc)
            assert r_unknown.get("type") == "error"
            assert r_unknown["code"] == "UNKNOWN_COMMAND"

            r_locale = _readline_json(proc)
            assert r_locale.get("type") == "error"
            assert r_locale["code"] == "UNSUPPORTED_LOCALE"

            r_spec = _readline_json(proc)
            assert "name" in r_spec, f"expected spec response with name field, got {r_spec!r}"

            proc.stdin.close()
            assert proc.wait(timeout=10.0) == 0

            stderr_text = proc.stderr.read() if proc.stderr is not None else ""
            assert stderr_text == "", f"expected empty stderr, got: {stderr_text!r}"
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5.0)
