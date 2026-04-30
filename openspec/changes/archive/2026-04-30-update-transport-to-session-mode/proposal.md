## Why

The Apilize Protocol v1.0.0 transport section currently specifies one-shot semantics: the platform sends "a single JSON message" to STDIN, the model reads, responds, exits. This forces the orchestrator to spawn a fresh container per command. For a typical scenario invocation that touches `spec`, `ui`, `i18n`, `validate`, `run`, and `export` in sequence, this means six cold Python starts, six rounds of importing PyYAML/jsonschema/openpyxl, six lru-cache warm-ups discarded — roughly **3 seconds of pure startup overhead per scenario** before any real work.

Production model orchestration (Kubernetes pods, language servers, Jupyter kernels, gRPC sidecars) is universally long-running for this reason: container starts once, serves many messages, exits when the orchestrator says so. The current protocol pattern is closer to AWS Lambda; appropriate for stateless one-off invocations, wrong for an orchestrator that drives multi-command scenarios.

This change updates v1.0.0 transport semantics to **session-based long-running** before any consumer depends on the one-shot behavior. Apilize Protocol is private, has no production model containers and no platform consumer yet, so editing v1.0.0 in-place (rather than bumping to v2) is safe and keeps the spec history clean.

## What Changes

- **BREAKING**: `spec/v1/protocol.yaml` transport section rewritten from "single message per process" to "session: multiple JSON messages framed as JSON Lines on STDIN, until EOF or SIGTERM". The `protocolVersion` value stays `1.0.0` (no consumers exist yet; in-place edit is the right call).
- **Framing**: input is JSONL — one JSON message per newline-terminated line on STDIN. Output framing is unchanged (single-line JSON for spec/ui/i18n/validate/export responses; JSONL stream for run).
- **Shutdown**: the model exits gracefully with code 0 when STDIN reaches EOF (orchestrator closes its write-end). `docker stop` (SIGTERM with grace period) remains the forcible fallback. No custom `{"type":"shutdown"}` message is added — EOF is the canonical signal.
- **Per-message error semantics**: process exit codes (0/1/2/3) now describe the FINAL state of the session, not per-command outcomes. Per-command errors (validation failure, unknown command, runtime error) are reported in the response payload (with the existing `validate` response shape, the existing structured-error stderr line, etc.) and the session continues. The model only exits non-zero on fatal session-level failures.
- **DCF example refactor** (in this change): `examples/dcf-example/model/__main__.py` is rewritten to read messages in a loop until EOF, sharing the lru-cached YAML loaders across calls.
- **Conformance harness refactor** (in this change): `conformance/tests/conftest.py` starts the container ONCE per session, holds STDIN open, sends messages over the same docker process. Tests reuse the same container.

## Capabilities

### Modified Capabilities

- `protocol-transport`: this is a NEW spec capability (no existing main spec yet). It captures the transport contract of Apilize Protocol v1 — framing, lifecycle, exit-code semantics. Carved out as its own capability because the transport contract is now substantial enough to warrant a dedicated spec, and because the conformance suite tests it directly.

### New Capabilities

(`protocol-transport` listed above.)

## Impact

- **`spec/v1/protocol.yaml`**: transport section rewritten. exitCodes section reworded to clarify they apply to session termination, not per-message outcomes.
- **`examples/dcf-example/model/__main__.py`**: refactored to session loop. lru_cache on YAML loaders becomes meaningful (was no-op for one-shot). No changes to handlers, dcf math, validation, or export writers.
- **`conformance/tests/conftest.py` and helpers**: `run_command` becomes a method on a session-scoped container fixture rather than spawning a new container per call. Tests that needed the `--rm -i` per-call pattern (e.g. those checking exit code 3 for unknown command) now check that the container reports the error in its response stream and continues serving subsequent commands. A separate test exercises the EOF-graceful-exit path explicitly.
- **`examples/dcf-example/README.md` and `conformance/README.md`**: invocation examples updated to show the new pattern (`docker run -i --rm` with multi-line stdin, or interactive sessions for demos).
- **Existing `feature/dcf-example-and-conformance` branch**: this PR lands first; that branch then rebases on the new main and updates the example/harness to match. The user's plan is explicit: ship transport-update first, then rebase the DCF example onto the new transport.
- **Public-ready boundary**: no proprietary content introduced. All changes are protocol-spec-level.
- **Out of scope**: building `apilize-platform` against the new transport (platform repo is empty), production model migrations (no production models exist).
