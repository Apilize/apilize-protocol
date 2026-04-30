## 1. Update protocol manifest

- [x] 1.1 Rewrite the `transport` section of `spec/v1/protocol.yaml` to describe session-based JSONL transport, EOF-graceful and SIGTERM-forcible shutdown, and request-response pairing
- [x] 1.2 Update the `exitCodes` section of `spec/v1/protocol.yaml` so codes 0/2/3 describe session-lifecycle (clean / fatal-runtime / fatal-session-init); remove or reword code 1 since per-validation outcomes no longer surface as exit codes
- [x] 1.3 Add a normative subsection in `spec/v1/protocol.yaml` clarifying per-message error reporting: errors flow on STDOUT as the command's response and carry `type: "error"` for catastrophic per-message conditions; STDERR is reserved for session-fatal diagnostics
- [x] 1.4 Update `spec/v1/commands/{spec,ui,i18n,validate,run,export}.yaml` exit-code tables and notes to match the new semantics (per-message errors no longer set process exit codes)
- [x] 1.5 Add a single example session transcript in `spec/v1/protocol.yaml` (`example_session` block) showing two messages on STDIN with their responses on STDOUT and a clean EOF exit

## 2. Schema touchpoints

- [x] 2.1 Confirm `spec/v1/schemas/error.schema.json` is unchanged — verified, `type` is unconstrained so the new discriminator doesn't require schema modification
- [x] 2.2 Cross-check `spec/v1/schemas/message.schema.json` — verified, description is framing-neutral ("STDIN command message sent by the platform to the model container")
- [x] 2.3 No new schema files are added in this change

## 3. Documentation

- [x] 3.1 No top-level `README.md` exists yet — N/A
- [x] 3.2 New `docs/transport.md` walks through the session lifecycle with framing, errors, shutdown, exit codes, and a request-response sequence diagram

## 4. Verification

- [x] 4.1 `openspec validate update-transport-to-session-mode --type change --strict` — passes
- [x] 4.2 Re-read `spec/v1/protocol.yaml` end-to-end — no residual "single message"/one-shot phrasing (grep `single message|one.shot|exits with code 1` returns empty)
- [x] 4.3 Per-command files no longer carry exitCodes tables; each has `perMessageErrors` and a notes pointer to `protocol.yaml` for session-level codes

## 5. Out of scope (explicit, for reviewer reference)

- [ ] 5.1 (Not done in this change) `examples/dcf-example/model/__main__.py` is NOT migrated here — the migration is a separate change on the rebased `feature/dcf-example-and-conformance` branch after this lands
- [ ] 5.2 (Not done in this change) `conformance/tests/` is NOT migrated here — same plan
- [ ] 5.3 (Not done in this change) `apilize-platform` orchestrator changes — platform repo is empty, separate concern
