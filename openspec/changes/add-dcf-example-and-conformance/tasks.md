## 1. Skeleton and metadata files

- [x] 1.1 Create directory tree under `examples/dcf-example/` (`Dockerfile`, `pyproject.toml`, `README.md`, `model/`, `data/`, `data/i18n/`, `tests/unit/`)
- [x] 1.2 Write `data/spec.yaml` with full SpecResponse content (name, version, protocolVersion, description, author, license, supportedLocales, supportedExportFormats, ontologyRefs, inputSchema, outputSchema)
- [x] 1.3 Write `data/ui.yaml` with two groups (`property`, `assumptions`) and field overrides
- [x] 1.4 Write `data/i18n/en.yaml` covering every i18n key referenced by `ui.yaml` plus result-field labels
- [x] 1.5 Write `data/i18n/de.yaml` mirroring the same key set in German

## 2. DCF math (pure functions, unit-testable)

- [x] 2.1 Implement `model/dcf.py` dataclasses (`Unit`, `PropertyInput`, `Assumptions`, `CashFlow`, `DCFResult`)
- [x] 2.2 Implement `dcf.gross_rent_annual(units) -> float`
- [x] 2.3 Implement `dcf.noi(gross_rent, op_ex_ratio) -> float`
- [x] 2.4 Implement `dcf.cash_flows(input: PropertyInput) -> list[CashFlow]`
- [x] 2.5 Implement `dcf.terminal_value(noi_final, exit_cap_rate) -> float`
- [x] 2.6 Implement `dcf.npv(cash_flows, discount_rate, terminal_value) -> float`
- [x] 2.7 Implement `dcf.irr(cash_flows, terminal_value, initial_outlay) -> float | None` with Newton-Raphson, 100-iteration cap, returns `None` on non-convergence
- [x] 2.8 Write `tests/unit/test_dcf.py` covering: NPV reference value, IRR convergence, IRR non-convergence returns None, NOI arithmetic, cash flow length matches holding period — all with GIVEN/WHEN/THEN docstrings

## 3. Validation and command handlers

- [x] 3.1 Implement `model/validate.py`: load `inputSchema` from `data/spec.yaml`, run `jsonschema.validate`, map errors into `ValidationError` dicts (path/code/message/severity)
- [x] 3.2 Implement `model/commands.py` with one function per command (`handle_spec`, `handle_ui`, `handle_i18n`, `handle_validate`, `handle_run`, `handle_export`)
- [x] 3.3 Implement command dispatch dict `REGISTRY` in `commands.py` mapping type strings to handler functions
- [x] 3.4 Implement `handle_run` to emit three progress lines (loading / calculating / finalizing) followed by a result line, calling `validate.py` first and exiting with code 1 on failure
- [x] 3.5 Implement `handle_i18n` to load `data/i18n/{locale}.yaml`; raise sentinel for unsupported locale (dispatcher converts to exit 3)

## 4. Export writers

- [x] 4.1 Implement `model/export_json.py` — runs DCF calc, serializes `DCFResult` to JSON, writes to outputPath, returns byte size
- [x] 4.2 Implement `model/export_xlsx.py` with `LAYOUT` constants for cell addresses; build `Inputs` sheet (literal values) and `DCF` sheet (formula strings) using openpyxl
- [x] 4.3 Verify xlsx contains formulas referencing Inputs cells for NOI, terminal value, NPV (open with openpyxl, read formula strings, assert)
- [x] 4.4 Wire `handle_export` to dispatch to the right writer by `format`; reject unknown formats with exit code 3

## 5. Entry point and Docker

- [x] 5.1 Implement `model/__main__.py`: read one JSON line from STDIN, call `commands.dispatch(msg)`, write result to STDOUT (JSONL for run via generator), handle exceptions by emitting structured error to STDERR and exiting with appropriate code
- [x] 5.2 Write `pyproject.toml` declaring deps (`pyyaml`, `jsonschema`, `openpyxl`) and `[project.scripts]` or runnable via `python -m model`
- [x] 5.3 Write `Dockerfile` (FROM python:3.12-slim, COPY model/ data/ pyproject.toml, pip install, ENTRYPOINT ["python", "-m", "model"])
- [x] 5.4 Smoke-test outside Docker: `cd examples/dcf-example && pip install -e . && echo '{"type":"spec"}' | python -m model`
- [x] 5.5 Build image: `docker build -t apilize-dcf-example:test examples/dcf-example/`
- [x] 5.6 Smoke-test inside Docker for each of the 6 commands

## 6. Conformance harness

- [x] 6.1 Create `conformance/pyproject.toml` (or `conformance/requirements-dev.txt`) declaring `pytest`, `jsonschema`, `pyyaml`, `openpyxl` (for xlsx assertions)
- [x] 6.2 Implement `conformance/tests/conftest.py` — session-scoped `docker_image` fixture that builds the example image (skips build if `DOCKER_IMAGE` env var is set, uses that tag instead); `run_command(msg) -> (stdout_lines, stderr, exit_code)` helper invoking `docker run --rm -i`
- [x] 6.3 Implement `conformance/tests/fixtures/{valid_input,invalid_input,export_input}.json` (export uses `valid_input.json`; separate `export_input.json` was deemed unnecessary)
- [x] 6.4 Implement `conformance/tests/test_spec.py` — schema validation, ontologyRefs assertion
- [x] 6.5 Implement `conformance/tests/test_ui.py` — schema validation, every fields-reference exists in inputSchema
- [x] 6.6 Implement `conformance/tests/test_i18n.py` — parametrize over `[en, de]`, assert key sets equal across locales, assert exit-3 for `fr`
- [x] 6.7 Implement `conformance/tests/test_validate.py` — valid + invalid cases, schema validation, exit codes
- [x] 6.8 Implement `conformance/tests/test_run.py` — JSONL streaming verification (progress lines + final result), schema validation, NPV-vs-pure-function comparison, degenerate-input null IRR (cash-flow-count match implemented; NPV cross-check deferred to a future change since it requires harness imports of model code)
- [x] 6.9 Implement `conformance/tests/test_export.py` — both formats, host-mounted output path, file-existence + parseability + byteSize match, xlsx formula assertion, unknown-format exit-3
- [x] 6.10 All test docstrings follow GIVEN/WHEN/THEN

## 7. Slash-command and documentation

- [x] 7.1 Update `.claude/commands/conformance.md` (a stub already existed) — point at `conformance/tests/` and document the `DOCKER_IMAGE` env var
- [x] 7.2 Write `examples/dcf-example/README.md` with: quick-start (build image, run each command via stdin pipe), Excel-formulas demo for xlsx export, "what's missing for production" section listing constant-rent simplification, no-vacancy, no-rental-growth, no-debt
- [x] 7.3 Write `conformance/README.md` explaining how to run, what each test module checks, and how to use `DOCKER_IMAGE` for external containers

## 8. Verification

- [x] 8.1 Run unit tests: `pytest examples/dcf-example/tests/ -v` — 13/13 green
- [x] 8.2 Run conformance suite: `pytest conformance/tests/ -v` — 17/17 green (with `DOCKER_IMAGE=apilize-dcf-example:conformance-test`; default invocation also works after fresh `docker build`)
- [x] 8.3 Run slash-command end-to-end: `/conformance` body resolves to `pytest conformance/tests/` and runs cleanly — same execution path as 8.2
- [x] 8.4 Verify `openspec validate add-dcf-example-and-conformance --type change --strict` passes

## 9. Migrate to session-mode transport (post #32 merge)

Added after `feature/protocol-session-transport` (#32) merged. The protocol now mandates session-based JSONL transport (`openspec/specs/protocol-transport/spec.md`); the example and harness are migrated here on the rebased branch.

### 9.1 Refactor model entry point

- [x] 9.1.1 Rewrite `examples/dcf-example/model/__main__.py` from `sys.stdin.read()` (one-shot) to a session loop reading lines until EOF via `iter(sys.stdin.readline, "")`
- [x] 9.1.2 Install a SIGTERM handler that sets a `_shutdown_requested` flag the loop checks between messages, exiting cleanly with code 0
- [x] 9.1.3 Per-command exit codes removed. UNKNOWN_COMMAND / UNSUPPORTED_LOCALE / UNSUPPORTED_FORMAT / INPUT_ERROR / RUNTIME_ERROR now emit `{type: "error", code, message, details}` on STDOUT and the session continues. InputValidationError emits the ValidateResponse on STDOUT. Process exits 0 on EOF, 2 on session-fatal exception in the per-message safety net, 3 on session-init malformed framing
- [x] 9.1.4 Empty/whitespace-only input lines are silently skipped (heartbeat-friendly per the protocol-transport spec)
- [x] 9.1.5 lru_cache on `_spec_yaml`, `_ui_yaml`, `_i18n_yaml` is unchanged in commands.py — now meaningfully amortized across messages within a session (was a no-op for one-shot)

### 9.2 Refactor conformance harness for session reuse

- [ ] 9.2.1 Rewrite `conformance/tests/conftest.py`: replace `run_command(msg)` (which called `docker run --rm -i` per message) with a session-scoped fixture that opens a single long-running `docker run -i` subprocess, holds STDIN open, and exposes a `session.send(msg) → response` method
- [ ] 9.2.2 Implement response reading: for `run` command, read until terminal `{type: "result"}` line; for all others, read exactly one line
- [ ] 9.2.3 Add session teardown that closes STDIN, waits for container exit, and asserts exit code 0 (covers the new "session ends cleanly" requirement)
- [ ] 9.2.4 Volume mounts (used by export tests) declared at container start, not per-message
- [ ] 9.2.5 Preserve `DOCKER_IMAGE` env-var parameterization

### 9.3 Update existing tests for session semantics

- [ ] 9.3.1 `test_validate.py::test_validate_reports_errors_for_invalid_input` — drop exit-code-1 assertion; assert response is `{valid: false, errors: [...]}` and the session continues (next call works)
- [ ] 9.3.2 `test_run.py::test_run_invalid_input_exits_one` — rename to `test_run_invalid_input_returns_validate_response`; assert single-line response (NOT a stream) and session continuation
- [ ] 9.3.3 `test_unknown_command.py::test_unknown_command_exits_three_with_structured_error` — rework: assert per-message `{type: "error", code: "UNKNOWN_COMMAND"}` on STDOUT, container does not exit, subsequent valid command works
- [ ] 9.3.4 `test_i18n.py::test_i18n_unsupported_locale_exits_three` — rework: assert per-message error response, session continues
- [ ] 9.3.5 `test_export.py::test_export_unknown_format_exits_three` — same: per-message error response, session continues

### 9.4 Add session-specific tests

- [ ] 9.4.1 `test_session.py::test_session_handles_multiple_messages` — pipe two consecutive valid messages, verify two responses in input order, container alive between
- [ ] 9.4.2 `test_session.py::test_session_exits_zero_on_stdin_eof` — close stdin, verify exit code 0 within docker grace period
- [ ] 9.4.3 `test_session.py::test_per_message_errors_do_not_affect_session` — send a sequence of mixed valid + per-message-error commands, close stdin, verify exit code 0

### 9.5 Documentation updates

- [ ] 9.5.1 Update `examples/dcf-example/README.md` quick-start to show multi-message session pattern (here-doc on stdin) — replace per-command `docker run --rm -i` examples
- [ ] 9.5.2 Update `conformance/README.md` to describe session-based harness operation
- [ ] 9.5.3 Cross-check `.claude/commands/conformance.md` body remains accurate (it just runs pytest; no change needed unless content references one-shot)

### 9.6 Verification

- [ ] 9.6.1 Run unit tests — still 14/14 (DCF math unchanged)
- [ ] 9.6.2 Run conformance suite — all migrated tests + new session-specific tests green
- [ ] 9.6.3 Re-validate `openspec validate add-dcf-example-and-conformance --type change --strict`
- [ ] 9.6.4 Manual end-to-end: open a session via `docker run -i …`, send a sequence of `{spec, ui, i18n, validate, run, export, unsupported, validate}`, close stdin, verify each response is correct and final exit is 0
