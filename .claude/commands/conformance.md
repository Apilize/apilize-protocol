---
description: Run Apilize Protocol conformance tests against the local container or the configured model targets
allowed-tools: Bash, Read
---

Run the Apilize Protocol conformance suite. Invoked as a release gate from `/dd:ship:release` (declared in `.drydock/config.yaml` `release.gates`); also runnable interactively for ad-hoc verification.

## Procedure

1. **Locate the conformance harness.** The runner lives at `${CLAUDE_PROJECT_DIR}/conformance/` per Apilize Protocol layout. Verify the directory exists:

   ```bash
   test -d "${CLAUDE_PROJECT_DIR}/conformance" \
     || { echo "conformance: harness not found at ${CLAUDE_PROJECT_DIR}/conformance" >&2; exit 1; }
   ```

2. **Run the suite.** Default invocation:

   ```bash
   cd "${CLAUDE_PROJECT_DIR}/conformance"
   pytest -v --tb=short
   ```

   Adjust as the harness evolves (add `--target=<model>` etc.). The exit code propagates: zero = pass, non-zero = fail. As a release gate this means a failing conformance run aborts the release before tagging.

3. **Report.** Summary line of pass/fail/total cases. On failure, list the failing test ids only (full output is already on stderr).

## Guardrails

- Never push test artifacts beyond the local directory.
- Never bypass a failing conformance run when invoked as a gate.
- Network-dependent tests must declare their dependencies; offline environments should still be able to run the local suite.
