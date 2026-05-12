## Why

The current conformance suite at `conformance/tests/` validates the **shape** of every Apilize Protocol v1 response (schemas, session lifecycle, error envelopes, JSONL streaming), but it does not verify that a model's **numeric output** matches a known-good reference. Release plan §EP-3 (`apilize-hub/backlog/release-plan-v1.0-kill-immotiss.md`) names four acceptance criteria for v1.0; only the first half are implemented today:

| EP-3 acceptance criterion | State |
|---|---|
| Shared pytest runner in `conformance/` | ✓ implemented |
| Runs models via `docker run`, asserts stdout shape, schema validation | ✓ implemented |
| `conformance.yaml` per-model schema | ✗ missing |
| Reference-output equivalence (ε < 0.01) | ✗ missing |
| CI integration: every model image tag triggers conformance | ✗ missing |
| Failure surfaces actionable diffs | ✗ missing |

Without numeric-parity machinery the EWV/DCF/Acquimod migrations (EP-13/14/15) cannot prove DoD-1 (calculation parity), which is the hardest constraint of v1.0 (release plan §1, §4). This change closes the four open gaps while preserving the existing harness as-is.

## What Changes

- Add a **declarative `conformance.yaml`** per-model format describing parity fixtures: each case names an input (inline or `$input_file:` reference), a partial `expected` output tree, and per-leaf `tolerance` overrides via JSON Pointer paths.
- Add a **numeric-tolerance diff engine** as a pure-function module (`conformance/tests/tolerance.py`): recursively walks the `expected` tree, applies `abs`/`rel` policy per leaf, and produces a list of `DiffEntry` records (JSON-pointer, expected, actual, abs_delta, rel_delta, passed).
- Add a **parity test module** (`conformance/tests/test_parity.py`) parametrized over cases from `conformance.yaml`. Reuses the existing session fixture; for each case sends `run`, captures the result, and asserts via the tolerance engine. On failure raises `AssertionError` with a JSON-pointer report listing every mismatched leaf.
- Add a **`conformance.yaml` JSON Schema** at `conformance/tests/conformance.schema.json` so the manifest format is itself versioned and validated at load time (via the already-vendored `jsonschema` dependency). No Pydantic.
- Add a **reference fixture** at `conformance/tests/fixtures/dcf_parity.conformance.yaml` exercising the harness against `dcf-example`. Expected values computed analytically from the existing `valid_input.json`.
- Add **two GitHub Actions workflows**:
  - `.github/workflows/conformance.yml` — protocol-repo CI: builds `dcf-example` and runs the full suite on every push and PR.
  - `.github/workflows/conformance-reusable.yml` — `workflow_call` entrypoint for model-repos (`apilize-models/apilize-model-{ewv,dcf,acquimod}`); takes `image-ref` + optional `conformance-yaml` path and runs the same suite against the provided image.
- Add **environment-variable parameterization** for parity-fixture discovery: `CONFORMANCE_YAML` env var points the parity test at an external manifest; defaults to the bundled dcf-example fixture.
- Extend the existing `conformance-suite` capability spec with the new requirements (parity testing, tolerance policy, fixture discovery, CI integration).
- Update `conformance/README.md` to document the manifest format, tolerance semantics, env vars, and CI usage.

This is **additive only**: no existing test changes, no protocol schema changes, no behavior change for models that don't ship a `conformance.yaml`.

## Capabilities

### New Capabilities

(None — extending an existing capability.)

### Modified Capabilities

- `conformance-suite`: gains parity-testing requirements — declarative `conformance.yaml` format, numeric-tolerance diff engine with per-leaf JSON-pointer overrides, parity test module discovered from manifest, CI-workflow integration, and actionable JSON-pointer diff output on failure.

## Impact

- **New code**: `conformance/tests/tolerance.py` (~80 LOC), `conformance/tests/parity.py` (~60 LOC manifest loader), `conformance/tests/test_parity.py` (~50 LOC), `conformance/tests/conformance.schema.json` (~80 LOC schema), `conformance/tests/fixtures/dcf_parity.conformance.yaml` (~40 LOC fixture).
- **New CI**: `.github/workflows/conformance.yml`, `.github/workflows/conformance-reusable.yml`.
- **Modified**: `conformance/tests/conftest.py` (add manifest-discovery fixture), `conformance/README.md` (parity section), `openspec/specs/conformance-suite/spec.md` (delta).
- **Dependencies**: no new runtime deps; reuses `pyyaml` and `jsonschema` already declared in `conformance/pyproject.toml`.
- **Drydock release gate**: `/conformance` continues to resolve to `pytest conformance/tests/`; parity tests run as part of the same invocation, so the gate now also enforces numeric parity for any model that ships a `conformance.yaml`.
- **Downstream consumers (EP-13/14/15)**: EWV/DCF/Acquimod model repos call the reusable workflow with their own `conformance.yaml`. DoD-1 (calculation parity) is then verifiable from CI alone.
- **Public-ready boundary**: all artifacts go into `apilize-protocol` (public-ready repo); the dcf-example fixture uses synthetic numbers, no client data. WertXpert reference corpus (open question §300 in release plan) lands in private model repos, not here.
- **Out of scope**: WertXpert test corpus itself (per EP-13/14/15); pluggable comparator registry (single `numeric` mode for v1.0); fixture authoring tooling (model authors write YAML by hand for v1.0).
