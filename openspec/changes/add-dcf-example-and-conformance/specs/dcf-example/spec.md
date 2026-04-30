## ADDED Requirements

### Requirement: Container packaging and entry point

The DCF example SHALL ship as a Docker image based on `python:3.12-slim` whose ENTRYPOINT reads a single JSON message from STDIN, dispatches by `type`, writes the response to STDOUT (JSONL for `run`, single-line JSON for all other commands), and exits with the protocol-defined exit code (0/1/2/3).

#### Scenario: Container reads STDIN and writes STDOUT

- **WHEN** the container is launched via `docker run --rm -i apilize-dcf-example` and a valid `{"type":"spec"}` message is piped to its STDIN
- **THEN** STDOUT contains a single JSON line conforming to `spec/v1/schemas/spec.schema.json`
- **AND** the process exits with code 0
- **AND** STDERR is empty

#### Scenario: Unknown command produces structured error

- **WHEN** a message with an unrecognized `type` is sent to the container
- **THEN** STDERR contains a JSON object conforming to `spec/v1/schemas/error.schema.json` with `code` matching `^[A-Z][A-Z0-9_]*$`
- **AND** the process exits with code 3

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

The `i18n` command SHALL return a flat key-value map of localized strings for `en` and `de`, with key sets identical between locales. An unsupported locale SHALL cause exit code 3.

#### Scenario: English strings returned

- **WHEN** the message `{"type":"i18n","locale":"en"}` is sent
- **THEN** the response validates against `spec/v1/schemas/i18n.schema.json`
- **AND** the `locale` field equals `en`

#### Scenario: German strings returned

- **WHEN** the message `{"type":"i18n","locale":"de"}` is sent
- **THEN** the response validates against `spec/v1/schemas/i18n.schema.json`
- **AND** the `locale` field equals `de`
- **AND** the set of keys in `strings` is identical to the set returned for `en`

#### Scenario: Unsupported locale rejected

- **WHEN** the message `{"type":"i18n","locale":"fr"}` is sent
- **THEN** the process exits with code 3
- **AND** STDERR contains a structured error

### Requirement: `validate` command behavior

The `validate` command SHALL accept input data, run JSON Schema validation against the `inputSchema` declared in `spec`, and return `{valid: true, errors: []}` with exit code 0 for valid inputs or `{valid: false, errors: [...]}` with exit code 1 for invalid inputs. Each error object SHALL include `path` (JSONPath), `code` (SCREAMING_SNAKE_CASE), `message`, and `severity`.

#### Scenario: Valid input passes

- **WHEN** the `validate` command is invoked with a property having at least one unit and complete `assumptions` object
- **THEN** the response is `{valid: true, errors: []}`
- **AND** the process exits with code 0

#### Scenario: Missing required field fails

- **WHEN** the `validate` command is invoked with input missing the `assumptions` object
- **THEN** the response has `valid: false`
- **AND** at least one error has `path` referencing the missing field
- **AND** the process exits with code 1

### Requirement: `run` command streaming and DCF computation

The `run` command SHALL stream JSONL output: zero or more `{type: "progress", percent, message?, stage?}` lines followed by exactly one terminal `{type: "result", data: <DCFResult>}` line. The `data` payload SHALL contain `npv` (number), `irr` (number or null), `terminal_value` (number), and `cash_flows` (array of `{year, noi, dcf}` objects of length equal to `holding_period_years`).

#### Scenario: Run produces a result line

- **WHEN** the `run` command is invoked with valid property input and `holding_period_years: 5`
- **THEN** the last STDOUT line is a JSON object with `type: "result"`
- **AND** `data.cash_flows` has exactly 5 entries
- **AND** every line before the last has `type: "progress"`
- **AND** the process exits with code 0

#### Scenario: Degenerate input returns null IRR

- **WHEN** the `run` command receives input where Newton-Raphson IRR cannot converge
- **THEN** `data.irr` is `null`
- **AND** `data.npv` is still computed as a finite number
- **AND** the process still exits with code 0

#### Scenario: NPV calculation matches reference

- **WHEN** the `run` command is invoked with one unit at 10000 EUR/month, holding period 5 years, discount rate 0.08, op-ex ratio 0.30, exit cap rate 0.06
- **THEN** the returned `npv` equals the value computed by the pure-function `dcf.npv()` invoked directly on the same inputs (within 1e-6 absolute tolerance)

### Requirement: `export` command formats

The `export` command SHALL write a file at `outputPath` in the requested `format` (`xlsx` or `json`), respond with `{format, outputPath, byteSize}`, and exit with code 0. Unsupported formats SHALL exit with code 3.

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

#### Scenario: Unknown format rejected

- **WHEN** the `export` command is invoked with `format: "pdf"`
- **THEN** the process exits with code 3
- **AND** STDERR contains a structured error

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

The example SHALL place the SpecResponse content in `data/spec.yaml`, the UiResponse content in `data/ui.yaml`, and per-locale strings in `data/i18n/{en,de}.yaml`. Command handlers SHALL load these files at runtime via `yaml.safe_load` and serialize their content as-is (no Python dict literals as a source of truth for protocol metadata).

#### Scenario: Editing spec.yaml propagates without code change

- **WHEN** the `description` field in `data/spec.yaml` is edited
- **AND** the container is rebuilt and the `spec` command invoked
- **THEN** the new description appears in the response without any Python code modification
