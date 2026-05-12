# model-metadata Specification

## Purpose

Codifies the **shape** of the response a model emits to the `spec` command. While the `protocol-transport` capability defines *how* messages move on the wire (framing, lifecycle, exit codes), `model-metadata` defines *what* a model declares about itself: its identity, its data schemas, its supported locales and export formats, the ontology entities it references, its container class, and the protocol-version range it is compatible with.

This is the single source of identity for a model. The Registry reads it to perform compat-checks at registration time; the UI runtime reads it to render input forms; the conformance harness reads it to discover supported locales and export formats. Future additive fields (`publisher`, `capabilities`, etc.) extend this same capability.

## Requirements

### Requirement: SpecResponse declares model identity, schemas, and metadata

The response a model emits to a `spec` command (subsequently called the *spec response*) SHALL be a single JSON object conforming to `spec/v1/schemas/spec.schema.json`. The required fields are `name`, `version`, `protocolVersion`, `inputSchema`, and `outputSchema`. Additional optional fields MAY be present including, but not limited to, `description`, `author`, `license`, `supportedExportFormats`, `supportedLocales`, `ontologyRefs`, `kind`, and `engines`.

The spec response is the single source of identity for a model: the platform learns from it what the model is called, what version it is, what protocol version it targets, what data it consumes and produces, and what classes of locales/exports/ontology entities it supports.

#### Scenario: Minimal valid spec response

- **GIVEN** a model that emits a spec response with only the five required fields populated
- **WHEN** the platform validates the response against `spec.schema.json`
- **THEN** validation succeeds

#### Scenario: Missing required field rejected

- **GIVEN** a model that emits a spec response without `inputSchema`
- **WHEN** the platform validates the response against `spec.schema.json`
- **THEN** validation fails with a schema error identifying the missing required property

### Requirement: Model declares container class via `kind`

The spec response MAY include an optional `kind` field. The field's value SHALL be one of the strings `valuation`, `source`, or `transform`. When the field is absent, downstream consumers SHALL interpret the model as `kind: valuation`.

The `kind` field discriminates the class of container and the command surface it implements. In v1.x, only the `valuation` class is fully specified; `source` and `transform` are reserved for future v1.x changes that add the corresponding command surfaces.

#### Scenario: Default to valuation when omitted

- **GIVEN** a spec response that does not declare `kind`
- **WHEN** any downstream consumer (Registry, conformance harness, UI runtime) reads the response
- **THEN** the consumer SHALL treat the model as `kind: valuation`

#### Scenario: Valuation kind explicitly declared

- **GIVEN** a spec response with `kind: valuation`
- **WHEN** the platform validates the response against `spec.schema.json`
- **THEN** validation succeeds

#### Scenario: Unknown kind value rejected

- **GIVEN** a spec response with `kind: "unknown-kind"`
- **WHEN** the platform validates the response against `spec.schema.json`
- **THEN** validation fails with a schema error identifying the invalid enum value

### Requirement: Model declares protocol-version compatibility range via `engines`

The spec response MAY include an optional `engines` object. When present, the `engines` object MAY contain a property `apilize-protocol` whose value SHALL be a semver-range expression (as defined in `spec/v1/schemas/defs.schema.json#/$defs/SemverRange`). The range expresses the set of Apilize Protocol major versions the model is compatible with.

When `engines.apilize-protocol` is absent, downstream consumers SHALL interpret the compatibility range as `^1.0` — that is, the model is assumed to be compatible with any v1.x release of the protocol.

The Registry (in `apilize-platform`) uses this declaration to perform a compatibility check at the time a model image is registered against a target protocol version: if the running protocol version does not satisfy the declared range, registration is rejected.

#### Scenario: Default range when engines absent

- **GIVEN** a spec response that does not declare `engines`
- **WHEN** the Registry registers the model against protocol version 1.1.0
- **THEN** registration succeeds and the assumed range `^1.0` is recorded

#### Scenario: Caret range accepted

- **GIVEN** a spec response with `engines.apilize-protocol: "^1.0"`
- **WHEN** the platform validates the response against `spec.schema.json`
- **THEN** validation succeeds

#### Scenario: Range expressions with comparators accepted

- **GIVEN** a spec response with `engines.apilize-protocol: ">=1.2.3 <2.0.0"`
- **WHEN** the platform validates the response against `spec.schema.json`
- **THEN** validation succeeds

#### Scenario: Non-semver string rejected

- **GIVEN** a spec response with `engines.apilize-protocol: "not-a-range"`
- **WHEN** the platform validates the response against `spec.schema.json`
- **THEN** validation fails with a schema error identifying the invalid pattern

### Requirement: Protocol version reflects schema additions

When the spec response schema gains new optional fields or new shared types under an additive-only change (per CLAUDE.md), the protocol semver minor version SHALL be incremented. The `protocol.version` declared in `spec/v1/protocol.yaml` and the `protocolVersion` declared in the dcf-example's spec response SHALL be updated in lockstep.

When an additive minor bump consists solely of new optional fields and new `$defs` (no tightening of existing field constraints, no removed enum values, no new required fields), models built against the prior minor version SHALL remain conformant against the newer minor version's schema. The additive rule guarantees the newer schema is a superset of the older only under those conditions; additive changes that introduce stricter constraints on pre-existing fields are out of scope for this requirement and require their own backward-compatibility analysis.

#### Scenario: Existing v1.0 model passes v1.1 schema validation

- **GIVEN** a spec response built against protocol version 1.0.0 (without `kind` or `engines`)
- **WHEN** the same response is validated against the v1.1 schema
- **THEN** validation succeeds

#### Scenario: Minor bump accompanies new optional fields

- **GIVEN** the protocol schema gains a new optional field
- **WHEN** the change ships
- **THEN** `protocol.yaml` declares the new minor version
- **AND** the worked example's spec response declares the matching `protocolVersion`

### Requirement: Schema forbids unknown top-level properties on SpecResponse

The `spec.schema.json` SHALL retain `additionalProperties: false` on the SpecResponse object. New optional fields are introduced by extending the schema with explicit property declarations, not by relaxing this constraint.

Together with the additive-only rule, this preserves predictable schema evolution: every supported field is named in the schema, and adding a new field is a deliberate, semver-bumped action.

#### Scenario: Unknown property rejected

- **GIVEN** a spec response containing a top-level property `arbitraryField`
- **WHEN** the platform validates the response against `spec.schema.json`
- **THEN** validation fails with a schema error identifying the unknown property

#### Scenario: Documented optional property accepted

- **GIVEN** a spec response containing a top-level property explicitly declared in `spec.schema.json` (e.g., `supportedExportFormats`)
- **WHEN** the platform validates the response against `spec.schema.json`
- **THEN** validation succeeds
