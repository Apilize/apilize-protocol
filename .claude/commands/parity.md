---
description: Validate numerical parity between Apilize-protocol model implementations and their legacy counterparts
allowed-tools: Bash, Read
---

Run the cross-model parity check from the protocol repo's perspective. Each model repo (`apilize-model-{dcf,ewv,acquimod}`) ships its own `parity.md` for in-repo runs; this version validates that the protocol-mandated parity tolerances hold across the model registry.

## Procedure

1. **Locate the parity harness.** Convention: `${CLAUDE_PROJECT_DIR}/conformance/parity/` runs cross-model parity scenarios. Verify presence:

   ```bash
   test -d "${CLAUDE_PROJECT_DIR}/conformance/parity" \
     || { echo "parity: harness not found at ${CLAUDE_PROJECT_DIR}/conformance/parity" >&2; exit 1; }
   ```

2. **Run.** Default invocation:

   ```bash
   cd "${CLAUDE_PROJECT_DIR}/conformance/parity"
   pytest -v --tb=short
   ```

   Tolerances and golden datasets are owned by the harness, not by this command. The exit code propagates to the caller.

3. **Report.** Summary of scenarios run, scenarios failing, tolerance bands.

## Guardrails

- Never edit golden datasets from this command; that requires explicit human review.
- Never modify model containers from this command.
- A failing parity run aborts the release when invoked as a gate — that is the intended safety property.
