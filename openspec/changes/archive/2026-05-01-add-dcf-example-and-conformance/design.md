## Context

The Apilize Protocol v1 contract is defined declaratively in `spec/v1/protocol.yaml`, `spec/v1/commands/*.yaml`, and `spec/v1/schemas/*.schema.json`. The contract is mature and stable. What does **not** exist:

- An executable container that demonstrates a fully compliant model.
- A test harness that proves any container conforms to the contract.

`examples/{minimal-model,calculator-model}/` exist as `.gitkeep` placeholders, `sdk/python/` and `conformance/tests/` are empty directories. `apilize-protocol/.drydock/config.yaml` declares `release.gates: [/dd:build:test, /conformance, /parity]`, but the latter two are broken — referenced commands do not exist.

This change creates the first compliant example (DCF property valuation) and the first conformance harness, and resolves the `/conformance` gate. `apilize-protocol` is **public-ready** (private on GitHub today, intended for open-sourcing per ADR-002), so all artifacts must be free of proprietary client information and German-EWV-specific formulas.

## Goals / Non-Goals

**Goals**
- One Docker container under `examples/dcf-example/` implementing all six v1 commands end-to-end.
- pytest harness under `conformance/tests/` that validates any compliant container against the canonical schemas.
- DCF business logic (NPV, IRR, NOI, terminal value) **unit-testable in isolation** without Docker, without protocol I/O — explicit user requirement.
- `xlsx` export contains live Excel formulas so the user can edit assumptions in Excel and see recalculated results.
- `/conformance` slash-command resolves the broken `release.gates` reference.

**Non-Goals**
- Building `sdk/python/` as a reusable library. The example is stand-alone; SDK is a separate initiative.
- Modifying the production `apilize-models/apilize-model-dcf/` repo. That repo holds proprietary DACH-market formulas; this example uses generic NPV/IRR.
- Populating `apilize-ontology/`. The example declares `ontologyRefs: [ontology://Building, ontology://Unit]` as opaque strings; full JSON Schemas are inline.
- `/parity` slash-command. Remains broken; out of scope here.
- The two existing `examples/{minimal-model,calculator-model}/` placeholders. Untouched, reserved for future simpler/different examples.

## Decisions

### D1 — Pragmatic flat package layout (architectural variant "C + dataclasses")

After comparing minimal-single-file (A), layered-clean (B), and pragmatic (C) variants from three architect proposals, the chosen layout is **C with one borrowing from B** — a flat package with `dcf.py` containing pure functions over typed dataclasses (`Unit`, `CashFlow`, `DCFResult`).

```
examples/dcf-example/
├── Dockerfile
├── README.md
├── pyproject.toml
├── model/
│   ├── __init__.py
│   ├── __main__.py        # STDIN read → dispatch → STDOUT/STDERR write, exit codes
│   ├── commands.py        # one function per command + REGISTRY dispatch dict
│   ├── dcf.py             # dataclasses + pure DCF math functions
│   ├── validate.py        # JSON Schema validation; reused by `validate` and `run`
│   ├── export_xlsx.py     # openpyxl with live formulas
│   └── export_json.py     # json.dump of DCFResult
├── data/
│   ├── spec.yaml          # SpecResponse content
│   ├── ui.yaml            # UiResponse content
│   └── i18n/
│       ├── en.yaml
│       └── de.yaml
└── tests/
    └── unit/
        └── test_dcf.py    # pure-function unit tests, no Docker

conformance/
└── tests/
    ├── conftest.py        # docker_image session fixture, run_command helper
    ├── fixtures/
    │   ├── valid_input.json
    │   ├── invalid_input.json
    │   └── export_input.json
    ├── test_spec.py
    ├── test_ui.py
    ├── test_i18n.py
    ├── test_validate.py
    ├── test_run.py
    └── test_export.py

.claude/
└── commands/
    └── conformance.md
```

**Rationale.** Variant A (single `model.py`) was rejected because DCF math is then inseparable from protocol I/O, violating the user's explicit requirement that business logic be unit-testable. Variant B (layered domain/commands/protocol-io with ~20 files) was rejected as overkill for ~250 LOC: each abstraction's payoff is too small to justify the cognitive cost of navigation. Variant C strikes the balance: math lives in `dcf.py` as pure functions on dataclasses (testable, typed); `commands.py` holds one function per command plus a dispatch dict; `__main__.py` is thin I/O glue. `validate.py` is the only "extra" file — earned because both `validate` and `run` need the same schema check, and inlining causes duplication.

### D2 — Declarative YAML for spec/ui/i18n, loaded at runtime

`data/spec.yaml`, `data/ui.yaml`, `data/i18n/{en,de}.yaml` are loaded once via `yaml.safe_load` and serialized as-is into protocol responses. No Python dicts as a source of truth — the contract surface is editable by non-Python contributors (e.g., a translator updates `de.yaml` without touching code). This matches the structure described in `apilize-models/apilize-model-dcf/CLAUDE.md` (`src/spec.yaml`, `src/ui.yaml`, `src/i18n/`), so the example doubles as a structural template for production model repos.

### D3 — DCF math: stdlib only, Newton-Raphson IRR

NPV is straightforward arithmetic. IRR is Newton-Raphson over the NPV equation, ~20 lines. **Rejected**: `numpy_financial` (adds a heavy native dependency to a python:3.12-slim image, signals that all financial models need scientific stacks — wrong message for an example). IRR may fail to converge for degenerate inputs (zero NOI, single year, sign-change anomalies); the function returns `None` and the `outputSchema` allows `null` for `irr`.

### D4 — `xlsx` export writes live Excel formulas via openpyxl

Two sheets: **Inputs** (literal values: assumptions, unit table) and **DCF** (formulas referencing Inputs cells: NOI = `=Inputs!$B$X*(1-Inputs!$B$Y)`, terminal value = `=DCF!$B$noi/Inputs!$B$capRate`, NPV via Excel `NPV()` + terminal-PV correction). User can change `op_ex_ratio` or `discount_rate` in Excel and the workbook recalculates. Cell addresses are constants at the top of `export_xlsx.py` to avoid copy-paste typos. `json` export is `json.dump` of the same `DCFResult` dataclass produced by `dcf.py`.

### D5 — Conformance harness: pytest + subprocess + jsonschema

`conftest.py` declares a session-scoped `docker_image` fixture that runs `docker build -t apilize-dcf-example:test .` once. A `run_command(msg) → (stdout_lines, stderr, exit_code)` helper invokes `docker run --rm -i` and pipes JSON to STDIN. Each test file (`test_<command>.py`) sends a representative message, parses the response, and validates against the schema imported from `spec/v1/schemas/<command>.schema.json` via `jsonschema.Draft202012Validator`. Schemas are loaded from canonical paths — there are **no copies**; if a schema renames, tests fail to import (intentional; that is the harness catching protocol drift).

### D6 — Test docstring convention

Every test docstring follows GIVEN/WHEN/THEN per repo-wide convention (CLAUDE.md). Both unit tests in `examples/dcf-example/tests/unit/` and conformance tests in `conformance/tests/` follow this.

### D7 — Dependency declaration

The example container has its own `pyproject.toml` declaring `pyyaml`, `jsonschema`, `openpyxl`. The conformance suite has its own dev dependencies: `pytest`, `jsonschema`, `pyyaml`. Top-level repo dependencies are not introduced — both layers are self-contained.

## Risks / Trade-offs

- **R1 — IRR Newton-Raphson divergence on degenerate inputs.** Mitigation: `irr()` returns `None`, `outputSchema` types `irr` as `[number, null]`, README documents the behavior. Conformance test `test_run.py` includes a degenerate-input case asserting `irr` may be `null` while `npv` is computed.
- **R2 — openpyxl formula brittleness (typo in cell reference produces silently broken xlsx).** Mitigation: cell addresses live in a single `LAYOUT` constant dict at the top of `export_xlsx.py`; conformance test `test_export.py` opens the produced xlsx with openpyxl and asserts that key cells contain expected formula substrings (e.g., `"NPV("`).
- **R3 — Conformance suite requires Docker daemon access.** Mitigation: `conftest.py` skips with a clear marker if Docker is unavailable; CI workflows must mount the daemon socket. Documented in `.claude/commands/conformance.md` and the harness README.
- **R4 — Schema drift between protocol and example.** Mitigation: this is the primary value the harness provides. Schemas are imported by canonical path; any schema rename or shape change fails the suite immediately.
- **R5 — Newton-Raphson cost on edge inputs may exceed reasonable iteration budget.** Mitigation: cap at 100 iterations, return `None` on non-convergence.
- **R6 — Constant-rent simplification (no rent growth, no vacancy).** Trade-off accepted: the example teaches the protocol handshake, not real-estate-DCF craft. Documented in `README.md`.

## Migration Plan

This is a green-field addition with no backward-compatibility concerns. Steps:

1. Create `examples/dcf-example/` artifacts (data files first, then `dcf.py` math, then commands, then `__main__.py`, then export, then Dockerfile).
2. Verify with manual smoke test (`echo '{"type":"spec"}' | python -m model`).
3. Build Docker image; smoke test inside container.
4. Implement conformance harness; run against the image; iterate until green.
5. Add `.claude/commands/conformance.md`.

Rollback: revert the change branch — no schemas modified, no shared infrastructure touched, no other repos affected.

## Open Questions

- **Q1 — `run` progress granularity.** Emit a fixed three progress lines (loading / calculating / finalizing) regardless of holding period? Or one progress line per year? Decision: three fixed stages — keeps progress UX consistent and decouples from input shape. (Settled here unless reviewer disagrees.)
- **Q2 — Conformance harness genericity.** Should `conftest.py` accept a `DOCKER_IMAGE` env var so the same suite can validate other containers (e.g., the production `apilize-model-dcf`)? Adds one line, opens a useful path. Decision: yes — generic by default, defaulting to the example image. (Settled.)
- **Q3 — README.md content depth.** Provide a runnable quick-start (`docker build && echo ... | docker run -i ...` examples) plus a "what's missing for production" section so readers don't mistake the example for a complete real-estate DCF. Decision: yes, both sections required. (Settled.)
