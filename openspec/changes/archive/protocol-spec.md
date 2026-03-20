---
name: protocol-spec
title: Protocol V1 Specification
status: done
completed: 2026-03-20
epic: protocol-spec
---

## Summary

Implemented the complete Apilize Protocol v1 specification: protocol definition, all 6 command docs, and all 10 JSON schemas.

## Files Created (17)

### Schemas (10)
- `spec/v1/schemas/defs.schema.json` — shared $defs (SemanticVersion, Locale, JsonPath, OntologyRef)
- `spec/v1/schemas/error.schema.json` — structured error (code, message, details)
- `spec/v1/schemas/message.schema.json` — STDIN command message envelope (discriminated union on type)
- `spec/v1/schemas/spec.schema.json` — SpecResponse
- `spec/v1/schemas/validate.schema.json` — ValidateResponse with per-field errors
- `spec/v1/schemas/run-progress.schema.json` — RunProgress (streaming)
- `spec/v1/schemas/run-result.schema.json` — RunResult (streaming)
- `spec/v1/schemas/ui.schema.json` — UiResponse (groups + fieldOverrides)
- `spec/v1/schemas/i18n.schema.json` — I18nResponse (locale + flat strings map)
- `spec/v1/schemas/export.schema.json` — ExportResponse

### Protocol Definition (1)
- `spec/v1/protocol.yaml` — transport, exit codes, commands, ontology section

### Command Documentation (6)
- `spec/v1/commands/spec.yaml`
- `spec/v1/commands/run.yaml`
- `spec/v1/commands/validate.yaml`
- `spec/v1/commands/ui.yaml`
- `spec/v1/commands/i18n.yaml`
- `spec/v1/commands/export.yaml`

## Backlog Items Completed
- #1 Create protocol.yaml — machine-readable protocol definition
- #2 Define `spec` command — model metadata and schema response
- #3 Define `run` command — calculation execution with streaming
- #4 Define `validate` command — input data validation
- #5 Define `ui` command — declarative UI definition
- #6 Define `i18n` command — localized strings
- #7 Define `export` command — report generation
- #8 Define JSON schemas for all command responses
