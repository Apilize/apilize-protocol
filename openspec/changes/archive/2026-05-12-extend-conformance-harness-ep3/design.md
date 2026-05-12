## Context

The existing conformance harness at `conformance/tests/` is the gate behind the `/conformance` release-step and validates the **wire-level shape** of every Apilize Protocol v1 response — schemas, session lifecycle, error envelopes, JSONL streaming, export file output. It treats the container as a black box, loads schemas directly from `spec/v1/schemas/`, and asserts on response structure. 21 tests across 8 modules. Coverage is mature.

What the harness does **not** do today: verify that a model produces the same **numbers** as a known-good reference. This is the substance of DoD-1 (calculation parity, ε < 0.01) — the hardest constraint in release plan §1 — and the gating criterion for the three model migrations (EP-13/14/15). Without it, "the model returns a `run` result with correct schema" passes today even if the NPV is off by a factor of ten.

Release plan §EP-3 names four implementation items. Two are already done (pytest runner, `docker run` + schema validation); two remain: `conformance.yaml` per-model schema, reference-output equivalence. The plan also names two delivery items: CI integration, actionable diffs. This change adds all four.

**Constraints in force:**

- `apilize-protocol` is public-ready (private on GitHub today, intended for open-source per ADR-002). Every artifact in this change must be safe to open-source.
- Protocol changes are additive only within v1. This change touches *the harness*, not the protocol — but the `conformance.yaml` format itself must be versioned for future additive extension.
- Existing tests must continue to pass unchanged. The session fixture, schema loading, slash-command wrapper, and `DOCKER_IMAGE` env var are load-bearing.
- WertXpert reference corpus is an open question (release plan §300); fixtures shipped here are synthetic. Real-corpus parity testing happens in private model repos, calling the same harness.

## Goals / Non-Goals

**Goals:**

- One declarative format (`conformance.yaml`) describes parity fixtures for any protocol-conformant model.
- Numeric tolerance with per-leaf overrides via JSON Pointer (IRR ≠ NPV by sensitivity — both need to be expressible).
- Failure output is a structured JSON report (pointer, expected, actual, abs_delta, rel_delta), not a raw stack trace.
- Parity tests are discoverable by pytest at collection time from a YAML manifest — no per-model Python glue required.
- CI runs the suite on every push to `apilize-protocol`, and the same suite is callable from model-repo workflows via `workflow_call`.
- Tolerance and manifest-loading logic is unit-testable without Docker.

**Non-Goals:**

- Pydantic. The manifest is validated by JSON Schema using the already-vendored `jsonschema`. Adding Pydantic for one validation point is overkill and crosses a complexity threshold not earned by the rest of the harness.
- Pluggable comparator registry. Only `numeric` is needed for v1.0 valuation models. Structural validation is already covered by schema tests. Hash-mode (deterministic exports) waits for an actual user.
- Bidirectional diff. `expected` is partial — actual may contain additional fields. Tests assert *that what is declared as expected matches*, not full equality. Strict-equality is opt-in later.
- WertXpert reference corpus. Lives in private `apilize-pilots/` or per-model repos, not here.
- Fixture authoring tooling. Model authors hand-write YAML for v1.0.
- The `/parity` Drydock release gate. Its broken state predates this change and is its own line item.

## Decisions

### D1 — `conformance.yaml` format with `version: "1"` envelope

The manifest is a YAML file with a top-level `version: "1"` declaration, a `default_tolerance: {abs, rel}` block, and a `cases: [...]` list. Each case has `id`, optional `description`, `command` (one of `run`/`export`/etc.), `input` (inline dict OR `$input_file: path` reference resolved relative to the manifest), `expected` (partial JSON tree — fields not declared are ignored on actual), and optional `tolerance: {<json-pointer>: {abs, rel}}` for per-leaf overrides.

**Rejected alternatives:**

- *Unversioned manifest.* Cheap to add `version: "1"` now; expensive to retrofit later when the format diverges. The `version` field is the integer cost of one line and gates `parity.py`'s loader from accepting a v2 file it can't interpret.
- *Full-equality `expected`.* Adding a new field to a model's `run` output would break every parity test. Partial expected makes the test surface stable across additive output changes.
- *Pydantic models for the manifest.* Adds a heavy dep for one validation point. JSON Schema (`conformance.schema.json`) is enforced by the same `jsonschema` already used for protocol-response validation — symmetric, zero new deps.
- *Inline `expected` JSON as a separate file.* Considered ref-by-path (`$expected_file:`) the way `$input_file` works. Skipped for v1.0: inline keeps a case readable on one screen; can be added later as an additive YAML key without breaking any v1 fixtures.

### D2 — Tolerance algorithm: depth-first, per-leaf, JSON-pointer-addressed

`tolerance.numeric_diff(actual, expected, default_eps, overrides)` walks the `expected` tree depth-first. At each leaf:

- If `expected_leaf is None` — pass iff `actual_leaf is None` (exact-None match).
- If `expected_leaf is bool` or `str` — pass iff `actual_leaf == expected_leaf` (exact match; tolerance does not apply).
- If `expected_leaf is int | float` — compute `abs_delta = abs(actual_leaf - expected_leaf)`; resolve effective `eps` by `overrides.get(current_pointer, default_eps)`; pass iff `(eps.rel is not None and rel_delta <= eps.rel)` or `abs_delta <= eps.abs`. Rel is preferred when both are set.
- Containers (`list`, `dict`) recurse. Arrays zip by index — `pointer = "/path/0"`, `"/path/1"`. Length mismatch is a failure recorded at the parent pointer with `expected_len`/`actual_len`.
- Missing key in `actual` — failure with `actual=MISSING` sentinel at the leaf pointer.
- Extra keys in `actual` — silently ignored (partial-expected semantics).

`assert_within_tolerance(diffs)` raises `AssertionError` if any leaf failed; the message is a `json.dumps(failure_list, indent=2)` block so pytest's `--tb=short` shows the structured diff cleanly.

**Rejected alternatives:**

- *Rel-only tolerance.* `abs` is needed for fields that legitimately reach zero (e.g., terminal-value cash flow on year-N).
- *Abs-only tolerance.* Doesn't scale across magnitudes — a 0.01 abs tolerance is laughable on a 50M EUR NPV and impossible on a 0.07 IRR.
- *`isclose`-like single rule.* `math.isclose(rel_tol, abs_tol)` uses `max(rel*max(a,b), abs)`. Workable but harder to explain in failure messages. Explicit "rel-if-set-else-abs" is one branch and one diff line per leaf.
- *Treat `expected: 0` specially.* No special case — when `expected == 0`, `rel_delta` is reported as `None` and the assertion falls back to `abs`. The leaf reporter shows both.

### D3 — Module layout: flat, no `harness/` package

All new code lives directly under `conformance/tests/`. Three new modules:

- `tolerance.py` — pure functions and `DiffEntry` dataclass. No I/O, no Docker. Unit-testable on its own.
- `parity.py` — manifest loading: YAML → `dict` → JSON-Schema validation → resolve `$input_file` references → produce a list of `ParityCase` dataclasses. Pure functions plus a small dataclass; no fixtures or pytest dependency.
- `test_parity.py` — pytest module. Uses the session fixture and a new `parity_cases` session fixture (added to `conftest.py`). `@pytest.mark.parametrize` over manifest cases.

**Rejected alternative:** a `conformance/harness/` subpackage with `loader.py`, `runner.py`, `reporter.py`, `models.py`. Crosses the threshold of complexity not earned by the current scope. Three files of pure functions in the existing test directory mirror the rest of the harness (`schemas.py` next to test modules).

### D4 — Manifest discovery via `CONFORMANCE_YAML` env var

Default: `conformance/tests/fixtures/dcf_parity.conformance.yaml` (bundled fixture).
Override: `CONFORMANCE_YAML=/path/to/manifest.yaml pytest conformance/tests/`.

This is symmetric with the existing `DOCKER_IMAGE` env var (also session-scoped, also defaults to the bundled example). Model-repo workflows pass both: `DOCKER_IMAGE=their-image:tag CONFORMANCE_YAML=their/conformance.yaml`.

When `CONFORMANCE_YAML` points to a path that doesn't exist, `parity_cases` collects zero cases and `test_parity` is skipped — not failed. Rationale: a model-repo that hasn't authored parity fixtures yet should still run the shape-validation suite. Skip > fail for a missing-but-optional artifact.

When `CONFORMANCE_YAML` points to a manifest that fails JSON Schema validation, the test collection itself fails with a clear `pytest.fail` — this is a developer error, not an optional artifact.

### D5 — JSON Schema for `conformance.yaml`, not Pydantic

`conformance/tests/conformance.schema.json` describes the manifest format. Loaded once per session via the same `Draft202012Validator` already used for protocol-response validation. Validation runs inside `parity.load_manifest()` and raises a `ManifestError` with the JSON Schema error path included.

**Rejected:** Pydantic. Adds a runtime dependency, a second source of truth (Pydantic models vs JSON Schema), and a separate validation idiom. The harness already standardizes on `jsonschema`; reuse trumps elegance.

### D6 — CI: one self-test workflow + one reusable workflow

Two workflows in `.github/workflows/`:

- `conformance.yml` — triggered on push/PR to the protocol repo. Builds `examples/dcf-example/`, runs the full pytest suite (shape tests + parity test against the bundled `dcf_parity.conformance.yaml`). This proves the harness self-passes against its own example on every change.
- `conformance-reusable.yml` — `on: workflow_call` with inputs `image-ref` (required), `conformance-yaml` (optional, defaults to the bundled fixture), `protocol-ref` (optional, defaults to `main`). Checks out the protocol repo at the specified ref, installs the conformance package, runs `pytest` with the inputs translated to env vars. Model repos call this with one line in their workflow.

**Rejected alternative:** a composite GitHub Action published from the protocol repo. Composite actions are leaner than reusable workflows but lose the ability to declare `jobs:` / `services:` / `permissions:` independently — workflow-call is the right shape for this. The model-repo author writes a `uses:` reference and is done.

### D7 — Test docstrings follow GIVEN/WHEN/THEN

Repo convention enforced by an existing conformance test (`test_session.py` already asserts on `GIVEN`/`WHEN`/`THEN` appearance). New `test_parity.py` follows the same convention. Parametrized cases use the manifest's `description` field as the test ID; the docstring of the test function itself documents the parametrized contract.

## Risks / Trade-offs

| Risk | Mitigation |
|---|---|
| **R1 — Bundled `dcf_parity.conformance.yaml` expected values drift if dcf-example's math is tweaked.** | Expected values are computed by re-running the example and freezing the output, *not* by hand-arithmetic. A separate task in `tasks.md` says "freeze expected output by running dcf-example against `valid_input.json` and committing the result". Future intentional math changes update the fixture in the same commit. |
| **R2 — JSON Pointer overrides become hard to author for deep array indices (`/data/cash_flows/0/dcf`, `/data/cash_flows/1/dcf`, ...).** | For v1.0 accept the verbosity — every IRR sits at one pointer, every NPV at one pointer. Glob/wildcard pointers (`/data/cash_flows/*/dcf`) are an additive future extension; not blocking. |
| **R3 — Partial-`expected` semantics let a regression hide.** A model that drops a field from its output passes parity as long as it still produces the declared fields. | This is by design — schema tests (`test_run.py`) catch shape regressions; parity tests catch numeric regressions. The two are complementary. Documented in `conformance/README.md`. |
| **R4 — `CONFORMANCE_YAML` env var defaults silently to the bundled fixture; a model-repo with a typoed path runs parity against dcf-example.** | When `CONFORMANCE_YAML` is *set* but the file doesn't exist, fail with `pytest.fail` at collection time. The "skip when missing" branch applies only when the env var is *unset*. |
| **R5 — `actions/checkout` of `apilize-protocol` from a private model-repo workflow needs a token with cross-repo read.** | Documented in `conformance/README.md`. For private-org callers, org-level `GITHUB_TOKEN` with `contents: read` on the protocol repo works; for fork-PRs from outside contributors, the model-repo workflow falls back to running shape-only (no checkout) via a `if: github.event.repository.fork == false` guard documented in the reusable workflow. |
| **R6 — Tolerance algorithm's depth-first walk has O(n) cost per case; large `expected` trees could blow up.** | Current dcf-example output is ~20 leaves. Acquimod (largest of the three migrations) is bounded by ~1000 leaves per `run`. Even at 100x that, single-digit-ms cost. Not a practical concern at v1.0 scale. |
| **R7 — Schema for `conformance.yaml` itself is unversioned at the schema level; only the manifest's `version: "1"` field gates it.** | `conformance.schema.json`'s `$id` includes `v1`. A `conformance.schema-v2.json` lands next to it when v2 is needed, and `parity.load_manifest()` dispatches on the manifest's `version` field. |

## Migration Plan

This is an additive change with no migration impact on existing tests, models, or downstream consumers. Steps:

1. Add `conformance/tests/tolerance.py` and unit tests for it (independent of Docker).
2. Add `conformance/tests/conformance.schema.json` and `conformance/tests/parity.py` (manifest loader); unit tests against synthetic manifests.
3. Add `conformance/tests/fixtures/dcf_parity.conformance.yaml`. Compute `expected` values by running `dcf-example` against `valid_input.json` once and committing the captured output.
4. Add `conformance/tests/test_parity.py`. Verify the full suite still passes locally (`pytest conformance/tests/`).
5. Add `parity_cases` fixture to `conftest.py`.
6. Add `.github/workflows/conformance.yml` and verify it passes on a PR.
7. Add `.github/workflows/conformance-reusable.yml` and verify it can be invoked from a hand-written test workflow.
8. Update `openspec/specs/conformance-suite/spec.md` via the change's delta.
9. Update `conformance/README.md` with parity-fixture docs.
10. (Out of band for this change) EP-13/14/15 author per-model `conformance.yaml` and call the reusable workflow.

**Rollback:** delete the new files and the conftest fixture addition. No protocol changes, no existing-test changes — straightforward revert.

## Open Questions

- **Q1 — Should `conformance.yaml` support multiple `command`s per case (e.g., `run` followed by `export` consuming the same input)?** Not needed for parity (which is fundamentally a `run`-output assertion). Deferred until a real use case appears in EP-13/14/15. Single-command cases for v1.0.
- **Q2 — Should the JSON-pointer override syntax accept globs (`/data/cash_flows/*/dcf`)?** Addressed in R2 above; out of scope for v1.0.
- **Q3 — Should `expected` itself be schema-validated against `run-result.schema.json`?** Considered. Currently the harness already runs `test_run.py` which validates the *actual* against `run-result.schema.json`. Validating `expected` adds a third check ("the human author wrote a structurally valid expected"). Cheap and useful — included in the manifest schema by asserting `$ref` to `run-result.schema.json` for `expected` when `command: run`. Conditional on `command` value via `allOf` / `if-then` in `conformance.schema.json`.
- **Q4 — What happens when `CONFORMANCE_YAML` is set but `DOCKER_IMAGE` is the bundled `dcf-example`?** The bundled fixture is dcf-specific; pointing it at a different image would fail. Documented in README: when overriding one env var, override both. No runtime guard — failure mode is a clear parity mismatch, which is honest.
