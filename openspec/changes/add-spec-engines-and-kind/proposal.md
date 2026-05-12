## Why

Apilize Protocol v1 currently lets a model declare *what it is* through the `spec` command, but the response shape lacks two fields that downstream platform work needs:

1. **`engines.apilize-protocol`** — a semver-range expression declaring which major versions of the Apilize Protocol the model is compatible with. The Registry capability (planned for the next protocol consumer in `apilize-platform`) needs this for compat-check at model registration time — without it, the platform cannot detect at registration time that an image was built against an incompatible protocol major.
2. **`kind`** — a discriminator declaring the class of container (`valuation` today; `source` and `transform` reserved for future v1.x). Adding `kind` now (with default `valuation`) reserves the field and lets the platform discriminate behavior between container classes when additional container classes are introduced, without needing another protocol bump.

Both fields are strictly additive: both are optional with sensible defaults (`kind=valuation`, `engines.apilize-protocol=^1.0`), so existing v1.0 models (including dcf-example) remain conformant without modification. This change bumps the protocol minor to `1.1.0` per the additive-only contract stated in `CLAUDE.md`.

## What Changes

- Add a new capability `model-metadata` that codifies the response shape of the `spec` command — currently defined only in `spec/v1/schemas/spec.schema.json` without a formal capability spec.
- Extend `spec/v1/schemas/spec.schema.json` with two optional fields:
  - `kind` — enum `["valuation", "source", "transform"]`, default `"valuation"` when omitted. Open enum: additional values may be added in future v1.x as additive changes.
  - `engines.apilize-protocol` — a semver-range string under a new `engines` object, default `"^1.0"` when omitted.
- Extend `spec/v1/schemas/defs.schema.json` with two new shared types:
  - `SemverRange` — pattern type for semver range expressions.
  - `Kind` — enum type for container-class discriminator.
- Bump `protocol.yaml` `protocol.version` from `"1.0.0"` to `"1.1.0"`.
- Update `examples/dcf-example/data/spec.yaml` to populate both new fields explicitly (`kind: valuation`, `engines.apilize-protocol: "^1.0"`) and bump its `protocolVersion` to `"1.1.0"` — serves as the worked example.
- Add three conformance tests in `conformance/tests/test_spec.py` verifying: (a) backward compatibility — spec without `kind`/`engines` still validates; (b) `kind: valuation` accepted; (c) `engines.apilize-protocol` accepts valid semver-range strings.

**No breaking changes.** Wire format, transport semantics (session-mode STDIN/STDOUT), all existing commands, all existing required fields — unchanged.

## Capabilities

### New Capabilities

- `model-metadata`: The structural contract of what a model declares about itself via the `spec` command — name, version, schemas, supported locales/formats, ontology references, container kind, and protocol-version compatibility range. Forms the metadata layer that the Registry, conformance harness, and UI runtime all read from. Forward-looking: future additive fields (`publisher`, `capabilities`, etc.) will be added here.

### Modified Capabilities

_None._ The existing `dcf-example` and `conformance-suite` capabilities continue to satisfy their requirements; only their implementation fixtures (`data/spec.yaml`, `test_spec.py`) are updated to exercise the new fields. No requirement-level behavior changes.

## Impact

- **Code**:
  - `spec/v1/schemas/spec.schema.json` — two optional properties added.
  - `spec/v1/schemas/defs.schema.json` — two new shared `$defs`.
  - `spec/v1/protocol.yaml` — version bump + brief documentation update under `commands.spec`.
  - `examples/dcf-example/data/spec.yaml` — populate new fields.
  - `conformance/tests/test_spec.py` — three new tests.
- **Dependencies**: none.
- **Systems**: Registry (v1.0 EP-8 in `apilize-platform`) gains the field it needs to perform compat-check at registration; no breaking change to other downstream consumers because both fields are optional with defaults.
- **Backward compatibility**: fully preserved per the v1 additive-only rule. Existing v1.0 models pass the new conformance tests unchanged.
- **Protocol version**: bumps from 1.0.0 → 1.1.0.
