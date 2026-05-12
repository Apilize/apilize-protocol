# python-sdk Specification

## Purpose

Codifies the Python authoring surface for Apilize Protocol v1 models. Where the `protocol-transport` capability defines *how* messages flow on the wire and the `model-metadata` capability defines *what* a model declares about itself, `python-sdk` defines *the Python library a model author imports* to build a conformant container with minimal boilerplate.

The SDK is published as `apilize-protocol` on PyPI and imported as `apilize_protocol`. A model author subclasses `Model`, overrides `handle_run` and (optionally) `handle_export`, and calls `Model.main()` from their `__main__.py`. The SDK handles the session loop, JSON-Lines framing, error envelopes, exit codes, and default implementations of the metadata commands (`spec`, `ui`, `i18n`, `validate`).

The current SDK release tracks Protocol v1.1. Additive SDK features (decorator APIs, logging helpers, async support) are documented as extensions to this capability.

## Requirements

### Requirement: SDK provides a `Model` base class for authoring v1 models

The package `apilize_protocol` SHALL export a `Model` base class. Authors subclass `Model` to author an Apilize Protocol v1 model. The subclass overrides `handle_run` and `handle_export` to provide model-specific behavior; default implementations of `handle_spec`, `handle_ui`, `handle_i18n`, and `handle_validate` SHALL be provided by `Model` and read from the `data/` directory adjacent to the subclass's module.

`Model.handle_run` and `Model.handle_export` on the base class SHALL raise `NotImplementedError` when invoked, ensuring authors implement them explicitly.

#### Scenario: Minimal model subclass authors a working container

- **GIVEN** a Python file with `class FooModel(Model): def handle_run(self, msg): yield {"type": "result", "data": {}}`
- **WHEN** the model is launched via `FooModel.main()`
- **THEN** the model serves the session loop, accepts a `run` message, and emits a valid `result` line
- **AND** authors did not need to override `handle_spec`, `handle_ui`, `handle_i18n`, or `handle_validate`

#### Scenario: Unimplemented `handle_run` surfaces as per-message error

- **GIVEN** a `Model` subclass that does not override `handle_run`
- **WHEN** a `run` command message is received
- **THEN** the SDK emits a single-line `{"type": "error", "code": "RUNTIME_ERROR", ...}` response on STDOUT
- **AND** the session continues for subsequent messages

### Requirement: SDK runs the session loop with correct lifecycle semantics

`Model.serve()` SHALL run the session loop as specified by the `protocol-transport` capability: read JSON Lines from STDIN, dispatch by message `type`, emit response(s) on STDOUT, continue until STDIN reaches EOF or SIGTERM is received. The method SHALL return the process exit code (0 on clean termination, 2 on fatal runtime error mid-session, 3 on session-init failure).

`Model.main()` SHALL be a class method that constructs an instance and calls `serve()`, intended as the one-line entry point invoked from a model's `__main__.py`.

#### Scenario: Clean session exit on STDIN EOF

- **GIVEN** a model serving a session
- **WHEN** STDIN is closed after the model has finished responding to the last message
- **THEN** `Model.serve()` returns exit code 0
- **AND** STDERR contains no output

#### Scenario: SIGTERM during idle exits with code 0

- **GIVEN** a model serving a session and awaiting the next message on STDIN
- **WHEN** SIGTERM is delivered to the process
- **THEN** `Model.serve()` returns exit code 0 within the Docker stop grace period

#### Scenario: Per-message error does not terminate the session

- **GIVEN** a model serving a session whose `handle_run` raises an unhandled exception
- **WHEN** a `run` command arrives that triggers the exception
- **THEN** the SDK emits a single-line `{"type": "error", ...}` response on STDOUT
- **AND** the session continues to process subsequent messages
- **AND** the eventual exit code remains 0 on clean STDIN EOF

#### Scenario: Streaming run failure emits terminal result line

- **GIVEN** a `handle_run` generator that yields one or more progress lines then raises an exception
- **WHEN** the SDK drives the generator and catches the exception
- **THEN** STDOUT contains the emitted progress lines followed by a `{"type": "error", ...}` envelope
- **AND** STDOUT contains a terminal `{"type": "result", "data": {}}` line so a streaming client that waits for `type == "result"` does not hang
- **AND** the session continues

### Requirement: SDK validates command-input payloads before invoking handlers

When a `validate`, `run`, or `export` command message arrives, the SDK SHALL validate `msg["input"]` against `spec.inputSchema` (read from the model's `data/spec.yaml`) using the `jsonschema` library against the canonical v1 input schemas. If validation fails:

- For `validate`: emit a `ValidateResponse` with `{valid: false, errors: [...]}` and do not invoke `handle_validate`.
- For `run`: emit a single-line `ValidateResponse` (NOT a streaming `progress`/`result` response) and do not invoke `handle_run`.
- For `export`: emit a single-line `ValidateResponse` and do not invoke `handle_export`.

If validation succeeds, the SDK SHALL invoke the corresponding handler. Authors do not call validation logic manually inside their handlers.

#### Scenario: Invalid run input short-circuits to ValidateResponse

- **GIVEN** a model whose `spec.inputSchema` requires field `property_name`
- **WHEN** a `run` message arrives with input that omits `property_name`
- **THEN** the SDK emits a single-line `{valid: false, errors: [{path: "$.property_name", code: "REQUIRED", ...}]}` on STDOUT
- **AND** the model's `handle_run` is not invoked
- **AND** the session continues

#### Scenario: Valid run input invokes the handler

- **GIVEN** a model whose `spec.inputSchema` accepts the incoming payload
- **WHEN** a `run` message arrives with valid input
- **THEN** the SDK invokes `handle_run(msg)` and streams its yielded messages on STDOUT
- **AND** the terminal `{"type": "result", ...}` line ends the stream

#### Scenario: Validator errors render as SCREAMING_SNAKE_CASE codes

- **GIVEN** a schema that fires a camelCase jsonschema validator (e.g., `maxItems`, `additionalProperties`)
- **WHEN** validation produces an error
- **THEN** the error `code` field is SCREAMING_SNAKE_CASE (`MAX_ITEMS`, `ADDITIONAL_PROPERTIES`)
- **AND** matches the pattern `^[A-Z][A-Z0-9_]*$`

### Requirement: SDK enforces STDOUT/STDERR discipline per the transport contract

Successful responses, per-message errors, and streaming `progress`/`result` lines SHALL be emitted only on STDOUT, one JSON object per line, newline-terminated. STDERR SHALL be used only for session-fatal conditions (per the `protocol-transport` capability's `errorReporting.sessionFatal`). The SDK SHALL NOT write to STDOUT outside its own emitter functions, and SHALL NOT write to STDERR during normal session operation.

The SDK's `Dockerfile.template` SHALL set `ENV PYTHONUNBUFFERED=1` to guarantee line-buffered STDOUT for the entire Python process lifetime in container.

#### Scenario: Clean session leaves STDERR empty

- **GIVEN** a model serving a session that processes multiple messages successfully
- **WHEN** STDIN is closed
- **THEN** STDERR contains zero bytes
- **AND** the exit code is 0

#### Scenario: Broken pipe during write terminates cleanly

- **GIVEN** a session whose orchestrator closes its read end of the pipe mid-write
- **WHEN** the SDK's emitter raises `BrokenPipeError`
- **THEN** the session loop catches the exception and returns exit code 0
- **AND** STDERR contains no fatal-error message

#### Scenario: Session-fatal error writes to STDERR

- **GIVEN** a model serving a session
- **WHEN** an unrecoverable runtime error occurs that the per-message error handler cannot convert into a structured response
- **THEN** a structured error message is written to STDERR
- **AND** the process exits with code 2

### Requirement: SDK exports typed dataclasses for response construction

The package SHALL export the following dataclasses as part of its public API: `SpecResponse`, `UiResponse`, `I18nResponse`, `ValidateResponse`, `ValidationError`, `RunProgress`, `RunResult`, `ExportResponse`, `ProtocolError`. Each dataclass SHALL provide a `.to_dict()` method that returns a JSON-serializable dict matching the corresponding schema in `spec/v1/schemas/`.

Type hints on dataclass fields SHALL match the JSON Schema types (`str`, `int`, `float`, `bool`, `dict`, `list`, `Optional[...]` for optional fields).

#### Scenario: Construct and serialize a SpecResponse

- **GIVEN** a Python program that imports `SpecResponse` from `apilize_protocol`
- **WHEN** the program constructs `SpecResponse(name="foo", version="1.0.0", protocolVersion="1.1.0", inputSchema={}, outputSchema={})` and calls `.to_dict()`
- **THEN** the resulting dict validates against `spec.schema.json`

#### Scenario: Streaming run via dataclass builders

- **GIVEN** a `handle_run` implementation that yields `RunProgress(stage="warmup", percent=10).to_dict()` followed by `RunResult(data={"npv": 100}).to_dict()`
- **WHEN** the SDK processes the generator
- **THEN** STDOUT contains one progress line and one result line, both validating against their respective schemas

### Requirement: SDK exports a public exception hierarchy

The package SHALL export the following exceptions: `ApilizeProtocolError` (base), `UnsupportedLocaleError`, `UnsupportedFormatError`, `InputValidationError`, `MissingFieldError`. When a `Model` handler raises one of these, the SDK SHALL convert it into a per-message error response with the appropriate canonical code on STDOUT:

- `UnsupportedLocaleError` → `code: "UNSUPPORTED_LOCALE"`, `details: {locale: ...}`
- `UnsupportedFormatError` → `code: "UNSUPPORTED_FORMAT"`, `details: {format: ...}`
- `InputValidationError` → `code: "VALIDATION_ERROR"`, plus the carried errors array
- `MissingFieldError` → `code: "INPUT_ERROR"`, `details: {field: ...}`
- Any other unhandled `Exception` → `code: "RUNTIME_ERROR"`

#### Scenario: Unsupported locale produces canonical error code

- **GIVEN** a model whose `data/i18n/` directory does not contain `fr.yaml`
- **WHEN** an `i18n` command arrives with `locale: "fr"`
- **THEN** the default `handle_i18n` raises `UnsupportedLocaleError(locale="fr")`
- **AND** the SDK emits `{"type": "error", "code": "UNSUPPORTED_LOCALE", "details": {"locale": "fr"}, ...}` on STDOUT
- **AND** the session continues

### Requirement: SDK bundles canonical v1 JSON Schemas as package data

The installed `apilize_protocol` package SHALL contain the v1 JSON Schemas (`spec.schema.json`, `ui.schema.json`, `i18n.schema.json`, `validate.schema.json`, `run-progress.schema.json`, `run-result.schema.json`, `error.schema.json`, `export.schema.json`, `message.schema.json`, `defs.schema.json`) accessible at runtime as package data under `apilize_protocol/schemas/v1/`. The source-tree representation MAY use symlinks to the canonical `spec/v1/schemas/` directory; build artifacts (sdist, wheel) SHALL contain the resolved file contents.

A CI test SHALL assert that schemas accessible via `apilize_protocol` package data are byte-identical to the canonical `spec/v1/schemas/` files.

#### Scenario: Schemas accessible via importlib.resources

- **GIVEN** the SDK installed via pip
- **WHEN** a program calls `importlib.resources.files("apilize_protocol.schemas.v1") / "spec.schema.json"`
- **THEN** the resource resolves to a readable file containing the canonical spec.schema.json contents

#### Scenario: Source-tree schemas stay in sync with canonical

- **GIVEN** the SDK source tree
- **WHEN** the CI test `test_schemas_in_sync` runs
- **THEN** every schema file under `sdk/python/src/apilize_protocol/schemas/v1/` resolves to a file whose contents are byte-identical to the corresponding file under `spec/v1/schemas/`

### Requirement: SDK ships a Dockerfile template for model packaging

The `sdk/python/` directory SHALL contain a `Dockerfile.template` file. The template SHALL:

- Use a slim Python base image (e.g., `python:3.12-slim`).
- Set `ENV PYTHONUNBUFFERED=1` for line-buffered STDOUT.
- Install the model's `pyproject.toml` dependencies (which include `apilize-protocol` as a dep).
- Copy the model source and `data/` directory.
- Set `ENTRYPOINT ["python", "-m", "model"]` (or the equivalent for the model's module name).

Model authors copy this template into their own repository and adapt it to their specific module name and additional dependencies. The template is not used as a `FROM` base; there is no published `apilize-python-base` image in v1.x.

#### Scenario: Dockerfile.template exists with required directives

- **GIVEN** the `sdk/python/` directory
- **WHEN** a reader inspects `sdk/python/Dockerfile.template`
- **THEN** the file is present
- **AND** it contains the directive `ENV PYTHONUNBUFFERED=1`
- **AND** it sets `ENTRYPOINT` to invoke the model module

### Requirement: SDK provides a reference `hello-valuation` model passing conformance

The `examples/hello-valuation/` directory SHALL contain a working Apilize Protocol v1 model that:

- Authors all six commands via the SDK (with default implementations for spec/ui/i18n/validate and explicit `handle_run`/`handle_export` overrides).
- Uses the same input/output schema shape as `examples/dcf-example/` so the existing conformance fixtures (`valid_input.json`, `invalid_input.json`) apply without modification.
- Implements a trivial calculation (sum of monthly rents over horizon) — demonstrating that a model with no domain math can still be a valid Apilize Protocol model.
- Contains less than 100 lines of model-specific Python glue (excluding `data/` YAML files, Dockerfile, pyproject.toml).
- Passes the protocol-conformance subset of the harness suite when launched with `DOCKER_IMAGE=apilize-hello-valuation`. Tests that assert DCF-example-specific worksheet content (xlsx with NPV formulas in Inputs/DCF sheets) are expected to skip when the model does not declare xlsx in `supportedExportFormats`.

#### Scenario: Hello-valuation passes conformance suite (with xlsx skipped)

- **GIVEN** the `examples/hello-valuation/` directory built into a Docker image tagged `apilize-hello-valuation`
- **WHEN** `DOCKER_IMAGE=apilize-hello-valuation pytest conformance/tests/` is run
- **THEN** all protocol-level conformance tests pass
- **AND** the xlsx-formula test is skipped (model declares JSON-only export)

#### Scenario: Hello-valuation model code stays under 100 LoC

- **GIVEN** the `examples/hello-valuation/model/` directory
- **WHEN** lines of Python source (excluding blank lines and comments) are counted across all `.py` files
- **THEN** the total is less than 100 lines

### Requirement: Existing dcf-example refactored onto the SDK

The `examples/dcf-example/model/` directory SHALL be refactored such that the model uses the SDK's `Model` base class and SDK-provided default implementations for `handle_spec`, `handle_ui`, `handle_i18n`, and `handle_validate`. The model's `__main__.py` SHALL be reduced to a one-line entry point invoking `Model.main()`. The DCF-specific math modules (`dcf.py`, `export_json.py`, `export_xlsx.py`) SHALL remain unchanged in their domain logic.

After refactoring, the dcf-example SHALL pass the full conformance suite without any test changes that affect protocol semantics — the conformance tests assert against the wire contract, not against the implementation strategy. Minor harness changes that decouple tests from the specific example name (e.g., replacing `assert response["name"] == "dcf-example"` with `assert "name" in response`) are permitted to support the additional hello-valuation conformance target.

#### Scenario: Refactored dcf-example passes existing conformance

- **GIVEN** `examples/dcf-example/` refactored onto the SDK
- **WHEN** `pytest conformance/tests/` is run with the default `DOCKER_IMAGE` build of dcf-example
- **THEN** all 31 conformance tests pass

#### Scenario: Refactored dcf-example contains no session-loop boilerplate

- **GIVEN** the refactored `examples/dcf-example/model/__main__.py`
- **WHEN** a reader inspects the file
- **THEN** it contains no `for line in sys.stdin` loop, no SIGTERM handler, and no JSON Lines emitter
- **AND** the entry calls `DCFModel.main()` (or equivalent SDK-provided entry point)
