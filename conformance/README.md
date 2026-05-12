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
| `test_parity.py`           | Parity: actual `run` output matches a declared `expected` tree within tolerance (ε < 0.01 by default). Parametrized from the conformance manifest under test. |
| `test_tolerance_unit.py`   | Unit tests for the numeric-tolerance engine — no Docker required. |
| `test_parity_loader_unit.py` | Unit tests for the conformance-manifest loader — no Docker required. |

Every test docstring follows GIVEN / WHEN / THEN per the repository
convention in `apilize-protocol/CLAUDE.md`.

## Parity testing (EP-3)

The shape tests above verify that a model's responses conform to the protocol
contract. **Parity tests** verify that a model produces the right *numbers*,
within a declared tolerance.

A model author writes a `conformance.yaml` declaring fixture cases:

```yaml
version: "1"
model: my-model
default_tolerance:
  abs: 0.01

cases:
  - id: base_scenario
    description: "Two units, 5-year hold"
    command: run
    input:
      $input_file: fixtures/base_input.json   # OR inline JSON object
    expected:                                  # partial — extras in actual are ignored
      type: result
      data:
        npv: 3478151.12
        irr: 0.0785
        cash_flows:
          - {year: 1, noi: 226800.0, dcf: 210000.0}
          # ...
    tolerance:                                 # per-leaf overrides via JSON Pointer
      "/data/irr": {rel: 0.0001}               # IRR is more sensitive than EUR amounts
```

The harness loads the manifest, sends each case's `command` with its `input`,
and asserts that the actual response matches `expected` within tolerance.
Failures report a JSON-pointer-keyed list of mismatched leaves with abs/rel
deltas.

**Tolerance semantics:**

- Numeric leaves: pass iff `abs(actual - expected) <= abs` (or, when `rel` is
  set and `expected != 0`, the relative branch). `rel` is preferred when both
  are set. When `expected == 0`, only `abs` applies.
- `None` in expected — exact-None match required.
- `bool` / `str` — exact equality required; tolerance does not apply.
- Containers recurse; arrays zip by index (`/path/0`, `/path/1`, …).
- Missing key in actual — failure with actual reported as `MISSING`.
- Extra key in actual — silently ignored. This is by design (partial-expected
  semantics let `expected` be stable across additive output changes); shape
  regressions are caught by the schema-validation tests.

**Discovery:**

- Default: bundled fixture at `conformance/tests/fixtures/dcf_parity.conformance.yaml`.
- Override: `CONFORMANCE_YAML=/abs/path/to/manifest.yaml pytest conformance/tests/`.
- When `CONFORMANCE_YAML` is set but the file does not exist, the suite fails
  loudly at collection time (developer error, not optional artifact).

**Manifest schema:** `conformance/tests/conformance.schema.json` describes the
manifest format. The loader validates every manifest against this schema at
load time and rejects unknown manifest `version`s.

## CI integration

Two GitHub Actions workflows ship with this repo:

- **`.github/workflows/conformance.yml`** — self-test of the protocol repo.
  Builds `examples/dcf-example/`, runs `pytest conformance/tests/` on every
  push and PR. Proves the harness passes against its own example.
- **`.github/workflows/conformance-reusable.yml`** — `on: workflow_call`
  entrypoint for model repositories. Inputs: `image-ref` (required),
  `conformance-yaml` (optional, defaults to bundled fixture), `protocol-ref`
  (optional, defaults to `main`).

Model-repo callers invoke it with a single `uses:` reference:

```yaml
# In, e.g., apilize-model-ewv/.github/workflows/conformance.yml
jobs:
  conformance:
    uses: Apilize/apilize-protocol/.github/workflows/conformance-reusable.yml@main
    with:
      image-ref: ghcr.io/apilize/apilize-model-ewv:${{ github.sha }}
      conformance-yaml: conformance/ewv.conformance.yaml
```

For private-org callers, the default `GITHUB_TOKEN` must have `contents: read`
on `apilize-protocol`. Add the protocol repo to the caller workflow's
`permissions:` block if needed.

## Slash-command

The release-gate `/conformance` defined in `.drydock/config.yaml` resolves to
`.claude/commands/conformance.md`, which wraps `pytest conformance/tests/`.

## Implementation notes

- `tests/conftest.py`: session-scoped `docker_image`, `host_export_dir`,
  `session`, and `parity_cases` fixtures. The `Session` class wraps the
  running subprocess and exposes `send(msg, *, streaming=False)`. Teardown
  closes STDIN, waits up to 10s for clean exit, and asserts code 0.
- `tests/schemas.py`: `referencing.Registry`-aware Draft202012Validator that
  resolves `defs.schema.json#/$defs/…` cross-references.
- `tests/tolerance.py`: pure-function numeric-tolerance diff engine.
  Importable and unit-testable without Docker.
- `tests/parity.py`: pure-function `conformance.yaml` loader. Validates
  against `conformance.schema.json`, resolves `$input_file` references,
  returns `ParityCase` dataclasses.
- `tests/conformance.schema.json`: JSON Schema describing the
  `conformance.yaml` manifest format.
- `tests/fixtures/`: canonical `valid_input.json`, `invalid_input.json`,
  and the bundled `dcf_parity.conformance.yaml` manifest.
- `tests/test_session.py`: spawns its own short-lived containers (separate
  from the suite-wide `session` fixture) because the lifecycle assertions
  exercise teardown directly.

## Related

- Release plan §EP-3 — `apilize-hub/backlog/release-plan-v1.0-kill-immotiss.md`
