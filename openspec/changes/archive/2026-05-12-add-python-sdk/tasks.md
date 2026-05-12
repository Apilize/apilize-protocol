## 1. SDK package scaffolding

- [x] 1.1 Create `sdk/python/pyproject.toml` — name `apilize-protocol`, version `1.1.0`, deps `jsonschema>=4.20` + `PyYAML>=6.0`, `requires-python>=3.10`, MIT license, setuptools backend, `package-data = {"apilize_protocol": ["schemas/v1/*.schema.json"]}`
- [x] 1.2 Create `sdk/python/README.md` — install instructions, "Hello, Apilize" 10-line example, link to repo
- [x] 1.3 Create `sdk/python/Dockerfile.template` — slim python base, `ENV PYTHONUNBUFFERED=1`, install pyproject, copy model+data, entrypoint
- [x] 1.4 Create directory `sdk/python/src/apilize_protocol/` with `__init__.py`

## 2. Bundled schemas (symlinks)

- [x] 2.1 Create directory `sdk/python/src/apilize_protocol/schemas/v1/`
- [x] 2.2 Create symlinks for all 10 schema files pointing to `../../../../../../../spec/v1/schemas/<file>.schema.json` (`defs`, `message`, `spec`, `ui`, `i18n`, `validate`, `run-progress`, `run-result`, `error`, `export`)
- [x] 2.3 Verify symlinks resolve to existing files (`readlink -e`)

## 3. SDK modules

- [x] 3.1 `constants.py` — `Kind` Enum, `DEFAULT_PROTOCOL_RANGE`, canonical error code constants (`UNKNOWN_COMMAND`, `UNSUPPORTED_LOCALE`, `UNSUPPORTED_FORMAT`, `VALIDATION_ERROR`, `RUNTIME_ERROR`, `INPUT_ERROR`)
- [x] 3.2 `exceptions.py` — `ApilizeProtocolError` base + `UnsupportedLocaleError(locale)`, `UnsupportedFormatError(format)`, `InputValidationError(errors)`, `MissingFieldError(field)`
- [x] 3.3 `messages.py` — dataclasses `SpecResponse`, `UiResponse`, `FieldGroup`, `I18nResponse`, `ValidateResponse`, `ValidationError`, `RunProgress`, `RunResult`, `ExportResponse`, `ProtocolError` with `.to_dict()` methods
- [x] 3.4 `validation.py` — `SchemaValidator` class wrapping `jsonschema.Draft202012Validator` with `referencing.Registry` loaded from package data; `validate(payload, schema_name)` and `validate_input(payload, input_schema_dict)` methods
- [x] 3.5 `data_loader.py` — `load_spec(data_dir)`, `load_ui(data_dir)`, `load_i18n(data_dir, locale)` (raises `UnsupportedLocaleError`); all with `functools.lru_cache`
- [x] 3.6 `io.py` — `emit_line(obj)` (stdout JSON Line + flush), `emit_error_response(code, message, details=None)` (stdout per-message error), `emit_stderr_fatal(code, message, details=None)` (stderr structured fatal), JSON Lines reader
- [x] 3.7 `model.py` — `Model` base class with `name`, `version`, `data_dir` (auto-resolved), default `handle_spec/ui/i18n/validate`, `handle_run`/`handle_export` raising `NotImplementedError`, `serve()` session loop, `main()` classmethod entry, SIGTERM handler
- [x] 3.8 `__init__.py` — public re-exports: `Model`, `Kind`, dataclasses, exceptions, `DEFAULT_PROTOCOL_RANGE`

## 4. SDK unit tests

- [x] 4.1 Create `sdk/python/tests/__init__.py`, `conftest.py`
- [x] 4.2 `test_messages.py` — dataclass construction + `.to_dict()` validates against schemas (positive + negative cases)
- [x] 4.3 `test_validation.py` — `SchemaValidator` accepts valid payloads, rejects invalid with correct `path` and `code`
- [x] 4.4 `test_data_loader.py` — loads spec/ui/i18n from a temp dir, raises `UnsupportedLocaleError` for missing locale, `lru_cache` returns same object on second call
- [x] 4.5 `test_io.py` — `emit_line` writes single JSON line with trailing newline to stdout, calls flush; `emit_error_response` produces correct envelope
- [x] 4.6 `test_model.py` — `Model` subclass with default handlers can serve `spec`/`ui`/`i18n`/`validate` from a fixture data dir; `handle_run` not overridden raises `NotImplementedError`; SDK converts to per-message error response
- [x] 4.7 `test_session_loop.py` — drives `Model.serve()` with stubbed stdin/stdout; verifies multi-message processing, EOF → exit 0, per-message error doesn't terminate session, SIGTERM → exit 0
- [x] 4.8 `test_schemas_in_sync.py` — for each `.schema.json` in `apilize_protocol/schemas/v1/`, assert bytewise-identical to canonical `spec/v1/schemas/<same-name>`

## 5. Hello-valuation reference model

- [x] 5.1 Create `examples/hello-valuation/` with subdirs: `model/`, `data/`, `data/i18n/`
- [x] 5.2 `pyproject.toml` — declares `apilize-protocol` as dep (local path during dev, `apilize-protocol==1.1.0` for release)
- [x] 5.3 `Dockerfile` — copy of `Dockerfile.template` adapted for hello-valuation
- [x] 5.4 `data/spec.yaml` — DCF-shaped inputSchema (property_name, units[name,monthly_rent_eur], assumptions{holding_period_years, discount_rate, op_ex_ratio, exit_cap_rate, purchase_price_eur}); outputSchema with cash_flows, npv, irr, terminal_value; `kind: valuation`, `engines.apilize-protocol: "^1.0"`
- [x] 5.5 `data/ui.yaml` — minimal groups matching inputSchema property paths
- [x] 5.6 `data/i18n/en.yaml` + `data/i18n/de.yaml` — same key set in both
- [x] 5.7 `model/handlers.py` — `class HelloValuationModel(Model)` with `handle_run` (trivial: total = sum of rents × 12 × years, all KPIs zero) and `handle_export` (JSON-only, write outputPath)
- [x] 5.8 `model/__main__.py` — `import sys; from .handlers import HelloValuationModel; sys.exit(HelloValuationModel.main())`
- [x] 5.9 Verify `examples/hello-valuation/model/` total Python LoC < 100 (excluding blanks and comments)

## 6. dcf-example refactor onto SDK

- [x] 6.1 Update `examples/dcf-example/pyproject.toml` — replace explicit `jsonschema`+`PyYAML` deps with `apilize-protocol` dep
- [x] 6.2 Delete `examples/dcf-example/model/__main__.py` content; replace with 3-line entry calling `DCFModel.main()`
- [x] 6.3 Delete `examples/dcf-example/model/commands.py` REGISTRY/dispatch/exceptions; keep only DCF-specific `_to_property_input` helper
- [x] 6.4 Delete `examples/dcf-example/model/validate.py` (replaced by SDK auto-validation)
- [x] 6.5 Rewrite `examples/dcf-example/model/handlers.py` (new file) — `class DCFModel(Model)` with `handle_run` calling `dcf.compute()` and yielding progress+result, `handle_export` routing to `export_json.write` or `export_xlsx.write` based on `msg["format"]`
- [x] 6.6 Keep `examples/dcf-example/model/dcf.py`, `export_json.py`, `export_xlsx.py` unchanged
- [x] 6.7 Verify total Python LoC in `examples/dcf-example/model/` reduced by at least 200 lines

## 7. Conformance verification

- [x] 7.1 Build `examples/dcf-example/` Docker image; run `pytest conformance/tests/` — all 31 tests pass
- [x] 7.2 Build `examples/hello-valuation/` Docker image; run `DOCKER_IMAGE=apilize-hello-valuation pytest conformance/tests/` — all 31 tests pass

## 8. Final verification

- [x] 8.1 Run `pytest sdk/python/tests/` — all SDK unit tests pass
- [x] 8.2 Run `openspec validate add-python-sdk` — change valid
- [x] 8.3 `git diff` review — no proprietary references (client names, internal codenames) in committed files (public-ready repo)
