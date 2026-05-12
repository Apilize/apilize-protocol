## Context

Apilize Protocol v1.1 is in production. The `protocol-transport` capability fixes the wire contract: session-mode STDIN/STDOUT, six commands (`spec`/`ui`/`i18n`/`validate`/`run`/`export`), JSON-Lines framing, exit codes 0/2/3, structured per-message errors that don't terminate the session. The `model-metadata` capability fixes the shape of `SpecResponse`. The `dcf-example` and `conformance-suite` capabilities together prove the protocol is implementable and verifiable.

What's missing is the *authoring affordance*. The dcf-example demonstrates the protocol by writing every line of it from scratch — 211 lines in `__main__.py` plus 216 in `commands.py`, of which ~290 lines are pure protocol plumbing repeated identically across any model. A second model would copy-paste, mutate, and drift; a third would do the same against the second. The Marketplace tier (v2.0+) only makes sense if external authors can ship a conformant model with significantly less than 400 lines of plumbing.

The SDK closes this gap. Its job is narrow: encapsulate the protocol mechanics (session loop, framing, error wrapping, exit codes), provide ergonomic Python affordances for what the protocol allows (typed response builders, default command implementations), and stay out of the way of model-specific calculation logic.

This is a green-field implementation. `sdk/python/` contains only `.gitkeep` today. The release plan EP-2 calls out `< 100 LoC of SDK glue` as the success metric and references hello-valuation as the reference target.

## Goals / Non-Goals

**Goals**

- Reduce the model-author boilerplate from ~400 LoC to < 100 LoC of glue per model.
- Make the SDK PyPI-installable as `apilize-protocol` so external authors `pip install apilize-protocol` and start.
- Bundle the v1 JSON Schemas as package data so the SDK doesn't depend on the model repo's filesystem layout.
- Provide one obvious way to author a model: subclass `Model`, override the handlers you care about, call `Model.main()` from `__main__.py`.
- Refactor the existing dcf-example onto the SDK without conformance regressions — the harness suite continues to pass 31/31.
- Ship a reference `hello-valuation` example that demonstrates the < 100 LoC target with a trivial calculation and the DCF-shaped input/output schema (so existing conformance fixtures work unchanged).

**Non-Goals**

- New protocol commands or new wire-level features. Protocol stays at v1.1.0.
- Async or multi-threaded handlers. Protocol is sequential request-response by design; async adds complexity without value.
- Decorator-based `@command` registration as a primary API. Subclassing is the one-way-to-do-it. Decorator-style remains a possible v1.2 addition if user research surfaces demand.
- Logging API. Authors use Python `logging` and configure handlers per their preference; SDK does not own a logging convention beyond "stderr is empty on clean session".
- Multi-language SDKs. Python only. Node.js/R/Julia SDKs deferred to v3.0+.
- Pre-built `apilize-python-base` Docker image published to a registry. The `Dockerfile.template` is copied into model repos and adapted; no upstream base image.
- A `kind: source` or `kind: transform` handler surface. The SDK's `Model` class targets `kind: valuation`. When source/transform classes get command surfaces in v1.2+, additional base classes (e.g., `Connector`) will be added — additive change.
- Runtime mutation of the SDK-bundled schemas. Schemas are read-only package data; canonical source is `spec/v1/schemas/`.

## Decisions

### Decision 1: PyPI package name is `apilize-protocol`, importable as `apilize_protocol`

The SDK is the Python expression of the protocol, not a client library for some other thing. Naming it after the protocol matches the repo, the spec, and the conformance package convention. `apilize-sdk` creates the wrong expectation (a generic SDK for "Apilize" in general); `apilize-protocol-sdk` is verbose without payoff. The import name `apilize_protocol` (underscored) follows PEP 8.

**Alternatives considered.** `apilize-sdk` — too generic, future-incompatible if we ship platform-side SDKs. `apilize-protocol-sdk` — verbose; "SDK" rarely appears in package names by convention. `apilize-model` — confusing because the package isn't *a model*, it's the *base class for models*.

### Decision 2: Hand-written dataclasses + `jsonschema` for validation. Not Pydantic. Not codegen.

The SDK exports public dataclasses (`SpecResponse`, `UiResponse`, `RunProgress`, `RunResult`, `ValidationError`) that authors construct directly. Validation happens via `jsonschema` against the bundled schemas. The dependencies are `jsonschema>=4.20` (already a transitive dep in conformance) and `PyYAML>=6.0` (for loading `data/spec.yaml` and friends).

Pydantic is rejected for three reasons: (a) it adds `pydantic-core` (~3 MB of compiled Rust) to every install; (b) JSON Schema Draft 2020-12 and Pydantic v2's schema generation diverge on `oneOf`/`discriminator`, bare-filename `$ref`, and `additionalProperties: false` on nested objects — round-tripping requires manual correction; (c) external authors should be able to install the SDK without consenting to a heavy schema-engine vendor lock-in.

Codegen (via `datamodel-code-generator`) is rejected because it creates two sources of truth (schema + generated code) that can silently drift; the additive-only v1 contract makes the maintenance burden negligible.

**Alternatives considered.** *Pydantic v2.* See above. *`datamodel-code-generator` build step.* See above. *No runtime validation — trust conformance in CI.* Rejected because authors need early feedback when they construct an invalid `SpecResponse` from Python; conformance is a late gate, not a developer feedback loop.

### Decision 3: Single API path — subclass `Model`, no decorators in v1.x

Model authors write `class DCFModel(Model): ...`, override the handlers they care about, and call `Model.main()` or `Model.serve()`. The `handle_spec`/`handle_ui`/`handle_i18n`/`handle_validate` methods have default implementations on `Model` that read from `data/`. `handle_run` and `handle_export` raise `NotImplementedError` on the base class — authors must override.

**Alternatives considered.** *Decorator-based `@command` registration on a `Model()` instance.* Adds a second API surface that confuses "what's the right way." If decorator-style demand surfaces, add it as a v1.2 additive. *Functional REGISTRY dict (matches existing dcf-example).* Rejected as primary API — no IDE-completion, no default fallback for unimplemented commands, dict literal noise.

### Decision 4: `handle_run` is a generator yielding dicts; the SDK iterates and writes lines

The author yields progress messages and a terminal result message, all as plain dicts (or via the `RunProgress`/`RunResult` builders that call `.to_dict()` internally). The SDK iterates the generator inside the session loop, writes each yielded dict as a JSON Line to stdout, and recognizes terminal `{type: "result", ...}` to return control to the dispatcher. Exception inside the generator → SDK emits per-message `{type: "error", ...}` and the session continues.

**Alternatives considered.** *Callback-based: `handle_run(msg, emit_progress)`.* Forces the author to think about emit ordering; generator is more natural Python. *Synchronous return with internal buffering of progress.* Defeats the purpose — UI updates would arrive only at the end. *`async def` generator (`AsyncGenerator`).* Adds asyncio overhead with no benefit; protocol is sequential by design.

### Decision 5: SDK auto-validates input against `spec.inputSchema` before invoking `handle_run` or `handle_export`

The session loop, after dispatching by message `type`, calls `SchemaValidator(spec.inputSchema).validate(msg["input"])`. If invalid, SDK emits a single-line `{valid: false, errors: [...]}` for `run` (per `protocol-transport` requirement that invalid `run` input returns a ValidateResponse, not a stream) or `{valid: false, errors: [...]}` for `export`, and skips the handler. Authors never call `validate` themselves.

**Alternatives considered.** *Make validation explicit in `handle_run`.* Authors forget; SDK should provide the safety. *Validate only on `validate` command, trust authors elsewhere.* Defeats the symmetry: `validate` and `run --dry-run` semantics should be identical, and `export` requires the same validation.

### Decision 6: `data_dir` auto-resolves via class file location

`Model._data_dir` is a cached property: `Path(inspect.getfile(self.__class__)).parent.parent / "data"`. For a model whose handlers live at `model/handlers.py`, `data/` resolves to `../data/` from there — matching the dcf-example convention. Authors override by setting `data_dir = Path(...)` as a class attribute when their layout differs.

**Alternatives considered.** *Explicit `data_dir` argument required.* Adds ceremony; the convention is established and covers the common case. *Environment variable.* Brittle and unexpected; defeats portability.

### Decision 7: Schemas bundled as package data via source-side symlinks

`sdk/python/src/apilize_protocol/schemas/v1/*.schema.json` are symlinks to `spec/v1/schemas/*.schema.json` at repo level. `setuptools` resolves symlinks at build time, so wheel/sdist artifacts contain the file contents. Canonical source remains `spec/v1/schemas/` — modifying a schema there is automatically reflected in the SDK on next install. A CI test (`test_schemas_in_sync.py`) asserts symlinks resolve to non-empty files identical to canonical paths.

**Alternatives considered.** *Real file copies + CI hash-equality test.* Works, but creates a manual maintenance step (forget to copy → silent divergence). *Custom setuptools build step.* Custom-code-in-pyproject.toml smell; breaks editable installs (`pip install -e`) unless extra work. *Read schemas from `spec/v1/schemas/` at runtime.* Doesn't work for pip-installed SDK — `spec/v1/schemas/` isn't shipped to PyPI.

### Decision 8: Line-buffered stdout enforced via `PYTHONUNBUFFERED=1` in `Dockerfile.template`

Python's default stdout buffering in a non-tty pipe (which is what `docker run -i` produces) causes the conformance harness's `readline()` to block until the buffer fills or the process exits. `PYTHONUNBUFFERED=1` in the Dockerfile makes stdout line-buffered for the entire process lifetime. The SDK does **not** call `sys.stdout.flush()` explicitly after every write — that would add per-message overhead and depend on author-side correctness if they bypass the SDK emitter.

**Alternatives considered.** *Explicit flush in SDK.* Adds overhead, doesn't help if author writes to stdout directly outside the SDK (which they shouldn't, but might). *Both: env var + flush.* Belt-and-suspenders without measurable benefit; pick one. *Reopen `sys.stdout` with `buffering=1` in SDK.* Fragile (reopening file descriptors is platform-dependent on Windows in some Python builds).

### Decision 9: dcf-example refactor lands in the same change

The refactor is the proof that the SDK is fit for purpose. Shipping the SDK without using it in-tree would leave the dcf-example as the de facto reference; new model authors would copy from dcf-example, not from the SDK. Refactoring dcf-example onto the SDK in the same change ensures every example in the repo speaks one idiom.

The refactor preserves all 31 conformance tests passing — no test assertions change, no fixtures change, no schemas change. The only changes are file deletions (boilerplate) and replacements (SDK calls).

**Alternatives considered.** *Ship SDK only; refactor dcf-example in a follow-up.* Creates a window where two idioms coexist; risks the SDK shipping with a subtle defect because nothing exercises it end-to-end except hello-valuation, which is trivially simple.

## Risks / Trade-offs

[`PYTHONUNBUFFERED=1` is set in the Dockerfile, not enforced by the SDK] → A model author who builds their image without the template can still ship a stdout-buffered container that deadlocks conformance. Mitigation: `Dockerfile.template` ships with the SDK and is documented as required; conformance harness can be extended later (out of scope for EP-2) to detect missing `PYTHONUNBUFFERED` via an environment probe.

[Schema symlinks may not survive on Windows file systems without developer-mode symlink support] → CI runs on Linux, and `setuptools` resolves symlinks before sdist packaging, so users installing from PyPI never see symlinks. Mitigation: documented in `sdk/python/README.md`; if a Windows developer encounters issues, fall back to Decision 7 alternative (file copies + CI sync check) via a follow-up additive change.

[Hand-written dataclasses can drift from schemas if a schema change forgets to update the corresponding dataclass] → Mitigation: SDK unit tests construct dataclass instances and validate their `.to_dict()` output against the bundled schemas. Drift is caught at SDK test time before publish.

[Generator-based `handle_run` API may surprise authors who expect to `return` the result] → Python semantics: a function with `yield` is always a generator; returning a value from a generator raises `StopIteration(value)` rather than ending the iteration cleanly. The SDK normalizes by treating the *last yielded* item as the result (must have `type: "result"`). Mitigation: documented prominently in `Model.handle_run` docstring with a working example; `RunResult` builder explicitly yields itself.

[`Model.main()` versus `Model.serve()` ambiguity] → `main()` is a class method that constructs an instance and calls `serve()`; `serve()` is an instance method that runs the session loop. Authors who want to do extra setup before serving construct the instance themselves and call `instance.serve()`. Authors who don't need that use `Model.main()`. Both are documented; SDK tests cover both paths.

[Initial SDK version 1.1.0 ties SDK version to protocol version] → Future SDK-internal changes (e.g., adding a decorator API) that don't change the protocol will need an SDK semver bump independent of the protocol. Mitigation: declare a minor-version policy in `README.md`. SDK 1.x.y where `x` matches protocol minor and `y` is SDK-internal. SDK 1.1.0 corresponds to protocol 1.1.0; SDK 1.1.1 would be a bugfix; an additive SDK change like adding decorators would be SDK 1.1.2 still targeting protocol 1.1.0.

## Migration Plan

This is an additive change at the SDK level (new package) and a self-contained refactor at the dcf-example level. No external models exist yet, so no migration affects users outside the repo.

**Steps:**

1. Land SDK source (`sdk/python/`) with full implementation and unit tests passing.
2. Land `examples/hello-valuation/` with passing conformance.
3. Refactor `examples/dcf-example/model/` onto SDK; conformance continues to pass 31/31.
4. CI updated: SDK has its own unit-test job; conformance jobs run against both `dcf-example` and `hello-valuation`.
5. After merge, publish `apilize-protocol==1.1.0` to PyPI (separate manual step; not part of this change).

**Rollback:** revert the change set. dcf-example reverts to its hand-written form; SDK source disappears. No downstream consumers depend on the SDK yet.

## Open Questions

- **PyPI publish credentials and timing.** The change ships the package source and a working build pipeline, but publish to PyPI requires GitHub Actions secrets and a release tag. First publish is a manual decision after the change merges; not part of EP-2 task list. Tracked separately.
- **README on PyPI vs README in repo.** The `sdk/python/README.md` doubles as PyPI long description (`readme = "README.md"` in `pyproject.toml`). Should it be tailored for PyPI's audience (external authors finding the package via search) versus repo readers (already in context)? Decision: write for PyPI audience; repo readers have the broader `CLAUDE.md` and release plan as context.
- **CI for cross-platform symlinks.** GitHub Actions Linux runners handle symlinks transparently. macOS runners likewise. Windows runners require developer-mode or admin permissions for symlink creation — but the SDK build pipeline doesn't need Windows runners since `setuptools` resolves symlinks during sdist packaging on Linux. Document Windows as "PyPI install supported, source-edit not supported" in SDK README.
- **Logging recommendation.** No SDK logging API in v1.0. Should the README give a worked recommendation (e.g., "use `logging.basicConfig(stream=sys.stderr)` if you want diagnostics in container logs")? Decision: yes — a 5-line section, not a library feature.
