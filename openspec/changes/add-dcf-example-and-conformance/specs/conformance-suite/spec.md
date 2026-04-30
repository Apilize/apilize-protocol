## ADDED Requirements

### Requirement: Conformance suite location and runner

The conformance suite SHALL live under `conformance/tests/` as a pytest test package and be runnable via `pytest conformance/tests/`. It SHALL NOT depend on any code in `examples/dcf-example/` other than the Docker image; the suite treats the container as a black box.

#### Scenario: Suite invocation from repo root

- **WHEN** `pytest conformance/tests/` is executed from the `apilize-protocol` repo root with a Docker daemon available
- **THEN** the suite builds the example image once
- **AND** runs every test file
- **AND** exits with code 0 when all assertions pass

### Requirement: Schema source of truth

Every JSON Schema validation in the suite SHALL load schemas directly from `spec/v1/schemas/*.schema.json` by canonical path. The suite SHALL NOT contain copies of schemas. A rename or shape change in the canonical schemas SHALL fail the suite immediately.

#### Scenario: Schemas loaded from canonical path

- **WHEN** any test validates a response against a schema
- **THEN** the schema is loaded from `<repo-root>/spec/v1/schemas/<name>.schema.json`
- **AND** validation uses `jsonschema.Draft202012Validator`

### Requirement: Per-command schema validation

The suite SHALL include one test module per protocol command (`test_spec.py`, `test_ui.py`, `test_i18n.py`, `test_validate.py`, `test_run.py`, `test_export.py`). Each module SHALL send a representative message to the container, parse the response, and validate it against the corresponding schema in `spec/v1/schemas/`.

#### Scenario: Spec response schema-valid

- **WHEN** `test_spec.py` runs against a compliant container
- **THEN** the container's response to `{"type":"spec"}` validates against `spec.schema.json`

#### Scenario: UI response schema-valid

- **WHEN** `test_ui.py` runs against a compliant container
- **THEN** the response to `{"type":"ui"}` validates against `ui.schema.json`

#### Scenario: Validate response schema-valid for both outcomes

- **WHEN** `test_validate.py` runs against a compliant container with a known-valid input and a known-invalid input
- **THEN** both responses validate against `validate.schema.json`
- **AND** the valid case has exit code 0 and `valid: true`
- **AND** the invalid case has exit code 1 and `valid: false` with non-empty `errors`

### Requirement: Run command JSONL streaming verification

`test_run.py` SHALL parse STDOUT as JSONL, verify that all lines except the last validate against `run-progress.schema.json`, and verify that the final line validates against `run-result.schema.json`.

#### Scenario: Progress lines precede result line

- **WHEN** `test_run.py` sends a valid run message and reads STDOUT line by line
- **THEN** the last non-empty line parses as JSON with `type: "result"` and validates against `run-result.schema.json`
- **AND** every preceding non-empty line parses as JSON with `type: "progress"` and validates against `run-progress.schema.json`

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

### Requirement: Exit-code contract verification

The suite SHALL include explicit assertions that the protocol exit-code contract holds: 0 for success, 1 for `validate` failure (only), 2 for runtime errors during `run`, 3 for malformed messages or unknown commands.

#### Scenario: Unknown command yields exit code 3

- **WHEN** the message `{"type":"nonexistent"}` is sent to the container
- **THEN** the process exits with code 3
- **AND** STDERR contains a JSON error object validating against `error.schema.json`

#### Scenario: Validation failure yields exit code 1

- **WHEN** `validate` is invoked with input missing required fields
- **THEN** the process exits with code 1

### Requirement: Container-image parameterization

The suite SHALL read the Docker image tag to test from a `DOCKER_IMAGE` environment variable, defaulting to the example's image (`apilize-dcf-example:test`). This allows the same suite to validate other protocol-compliant containers (e.g., production model containers) without code change.

#### Scenario: Default image used when env var unset

- **WHEN** `pytest conformance/tests/` runs with no `DOCKER_IMAGE` env var set
- **THEN** the suite builds and tests `apilize-dcf-example:test`

#### Scenario: External image used when env var set

- **WHEN** `pytest conformance/tests/` runs with `DOCKER_IMAGE=some-other-model:latest`
- **THEN** the suite skips the local docker-build step
- **AND** runs every command test against the externally provided image

### Requirement: Slash-command wrapper

A project-local slash-command at `.claude/commands/conformance.md` SHALL invoke the suite. This satisfies the `release.gates: /conformance` reference in `.drydock/config.yaml`.

#### Scenario: Slash-command file exists

- **WHEN** the change is applied
- **THEN** `.claude/commands/conformance.md` exists
- **AND** its body documents the build-then-pytest invocation

### Requirement: Test docstring convention

Every test function in the conformance suite SHALL have a docstring formatted as GIVEN / WHEN / THEN, matching the repository-wide convention from `apilize-protocol/CLAUDE.md`.

#### Scenario: Docstrings follow GIVEN/WHEN/THEN

- **WHEN** any test function is inspected
- **THEN** its docstring contains the words `GIVEN`, `WHEN`, and `THEN` in that order
