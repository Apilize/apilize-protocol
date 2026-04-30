## 1. Update protocol manifest

- [ ] 1.1 Rewrite the `transport` section of `spec/v1/protocol.yaml` to describe session-based JSONL transport, EOF-graceful and SIGTERM-forcible shutdown, and request-response pairing
- [ ] 1.2 Update the `exitCodes` section of `spec/v1/protocol.yaml` so codes 0/2/3 describe session-lifecycle (clean / fatal-runtime / fatal-session-init); remove or reword code 1 since per-validation outcomes no longer surface as exit codes
- [ ] 1.3 Add a normative subsection in `spec/v1/protocol.yaml` clarifying per-message error reporting: errors flow on STDOUT as the command's response and carry `type: "error"` for catastrophic per-message conditions; STDERR is reserved for session-fatal diagnostics
- [ ] 1.4 Update `spec/v1/commands/{spec,ui,i18n,validate,run,export}.yaml` exit-code tables and notes to match the new semantics (per-message errors no longer set process exit codes)
- [ ] 1.5 Add a single example session transcript in `spec/v1/protocol.yaml` (or a new `spec/v1/transport.md`) showing two messages on STDIN with their responses on STDOUT and a clean EOF exit

## 2. Schema touchpoints

- [ ] 2.1 Confirm `spec/v1/schemas/error.schema.json` is unchanged (the `type` discriminator does not require schema modification because the existing schema does not constrain `type`); verify by re-reading the schema
- [ ] 2.2 Cross-check `spec/v1/schemas/message.schema.json` — does any text suggest a single-message-per-process contract? If so, reword
- [ ] 2.3 No new schema files are added in this change

## 3. Documentation

- [ ] 3.1 Update top-level `README.md` (if it references one-shot transport) to describe session mode
- [ ] 3.2 Add a "Transport lifecycle" section to `docs/` (or extend existing protocol docs) walking through a sample session

## 4. Verification

- [ ] 4.1 Run `openspec validate update-transport-to-session-mode --type change --strict` — all artifacts valid
- [ ] 4.2 Manually re-read `spec/v1/protocol.yaml` end-to-end and check no remaining "single message" / one-shot phrasing
- [ ] 4.3 Confirm `spec/v1/commands/*.yaml` per-command exit-code references are consistent with the new exit-code table

## 5. Out of scope (explicit, for reviewer reference)

- [ ] 5.1 (Not done in this change) `examples/dcf-example/model/__main__.py` is NOT migrated here — the migration is a separate change on the rebased `feature/dcf-example-and-conformance` branch after this lands
- [ ] 5.2 (Not done in this change) `conformance/tests/` is NOT migrated here — same plan
- [ ] 5.3 (Not done in this change) `apilize-platform` orchestrator changes — platform repo is empty, separate concern
