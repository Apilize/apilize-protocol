# protocol-transport Specification

## Purpose

Defines the wire-level lifecycle of an Apilize Protocol v1 model container: how the orchestrator and the container exchange JSON messages over STDIN/STDOUT, how sessions begin and end, how per-message errors are reported without terminating the session, and what the process exit codes mean.

This capability is the contract every conformance-tested model implements and every orchestrator depends on. Schemas in `spec/v1/schemas/` define message *shapes*; this spec defines the *protocol* — sequencing, framing, lifecycle, and error semantics — that frames those shapes.

## Requirements
### Requirement: Session-based transport over STDIN/STDOUT

A model container SHALL implement Apilize Protocol v1 as a long-running session: it reads zero or more JSON messages from STDIN over its lifetime, emits a response on STDOUT for each, and continues serving until STDIN reaches EOF or the process is terminated. The container SHALL NOT exit after the first message.

#### Scenario: Container serves multiple commands over a single session

- **WHEN** the platform pipes two JSON messages on separate lines to the same `docker run -i` invocation (e.g. `{"type":"spec"}\n{"type":"ui"}\n`)
- **THEN** the container emits two responses on STDOUT, one per input message, in input order
- **AND** the container does not exit between the two responses

### Requirement: JSONL framing on STDIN

Each input message SHALL be a single JSON document terminated by a newline character (LF, U+000A). One message occupies one line. Empty lines (zero non-whitespace characters before the newline) SHALL be ignored. Models SHALL NOT accept embedded raw newlines inside JSON string values; senders rely on standard JSON escape (`\\n`) for any newlines within string content.

#### Scenario: Two messages on adjacent lines

- **WHEN** the input stream contains `{"type":"spec"}\n{"type":"ui"}\n`
- **THEN** the container parses two messages and emits two responses

#### Scenario: Empty line is ignored

- **WHEN** the input stream contains `{"type":"spec"}\n\n{"type":"ui"}\n`
- **THEN** the container emits exactly two responses (the blank line is treated as a no-op, not an error)

### Requirement: STDOUT framing per command

A response to `spec`, `ui`, `i18n`, `validate`, or `export` SHALL be emitted as exactly one line of JSON on STDOUT, terminated by a newline. A response to `run` SHALL be emitted as JSON Lines: zero or more lines of `{"type":"progress", …}` followed by exactly one terminal line of `{"type":"result", …}`. After the terminal `result` line, the container is ready to receive the next message.

#### Scenario: Single-line response for spec

- **WHEN** the platform sends `{"type":"spec"}` on STDIN
- **THEN** STDOUT contains exactly one newline-terminated line, parseable as a JSON object validating against `spec.schema.json`

#### Scenario: JSONL response for run

- **WHEN** the platform sends a `run` message
- **THEN** STDOUT contains zero or more progress-typed lines followed by exactly one result-typed line
- **AND** after the result line, the container is ready to read the next message

### Requirement: Graceful shutdown on STDIN EOF

When STDIN reaches EOF (the orchestrator closes its write-end), the container SHALL finish any in-flight message processing, flush STDOUT, and exit with code 0. The container SHALL NOT continue running after EOF.

#### Scenario: Container exits 0 when stdin closes

- **WHEN** the orchestrator closes the container's STDIN after sending one or more messages and reading their responses
- **THEN** the container exits with code 0 within a reasonable time (implementation-specific, but typically under one second after stdin EOF)

### Requirement: Forcible shutdown via SIGTERM

When the container receives SIGTERM (typically from `docker stop`), it SHALL attempt to finish the in-flight message and exit with code 0. If the container is idle (waiting for the next message) when SIGTERM arrives, it SHALL exit immediately with code 0. The Docker grace period before SIGKILL applies as configured by the orchestrator.

#### Scenario: SIGTERM during idle wait

- **GIVEN** a container that has just emitted a response and is awaiting the next message on STDIN
- **WHEN** SIGTERM is delivered to the container process
- **THEN** the container exits with code 0 within Docker's stop grace period

### Requirement: Per-message error reporting on STDOUT

Errors that pertain to a single command MUST be reported as part of that command's response on STDOUT, and the session SHALL continue. The session SHALL NOT terminate due to a per-command error. Specifically:

- A `validate` failure SHALL emit `{valid: false, errors: [...]}` and the session continues.
- A `run` invocation with invalid input SHALL emit a single-line response of the same `{valid: false, errors: [...]}` shape (rather than the streaming `progress`/`result` JSONL) and the session continues.
- An unknown command type, unsupported locale, unsupported export format, or unhandled handler exception SHALL emit a single-line `{type: "error", code: SCREAMING_SNAKE, message: "...", details: {...}}` validating against `error.schema.json` (with the additional `type: "error"` discriminator) on STDOUT, and the session continues.

#### Scenario: Validate failure does not end session

- **GIVEN** a session that has just received a `validate` message with invalid input
- **WHEN** the container responds with `{valid: false, errors: [...]}`
- **THEN** the session continues
- **AND** a subsequent `spec` message is processed normally

#### Scenario: Unknown command does not end session

- **GIVEN** a session
- **WHEN** the platform sends `{"type":"unknown-command"}`
- **THEN** the container responds with a single-line JSON error object on STDOUT containing `type: "error"` and a SCREAMING_SNAKE code
- **AND** the session continues
- **AND** a subsequent valid command is processed normally

### Requirement: Process exit codes describe session lifecycle

Process exit codes SHALL describe the session's terminal state, not per-message outcomes:

- `0` — clean session termination (EOF received, or SIGTERM during idle / mid-message with successful completion).
- `2` — fatal runtime error that aborted the session (out-of-memory, unrecoverable handler exception that bypassed structured per-message reporting). The model SHOULD still attempt to emit a structured error on STDERR before terminating.
- `3` — fatal session-init error: STDIN closed or unreadable before the model could read the first message; or first input bytes were unparseable as JSONL framing. Reserved for sessions that never reached steady state.

The codes `1`, `4`, `5`, `6`, `7` are NOT used at the process level; they collide with per-message semantics.

#### Scenario: Clean session ends with exit 0

- **WHEN** the orchestrator sends two valid messages, reads both responses, then closes STDIN
- **THEN** the container exits with code 0

#### Scenario: Unhandled exception ends session with exit 2

- **WHEN** a handler raises an unrecoverable exception that the dispatcher's safety net cannot convert into a structured per-message error
- **THEN** the container emits a structured error on STDERR
- **AND** exits with code 2

### Requirement: Request-response pairing

For every message accepted on STDIN, the container SHALL emit exactly one logical response (one JSON line for non-streaming commands; one JSONL stream terminated by a `result` line for `run`) before reading the next message from STDIN. The orchestrator SHALL wait for the response before sending the next message.

#### Scenario: Sequential messages get sequential responses

- **WHEN** the orchestrator sends three messages back-to-back without waiting
- **THEN** the container emits three responses in input order, each complete before the next begins

