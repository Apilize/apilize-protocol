# CLAUDE.md

This file provides guidance to Claude Code when working in this repository.

## Repository Overview

This is the **Apilize Protocol** repository -- the specification for the interface between the Apilize platform and financial models.

## IMPORTANT: Public-ready (currently private)

This repo is **private on GitHub today**, but its long-term intent is to become a public open protocol specification (per ADR-002). Treat its contents as if they were already public:

- Never add proprietary business logic, client information, internal implementation details, or credentials.
- Anything committed here should be safe to open-source at any point without post-hoc review.

Switching to public will be a deliberate decision (license review, client agreements). Until then, assume a future commit-log audit — don't rely on privacy as a safety net.

## Structure

- `spec/v1/` -- Protocol v1 specification
  - `protocol.yaml` -- Machine-readable protocol definition
  - `commands/` -- Per-command documentation (spec, ui, i18n, validate, run, export)
  - `schemas/` -- JSON Schema for each response type
  - `ontology/` -- Ontology schemas (core, real-estate, renewable)
- `sdk/python/` -- Python SDK for model developers
- `conformance/` -- Protocol conformance test suite
- `examples/` -- Example model implementations
- `docs/` -- Documentation site

## Protocol Commands

| Command | Purpose |
|---------|---------|
| `spec` | Returns model metadata and JSON schemas |
| `ui` | Returns declarative UI definition |
| `i18n --locale {locale}` | Returns localized strings |
| `validate --input {path}` | Validates input data |
| `run --input {path}` | Executes calculation (streams results) |
| `export --input {path} --output {path} --format {format}` | Generates reports |

## Protocol Version

Current: **v1.1.0**.

### v1.1 additions (over v1.0)

Additive-only — all v1.0 models remain conformant against the v1.1 schema. New optional fields in the spec-response:

- `kind` — container-class discriminator (`valuation` default; `source`, `transform` reserved).
- `engines.apilize-protocol` — semver-range string declaring protocol-major compatibility (default `^1.0` when omitted). Used by the Registry for compat-check at registration time.

See `openspec/specs/model-metadata/spec.md` for the formal capability.

## Backward Compatibility Rules

- Within v1: only **additive** changes (new optional fields, new commands)
- Breaking changes require v2 major version
- All changes must pass conformance test suite against example models
- New schema must be a superset of old schema

## Ontology (from ADR-003)

Models reference ontology entities via `$ref: "ontology://Entity"`:
- `core.json` -- Building, Unit, Lease, Tenant
- `real-estate.json` -- LandPlot, Zoning
- `renewable.json` -- Turbine, PPA

Ontology versioning follows the same rules: additive-only within major version.

## Testing

- Conformance tests: `pytest conformance/tests/`
- Test docstrings in GIVEN WHEN THEN pattern
- Every protocol change must pass all conformance tests
