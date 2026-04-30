"""Conformance harness fixtures and helpers.

The harness treats any Apilize Protocol v1 container as a black box. It builds
the bundled DCF example image once per session by default, but can be pointed
at any other compliant image via the ``DOCKER_IMAGE`` environment variable
(handy for validating production model containers without code change).

Schemas are loaded directly from ``apilize-protocol/spec/v1/schemas/``; there
are no copies. A schema rename or shape change therefore fails the suite
immediately — that is the harness's primary value.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from .schemas import load_schema  # noqa: F401 — re-exported via this module

_REPO_ROOT = Path(__file__).resolve().parents[2]
_EXAMPLE_DIR = _REPO_ROOT / "examples" / "dcf-example"
_FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"

DEFAULT_IMAGE_TAG = "apilize-dcf-example:conformance-test"


def load_fixture(name: str) -> dict[str, Any]:
    """Load a JSON fixture from ``conformance/tests/fixtures/``.

    Imported from the test modules so each one no longer needs its own
    copy of the loader.
    """
    return json.loads((_FIXTURES_DIR / name).read_text(encoding="utf-8"))


@dataclass(frozen=True)
class CommandResult:
    """Captured output of a single ``docker run`` invocation."""

    stdout_lines: list[dict[str, Any]]
    stdout_raw: str
    stdout_malformed: list[str]
    stderr: str
    exit_code: int

    def last_stdout(self) -> dict[str, Any]:
        if not self.stdout_lines:
            raise AssertionError("Container produced no parseable JSON on STDOUT.")
        return self.stdout_lines[-1]

    def stderr_json(self) -> dict[str, Any]:
        """Parse the first JSON-object line from STDERR.

        More robust than ``stderr.splitlines()[-1]``: containers, base images,
        or library imports may write extra warning lines to stderr that would
        otherwise mask the protocol error.
        """
        import json as _json

        for line in self.stderr.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            try:
                obj = _json.loads(stripped)
            except _json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                return obj
        raise AssertionError(
            f"No JSON object found on STDERR.\nstderr was:\n{self.stderr!r}"
        )


def _docker_available() -> bool:
    if shutil.which("docker") is None:
        return False
    try:
        subprocess.run(
            ["docker", "info"],
            check=True,
            capture_output=True,
            timeout=15,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError):
        return False
    return True


@pytest.fixture(scope="session")
def docker_image() -> str:
    """Build the example image once per session, or use ``$DOCKER_IMAGE`` if set.

    Skips the entire suite gracefully if Docker is unavailable.
    """
    if not _docker_available():
        pytest.skip("Docker is not available — conformance suite requires a Docker daemon.")

    env_tag = os.environ.get("DOCKER_IMAGE")
    if env_tag:
        return env_tag

    tag = DEFAULT_IMAGE_TAG
    subprocess.run(
        ["docker", "build", "-t", tag, str(_EXAMPLE_DIR)],
        check=True,
        capture_output=True,
        timeout=600,
    )
    return tag


@pytest.fixture(scope="session")
def run_command(docker_image: str):  # noqa: ANN201 — pytest fixture
    """Return a callable that invokes the container with a JSON message.

    The callable supports an optional ``mounts`` mapping of host_path → container_path
    for tests that need to read files written by the container (e.g. export tests).
    """

    def _invoke(
        msg: dict[str, Any],
        *,
        mounts: dict[str, str] | None = None,
        timeout: float = 30.0,
    ) -> CommandResult:
        cmd: list[str] = ["docker", "run", "--rm", "-i"]
        for host_path, container_path in (mounts or {}).items():
            cmd.extend(["-v", f"{host_path}:{container_path}"])
        cmd.append(docker_image)

        proc = subprocess.run(
            cmd,
            input=json.dumps(msg),
            text=True,
            capture_output=True,
            timeout=timeout,
        )

        stdout_lines: list[dict[str, Any]] = []
        stdout_malformed: list[str] = []
        for line in proc.stdout.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            try:
                stdout_lines.append(json.loads(stripped))
            except json.JSONDecodeError:
                # Capture rather than discard — a non-JSON line on STDOUT is
                # itself a protocol violation, and tests can assert on it via
                # CommandResult.stdout_malformed.
                stdout_malformed.append(stripped)
        return CommandResult(
            stdout_lines=stdout_lines,
            stdout_raw=proc.stdout,
            stdout_malformed=stdout_malformed,
            stderr=proc.stderr,
            exit_code=proc.returncode,
        )

    return _invoke
