"""Shared fixtures for SDK unit tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml


@pytest.fixture
def fixture_data_dir(tmp_path: Path) -> Path:
    """Create a minimal ``data/`` directory tree with spec/ui/i18n files.

    Models in production resolve `data_dir` relative to their class file.
    Unit tests use a tmp_path override (``Model.data_dir_override``) to point
    here.
    """
    data_dir = tmp_path / "data"
    (data_dir / "i18n").mkdir(parents=True)
    spec: dict[str, Any] = {
        "name": "fixture-model",
        "version": "1.0.0",
        "protocolVersion": "1.1.0",
        "kind": "valuation",
        "engines": {"apilize-protocol": "^1.0"},
        "inputSchema": {
            "type": "object",
            "required": ["x"],
            "properties": {"x": {"type": "integer"}},
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {"y": {"type": "integer"}},
        },
        "supportedLocales": ["en"],
        "supportedExportFormats": ["json"],
    }
    (data_dir / "spec.yaml").write_text(yaml.safe_dump(spec))
    ui = {"groups": [{"key": "main", "label": "Main", "fields": [".x"]}]}
    (data_dir / "ui.yaml").write_text(yaml.safe_dump(ui))
    (data_dir / "i18n" / "en.yaml").write_text(
        yaml.safe_dump({"locale": "en", "strings": {"hello": "Hello"}})
    )
    return data_dir
