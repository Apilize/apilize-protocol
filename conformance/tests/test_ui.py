"""Conformance tests for the `ui` command."""

from __future__ import annotations

from .schemas import assert_valid


def test_ui_returns_valid_response(run_command) -> None:
    """
    GIVEN a compliant container
    WHEN the `ui` command is invoked
    THEN STDOUT contains a JSON object validating against ui.schema.json
      AND the process exits with code 0
    """
    result = run_command({"type": "ui"})
    assert result.exit_code == 0
    assert_valid("ui.schema.json", result.last_stdout())


def test_ui_groups_reference_only_real_input_paths(run_command) -> None:
    """
    GIVEN a compliant container
    WHEN both `spec` and `ui` are invoked
    THEN every field path referenced under `groups[*].fields` corresponds to a
      property declared somewhere in spec.inputSchema (using dot-prefix matching
      to handle nested groups).
    """
    spec_response = run_command({"type": "spec"}).last_stdout()
    ui_response = run_command({"type": "ui"}).last_stdout()

    declared_paths = _collect_property_paths(spec_response["inputSchema"])
    referenced_paths: set[str] = set()
    for group in ui_response["groups"]:
        referenced_paths.update(group.get("fields", []))

    for ref in referenced_paths:
        assert any(ref == p or p.startswith(ref + ".") or ref.startswith(p + ".") for p in declared_paths), (
            f"UI field reference {ref!r} does not match any path in inputSchema"
        )


def _collect_property_paths(schema: dict, prefix: str = "") -> set[str]:
    """Walk a JSON Schema collecting dot-paths of declared properties."""
    paths: set[str] = set()
    if not isinstance(schema, dict):
        return paths
    if schema.get("type") == "object" and "properties" in schema:
        for key, sub in schema["properties"].items():
            full = f"{prefix}.{key}" if prefix else key
            paths.add(full)
            paths.update(_collect_property_paths(sub, full))
    elif schema.get("type") == "array" and "items" in schema:
        paths.update(_collect_property_paths(schema["items"], prefix))
    return paths
