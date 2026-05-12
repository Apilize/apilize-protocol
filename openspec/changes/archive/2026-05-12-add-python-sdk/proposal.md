## Why

The Apilize Protocol v1.1 specifies a wire contract — message shapes, transport semantics, exit codes — but provides no language-level affordances for authoring conformant models. Today every model author who wants to ship a container must hand-write ~400 LoC of boilerplate: STDIN/STDOUT session loop, SIGTERM handler, exit-code semantics, YAML data loaders, per-message error wrapping, JSON Lines serialization, dispatcher table. The dcf-example reference implementation contains exactly this boilerplate at 427 lines, of which ~290 are pure protocol plumbing that has nothing to do with discounted cash flow.

This boilerplate has three concrete costs:

1. **Onboarding friction for external model authors.** Anyone publishing to the future Marketplace tier must internalize the entire protocol-transport spec, the v1 schemas, and the conformance harness expectations — just to emit `{name: "...", version: "..."}` from a `spec` command.
2. **Drift risk between models.** Each model owns its own session loop, error envelope construction, and exit-code logic. Subtle differences accumulate over time; conformance catches the obvious ones, but stylistic drift (logging conventions, signal handling, edge-case behaviors) is invisible to the harness.
3. **Brittle dcf-example.** The current reference is not a *library use* — it's a complete from-scratch implementation. Bugs in the session loop or error wrapping are duplicated in every model that copies it as a starting point.

Shipping a Python SDK (`apilize-protocol` on PyPI) collapses the boilerplate to ~80 LoC of model-specific glue. Model authors subclass `Model`, override `handle_run` and `handle_export`, and invoke `Model.main()` from `__main__.py`. The dcf-example then becomes a 3-line entry plus ~100 lines of DCF math — a working demonstration of the SDK rather than a parallel implementation of the protocol.

## What Changes

- New PyPI-publishable Python package `apilize-protocol` shipped from `sdk/python/`:
  - `Model` base class with default `handle_spec`/`handle_ui`/`handle_i18n`/`handle_validate` (load from `data/spec.yaml`, `data/ui.yaml`, `data/i18n/<locale>.yaml`; validate against `spec.inputSchema`).
  - `Model.main()` / `Model.serve()` — session loop entry that handles stdin reading, dispatch, per-message error wrapping, SIGTERM, and exit codes per `protocol-transport` capability.
  - Public dataclasses (`SpecResponse`, `UiResponse`, `RunProgress`, `RunResult`, `ValidationError`) for type-safe response construction.
  - Public exception hierarchy (`ApilizeProtocolError`, `UnsupportedLocaleError`, `UnsupportedFormatError`, `InputValidationError`, `MissingFieldError`).
  - `Kind` enum and `DEFAULT_PROTOCOL_RANGE` constant exported from `apilize_protocol.constants`.
  - Bundled JSON Schemas as package data — `apilize_protocol/schemas/v1/*.schema.json` synced from canonical `spec/v1/schemas/` via symlinks at source.
- New `Dockerfile.template` in `sdk/python/` — base container pattern with `PYTHONUNBUFFERED=1`, intended to be copied (not inherited via FROM) into model repos.
- New `examples/hello-valuation/` model — DCF-shaped input/output schema, trivial calculation (sum of monthly rents over horizon), passes conformance against existing `valid_input.json`/`invalid_input.json` fixtures with no harness changes. Demonstrates the < 100 LoC SDK glue target.
- `examples/dcf-example/` refactored onto SDK — all 290 lines of session-loop/dispatcher/error-wrapping boilerplate deleted; replaced by `class DCFModel(Model)` with only `handle_run` and `handle_export` overridden plus the existing DCF math modules (`dcf.py`, `export_json.py`, `export_xlsx.py`) unchanged. Conformance still passes 31/31.

**No protocol changes.** Wire format unchanged. All 6 commands (`spec`, `ui`, `i18n`, `validate`, `run`, `export`) supported. No schema changes. Protocol version stays at 1.1.0.

## Capabilities

### New Capabilities

- `python-sdk`: The Python authoring surface for Apilize Protocol v1 models. Defines what model authors get from the SDK — the `Model` base class contract, default command handlers, session-loop guarantees, response dataclasses, exception hierarchy, and packaging conventions. Future additive features (decorator API, async support, logging helpers) extend this capability.

### Modified Capabilities

_None._ The `protocol-transport` and `model-metadata` capabilities are unchanged; the SDK *implements* them in Python. The `dcf-example` and `conformance-suite` capabilities are unchanged in their requirements — only their implementations are reorganized to use the SDK.

## Impact

- **Code**:
  - New: `sdk/python/` (~700 LoC source + ~200 LoC tests).
  - New: `examples/hello-valuation/` (~150 LoC).
  - Modified: `examples/dcf-example/model/` — net −225 LoC after SDK adoption.
- **Dependencies**: SDK adds `jsonschema>=4.20` and `PyYAML>=6.0` to its own `pyproject.toml`. Already-published `dcf-example/pyproject.toml` declares the same deps; refactor replaces direct deps with `apilize-protocol` dep.
- **CI**: SDK gets its own test job (unit tests in `sdk/python/tests/`). Conformance job re-runs against refactored dcf-example with `DOCKER_IMAGE=apilize-dcf-example` and optionally against hello-valuation with `DOCKER_IMAGE=apilize-hello-valuation`.
- **Backward compatibility**: protocol-level — no impact (protocol unchanged). Model-author level — dcf-example refactor is a breaking internal change (anyone copying dcf-example's `commands.py` will need to migrate to SDK), but dcf-example is a reference implementation, not a contract; third-party models in the wild are zero in v1.1.
- **PyPI**: New package `apilize-protocol` published from `sdk/python/`. Initial version aligned with protocol version (1.1.0).
- **Schemas**: Bundled as package data via symlinks at source — canonical `spec/v1/schemas/` remains single source of truth.
