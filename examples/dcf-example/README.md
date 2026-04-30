# DCF Example Model

Reference implementation of an Apilize Protocol v1 model — a generic
discounted-cash-flow valuation for income property. **Not** a production
real-estate engine; it exists so SDK and model authors have a working
container to anchor against, and so the conformance harness has something
concrete to validate.

This is the canonical worked example for the protocol. If you are starting a
new model repo (`apilize-model-*`), the structure here is the structure to
copy.

## Quick start

Build the image:

```bash
docker build -t apilize-dcf-example:latest .
```

Send a JSON message on STDIN, read JSON on STDOUT:

```bash
echo '{"type":"spec"}' | docker run --rm -i apilize-dcf-example:latest
echo '{"type":"i18n","locale":"de"}' | docker run --rm -i apilize-dcf-example:latest
```

Run the calculation (streams progress + a final result line as JSONL):

```bash
echo '{
  "type": "run",
  "input": {
    "property_name": "Office Plaza",
    "units": [
      {"name": "Floor 1", "monthly_rent_eur": 12000},
      {"name": "Floor 2", "monthly_rent_eur": 15000}
    ],
    "assumptions": {
      "holding_period_years": 5,
      "discount_rate": 0.08,
      "op_ex_ratio": 0.30,
      "exit_cap_rate": 0.06
    }
  }
}' | docker run --rm -i apilize-dcf-example:latest
```

Export an Excel workbook with **live formulas** (mount a host directory so
the file lands on your filesystem):

```bash
mkdir -p out && chmod 777 out
echo '{
  "type": "export",
  "input": { ... same as above ... },
  "outputPath": "/export/report.xlsx",
  "format": "xlsx"
}' | docker run --rm -i -v "$PWD/out:/export" apilize-dcf-example:latest

open out/report.xlsx
```

Open the file: change any value on the `Inputs` sheet (e.g. drop the discount
rate), and Excel recalculates the NPV cell on the `DCF` sheet. The xlsx is a
working DCF model, not a static dump.

## Layout

```
examples/dcf-example/
├── Dockerfile
├── pyproject.toml
├── README.md                  ← you are here
├── model/
│   ├── __main__.py            ← STDIN read → dispatch → STDOUT/STDERR write
│   ├── commands.py            ← REGISTRY: type → handler function
│   ├── dcf.py                 ← pure-function DCF math + dataclasses
│   ├── validate.py            ← jsonschema validation
│   ├── export_xlsx.py         ← openpyxl with live formulas
│   └── export_json.py         ← json.dump
├── data/
│   ├── spec.yaml              ← SpecResponse content (loaded at runtime)
│   ├── ui.yaml                ← UiResponse content
│   └── i18n/
│       ├── en.yaml
│       └── de.yaml
└── tests/
    └── unit/
        └── test_dcf.py        ← runs without Docker; pure-function checks
```

## Implemented protocol surface

| Command   | Behavior                                                                            |
|-----------|-------------------------------------------------------------------------------------|
| `spec`    | Returns metadata, inputSchema, outputSchema, ontologyRefs, en+de locales, xlsx+json formats. |
| `ui`      | Returns two field groups (`property`, `assumptions`) with i18n labels and slider hints. |
| `i18n`    | Returns flat key-value strings for `en` or `de`. Unsupported locale → exit 3.      |
| `validate`| jsonschema check; exit 0 + `{valid:true,errors:[]}` or exit 1 + structured errors. |
| `run`     | Streams JSONL: 3 progress lines + 1 final `{type:"result",data:{...}}`. Validates first; exit 1 on validation failure. |
| `export`  | Writes file at `outputPath` in `xlsx` or `json` format. Unknown format → exit 3.   |

Exit codes: 0 success, 1 validation failure, 2 runtime error, 3 input error.
Errors are written to STDERR as JSON validating against `error.schema.json`.

## What is missing for production

These simplifications keep the example small enough to read in 20 minutes;
none of them are limitations of the protocol itself. A real DCF model would
add at least:

- **Rental growth.** Constant rent per year is fine for an example, badly
  wrong for a 10-year hold.
- **Vacancy and re-letting risk.** No vacancy provision, no Mietausfallwagnis.
- **CAPEX schedule.** No periodic capital expenditures during the hold.
- **Debt financing.** No LTV, no amortization, no levered IRR.
- **Multiple unit types and lease structures.** The schema accepts a flat
  list of (name, monthly_rent_eur); real properties have step rents,
  indexation, options to extend, and so on.
- **Sensitivity analysis.** A single point estimate, no scenarios.
- **Locale-aware number formatting.** Output is plain numbers; production
  models typically format per locale and currency.

For all of those concerns, see the production `apilize-models/apilize-model-dcf/`
repo (private; not public-ready).

## Running the unit tests

```bash
cd examples/dcf-example
pip install -e .[dev]
pytest tests/
```

13 tests, all without Docker.

## Running the conformance suite against this image

From the `apilize-protocol` repo root:

```bash
pytest conformance/tests/ -v
```

The harness builds this image automatically once per session. To validate
a different protocol-compliant container instead, set `DOCKER_IMAGE`:

```bash
DOCKER_IMAGE=my-org/my-other-model:latest pytest conformance/tests/ -v
```
