# conformance-suite Specification

## Purpose

Defines the behavior of the conformance harness at `conformance/tests/` — a pytest test suite that validates any Apilize Protocol v1 container against the canonical JSON Schemas at `spec/v1/schemas/` and the session-mode transport contract at `protocol-transport`.

The harness treats containers as black boxes: it spawns one long-running process per pytest session, sends JSON messages over a single shared STDIN pipe, and validates responses. Schemas are loaded directly from the canonical paths — no copies — so any drift between protocol spec and container behavior fails the suite immediately. The harness is the gate behind `/conformance` in the release pipeline.
## Requirements
### Requirement: Conformance suite location and runner

The conformance suite SHALL live under `conformance/tests/` as a pytest test package and be runnable via `pytest conformance/tests/`. It SHALL NOT depend on any code in `examples/dcf-example/` other than the Docker image; the suite treats the container as a black box implementing `protocol-transport`.

#### Scenario: Suite invocation from repo root

- **WHEN** `pytest conformance/tests/` is executed from the `apilize-protocol` repo root with a Docker daemon available
- **THEN** the suite builds the example image once
- **AND** runs every test file
- **AND** exits with code 0 when all assertions pass

### Requirement: Session-based container reuse

The harness SHALL launch the container ONCE per pytest session and send all command messages over a single, persistent STDIN pipe. Each test SHALL send one or more JSON messages on the shared pipe and read the corresponding responses; the container SHALL NOT be torn down between tests. Session teardown SHALL close STDIN, allowing the container to exit gracefully (exit code 0).

#### Scenario: Single container serves all tests

- **WHEN** the conformance suite runs
- **THEN** there is exactly one `docker run -i` invocation per pytest session (per Docker image under test)
- **AND** every test in the session uses the same long-running container process

#### Scenario: Session ends cleanly after the last test

- **WHEN** the suite finishes
- **THEN** the harness closes the container's STDIN
- **AND** the container exits with code 0
- **AND** the suite's exit code is 0

### Requirement: Schema source of truth

Every JSON Schema validation in the suite SHALL load schemas directly from `spec/v1/schemas/*.schema.json` by canonical path. The suite SHALL NOT contain copies of schemas. A rename or shape change in the canonical schemas SHALL fail the suite immediately.

#### Scenario: Schemas loaded from canonical path

- **WHEN** any test validates a response against a schema
- **THEN** the schema is loaded from `<repo-root>/spec/v1/schemas/<name>.schema.json`
- **AND** validation uses `jsonschema.Draft202012Validator`

### Requirement: Per-command schema validation

The suite SHALL include one test module per protocol command (`test_spec.py`, `test_ui.py`, `test_i18n.py`, `test_validate.py`, `test_run.py`, `test_export.py`). Each module SHALL send a representative message to the running container, parse the response, and validate it against the corresponding schema in `spec/v1/schemas/`.

#### Scenario: Spec response schema-valid

- **WHEN** `test_spec.py` runs against a compliant container
- **THEN** the response to `{"type":"spec"}` validates against `spec.schema.json`

#### Scenario: UI response schema-valid

- **WHEN** `test_ui.py` runs against a compliant container
- **THEN** the response to `{"type":"ui"}` validates against `ui.schema.json`

#### Scenario: Validate response schema-valid for both outcomes

- **WHEN** `test_validate.py` sends a known-valid input and a known-invalid input on the same session
- **THEN** both responses validate against `validate.schema.json`
- **AND** the valid case yields `valid: true`
- **AND** the invalid case yields `valid: false` with non-empty `errors`
- **AND** the container does NOT exit between the two requests

### Requirement: Run command JSONL streaming verification

`test_run.py` SHALL parse the response to a `run` message as JSONL, verify that all lines except the last validate against `run-progress.schema.json`, and verify that the final line validates against `run-result.schema.json`. The harness SHALL read until the terminal `result` line and stop, then proceed to the next test on the same session.

#### Scenario: Progress lines precede result line

- **WHEN** `test_run.py` sends a valid run message and reads STDOUT line by line
- **THEN** the last response line for this command is JSON with `type: "result"` and validates against `run-result.schema.json`
- **AND** every preceding non-empty response line for this command is JSON with `type: "progress"` and validates against `run-progress.schema.json`

#### Scenario: Run with invalid input yields a single-line ValidateResponse, not a stream

- **WHEN** `test_run.py` sends a `run` message with input that fails schema validation
- **THEN** the response is a single line validating against `validate.schema.json` (NOT a streaming progress/result response)
- **AND** the container does NOT exit; the next test reuses the session

### Requirement: Export command file output verification

`test_export.py` SHALL invoke the `export` command with both supported formats, mounting a host directory as the container's output path, then verify that the produced file exists, is non-empty, has format-specific structural validity (xlsx readable by openpyxl, json parseable by `json.load`), and that the response payload validates against `export.schema.json` with `byteSize` matching the actual file size on disk.

#### Scenario: JSON export file written and reported

- **WHEN** `test_export.py` invokes `export` with `format: "json"`
- **THEN** the file at the host-mounted output path exists
- **AND** the file is parseable as JSON
- **AND** the response payload's `byteSize` equals the file's actual byte size

#### Scenario: XLSX export file written and contains formulas

- **WHEN** `test_export.py` invokes `export` with `format: "xlsx"`
- **THEN** the file at the host-mounted output path exists and is openable by openpyxl
- **AND** at least one cell on the `DCF` sheet contains a string value starting with `=`

### Requirement: Per-message error response verification

The suite SHALL verify that error conditions previously expected to terminate the process are now reported as per-message error responses on STDOUT, and that the session continues. Specifically: unknown command, unsupported locale, unsupported export format, missing/invalid `outputPath`, and validation failures SHALL produce response payloads conforming to the protocol contract while the container stays alive.

#### Scenario: Unknown command produces structured per-message error, session continues

- **WHEN** the message `{"type":"this-command-does-not-exist"}` is sent
- **THEN** STDOUT contains a single JSON line with `type: "error"`, a `code` matching `^[A-Z][A-Z0-9_]*$`, and a non-empty `message`
- **AND** the response validates against `error.schema.json`
- **AND** the container does NOT exit
- **AND** a subsequent valid command on the same session is processed normally

#### Scenario: Unsupported locale produces error response, session continues

- **WHEN** the message `{"type":"i18n","locale":"fr"}` is sent
- **THEN** STDOUT contains a single JSON line with `type: "error"`, `code: "UNSUPPORTED_LOCALE"`, `details.locale: "fr"`
- **AND** the container does NOT exit

#### Scenario: Unsupported export format produces error response

- **WHEN** the `export` command is invoked with `format: "pdf"`
- **THEN** STDOUT contains a single JSON line with `type: "error"`, `code: "UNSUPPORTED_FORMAT"`, `details.format: "pdf"`
- **AND** the container does NOT exit

### Requirement: Session-lifecycle exit-code verification

The suite SHALL verify the protocol-transport exit-code contract: code 0 on clean session termination (EOF or graceful SIGTERM). The suite SHALL NOT assert on exit codes 1, 2, or 3 except in dedicated session-init failure tests (out of scope here).

#### Scenario: Session ends with exit code 0 after EOF

- **WHEN** the harness closes the container's STDIN at the end of the pytest session
- **THEN** the container exits with code 0 within Docker's stop grace period
- **AND** no per-message-error condition has affected the process exit code

### Requirement: Container-image parameterization

The suite SHALL read the Docker image tag to test from a `DOCKER_IMAGE` environment variable, defaulting to the example's image (`apilize-dcf-example:conformance-test`). This allows the same suite to validate other protocol-compliant containers (e.g., production model containers) without code change.

#### Scenario: Default image used when env var unset

- **WHEN** `pytest conformance/tests/` runs with no `DOCKER_IMAGE` env var set
- **THEN** the suite builds and tests `apilize-dcf-example:conformance-test`

#### Scenario: External image used when env var set

- **WHEN** `pytest conformance/tests/` runs with `DOCKER_IMAGE=some-other-model:latest`
- **THEN** the suite skips the local docker-build step
- **AND** runs every command test against the externally provided image over a single session

### Requirement: Slash-command wrapper

A project-local slash-command at `.claude/commands/conformance.md` SHALL invoke the suite. This satisfies the `release.gates: /conformance` reference in `.drydock/config.yaml`.

#### Scenario: Slash-command file exists

- **WHEN** the change is applied
- **THEN** `.claude/commands/conformance.md` exists
- **AND** its body documents the pytest invocation and the optional `DOCKER_IMAGE` env var

### Requirement: Test docstring convention

Every test function in the conformance suite SHALL have a docstring formatted as GIVEN / WHEN / THEN, matching the repository-wide convention from `apilize-protocol/CLAUDE.md`.

#### Scenario: Docstrings follow GIVEN/WHEN/THEN

- **WHEN** any test function is inspected
- **THEN** its docstring contains the words `GIVEN`, `WHEN`, and `THEN` in that order

### Requirement: Per-model conformance manifest

The harness SHALL accept a per-model declarative manifest file (`conformance.yaml`) describing parity fixtures: pairs of inputs and expected outputs against which a model's `run` (or other future command) output is compared. The manifest SHALL have a top-level `version` field whose only currently-supported value is `"1"`. The harness SHALL reject manifests with an unknown `version` at load time.

The manifest SHALL be discovered via the `CONFORMANCE_YAML` environment variable. When the variable is unset, the harness SHALL load the bundled manifest at `conformance/tests/fixtures/dcf_parity.conformance.yaml`. When the variable is set and points to an existing file, the harness SHALL load that file. When the variable is set and points to a path that does not exist, the harness SHALL fail loudly at test collection time (this is a developer error, not an optional artifact).

#### Scenario: Default manifest loaded when env var unset

- **GIVEN** `CONFORMANCE_YAML` is not set in the environment
- **WHEN** the parity test module collects cases
- **THEN** the bundled manifest at `conformance/tests/fixtures/dcf_parity.conformance.yaml` is loaded
- **AND** all cases declared in that file become parametrized test cases

#### Scenario: External manifest loaded when env var set

- **GIVEN** `CONFORMANCE_YAML=/abs/path/to/manifest.yaml` is set in the environment
- **AND** the file exists and is a valid `version: "1"` manifest
- **WHEN** the parity test module collects cases
- **THEN** the cases from `/abs/path/to/manifest.yaml` are loaded
- **AND** the bundled fixture is NOT loaded

#### Scenario: Missing env-var-specified manifest fails collection

- **GIVEN** `CONFORMANCE_YAML=/nonexistent/path.yaml` is set in the environment
- **WHEN** pytest collects the parity test module
- **THEN** test collection fails with a clear error referencing the missing path
- **AND** no parity cases run

#### Scenario: Unknown manifest version rejected

- **GIVEN** a manifest with `version: "2"` (a future version not yet supported)
- **WHEN** the harness loads the manifest
- **THEN** a `ManifestError` is raised at load time
- **AND** the error message identifies the unknown version

### Requirement: Conformance manifest is itself schema-validated

The harness SHALL validate every loaded `conformance.yaml` against a versioned JSON Schema at `conformance/tests/conformance.schema.json` using the same `Draft202012Validator` already used for protocol-response validation. The schema SHALL require the top-level `version`, `default_tolerance`, and `cases` fields. Schema-validation failures SHALL produce a `ManifestError` whose message includes the JSON-pointer path to the offending node.

#### Scenario: Valid manifest loads successfully

- **GIVEN** a manifest conforming to `conformance.schema.json`
- **WHEN** the harness loads the manifest
- **THEN** loading succeeds and the parsed cases are returned

#### Scenario: Missing required top-level field rejected

- **GIVEN** a manifest missing the `cases` field
- **WHEN** the harness loads the manifest
- **THEN** a `ManifestError` is raised
- **AND** the error message identifies `cases` as the missing field

#### Scenario: Case missing required field rejected

- **GIVEN** a manifest whose first case omits the required `input` field
- **WHEN** the harness loads the manifest
- **THEN** a `ManifestError` is raised
- **AND** the error message includes the JSON-pointer path `/cases/0/input`

### Requirement: Manifest case structure

Each case in the manifest's `cases` list SHALL declare:
- `id` (string, unique within the manifest) — case identifier used as the pytest parametrize ID
- `command` (string, one of `run`) — the protocol command to send to the container; v1.0 supports `run` only, additive values reserved
- `input` (object) — the message input, either as an inline JSON object or via the special form `{$input_file: <path>}` resolved relative to the manifest's directory
- `expected` (object) — the partial expected output tree against which the container's actual response is compared; fields present in actual but not in expected SHALL be ignored

Each case MAY optionally declare:
- `description` (string) — human-readable summary used in test output
- `tolerance` (object) — per-leaf tolerance overrides keyed by JSON Pointer; values are `{abs?: number, rel?: number}` objects that override the manifest-level `default_tolerance` for the specified leaf

#### Scenario: Inline input accepted

- **GIVEN** a case whose `input` is an inline JSON object with the required model fields
- **WHEN** the harness loads the case
- **THEN** the parsed `input` matches the inline object verbatim

#### Scenario: $input_file reference resolved relative to manifest

- **GIVEN** a manifest at `/repo/conformance.yaml` and a case with `input: {$input_file: fixtures/x.json}`
- **WHEN** the harness loads the case
- **THEN** the file at `/repo/fixtures/x.json` is read
- **AND** its parsed JSON content becomes the case's `input`

#### Scenario: Unknown command in case rejected

- **GIVEN** a case with `command: "render"` (not in the supported set)
- **WHEN** the harness loads the manifest
- **THEN** a `ManifestError` is raised identifying the invalid `command` value

### Requirement: Numeric tolerance with per-leaf overrides

The harness SHALL compare a case's `expected` output against the container's actual `run` response by recursively walking the `expected` tree depth-first, comparing each leaf according to its type:

- `None` in expected — leaf passes iff actual leaf is `None` (exact match; tolerance does not apply)
- `bool` or `str` in expected — leaf passes iff actual leaf equals expected exactly (tolerance does not apply)
- `int` or `float` in expected — leaf passes iff `abs(actual - expected) <= abs_tolerance` OR (when `rel` is set) `abs(actual - expected) / abs(expected) <= rel_tolerance`. When both `abs` and `rel` are set, `rel` is preferred (more sensitive). When `expected` is zero, only `abs` is meaningful.
- `dict` or `list` in expected — the harness recurses; arrays are zipped by index and pointers extend with the index (`/path/0`, `/path/1`, …)
- key in expected missing from actual — leaf fails with actual reported as a `MISSING` sentinel
- key in actual missing from expected — silently ignored (partial-expected semantics)

The effective tolerance for each leaf SHALL be resolved by looking up the leaf's full JSON Pointer in the case's `tolerance` overrides; when no override is set, the manifest-level `default_tolerance` SHALL apply.

#### Scenario: Numeric leaf within abs tolerance passes

- **GIVEN** an expected leaf `3421847.32` with `default_tolerance: {abs: 0.01}`
- **AND** an actual leaf of `3421847.318`
- **WHEN** the harness compares the two
- **THEN** the leaf passes (abs delta 0.002 ≤ 0.01)

#### Scenario: Numeric leaf outside abs tolerance fails

- **GIVEN** an expected leaf `100.0` with `default_tolerance: {abs: 0.01}`
- **AND** an actual leaf of `100.5`
- **WHEN** the harness compares the two
- **THEN** the leaf fails (abs delta 0.5 > 0.01)
- **AND** the failure is reported with abs_delta=0.5

#### Scenario: Per-leaf rel tolerance overrides default abs

- **GIVEN** an expected `irr: 0.0812` with `default_tolerance: {abs: 0.01}` and per-leaf override `tolerance: {"/data/irr": {rel: 0.001}}`
- **AND** an actual `irr` of `0.0812812`
- **WHEN** the harness compares `/data/irr`
- **THEN** the rel-tolerance branch is used (rel delta ≈ 0.001 ≤ 0.001 passes)

#### Scenario: None in expected requires None in actual

- **GIVEN** an expected leaf of `null`
- **AND** an actual leaf of `0.0`
- **WHEN** the harness compares the two
- **THEN** the leaf fails (None-match requires exact None)

#### Scenario: Array length mismatch reported at parent pointer

- **GIVEN** an expected `cash_flows` array of length 5
- **AND** an actual `cash_flows` array of length 4
- **WHEN** the harness compares the two
- **THEN** the failure is reported at pointer `/data/cash_flows` with expected_len=5, actual_len=4
- **AND** no per-element comparisons are attempted

#### Scenario: Extra keys in actual silently ignored

- **GIVEN** an expected `data: {npv: 1.0}`
- **AND** an actual `data: {npv: 1.0, debug_info: "ok"}`
- **WHEN** the harness compares the two
- **THEN** the comparison passes (extra `debug_info` is ignored)

### Requirement: Actionable diff output on parity failure

When any leaf comparison fails, the harness SHALL raise `AssertionError` whose message contains a structured JSON report. The report SHALL list every failed leaf with the fields: `pointer` (JSON Pointer string), `expected`, `actual`, `abs_delta`, `rel_delta` (or `null` when expected is zero), and `tolerance_used`. The harness SHALL NOT abbreviate or omit failures; pytest's diff display SHALL show the full failure list.

#### Scenario: Failure report includes all failed leaves

- **GIVEN** a case where two leaves (`/data/npv` and `/data/irr`) both exceed their tolerance
- **WHEN** the harness asserts
- **THEN** the `AssertionError` message includes JSON entries for both `/data/npv` and `/data/irr`
- **AND** each entry includes pointer, expected, actual, abs_delta, rel_delta, tolerance_used

#### Scenario: Failure report uses JSON Pointer notation

- **GIVEN** a failure at `data.cash_flows[2].dcf`
- **WHEN** the harness reports the failure
- **THEN** the `pointer` field reads `/data/cash_flows/2/dcf` (RFC 6901 JSON Pointer)

### Requirement: Parity test module discovers cases at collection time

The parity test SHALL live at `conformance/tests/test_parity.py`. It SHALL be parametrized via `@pytest.mark.parametrize` over the manifest cases discovered at pytest collection time. Each parametrized invocation SHALL use the existing session fixture to send the case's `command` with the case's `input`, capture the response, and assert with `assert_within_tolerance`. The test SHALL use the case's `id` as the parametrize ID for human-readable test output.

#### Scenario: Each case becomes a separate parametrized test

- **GIVEN** a manifest with three cases `base_scenario`, `single_unit`, `zero_assumptions`
- **WHEN** pytest collects `test_parity.py`
- **THEN** three parametrized invocations of `test_parity` are collected
- **AND** each one shows the case id in pytest's output

#### Scenario: Empty manifest collected without failure

- **GIVEN** a manifest at the discovered path with `cases: []`
- **WHEN** pytest collects `test_parity.py`
- **THEN** no parametrized cases are collected
- **AND** the test is reported as skipped (no parametrized inputs) — not failed

### Requirement: CI integration via reusable workflow

The repository SHALL provide two GitHub Actions workflows:

- `.github/workflows/conformance.yml` — triggered on `push` and `pull_request`. Builds `examples/dcf-example/` and runs the full pytest suite against the bundled fixture. This proves the harness self-passes on every change to the protocol repo.
- `.github/workflows/conformance-reusable.yml` — `on: workflow_call`. Inputs: `image-ref` (required string), `conformance-yaml` (optional string), `protocol-ref` (optional string, defaults to `main`). Checks out the protocol repo at the specified ref, installs the conformance package, runs `pytest conformance/tests/` with `DOCKER_IMAGE` and (when supplied) `CONFORMANCE_YAML` set as env vars.

Model repos call the reusable workflow with a single `uses:` reference.

#### Scenario: Protocol repo CI passes against bundled fixture

- **GIVEN** the protocol repo on the main branch
- **WHEN** a commit is pushed
- **THEN** the `conformance.yml` workflow runs
- **AND** it builds `dcf-example` and runs `pytest conformance/tests/`
- **AND** the workflow succeeds when all tests (shape + parity) pass

#### Scenario: Model repo invokes reusable workflow

- **GIVEN** a model-repo workflow with `uses: Apilize/apilize-protocol/.github/workflows/conformance-reusable.yml@main` and inputs `image-ref: my-model:tag`, `conformance-yaml: conformance/my.yaml`
- **WHEN** the model-repo's workflow runs
- **THEN** the conformance suite executes against `my-model:tag` using the model's own manifest
- **AND** the model-repo's job succeeds iff the suite passes

### Requirement: Manifest loader and tolerance engine unit-testable in isolation

The manifest loader (`conformance/tests/parity.py`) and the tolerance engine (`conformance/tests/tolerance.py`) SHALL be pure Python modules with no imports from Docker, subprocess, pytest fixtures, or the protocol container. Their public functions SHALL be importable and callable from a unit test that uses no Docker daemon.

#### Scenario: Tolerance engine imported and used without Docker

- **GIVEN** a Python interpreter with the conformance package installed
- **WHEN** a unit test imports `tolerance.numeric_diff` and calls it on hand-crafted dicts
- **THEN** the call succeeds with no Docker daemon running
- **AND** the function returns a list of `DiffEntry` records

#### Scenario: Manifest loader imported and used without Docker

- **GIVEN** a Python interpreter with the conformance package installed
- **WHEN** a unit test imports `parity.load_manifest` and calls it on a YAML string
- **THEN** the call succeeds with no Docker daemon running
- **AND** the function returns a list of `ParityCase` records

