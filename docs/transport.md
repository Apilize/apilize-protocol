# Apilize Protocol v1 — Transport Lifecycle

Apilize Protocol containers run as **long-running sessions** over Docker's
STDIN/STDOUT pipes. The orchestrator launches one container per session,
sends one or more JSON messages on STDIN, reads JSON (or JSON Lines)
responses on STDOUT, and ends the session by closing STDIN (graceful) or
sending SIGTERM (forcible).

This page is a self-contained walkthrough of the lifecycle. The normative
contract lives in [`spec/v1/protocol.yaml`](../spec/v1/protocol.yaml).

## Session lifecycle

```
   Orchestrator                              Container
        │                                        │
        │  docker run -i <image>                 │
        │ ─────────────────────────────────────► │  start, await first message on STDIN
        │                                        │
        │  {"type":"spec"}\n                     │
        │ ─────────────────────────────────────► │
        │                                        │  read line, dispatch, write response
        │  {"name":"…", …}\n                     │
        │ ◄───────────────────────────────────── │
        │                                        │
        │  {"type":"i18n","locale":"en"}\n       │
        │ ─────────────────────────────────────► │
        │                                        │
        │  {"locale":"en","strings":{…}}\n       │
        │ ◄───────────────────────────────────── │
        │                                        │
        │  close stdin (EOF)                     │
        │ ─────────────────────────────────────► │  readline() == "" → graceful exit
        │                                        │
        │                                        ▼
        │                                  exit code 0
```

## Framing

### Input — JSONL on STDIN

Each input message is a single JSON document terminated by a newline.

```
{"type":"spec"}
{"type":"i18n","locale":"en"}
{"type":"run","input":{...}}
```

Empty lines are ignored. Embedded raw newlines inside JSON string values
are forbidden — senders use the standard `\n` JSON escape.

### Output — single-line or JSONL on STDOUT

| Command | Response framing |
|---------|------------------|
| `spec`, `ui`, `i18n`, `validate`, `export` | One newline-terminated JSON line. |
| `run` | JSON Lines: zero or more `{"type":"progress",...}` lines, then exactly one terminal `{"type":"result",...}` line. |

After the terminal response of any command, the container reads the next
message.

## Errors

There are **two error channels**:

### Per-message errors (STDOUT) — session continues

Most error conditions are reported as the command's response on STDOUT,
and the session continues:

- `validate` failure → `{"valid": false, "errors": [...]}`. **Not** an
  error envelope — this is the canonical validate response shape.
- `run` with invalid input → single-line `{"valid": false, "errors": [...]}`
  (NOT a streaming `progress`/`result` response).
- Unknown command, unsupported locale, unsupported export format,
  unhandled handler exception → single-line response of shape
  `{"type": "error", "code": "SCREAMING_SNAKE", "message": "...", "details": {...}}`
  conforming to [`error.schema.json`](../spec/v1/schemas/error.schema.json),
  with `type: "error"` as the discriminator.

### Session-fatal errors (STDERR + exit ≠ 0)

Genuinely unrecoverable conditions terminate the session:

- Out-of-memory or other resource exhaustion → STDERR JSON, exit code 2.
- Unhandled exception that bypasses the dispatcher's safety net →
  STDERR JSON, exit code 2.
- STDIN closes or unreadable before the first message could be
  processed → STDERR JSON, exit code 3.

## Shutdown

### Graceful — close STDIN

When the orchestrator finishes the session, it closes its write-end of
the container's STDIN. The container's `readline()` returns the empty
string (EOF); the container finishes any in-flight message, flushes
STDOUT, and exits with code 0.

### Forcible — SIGTERM via `docker stop`

`docker stop` sends SIGTERM, then SIGKILL after the configured grace
period (default 10s). Containers SHOULD install a SIGTERM handler that
finishes the in-flight message and exits cleanly. Containers that do not
will be killed by Docker after the grace window — acceptable but not
graceful.

## Process exit codes

Process exit codes describe the session's **terminal state**, not
per-command outcomes.

| Code | Meaning             | When                                                                 |
|------|---------------------|----------------------------------------------------------------------|
| 0    | clean_session       | EOF received, or SIGTERM during idle / mid-message with completion.  |
| 2    | fatal_runtime       | Mid-session fatal error (OOM, unhandled exception bypassing reporting). |
| 3    | fatal_session_init  | Session never reached steady state (unreadable STDIN, malformed first frame). |

Code 1 is **not** used at the process level. Per-command validation and
error outcomes are reported in payloads, not via exit codes.

## Request-response pairing

For every message accepted on STDIN, the container emits exactly one
logical response (single line for non-streaming commands; JSONL stream
terminated by a `result` line for `run`) before reading the next message.

The orchestrator SHOULD wait for the response before sending the next
request. Containers process messages strictly in input order.

## Building a model — SDK pointers

This document describes the **wire** contract. For a working
implementation, see the reference DCF example at
[`examples/dcf-example/`](../examples/dcf-example/) (after the
`feature/dcf-example-and-conformance` branch lands and is migrated to
session mode). The conformance harness at
[`conformance/tests/`](../conformance/tests/) validates any container
against this contract.
