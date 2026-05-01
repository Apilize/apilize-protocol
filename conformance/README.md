# Apilize Protocol v1 — Conformance Suite

A pytest test harness that validates any Apilize Protocol v1 container
against the canonical JSON Schemas at `../spec/v1/schemas/*.schema.json` and
the transport contract at `../openspec/specs/protocol-transport/spec.md`.

The suite treats the container as a **black box**: it launches one
long-running process per pytest session, sends JSON messages over a single
shared STDIN pipe, and validates every response. Schemas are loaded directly
from the canonical paths — no copies — so a rename or shape change there
fails the suite immediately.

## Quick start

```bash
# From apilize-protocol repo root
pip install -e conformance/
pytest conformance/tests/ -v
```

By default the suite builds `examples/dcf-example/` once per session and
tests that. To validate a different container, set `DOCKER_IMAGE`:

```bash
DOCKER_IMAGE=my-org/my-protocol-model:latest pytest conformance/tests/ -v
```

The suite skips the local build step when `DOCKER_IMAGE` is set, and skips
the entire suite gracefully when no Docker daemon is reachable.

## How sessions work

Per the protocol-transport contract, a model container runs as a long-running
session. The harness implements this directly:

1. **Once per pytest session**: `docker run -i <image>` starts a single
   container with STDIN, STDOUT, STDERR pipes open and a host directory
   mounted at `/export` for export tests.
2. **Each test** receives a `session` fixture and calls `session.send(msg)`
   to write one JSON message and read its response. The container stays
   alive between tests; lru-cached YAML loaders amortize across messages.
3. **At session teardown** the harness closes STDIN. The container's
   `readline()` returns EOF and the process exits with code 0. The teardown
   asserts the exit code; a non-zero exit fails the suite.

Per-message errors (validation failure, unknown command, unsupported
locale/format) are returned as response payloads on STDOUT — the session
continues. The harness never expects per-command exit codes.

## What the suite checks

| Test module                | What it asserts                                                                |
|----------------------------|--------------------------------------------------------------------------------|
| `test_spec.py`             | spec response validates schema; ontologyRefs match canonical pattern.          |
| `test_ui.py`               | ui response validates schema; every `groups[*].fields` reference exists in spec.inputSchema (cross-check on the same session). |
| `test_i18n.py`             | en + de responses validate schema; key sets equal across locales; unsupported locale yields a `type:"error"` envelope and the session continues. |
| `test_validate.py`         | known-valid + known-invalid inputs produce correct `{valid, errors}` shapes; session continues after invalid input. |
| `test_run.py`              | JSONL streaming: every non-final line is a progress line; final line is a result line; cash-flow count matches holding period; invalid run input → single-line ValidateResponse (NOT a stream), session continues. |
| `test_export.py`           | json + xlsx writers produce parseable files; `byteSize` matches file size on disk; xlsx contains live Excel formulas (`=…`) on the `DCF` sheet, including an `NPV(` reference; unknown format → `type:"error"` response, session continues. |
| `test_unknown_command.py`  | unknown command type → `type:"error"` envelope on STDOUT; session continues; follow-up valid command succeeds. |
| `test_session.py`          | Session lifecycle: multi-message sequence preserves input order; STDIN EOF yields exit code 0 within Docker grace; mixed valid + per-message-error sequence still ends with exit 0 and empty STDERR. |

21 tests total. Every test docstring follows GIVEN / WHEN / THEN per the
repository convention in `apilize-protocol/CLAUDE.md`.

## Slash-command

The release-gate `/conformance` defined in `.drydock/config.yaml` resolves to
`.claude/commands/conformance.md`, which wraps `pytest conformance/tests/`.

## Implementation notes

- `tests/conftest.py`: session-scoped `docker_image`, `host_export_dir`, and
  `session` fixtures. The `Session` class wraps the running subprocess and
  exposes `send(msg, *, streaming=False)`. Teardown closes STDIN, waits up
  to 10s for clean exit, and asserts code 0.
- `tests/schemas.py`: `referencing.Registry`-aware Draft202012Validator that
  resolves `defs.schema.json#/$defs/…` cross-references.
- `tests/fixtures/`: canonical `valid_input.json` + `invalid_input.json`
  shared across multiple test modules.
- `tests/test_session.py`: spawns its own short-lived containers (separate
  from the suite-wide `session` fixture) because the lifecycle assertions
  exercise teardown directly.
