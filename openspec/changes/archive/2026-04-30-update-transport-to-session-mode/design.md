## Context

Apilize Protocol v1.0.0 currently specifies one-shot transport: the platform spawns a container, pipes one JSON message to STDIN, reads response on STDOUT, and the container exits. This was inherited from a CLI-tool mental model. It works correctly for trivial demos but imposes punitive cold-start cost on any orchestrator that wants to issue more than one command per scenario — Python interpreter startup + dependency imports (PyYAML, jsonschema, openpyxl) is on the order of 0.5 seconds per call. A platform-driven scenario touching all six commands burns ~3 seconds on overhead alone.

Production model orchestration is universally long-running: K8s pods serve many requests over their lifetime, language servers (LSP) read messages on stdin until shutdown, Jupyter kernels host many evaluations. The current protocol design rules out this pattern by forcing per-command process churn.

The Apilize Protocol is private and has no consumers yet — neither `apilize-platform` nor any production model in `apilize-models/*` reads or implements the transport. This is the cheapest moment in the protocol's life to rewrite transport semantics. Once a consumer ships, this kind of change becomes a coordinated multi-repo migration. Today it is local to one repo (`apilize-protocol`) and one example.

The branch `feature/dcf-example-and-conformance` (not yet merged) implements the example and conformance harness against the one-shot transport. Per the user's explicit plan: this transport-update change merges to main first, then that branch is rebased onto the new main and the example/harness are updated to match.

## Goals / Non-Goals

**Goals**
- Replace one-shot transport with session-based JSONL framing in `spec/v1/protocol.yaml`.
- Define EOF-on-STDIN as the canonical graceful-shutdown signal; SIGTERM as forcible fallback.
- Define per-message error reporting semantics so the existing exit-code contract (0/1/2/3) still has meaning at the process boundary, but per-command outcomes are reported in payloads, not exit codes.
- Keep `protocolVersion: 1.0.0` — pre-consumer in-place edit, not a major bump.
- This change ships a coherent transport-spec update; the DCF example and conformance harness are migrated **separately** on the rebased `feature/dcf-example-and-conformance` branch after this lands.

**Non-Goals**
- Build `apilize-platform` against the new transport (platform repo is empty; not in scope).
- Migrate production model containers (none exist).
- Add a custom `{"type":"shutdown"}` message-type (rejected — EOF is sufficient and adds no surface).
- Length-prefix or RFC-7464 framing (rejected — JSONL keeps `echo … | docker run -i` natural and matches existing JSONL output for `run`).
- Optional capability flag in spec response declaring session-mode support (rejected — protocol mandates session-mode universally; opting out makes no sense in a homogeneous protocol).

## Decisions

### D1 — JSONL framing on STDIN

Each JSON message occupies exactly one newline-terminated line. The model uses `for line in sys.stdin:` (or `sys.stdin.readline()`) to receive messages. Trailing whitespace is stripped; empty lines are ignored (heartbeat-friendly).

**Rationale**: the existing protocol already specifies JSONL as the response framing for the `run` command. Symmetric input framing keeps the format consistent and makes the protocol explorable from a shell with no tooling beyond `echo`/`cat`. Length-prefix framing (LSP-style) was considered and rejected: more correct for embedded multi-line strings but introduces a binary header parser, breaks shell ergonomics, and provides no benefit since JSON's mandatory `\n` escaping makes JSONL already lossless.

**Multi-line JSON inputs**: forbidden on the wire. The standard JSON serializer with default settings emits no embedded raw newlines (all `\n` characters are escaped as `\\n`), so this is the natural state and requires no extra work from senders. The protocol does not promise to accept human-formatted multi-line JSON on STDIN.

### D2 — Graceful shutdown via STDIN EOF

The orchestrator signals end-of-session by closing its write-end of the container's STDIN. The model's `readline()` returns the empty string on EOF; the model breaks the loop and exits with code 0 (or whatever code summarizes the final session state — see D4).

**SIGTERM**: Docker's `docker stop` sends SIGTERM, then SIGKILL after a grace period. The model SHOULD treat SIGTERM as a request to finish the in-flight message and exit. Implementation may use `signal.signal(SIGTERM, …)` to set a flag the loop checks. Models that do not install a SIGTERM handler will be killed by Docker after the grace window — acceptable but not graceful.

**Rejected**: a `{"type":"shutdown"}` message-type. EOF is sufficient, requires no schema additions, and matches the LSP and Unix-pipe norms. A custom message would also need an acknowledgment-and-then-close handshake, growing protocol surface for no clear gain.

### D3 — Per-message error reporting; exit codes describe session

Inside a session, errors that previously caused exit codes 1/2/3 now flow through response payloads:

| Old (one-shot)                        | New (session)                                                 |
|---------------------------------------|---------------------------------------------------------------|
| validate fail → exit 1                | response is `{valid: false, errors: […]}`; session continues  |
| run fail (input invalid) → exit 1     | response is `{valid: false, errors: […]}`; session continues  |
| run fail (runtime) → exit 2           | response is `{type: "error", code: …, message: …}` on stdout  |
| unknown command → exit 3              | response is `{type: "error", code: "UNKNOWN_COMMAND", …}`     |
| unsupported locale / format → exit 3  | response is `{type: "error", …}`                              |

The structured-error JSON object keeps the same shape it has today on STDERR (`error.schema.json`) but is emitted on STDOUT inside the session. STDERR remains for fatal session-level conditions and human diagnostics.

**Process exit codes**:
- **0** — session ended cleanly (EOF received, graceful shutdown).
- **2** — fatal runtime error that aborts the session (out-of-memory, bug in handler that bypasses error reporting, unhandled exception). The model should still attempt to emit a final structured error on STDOUT before terminating.
- **3** — fatal input error at session start (e.g. STDIN closes immediately with no message; malformed framing on the very first byte). Reserved for cases where the session never reached steady state.

Codes 1 and 4-7 (currently used in protocol.yaml only by exit-code 1 = validation_error) are removed from the process-exit table; they collide with per-message semantics.

### D4 — Schema and example tag changes are minimal

`spec/v1/schemas/*.schema.json` files are unchanged. The message envelope, response shapes, and structured-error schema all carry forward unmodified. The transport contract is purely behavioral (sequencing and lifecycle) and lives in `protocol.yaml`, not in the schemas.

The new error-on-stdout payload uses the existing `error.schema.json` shape with no extension. We add a single normative note in `protocol.yaml`: errors emitted as command responses (rather than session-fatal errors on stderr) carry `type: "error"` as a discriminator alongside `code` and `message`.

### D5 — Example and harness migration deferred

The DCF example (`examples/dcf-example/`) and conformance harness (`conformance/tests/`) currently implement one-shot transport. They are NOT updated in this change. The plan is:

1. Land this transport-update PR to `main` (touches only `spec/v1/protocol.yaml` and adds `openspec/specs/protocol-transport/` after archive).
2. Rebase `feature/dcf-example-and-conformance` on the new `main`.
3. On that branch: rewrite `__main__.py` to a session loop, refactor `conformance/tests/conftest.py` to reuse a single container, update tests, push.

Bundling the migration into this change would mix protocol-spec and code-refactor concerns. Splitting keeps each PR's scope tight and reviewable.

## Risks / Trade-offs

- **R1 — Asymmetry between input and output framing on the `run` command.** Input is JSONL (one message per line). Output for `run` is also JSONL (progress lines + result line). Other commands (spec/ui/i18n/validate/export) emit a single-line JSON response per message. This is consistent but worth a deliberate sentence in `protocol.yaml`. Mitigation: explicit table in transport section.
- **R2 — Models that do not handle SIGTERM will be force-killed.** Acceptable: Docker waits a configurable grace period, then SIGKILLs. Lost in-flight responses are a known limitation of any unix-process model. Mitigation: example demonstrates SIGTERM handling so anyone copying it gets graceful shutdown by default.
- **R3 — Per-message error format for runtime errors does not exist as a schema today.** The `error.schema.json` is currently described as "stderr error". We are extending it to also flow over stdout as a command response. Mitigation: add the `type: "error"` discriminator to make the same shape parseable in either context. Schema does not need formal modification because `type` is not currently constrained for the error response.
- **R4 — `validate` exit-code 1 was a contract.** The `validate` command currently exits 1 when invalid. In session mode it just returns `{valid: false}` and stays alive. Anyone implementing a v1.0.0 model against the old wording would break. Mitigation: there are no consumers yet; no break exists in the wild. The protocol is also private; we capture the change in the proposal.
- **R5 — Backward compatibility, future-proofing.** If the protocol later goes public, this change becomes harder. Mitigation is implicit: this is precisely why we do it now.

## Migration Plan

1. Update `spec/v1/protocol.yaml` (this change).
2. Verify `openspec validate update-transport-to-session-mode --type change --strict` passes.
3. Merge to `main`.
4. Rebase `feature/dcf-example-and-conformance` on the new `main`. Update example + harness on that branch (separate change/PR or amendment to the existing one — to be decided when we get there).
5. Once both branches are on `main`, the protocol and the example agree.

Rollback: revert this commit. No schemas modified, no consumers exist; revert is local to `apilize-protocol`.

## Open Questions

- **Q1 — Should the per-message error response carry `type: "error"` always, or only for runtime/unknown-command errors?** Currently `validate` returns `{valid: bool, errors: [...]}` without `type`. Keeping `validate`'s shape unchanged means each command's error format is command-specific; only catastrophic errors (unknown command, unsupported locale, runtime exception) use the structured `error.schema.json` shape. Decision: keep `validate` and `export` shapes as-is; only catastrophic per-message errors gain `type: "error"` discriminator. (Settled.)
- **Q2 — How should the orchestrator know it is safe to send the next message?** In one-shot, "process exits" was the signal. In session mode, the orchestrator should wait for one response per request. For `run` (streaming), the response is a JSONL stream terminated by `{"type":"result", …}`. For all others, the response is exactly one line. This is implicit but worth one explicit sentence in `protocol.yaml`. Decision: add a "request-response pairing" subsection. (Settled.)
- **Q3 — Heartbeats and idle-timeout?** The protocol says nothing about how long a model may sit idle waiting for a message, or how the orchestrator detects a stuck container. Out of scope for this change. The orchestrator can implement its own watchdog. Future change can add an explicit `{"type":"ping"}` message if needed. (Deferred.)
