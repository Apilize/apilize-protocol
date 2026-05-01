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

