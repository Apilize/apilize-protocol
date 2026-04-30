## Why

The Apilize Protocol v1 contract (`spec/v1/`) is fully specified in YAML and JSON Schema, but no executable artifact demonstrates a compliant container. This blocks two downstream needs:

1. SDK and model authors cannot anchor their work to a working reference — they must reverse-engineer the contract from schemas alone.
2. Protocol changes cannot be validated end-to-end — `release.gates` in `.drydock/config.yaml` declares `/conformance` as a gate, but the suite does not exist and the slash-command is unimplemented, so the gate is silently broken.

A single reference example that fully exercises every protocol surface — paired with a conformance harness that proves it does — closes both gaps with one change.

## What Changes

- Add a reference DCF property-valuation example under `examples/dcf-example/` that implements all six v1 commands (`spec`, `ui`, `i18n`, `validate`, `run`, `export`), runs as a `python:3.12-slim` Docker container speaking STDIN→STDOUT JSON, and supports `en` + `de` locales with `xlsx` (with live Excel formulas via `openpyxl`) and `json` export formats.
- Add a pytest-based conformance harness under `conformance/tests/` that builds the example image once per session, runs each protocol command against the running container via `docker run -i`, and validates every response against the canonical JSON Schemas at `spec/v1/schemas/*.schema.json`. Coverage: all six commands plus malformed-input edge cases.
- Add `.claude/commands/conformance.md` slash-command wrapping `pytest conformance/tests/` so the existing `release.gates` reference resolves.
- The two existing empty placeholders (`examples/minimal-model/`, `examples/calculator-model/`) are left untouched as scaffolding for future, simpler examples.

## Capabilities

### New Capabilities

- `dcf-example`: a reference DCF model demonstrating full Apilize Protocol v1 compliance — declarative YAML metadata (`spec.yaml`, `ui.yaml`, `i18n/{en,de}.yaml`), pure-function DCF math (NOI, NPV, IRR, terminal value) over typed dataclasses, JSON Schema input validation, JSONL streaming `run`, and `xlsx`/`json` export.
- `conformance-suite`: a pytest test harness that validates any protocol-compliant Docker container against `spec/v1/schemas/` — covers all six commands, exit-code contract (0/1/2/3), error format, and JSONL streaming semantics for `run`.

### Modified Capabilities

(None — `openspec/specs/` is currently empty.)

## Impact

- **New code**: `examples/dcf-example/` (~250 LOC Python + YAML), `conformance/tests/` (~150 LOC pytest), `.claude/commands/conformance.md`.
- **Dependencies**: `pyyaml`, `jsonschema`, `openpyxl` (vendored into example container only; not added to repo-level Python tooling). `pytest`, `jsonschema` for the test harness (declared in `conformance/pyproject.toml` or top-level dev requirements — to be decided in `tasks.md`).
- **Build/CI**: `docker build` becomes part of the conformance suite; CI environments running the suite must have a usable Docker daemon.
- **Drydock release gate**: the previously broken `/conformance` reference in `.drydock/config.yaml` becomes functional. `/parity` remains broken (out of scope here).
- **Public-ready boundary**: every artifact in this change is intended for eventual open-source release of `apilize-protocol`. Math is generic DCF (NPV/IRR/NOI/cap-rate), no proprietary German-EWV formulas or client identifiers.
- **Out of scope**: building `sdk/python/` as a reusable library, modifying the production `apilize-models/apilize-model-dcf/` repo, populating `apilize-ontology/` (ontology references in the example are declarative strings only).
