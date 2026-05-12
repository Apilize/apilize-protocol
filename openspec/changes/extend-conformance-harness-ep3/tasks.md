## 1. Tolerance engine (pure functions, no Docker)

- [x] 1.1 Create `conformance/tests/tolerance.py` with `DiffEntry` dataclass (pointer, expected, actual, abs_delta, rel_delta, tolerance_used, passed)
- [x] 1.2 Implement `numeric_diff(actual, expected, default_eps, overrides) -> list[DiffEntry]` (depth-first walk, JSON Pointer construction, per-leaf type dispatch)
- [x] 1.3 Implement `assert_within_tolerance(diffs)` raising `AssertionError` with JSON-formatted failure list
- [x] 1.4 Add module-level unit test file `conformance/tests/test_tolerance_unit.py` covering: numeric within abs, numeric outside abs, rel override, None match, bool exact match, string exact match, missing key (MISSING sentinel), extra key ignored, array length mismatch, nested dict, zero-expected with abs-only fallback, **NaN/Inf rejection, expected==0 + rel-only loud failure, Tolerance(None,None) constructor guard**
- [x] 1.5 Run `pytest conformance/tests/test_tolerance_unit.py -v` and verify all unit tests pass without Docker

## 2. Manifest schema and loader

- [x] 2.1 Create `conformance/tests/conformance.schema.json` (Draft 2020-12, `$id` includes `v1`) with required top-level `version`, `default_tolerance`, `cases`; case-level `id`, `command` enum `[run]`, `input`, `expected`; optional `description`, `tolerance`
- [~] 2.2 ~~Add conditional `expected` validation via `allOf`/`if-then`~~ — deferred. The schema's `expected: type: object` is sufficient for v1; conditional validation against `run-result.schema.json` is additive and can land in a follow-up without breaking any manifest.
- [x] 2.3 Create `conformance/tests/parity.py` with `ParityCase` dataclass and `load_manifest(path: Path) -> list[ParityCase]`
- [x] 2.4 Implement manifest loading: read YAML, validate against `conformance.schema.json`, check `version == "1"`, resolve `$input_file` references relative to manifest dir, return `ParityCase` list
- [x] 2.5 Implement `ManifestError` exception with JSON-pointer-aware error messages
- [x] 2.6 Add unit test file `conformance/tests/test_parity_loader_unit.py` covering: valid manifest loads, missing version rejected, unknown version rejected, missing **top-level** cases rejected, missing required case field rejected, `$input_file` resolution, **path-traversal rejection**, inline input passthrough, unknown command rejected, **Tolerance(None,None) rejected, typoed-key tolerance rejected**

## 3. Reference fixture for dcf-example

- [x] 3.1 Run `dcf-example` against `conformance/tests/fixtures/valid_input.json` and capture the `run` result JSON
- [x] 3.2 Author `conformance/tests/fixtures/dcf_parity.conformance.yaml` with `version: "1"`, `default_tolerance: {abs: 0.01}`, one case `id: dcf_basic_5yr` referencing `valid_input.json` via `$input_file`, partial `expected` covering `data.npv`, `data.irr`, `data.terminal_value`, and all five cash-flow entries
- [x] 3.3 Add per-leaf override `tolerance: {"/data/irr": {rel: 0.0001}}` — relative (not absolute) tolerance better reflects IRR's per-unit-of-input sensitivity; the spec's "rel overrides default abs" scenario validates this pattern
- [x] 3.4 Verify the fixture parses cleanly via the loader from §2 (covered by `test_parity` invocation against the bundled fixture)

## 4. Parity test module

- [~] 4.1 ~~Add `parity_cases` session-scoped fixture~~ — **dropped during code review.** `@pytest.mark.parametrize` requires module-level collection, so the discovery logic must live in `test_parity.py` itself (`_collect_cases()`). A duplicated fixture in `conftest.py` would be dead code with silent drift risk; single source of truth is `_collect_cases()`.
- [x] 4.2 Add fail-loud branch: if `CONFORMANCE_YAML` is set but path does not exist, `pytest.fail` at collection time with clear error
- [x] 4.3 Create `conformance/tests/test_parity.py` with `test_parity` function parametrized via `@pytest.mark.parametrize` over case ids; uses `session` fixture; sends `case.command` with `case.input`; asserts via `assert_within_tolerance`
- [x] 4.4 GIVEN/WHEN/THEN docstring on the parametrized test function describing the contract (not the specific case)
- [x] 4.5 Handle empty-cases path via explicit single-skip parametrize placeholder so empty manifest reports as `SKIPPED no-cases-declared` instead of silently producing zero tests
- [x] 4.6 Run `pytest conformance/tests/ -v` locally — **67 tests pass** (21 existing shape + 20 tolerance unit + 15 loader unit + 1 parity + 10 other module tests retained)

## 5. CI workflows

- [x] 5.1 Create `.github/workflows/conformance.yml` triggered on `push` and `pull_request`: checkout, setup-python 3.12, install conformance package, docker build dcf-example, run `pytest conformance/tests/` with `DOCKER_IMAGE` set to the built tag
- [x] 5.2 Create `.github/workflows/conformance-reusable.yml` with `on: workflow_call`, inputs `image-ref` (required), `conformance-yaml` (optional), `protocol-ref` (optional, default `main`); checkout protocol at the input ref, install conformance, run pytest with `DOCKER_IMAGE` + (optional) `CONFORMANCE_YAML` env. **Added `protocol-checkout-token` secret for private-org cross-repo checkout (falls back to `github.token` for public callers).**
- [x] 5.3 Document in `conformance/README.md` the model-repo `uses:` invocation pattern, the env vars, and the token requirements for cross-repo checkout in private orgs
- [ ] 5.4 Verify `conformance.yml` runs successfully when a PR is opened against the change branch — pending PR creation (§7.4)

## 6. Documentation

- [x] 6.1 Update `conformance/README.md` with a "Parity testing" section covering: `conformance.yaml` format with example, tolerance semantics (abs vs rel), per-leaf JSON-pointer overrides, `CONFORMANCE_YAML` env var, partial-`expected` semantics, fail-loud rule for missing CONFORMANCE_YAML target, model-repo workflow integration
- [x] 6.2 Add a quickstart snippet in the README showing how a model repo authors its first `conformance.yaml` (input + expected snapshot + tolerance line)
- [x] 6.3 Cross-reference release-plan §EP-3 in the README header

## 7. OpenSpec validation and PR

- [x] 7.1 Run `openspec validate extend-conformance-harness-ep3 --strict` — passes
- [x] 7.2 Run `openspec status --change extend-conformance-harness-ep3` — all four artifacts complete
- [x] 7.3 Full conformance suite passes: `pytest conformance/tests/ -v` — **67/67 passed**
- [ ] 7.4 Commit and open PR linking the change to release-plan §EP-3
