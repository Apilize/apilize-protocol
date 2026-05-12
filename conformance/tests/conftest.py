"""Conformance harness fixtures and helpers — session-based.

The harness launches the container ONCE per pytest session and reuses the
same long-running process across every test. Each test sends one or more
JSON messages on the shared STDIN pipe and reads responses on STDOUT. Per
the protocol-transport spec, this is the canonical operating mode; running
a fresh container per message is unsupported.

Schemas are loaded directly from ``apilize-protocol/spec/v1/schemas/``;
there are no copies. A schema rename or shape change therefore fails the
suite immediately — that is the harness's primary value.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from .schemas import load_schema  # noqa: F401 — re-exported via this module

_REPO_ROOT = Path(__file__).resolve().parents[2]
_EXAMPLE_DIR = _REPO_ROOT / "examples" / "dcf-example"
_FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"

DEFAULT_IMAGE_TAG = "apilize-dcf-example:conformance-test"

# Directory inside the container where the export host directory is mounted.
# Tests write files at f"{CONTAINER_EXPORT_DIR}/<filename>" and read them via
# host_export_dir / "<filename>".
CONTAINER_EXPORT_DIR = "/export"


def load_fixture(name: str) -> dict[str, Any]:
    """Load a JSON fixture from ``conformance/tests/fixtures/``."""
    return json.loads((_FIXTURES_DIR / name).read_text(encoding="utf-8"))


@dataclass
class CommandResult:
    """Captured output of a single message exchange.

    Note: in session mode there is no per-message exit code — the process
    keeps running. The exit code is only observed at session teardown
    (asserted = 0). Tests that previously asserted on ``exit_code`` now
    inspect ``response`` and ``stdout_malformed``.
    """

    response: Any
    stdout_lines: list[Any] = field(default_factory=list)
    stdout_malformed: list[str] = field(default_factory=list)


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
    """Build the example image once per session, or use ``$DOCKER_IMAGE`` if set."""
    if not _docker_available():
        pytest.skip("Docker is not available — conformance suite requires a Docker daemon.")

    env_tag = os.environ.get("DOCKER_IMAGE")
    if env_tag:
        return env_tag

    tag = DEFAULT_IMAGE_TAG
    # Build context = repo root so the Dockerfile can COPY the SDK source
    # (`sdk/python/`) alongside the example. The Dockerfile path is relative
    # to the context root.
    dockerfile = _EXAMPLE_DIR.relative_to(_REPO_ROOT) / "Dockerfile"
    subprocess.run(
        ["docker", "build", "-t", tag, "-f", str(dockerfile), str(_REPO_ROOT)],
        check=True,
        capture_output=True,
        timeout=600,
    )
    return tag


@pytest.fixture(scope="session")
def host_export_dir():  # noqa: ANN201 — pytest fixture
    """A host directory mounted into the container at ``CONTAINER_EXPORT_DIR``.

    Tests that exercise the export command write files here. The directory is
    shared across the whole session — tests use distinct filenames to avoid
    interference.
    """
    with tempfile.TemporaryDirectory() as td:
        os.chmod(td, 0o777)
        yield Path(td)


class Session:
    """A long-running container process the harness exchanges messages with.

    The orchestrator-side abstraction:
      - ``send(msg)`` writes one JSON message to STDIN, reads one logical
        response. For non-streaming commands that's exactly one line; for
        the ``run`` command (``streaming=True``) the response is read until
        the terminal ``{type: "result"}`` line.
      - ``close()`` shuts the session down: closes STDIN, waits for the
        container to exit, and asserts the expected exit code (0 by
        default — the protocol-transport contract for clean termination).
    """

    def __init__(self, proc: subprocess.Popen[str]) -> None:
        self._proc = proc
        self._closed = False
        self.exit_code: int | None = None

    def send(
        self,
        msg: dict[str, Any],
        *,
        streaming: bool = False,
    ) -> CommandResult:
        if self._closed:
            raise RuntimeError("session is closed")

        line = json.dumps(msg) + "\n"
        assert self._proc.stdin is not None
        self._proc.stdin.write(line)
        self._proc.stdin.flush()

        stdout_lines: list[Any] = []
        stdout_malformed: list[str] = []

        if streaming:
            # `run` command: read until we see {type: "result"}. Other lines
            # MUST be progress lines; malformed lines are recorded but the
            # read loop continues.
            while True:
                stripped = self._readline()
                if stripped is None:
                    raise RuntimeError(
                        f"container closed STDOUT during streaming response; "
                        f"received {len(stdout_lines)} valid lines"
                    )
                if not stripped:
                    continue
                try:
                    obj = json.loads(stripped)
                except json.JSONDecodeError:
                    stdout_malformed.append(stripped)
                    continue
                stdout_lines.append(obj)
                if isinstance(obj, dict) and obj.get("type") == "result":
                    return CommandResult(
                        response=obj,
                        stdout_lines=stdout_lines,
                        stdout_malformed=stdout_malformed,
                    )

        # Non-streaming: read exactly one non-empty line.
        while True:
            stripped = self._readline()
            if stripped is None:
                raise RuntimeError(
                    "container closed STDOUT before responding to a non-streaming message"
                )
            if not stripped:
                continue
            try:
                obj = json.loads(stripped)
            except json.JSONDecodeError:
                stdout_malformed.append(stripped)
                continue
            stdout_lines.append(obj)
            return CommandResult(
                response=obj,
                stdout_lines=stdout_lines,
                stdout_malformed=stdout_malformed,
            )

    def _readline(self) -> str | None:
        """Read one line from container STDOUT and return it stripped, or None on EOF."""
        assert self._proc.stdout is not None
        raw = self._proc.stdout.readline()
        if raw == "":
            return None  # EOF
        return raw.strip()

    def close(self, *, expect_exit_code: int | None = 0, timeout: float = 10.0) -> int:
        if self._closed:
            return self.exit_code if self.exit_code is not None else -1

        assert self._proc.stdin is not None
        try:
            self._proc.stdin.close()
        except BrokenPipeError:
            pass

        try:
            self._proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait(timeout=5.0)

        self._closed = True
        self.exit_code = self._proc.returncode

        if expect_exit_code is not None and self.exit_code != expect_exit_code:
            stderr_text = ""
            if self._proc.stderr is not None:
                try:
                    stderr_text = self._proc.stderr.read()
                except Exception:  # noqa: BLE001
                    pass
            raise AssertionError(
                f"container exit code {self.exit_code} != expected {expect_exit_code}; "
                f"stderr=\n{stderr_text!r}"
            )
        return self.exit_code


@pytest.fixture(scope="session")
def session(docker_image: str, host_export_dir: Path):  # noqa: ANN201 — pytest fixture
    """Start one long-running container per pytest session and yield a Session.

    Closes STDIN at teardown and asserts the container exits with code 0 —
    the protocol-transport contract for clean session termination.
    """
    cmd = [
        "docker",
        "run",
        "--rm",
        "-i",
        "-v",
        f"{host_export_dir}:{CONTAINER_EXPORT_DIR}",
        docker_image,
    ]
    proc = subprocess.Popen(  # noqa: S603 — controlled invocation
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    sess = Session(proc)
    try:
        yield sess
    finally:
        sess.close(expect_exit_code=0)
