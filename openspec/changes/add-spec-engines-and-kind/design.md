## Context

Apilize Protocol v1.0 is a working, conformance-tested wire contract: session-mode STDIN/STDOUT, six commands (`spec`, `ui`, `i18n`, `validate`, `run`, `export`), formally specified in `openspec/specs/protocol-transport/spec.md`. A reference implementation (`examples/dcf-example/`) and conformance harness (`conformance/tests/`) exercise the protocol end-to-end.

The repo's `CLAUDE.md` codifies the cardinal rule: **within v1, only additive changes; breaking changes require v2 major version, with the new schema being a superset of the old.** This is a public-facing protocol intended for eventual open-sourcing, so the contract has to be enforced strictly.

Two upcoming Apilize platform features need information from `SpecResponse` that today's schema does not provide:

1. The **Registry** (EP-8 in the v1.0 release plan) needs to know which protocol majors a model image is compatible with, so it can reject incompatible images at registration time rather than discovering the incompatibility at runtime. Without an in-band declaration, the platform must guess from the `protocolVersion` field (which only declares what the model *currently* targets, not the range it accepts).
2. The platform must discriminate container classes (valuation vs corporate-system source connector vs transform) before it spawns or invokes a container. In v1.0 there is only one class (`valuation`); future v1.x may introduce source connectors (`kind: source` with `check`/`discover`/`freshness` commands) and `transform`. Reserving the `kind` field now — defaulting to `valuation` — avoids a second protocol bump when those classes land.

The constraint shape is therefore: extend `SpecResponse` with the minimum optional fields the platform needs, preserving backward compatibility with all existing v1.0 models including dcf-example.

## Goals / Non-Goals

**Goals**

- Make `engines.apilize-protocol` available as a compat-check input for the Registry.
- Reserve `kind` as a discriminator for future container-class differentiation.
- Codify `SpecResponse` as a formal OpenSpec capability (`model-metadata`) so future additive fields (`publisher`, `capabilities`, etc.) have a documented home.
- Bump the protocol minor to `1.1.0` per the additive-only contract.
- Keep all existing v1.0 models conformant without modification.

**Non-Goals**

- Folding the six commands into a smaller set (`i18n` → `spec`, `validate` → `run --dry-run`, `export` → `run --format`). The audit in `architecture/inspirations/singer-meltano.md` §8 proposed this; it would be breaking and belongs to a v2 change, not this one.
- Switching wire transport to file-mounted I/O. Target design `architecture/orchestrator-target-design.md` §3.3 proposes this; it conflicts with the already-approved `protocol-transport` capability and is therefore out of v1 scope.
- Consolidating the ten JSON Schema files into a single `apilize_protocol.yaml`. Pure reorganization, no wire change; can ship as a separate refactor epic if/when the codegen surface justifies the churn.
- Implementing the platform-side Registry compat-check logic (EP-8). This change only ships the wire contract; the Registry consumes it.
- Adding `kind: source` or `kind: transform` semantics. The enum has these values reserved but only `valuation` is exercised by the dcf-example and conformance suite in this change.

## Decisions

### Decision 1: Both fields are optional with documented defaults

Both `kind` and `engines.apilize-protocol` are optional in the JSON Schema. When absent, downstream consumers interpret them as `kind = "valuation"` and `engines.apilize-protocol = "^1.0"`.

**Rationale.** Making them required would break the v1 additive-only rule — every existing model that doesn't emit these fields (including the worked dcf-example until updated) would fail validation against the new schema. Defaults capture the only sensible interpretation of an omitted value: a model that doesn't declare `kind` is a valuation model (that's all v1.0 supports), and a model that doesn't declare protocol compat is assumed compatible with the major it was built against.

**Alternatives considered.** *Require both fields in v1.1.* Rejected — direct violation of CLAUDE.md. *Require them only in v2.* Acceptable but defers the value of the Registry compat-check to v2, blocking EP-8. *Inject defaults at the platform side without changing the schema.* Acceptable but hides the contract; a third-party SDK author reading the schema wouldn't know what to emit.

### Decision 2: `kind` is a closed enum, not a free string

The `kind` field is constrained to `["valuation", "source", "transform"]`. Adding new values in a future v1.x is permitted as an additive change (CLAUDE.md: "Extend enum with new value (with caution)").

**Rationale.** Closed enum gives schema validators and code generators a definite type to work with. Most downstream consumers (Registry, conformance harness, UI runtime) will dispatch on `kind`; an open string would force them to either accept anything or maintain their own allowlist.

**Alternatives considered.** *Open string with documented values.* Rejected for the above reasons. *Two separate booleans (`is_source`, `is_transform`).* Rejected — combinatorial blow-up, doesn't compose for hypothetical future kinds.

### Decision 3: `engines.apilize-protocol` is a semver-range string under an `engines` object

Mirroring the [npm `engines` field convention](https://docs.npmjs.com/cli/v9/configuring-npm/package-json#engines) — an object whose properties are engine names and whose values are semver-range expressions. The single supported engine name in v1.1 is `apilize-protocol`.

**Rationale.** Future protocol additions may want to declare compat against other engines (e.g., `python-cdk`, `ontology`, `apilize-sdk`). The `engines` object is the right home for any such declaration. The `^1.0`-style range matches npm's familiar conventions and is supported by the python-semver library that the Registry will likely use.

**Alternatives considered.** *Flat `protocolCompat: "^1.0"` at the top level.* Rejected — no extensibility, conflicts with the existing `protocolVersion` field. *Object with `minVersion`/`maxVersion`/`major`/`minor`.* Rejected — bespoke shape, no existing tooling.

### Decision 4: New capability `model-metadata`, not modification of `protocol-transport`

The new capability `model-metadata` codifies the **shape** of `SpecResponse`. The existing `protocol-transport` capability stays focused on **framing and lifecycle** (session semantics, exit codes, request-response pairing).

**Rationale.** `protocol-transport` is about how messages flow on the wire; `model-metadata` is about what models declare about themselves. Separating these capabilities keeps each focused and makes future additive changes to model declarations land cleanly in one place. Concretely: future fields like `publisher`, `capabilities`, `tier` are about who built the model and what it needs, not about wire transport.

**Alternatives considered.** *Add requirements to `protocol-transport`.* Rejected — bloats one capability with unrelated concerns. *Modify `dcf-example` spec.* Rejected — the `dcf-example` capability is about a specific implementation, not the schema contract.

### Decision 5: Protocol version bumps from 1.0.0 to 1.1.0

The protocol semver bumps from `1.0.0` → `1.1.0` because new fields are added. Both `protocol.yaml`'s `protocol.version` and the worked example's `protocolVersion` in `data/spec.yaml` move to `1.1.0`.

**Rationale.** Standard semver: additive new optional fields = minor bump. This is the first such bump for the protocol; subsequent additive changes follow the same rule until a breaking change forces v2.0.0.

**Alternatives considered.** *Patch bump 1.0.0 → 1.0.1.* Rejected — patch is for fixes, not capability additions. *No bump.* Rejected — silent additions break the contract semantic.

### Decision 6: Tests verify defaults and at least one new value

Three conformance tests are added — backward compatibility (spec without the new fields), `kind: valuation` accepted, `engines.apilize-protocol` accepts valid semver-range strings. We do not test `kind: source` or `kind: transform` because no models implementing those kinds exist yet in v1.1, and tests assert against the wire shape, not against the eventual platform behavior.

**Rationale.** Conformance tests verify the wire contract: what the schema accepts. The downstream semantic ("source models expose `check`/`discover`/`freshness`") will be tested when those commands exist (separate change). Adding placeholder tests for unimplemented behavior creates noise.

## Risks / Trade-offs

[Schema validation may regress for `additionalProperties: false`] → The current `spec.schema.json` has `"additionalProperties": false`. Adding new top-level properties (`kind`, `engines`) is fine because they become *known* properties. But any downstream model that previously emitted a typo'd or unknown field that happened to be permissive somewhere will not be affected (the schema was already strict). Mitigation: none needed — tests run on existing dcf-example fixtures and pass.

[`SemverRange` pattern may be too strict or too lenient] → The proposed regex is a compromise: covers `^1.0`, `>=1.2.3 <2.0.0`, `1.x`, `*` style ranges. Edge cases (whitespace variations, prerelease tags, build metadata) may not parse. Mitigation: keep the pattern permissive; rely on a python-side semver-range parser (e.g., `node-semver`-compatible) for actual validation when the Registry consumes the field. Schema-level pattern is a coarse filter, not the full validator.

[Future open-enum `kind` values create stale assumptions] → Downstream consumers may switch-case on `kind = "valuation"` and silently ignore future values. Mitigation: closed enum forces validators to reject unknown values until the schema is bumped; opens the path for v1.2 to add a new value as additive.

[The `engines` object as currently specified accepts only `apilize-protocol`; widening it later is a JSON Schema concern] → If we add `engines.python-cdk` in v1.2, we extend the `engines` object. `additionalProperties: false` on the `engines` object means future additive engine names need a schema bump. Mitigation: that's exactly the v1 additive-only intent — adding new known properties is additive, not breaking.

[Conformance harness already has 21 tests passing — risk that test additions break loader] → The `schemas.py` loader uses `referencing.Registry` to resolve cross-file `$ref`. Adding two new `$defs` to `defs.schema.json` and two new properties to `spec.schema.json` does not change file count or `$id` URIs. Mitigation: no loader change needed.

## Migration Plan

This is a v1.x additive change; there is no migration path needed for existing v1.0 models. The new fields are optional with defaults.

**Steps:**

1. Land schema changes (`spec.schema.json`, `defs.schema.json`), `protocol.yaml` version bump.
2. Update `examples/dcf-example/data/spec.yaml` to emit `kind` and `engines` (demonstrates conformance with new fields populated).
3. Add three conformance tests in `conformance/tests/test_spec.py`.
4. Run `pytest conformance/tests/` against dcf-example — all 21 existing tests pass, 3 new tests pass.
5. Update repo `CLAUDE.md` reference table noting v1.1 fields.

**Rollback:** revert the change set. No downstream model has shipped depending on these fields yet; revert is a no-op for users.

## Open Questions

- **SemverRange regex specificity.** The proposed pattern is a coarse filter. Should we instead use `format: "semver-range"` (a custom format) and rely on python-side validation? Decision deferred — start with regex, tighten if false-positives surface in conformance tests.
- **Should `engines` be required (even if its contents are optional)?** Current design: `engines` itself is optional. Alternative: require `engines` as an empty object `{}` by default, push the optionality to its properties. Decision: keep `engines` optional — adding an empty container object adds noise without value.
- **Should we also add `log` as a new STDOUT message type now?** Target design proposes `progress | log | result | error` discriminated union; current spec has `progress | result | error` (no `log`). Adding `log` is additive and trivially scoped. Decision: deferred to a separate small change — keeps this change focused on `SpecResponse` shape.
