# Apilize Protocol

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)
[![Protocol Version](https://img.shields.io/badge/protocol-v1.1-green)](spec/v1/protocol.yaml)
[![PyPI](https://img.shields.io/pypi/v/apilize-protocol.svg)](https://pypi.org/project/apilize-protocol/)

An open protocol for **financial-modeling containers**. Authors package a financial model (DCF, valuation, acquisition analysis, …) as a Docker container that speaks a small, language-agnostic CLI-over-stdio contract. Orchestrators (UIs, batch runners, marketplaces) drive the container without knowing its internals. The protocol is the seam.

> Status: **public-ready spec + reference implementation**. Protocol v1.1 stable. SDK and conformance suite cover all six commands. Open to third-party model authors; Marketplace tier coming in subsequent releases.

## What's in this repository

| Path | What |
|---|---|
| **[`spec/v1/`](spec/v1/)** | The protocol specification — `protocol.yaml` manifest, ten JSON Schemas for messages and responses, ontology schemas. |
| **[`sdk/python/`](sdk/python/)** | The Python SDK published as [`apilize-protocol`](https://pypi.org/project/apilize-protocol/) on PyPI. Subclass `Model`, override `handle_run`, ship a container. See the [SDK README](sdk/python/README.md). |
| **[`conformance/`](conformance/)** | Conformance test suite. Run against any container image; if all tests pass, the container is a conformant Apilize Protocol v1 model. |
| **[`examples/`](examples/)** | Reference implementations — minimal [`hello-valuation`](examples/hello-valuation/) and a fuller [`dcf-example`](examples/dcf-example/) (property DCF with Excel/PDF export). |
| **[`openspec/`](openspec/)** | Spec capabilities (`protocol-transport`, `model-metadata`, `python-sdk`, `dcf-example`, `conformance-suite`) and the OpenSpec change archive. |
| **[`docs/`](docs/)** | Documentation site (work in progress). |

## Quickstart: author a model

```python
# my-model/model/handlers.py
from apilize_protocol import Model

class MyModel(Model):
    def handle_run(self, msg):
        yield {"type": "progress", "stage": "compute", "percent": 50}
        result = sum(u["monthly_rent_eur"] for u in msg["input"]["units"])
        yield {"type": "result", "data": {"total_rent": result}}
```

```python
# my-model/model/__main__.py
import sys
from .handlers import MyModel
sys.exit(MyModel.main())
```

Then ship a [`Dockerfile`](sdk/python/Dockerfile.template) (one is provided as a template), `pyproject.toml` with `apilize-protocol` as a dep, and a `data/spec.yaml` declaring inputs/outputs. The SDK handles the session loop, JSON-Lines framing, error envelopes, exit codes, and the metadata commands.

See [`sdk/python/README.md`](sdk/python/README.md) for the full authoring guide and [`examples/hello-valuation/`](examples/hello-valuation/) for a complete worked example (45 lines of Python).

## The protocol at a glance

A model container speaks JSON Lines over STDIN/STDOUT in a long-running session. The orchestrator sends typed messages; the container emits typed responses. Six commands:

| Command | Purpose |
|---|---|
| `spec` | Returns model metadata + JSON schemas for inputs/outputs |
| `ui` | Returns a declarative UI definition |
| `i18n` | Returns localized strings for a given locale |
| `validate` | Validates input data against the spec |
| `run` | Executes calculation, streams `progress` lines and a terminal `result` |
| `export` | Generates an export file (PDF, Excel, …) |

The full normative spec is in [`openspec/specs/protocol-transport/spec.md`](openspec/specs/protocol-transport/spec.md) and the message schemas are in [`spec/v1/schemas/`](spec/v1/schemas/).

## Backward-compatibility contract

Within protocol v1, **all changes are strictly additive** — new optional fields, new commands, new enum values. Breaking changes require a v2 major version with the new schema being a superset of the old. Every change passes the conformance suite against `dcf-example` and `hello-valuation` before shipping. See [`CLAUDE.md`](CLAUDE.md) for the agent-level rules.

## Conformance testing

After building your container image (`docker build -t my-model .`):

```bash
DOCKER_IMAGE=my-model pytest conformance/tests/
```

If all tests pass — including 31 tests covering session lifecycle, framing, all six commands, error envelopes, and exit-code semantics — your container is a conformant Apilize Protocol v1 model. The suite skips export-format tests when the model declares a different `supportedExportFormats` set.

## Versioning

| Component | Current | Policy |
|---|---|---|
| **Protocol** | 1.1.0 | Semver. Within v1: additive only. v2 reserved for breaking changes. |
| **Python SDK** | 1.1.0 | Tracks protocol minor; patch bump for SDK-internal changes. |
| **JSON Schemas** | v1 | New `$defs` and new optional properties only within v1. |

## License

Apache 2.0. See [LICENSE](LICENSE).

This is an open protocol intended to be implemented by anyone, in any language, for any financial domain. Third-party model authors retain full ownership of their model code; the protocol contract is the only shared surface.

## Status & roadmap

- **v1.0** (released): single-container models with all six commands, session-mode transport, conformance suite, dcf-example reference.
- **v1.1** (released): additive `kind` + `engines.apilize-protocol` fields in spec response, Python SDK on PyPI, hello-valuation reference.
- **v1.2+** (planned): connector class (`kind: source`) with `check`/`discover`/`freshness` for corporate-system data ingestion.
- **v2.0+** (planned): Marketplace tier — registry of third-party models with governance and aliases.

Track open work via [GitHub Issues](https://github.com/Apilize/apilize-protocol/issues) on this repo.
