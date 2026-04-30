# Apilize Protocol v1 — Conformance Suite

A pytest test harness that validates any Apilize Protocol v1 container
against the canonical JSON Schemas at `../spec/v1/schemas/*.schema.json`.

The suite treats the container as a **black box**: it sends JSON messages on
STDIN, reads STDOUT/STDERR/exit-code, and validates every response against
the schema. There are no copies of schemas — a rename or shape change in
`spec/v1/schemas/` fails the suite immediately.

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

## What the suite checks

| Test module                    | What it asserts                                                                |
|--------------------------------|--------------------------------------------------------------------------------|
| `test_spec.py`                 | spec response validates schema; ontologyRefs match canonical pattern.          |
| `test_ui.py`                   | ui response validates schema; every `groups[*].fields` reference exists in spec.inputSchema. |
| `test_i18n.py`                 | en + de responses validate schema; key sets equal across locales; unknown locale → exit 3. |
| `test_validate.py`             | known-valid + known-invalid inputs produce correct `{valid, errors}` shapes; exit 0 vs exit 1. |
| `test_run.py`                  | JSONL streaming: every non-final line is a progress line; final line is a result line; cash-flow count matches holding period; validate-on-run failure → exit 1. |
| `test_export.py`               | json + xlsx writers produce parseable files; `byteSize` matches file size on disk; xlsx contains live Excel formulas (`=...`) on the `DCF` sheet, including an `NPV(` reference; unknown format → exit 3. |
| `test_unknown_command.py`      | unknown command type → exit 3 with structured stderr error.                    |

17 tests total. Every test docstring follows GIVEN / WHEN / THEN per the
repository convention in `apilize-protocol/CLAUDE.md`.

## Slash-command

The release-gate `/conformance` defined in `.drydock/config.yaml` resolves to
`.claude/commands/conformance.md`, which wraps `pytest conformance/tests/`.

## Implementation notes

- `tests/conftest.py`: session-scoped `docker_image` fixture; `run_command`
  helper; volume-mount support for export tests.
- `tests/schemas.py`: `referencing.Registry`-aware Draft202012Validator that
  resolves `defs.schema.json#/$defs/...` cross-references.
- `tests/fixtures/`: canonical `valid_input.json` + `invalid_input.json` used
  across multiple test modules.
