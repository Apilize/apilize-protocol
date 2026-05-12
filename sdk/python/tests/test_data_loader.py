"""Unit tests for YAML data loaders."""

from __future__ import annotations

from pathlib import Path

import pytest

from apilize_protocol.data_loader import load_i18n, load_spec, load_ui
from apilize_protocol.exceptions import UnsupportedLocaleError


def test_load_spec_returns_yaml_contents(fixture_data_dir: Path) -> None:
    """
    GIVEN a data/ directory with a populated spec.yaml
    WHEN load_spec() is called
    THEN it returns the parsed spec dict
    """
    spec = load_spec(fixture_data_dir)
    assert spec["name"] == "fixture-model"
    assert spec["protocolVersion"] == "1.1.0"


def test_load_ui_returns_yaml_contents(fixture_data_dir: Path) -> None:
    """
    GIVEN a data/ directory with a populated ui.yaml
    WHEN load_ui() is called
    THEN it returns the parsed ui dict with groups
    """
    ui = load_ui(fixture_data_dir)
    assert ui["groups"][0]["key"] == "main"


def test_load_i18n_returns_locale_contents(fixture_data_dir: Path) -> None:
    """
    GIVEN a data/i18n/en.yaml file
    WHEN load_i18n(data_dir, 'en') is called
    THEN it returns the parsed i18n dict
    """
    i18n = load_i18n(fixture_data_dir, "en")
    assert i18n["locale"] == "en"
    assert i18n["strings"]["hello"] == "Hello"


def test_load_i18n_unsupported_locale_raises(fixture_data_dir: Path) -> None:
    """
    GIVEN a data/i18n/ directory without fr.yaml
    WHEN load_i18n(data_dir, 'fr') is called
    THEN UnsupportedLocaleError is raised with locale='fr'
    """
    with pytest.raises(UnsupportedLocaleError) as exc_info:
        load_i18n(fixture_data_dir, "fr")
    assert exc_info.value.locale == "fr"
    assert exc_info.value.code == "UNSUPPORTED_LOCALE"
    assert exc_info.value.details == {"locale": "fr"}
