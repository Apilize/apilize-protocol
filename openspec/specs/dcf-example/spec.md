# dcf-example Specification

## Purpose

Defines the behavior of the bundled reference DCF model (`examples/dcf-example/`) — a generic discounted-cash-flow valuation for income property packaged as a Docker container that fully implements the Apilize Protocol v1 over session-mode transport.

This spec is the contract the example must honor (and the conformance suite verifies). It is also the canonical structural template for new model repos: the layout, the declarative YAML metadata, the pure-function math, the Docker entrypoint pattern. Authors of `apilize-model-{ewv,acquimod,…}` should match the shape described here.

## Requirements
### Requirement: Container packaging and entry point

The DCF example SHALL ship as a Docker image based on `python:3.12-slim` whose ENTRYPOINT runs a long-running session: it reads JSON messages from STDIN one per newline-terminated line (JSONL), dispatches by `type`, writes the response to STDOUT (single-line JSON for `spec`/`ui`/`i18n`/`validate`/`export`; JSONL stream for `run`), and continues until STDIN reaches EOF or SIGTERM is received. The container SHALL conform to `protocol-transport`.

#### Scenario: Container handles multiple messages over a single session

- **WHEN** the container is launched via `docker run --rm -i apilize-dcf-example` and two valid messages (`{"type":"spec"}\n{"type":"ui"}\n`) are piped to its STDIN
- **THEN** STDOUT contains exactly two newline-terminated JSON responses, in input order
- **AND** the container does not exit between the two responses
- **AND** the container exits with code 0 after STDIN closes

#### Scenario: Container exits cleanly on STDIN EOF

- **WHEN** the orchestrator sends one or more messages, reads their responses, then closes the container's STDIN
- **THEN** the container's `readline()` returns the empty string
- **AND** the container exits with code 0 within a reasonable time (well under one second on idle)

### Requirement: `spec` command response

The `spec` command SHALL return a SpecResponse declaring `name: "dcf-example"`, `version: "1.0.0"`, `protocolVersion: "1.0.0"`, `supportedLocales: ["en", "de"]`, `supportedExportFormats: ["xlsx", "json"]`, `ontologyRefs: ["ontology://Building", "ontology://Unit"]`, and inline `inputSchema` and `outputSchema` covering property valuation inputs and DCF outputs.

#### Scenario: Spec response declares all required protocol fields

- **WHEN** the `spec` command is invoked
- **THEN** the response includes `name`, `version`, `protocolVersion`, `inputSchema`, `outputSchema` (the five fields the protocol marks `required`)
- **AND** the response validates against `spec/v1/schemas/spec.schema.json`
- **AND** `supportedLocales` contains exactly `en` and `de`
- **AND** `supportedExportFormats` contains exactly `xlsx` and `json`

### Requirement: `ui` command response

The `ui` command SHALL return a UiResponse with two field groups (`property`, `assumptions`) referencing fields declared in `inputSchema`, plus per-field UI overrides (widget hints, helpText i18n keys) for assumption fields.

#### Scenario: UI response groups input fields

- **WHEN** the `ui` command is invoked
- **THEN** the response validates against `spec/v1/schemas/ui.schema.json`
- **AND** every field path referenced under `groups[*].fields` exists in the `inputSchema` returned by `spec`
- **AND** every i18n key referenced under `fieldOverrides[*].helpText` and `groups[*].label` is defined in both `en.yaml` and `de.yaml`

### Requirement: `i18n` command response per supported locale

The `i18n` command SHALL return a flat key-value map of localized strings for `en` and `de`, with key sets identical between locales. An unsupported locale SHALL produce a per-message error response on STDOUT (NOT a process exit) with `type: "error"`, `code: "UNSUPPORTED_LOCALE"`, and the session SHALL continue.

#### Scenario: English strings returned

- **WHEN** the message `{"type":"i18n","locale":"en"}` is sent
- **THEN** the response validates against `spec/v1/schemas/i18n.schema.json`
- **AND** the `locale` field equals `en`

#### Scenario: German strings returned

- **WHEN** the message `{"type":"i18n","locale":"de"}` is sent
- **THEN** the response validates against `spec/v1/schemas/i18n.schema.json`
- **AND** the `locale` field equals `de`
- **AND** the set of keys in `strings` is identical to the set returned for `en`

#### Scenario: Unsupported locale produces a per-message error response

- **WHEN** the message `{"type":"i18n","locale":"fr"}` is sent during a session
- **THEN** STDOUT contains a single JSON line with `type: "error"`, `code: "UNSUPPORTED_LOCALE"`, and `details.locale: "fr"`
- **AND** the response validates against `spec/v1/schemas/error.schema.json`
- **AND** the container does NOT exit
- **AND** a subsequent valid command on the same session is processed normally

### Requirement: `validate` command behavior

The `validate` command SHALL accept input data, run JSON Schema validation against the `inputSchema` declared in `spec`, and return `{valid: true, errors: []}` for valid inputs or `{valid: false, errors: [...]}` for invalid inputs. Each error object SHALL include `path` (JSONPath), `code` (SCREAMING_SNAKE_CASE), `message`, and `severity`. Both outcomes are normal command responses; the session continues regardless of validity.

#### Scenario: Valid input passes

- **WHEN** the `validate` command is invoked with a property having at least one unit and complete `assumptions` object
- **THEN** the response is `{valid: true, errors: []}`
- **AND** the container does NOT exit; the session continues

#### Scenario: Missing required field is reported, session continues

- **WHEN** the `validate` command is invoked with input missing the `assumptions` object
- **THEN** the response has `valid: false`
- **AND** at least one error has `path` referencing the missing field
- **AND** the container does NOT exit
- **AND** a subsequent command on the same session is processed normally

### Requirement: `run` command streaming and DCF computation

The `run` command SHALL stream JSONL output: zero or more `{type: "progress", percent, message?, stage?}` lines followed by exactly one terminal `{type: "result", data: <DCFResult>}` line. The `data` payload SHALL contain `npv` (number), `irr` (number or null), `terminal_value` (number), and `cash_flows` (array of `{year, noi, dcf}` objects of length equal to `holding_period_years`). After the terminal `result` line, the container is ready to read the next message.

#### Scenario: Run produces progress lines then a result line

- **WHEN** the `run` command is invoked with valid property input and `holding_period_years: 5`
- **THEN** the last STDOUT line for this command is a JSON object with `type: "result"`
- **AND** `data.cash_flows` has exactly 5 entries
- **AND** every line before the result has `type: "progress"`
- **AND** the container does NOT exit; the session continues for the next message

#### Scenario: Run with invalid input returns single-line ValidateResponse, session continues

- **WHEN** the `run` command is invoked with input that does not pass schema validation
- **THEN** STDOUT contains a single JSON line with `valid: false` and a non-empty `errors` array (NOT a streaming progress/result response)
- **AND** the container does NOT exit
- **AND** a subsequent valid command is processed normally

#### Scenario: Degenerate input returns null IRR

- **WHEN** the `run` command receives input where Newton-Raphson IRR cannot converge or no `purchase_price_eur` is provided
- **THEN** `data.irr` is `null`
- **AND** `data.npv` is still computed as a finite number

#### Scenario: NPV calculation matches reference

- **WHEN** the `run` command is invoked with one unit at 10000 EUR/month, holding period 5 years, discount rate 0.08, op-ex ratio 0.30, exit cap rate 0.06
- **THEN** the returned `npv` equals the value computed by the pure-function `dcf.npv()` invoked directly on the same inputs (within 1e-6 absolute tolerance)

### Requirement: `export` command formats

The `export` command SHALL write a file at `outputPath` in the requested `format` (`xlsx` or `json`) and respond with `{format, outputPath, byteSize}`. Unsupported formats SHALL produce a per-message error response with `type: "error"`, `code: "UNSUPPORTED_FORMAT"`. Missing or non-string `outputPath` SHALL produce a per-message error with `code: "INPUT_ERROR"`. The session SHALL continue after either error.

#### Scenario: JSON export writes the full DCFResult

- **WHEN** the `export` command is invoked with `format: "json"` and a writable `outputPath`
- **THEN** the file at `outputPath` is valid JSON
- **AND** parsing it yields the same `npv`, `irr`, `terminal_value`, `cash_flows` produced by `run`
- **AND** the response `byteSize` matches the actual file size on disk

#### Scenario: XLSX export contains live Excel formulas

- **WHEN** the `export` command is invoked with `format: "xlsx"` and a writable `outputPath`
- **THEN** the file at `outputPath` is a valid xlsx workbook openable by openpyxl
- **AND** the workbook contains an `Inputs` sheet with literal assumption values
- **AND** the workbook contains a `DCF` sheet with formula strings (cells whose value starts with `=`) referencing `Inputs` cells for at least the NOI and terminal-value rows
- **AND** the workbook contains an NPV cell whose formula string contains the substring `NPV(`

#### Scenario: Unknown format produces per-message error, session continues

- **WHEN** the `export` command is invoked with `format: "pdf"`
- **THEN** STDOUT contains a single JSON line with `type: "error"`, `code: "UNSUPPORTED_FORMAT"`, `details.format: "pdf"`
- **AND** the response validates against `spec/v1/schemas/error.schema.json`
- **AND** the container does NOT exit

### Requirement: Unknown command handling

A message whose `type` field is not in the model's known command set SHALL produce a per-message error response on STDOUT with `type: "error"`, a `code` matching `^[A-Z][A-Z0-9_]*$`, and a non-empty `message`. The session SHALL continue.

#### Scenario: Unknown command type produces structured per-message error

- **WHEN** the message `{"type":"this-command-does-not-exist"}` is sent during a session
- **THEN** STDOUT contains a single JSON line with `type: "error"` and `code: "UNKNOWN_COMMAND"`
- **AND** the response validates against `spec/v1/schemas/error.schema.json`
- **AND** the container does NOT exit
- **AND** a subsequent valid command on the same session is processed normally

### Requirement: Process exit codes describe session lifecycle

The container SHALL emit process exit codes consistent with the protocol-transport contract: 0 for clean session end (EOF received, or SIGTERM during idle), 2 for fatal mid-session runtime errors that bypass per-message reporting, 3 for fatal session-init errors. The container SHALL NOT exit with a non-zero code in response to a per-command error condition (validation failure, unknown command, unsupported locale, unsupported format).

#### Scenario: Session ending with EOF returns exit code 0

- **WHEN** the orchestrator sends one or more valid messages, reads responses, and closes STDIN
- **THEN** the container exits with code 0

#### Scenario: Per-message errors do not affect exit code

- **WHEN** the orchestrator sends a sequence including invalid validate input, unknown command, and unsupported locale, reads each response, then closes STDIN
- **THEN** the container exits with code 0
- **AND** all per-message errors were reported on STDOUT

### Requirement: Pure-function DCF math is unit-testable in isolation

The DCF business logic (`gross_rent_annual`, `noi`, `cash_flows`, `terminal_value`, `npv`, `irr`) SHALL be implemented as pure functions in `model/dcf.py` operating on typed dataclasses, importable and callable without any protocol I/O, Docker, or YAML loading. Unit tests under `examples/dcf-example/tests/unit/` SHALL exercise each function independently and run via plain `pytest examples/dcf-example/tests/`.

#### Scenario: NPV unit test

- **WHEN** `dcf.npv(cash_flows=[100, 100, 100], discount_rate=0.10, terminal_value=0)` is called directly
- **THEN** the returned value equals 248.685... (within 1e-3) computed by the standard DCF formula

#### Scenario: IRR convergence

- **WHEN** `dcf.irr(cash_flows=[100, 100, 100], terminal_value=1000, initial_outlay=1200)` is called
- **THEN** the returned value is a finite float between 0 and 1

#### Scenario: IRR non-convergence returns None

- **WHEN** `dcf.irr` is called on a cash flow series with no sign change and no terminal payment
- **THEN** the returned value is `None`

### Requirement: Declarative metadata files

The example SHALL place the SpecResponse content in `data/spec.yaml`, the UiResponse content in `data/ui.yaml`, and per-locale strings in `data/i18n/{en,de}.yaml`. Command handlers SHALL load these files at runtime via `yaml.safe_load` and serialize their content as-is (no Python dict literals as a source of truth for protocol metadata). lru_cache SHALL be used so files are read once per session, not once per message.

#### Scenario: Editing spec.yaml propagates without code change

- **WHEN** the `description` field in `data/spec.yaml` is edited
- **AND** the container is rebuilt and the `spec` command invoked
- **THEN** the new description appears in the response without any Python code modification

