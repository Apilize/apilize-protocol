## 1. Shared types

- [x] 1.1 Add `$defs/SemverRange` to `spec/v1/schemas/defs.schema.json` (string with pattern covering `^1.0`, `>=1.2.3 <2.0.0`, `1.x`, `*`)
- [x] 1.2 Add `$defs/Kind` to `spec/v1/schemas/defs.schema.json` (closed enum: `valuation`, `source`, `transform`)

## 2. SpecResponse extension

- [x] 2.1 Add optional `kind` property to `spec/v1/schemas/spec.schema.json` referencing `defs.schema.json#/$defs/Kind` with `default: "valuation"`
- [x] 2.2 Add optional `engines` property to `spec/v1/schemas/spec.schema.json` (object with `additionalProperties: false`, single property `apilize-protocol` of type `SemverRange`)
- [x] 2.3 Verify `additionalProperties: false` is retained on `SpecResponse` after the additions

## 3. Protocol version bump

- [x] 3.1 Update `spec/v1/protocol.yaml` `protocol.version` from `"1.0.0"` to `"1.1.0"`
- [x] 3.2 Add a brief note under `commands.spec` in `protocol.yaml` describing the two new optional fields and their defaults

## 4. Worked example update

- [x] 4.1 Update `examples/dcf-example/data/spec.yaml` to declare `kind: valuation` explicitly
- [x] 4.2 Update `examples/dcf-example/data/spec.yaml` to declare `engines.apilize-protocol: "^1.0"` explicitly
- [x] 4.3 Update `examples/dcf-example/data/spec.yaml` `protocolVersion` from `"1.0.0"` to `"1.1.0"`

## 5. Conformance tests

- [x] 5.1 Add `test_spec_without_kind_or_engines_still_validates` to `conformance/tests/test_spec.py` — GIVEN a spec response without the new fields / WHEN validated against `spec.schema.json` / THEN validation succeeds (backward compat)
- [x] 5.2 Add `test_spec_with_kind_valuation_validates` to `conformance/tests/test_spec.py` — GIVEN spec response declares `kind: valuation` / WHEN validated / THEN validation succeeds
- [x] 5.3 Add `test_spec_with_engines_apilize_protocol_caret_range_validates` to `conformance/tests/test_spec.py` — GIVEN `engines.apilize-protocol: "^1.0"` / WHEN validated / THEN validation succeeds
- [x] 5.4 Add `test_spec_with_engines_apilize_protocol_comparator_range_validates` — `">=1.2.3 <2.0.0"` accepted
- [x] 5.5 Add `test_spec_with_engines_apilize_protocol_invalid_string_rejected` — `"not-a-range"` rejected

## 6. Verification

- [x] 6.1 Run `pytest conformance/tests/` against `dcf-example` — all existing tests pass plus 5 new tests pass
- [x] 6.2 Run `openspec verify --change add-spec-engines-and-kind` to validate the change artifacts

## 7. Documentation

- [x] 7.1 Update repository `CLAUDE.md` Protocol Commands table to note v1.1 additions to spec response (`kind`, `engines.apilize-protocol`)
