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

The container runs as a **long-running session** (per the protocol-transport
contract): one `docker run -i …` accepts a stream of JSON messages on
STDIN, one per line, and emits responses on STDOUT in input order. The
container exits when STDIN closes.

### One-off probe

You can still pipe a single message and let the natural EOF after `echo`
end the session:

```bash
echo '{"type":"spec"}' | docker run --rm -i apilize-dcf-example:latest
echo '{"type":"i18n","locale":"de"}' | docker run --rm -i apilize-dcf-example:latest
```

Each invocation pays Python startup cost. For real orchestrators, use the
session pattern below.

### Multi-message session

Send several messages in sequence and watch responses come back in order:

```bash
docker run --rm -i apilize-dcf-example:latest <<'EOF'
{"type":"spec"}
{"type":"ui"}
{"type":"i18n","locale":"en"}
EOF
```

Output (one line per response):

```
{"name":"dcf-example","version":"1.0.0", … }
{"groups":[…], "fieldOverrides":{…}}
{"locale":"en","strings":{…}}
```

The container exits with code 0 when the here-doc ends.

### Run the calculation (streams JSONL)

```bash
docker run --rm -i apilize-dcf-example:latest <<'EOF'
{"type":"run","input":{"property_name":"Office Plaza","units":[{"name":"Floor 1","monthly_rent_eur":12000},{"name":"Floor 2","monthly_rent_eur":15000}],"assumptions":{"holding_period_years":5,"discount_rate":0.08,"op_ex_ratio":0.30,"exit_cap_rate":0.06,"purchase_price_eur":3500000}}}
EOF
```

Yields zero or more `{"type":"progress",…}` lines, then exactly one
`{"type":"result","data":{…}}` line, then the container exits.

### Export with live Excel formulas

Mount a host directory so the produced file lands on your filesystem:

```bash
mkdir -p out && chmod 777 out
docker run --rm -i -v "$PWD/out:/export" apilize-dcf-example:latest <<'EOF'
{"type":"export","input":{"property_name":"Office Plaza","units":[{"name":"Floor 1","monthly_rent_eur":12000},{"name":"Floor 2","monthly_rent_eur":15000}],"assumptions":{"holding_period_years":5,"discount_rate":0.08,"op_ex_ratio":0.30,"exit_cap_rate":0.06,"purchase_price_eur":3500000}},"outputPath":"/export/report.xlsx","format":"xlsx"}
EOF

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
│   ├── __main__.py            ← session loop: STDIN-readline → dispatch → STDOUT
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

| Command   | Response on STDOUT                                                                   |
|-----------|--------------------------------------------------------------------------------------|
| `spec`    | Single line — metadata, inputSchema, outputSchema, ontologyRefs, en+de, xlsx+json.   |
| `ui`      | Single line — two field groups (`property`, `assumptions`) with i18n labels and slider hints. |
| `i18n`    | Single line — flat key-value strings for `en` or `de`. Unsupported locale → per-message error envelope `{"type":"error","code":"UNSUPPORTED_LOCALE", …}`, session continues. |
| `validate`| Single line `{valid: …, errors: […]}`. Both outcomes are normal responses; the session continues. |
| `run`     | JSONL stream: zero or more `{"type":"progress",…}` lines + one final `{"type":"result","data":{…}}`. Invalid input → single-line `{valid:false, errors:[…]}` (no stream). |
| `export`  | Single line — writes file at `outputPath` in `xlsx` or `json` format. Unknown format → per-message error `{"type":"error","code":"UNSUPPORTED_FORMAT", …}`. |

Per-message errors stay on STDOUT; the session continues. Process exit
codes describe **session lifecycle**: `0` clean (EOF or graceful SIGTERM),
`2` mid-session fatal runtime, `3` malformed first-message framing.

The container handles SIGTERM gracefully — `docker stop` lets the in-flight
message finish before exiting.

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

14 tests, all without Docker.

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
