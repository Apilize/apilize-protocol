"""YAML loaders for the model's ``data/`` directory.

A conformant model ships three classes of data files: ``spec.yaml`` (the
spec-response payload), ``ui.yaml`` (the UI-response payload), and
``i18n/<locale>.yaml`` (per-locale strings). These loaders are wrapped in
``functools.lru_cache`` so repeat reads in the same session don't hit disk.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from apilize_protocol.exceptions import UnsupportedLocaleError


@lru_cache(maxsize=8)
def load_spec(data_dir: Path) -> dict[str, Any]:
    """Load ``<data_dir>/spec.yaml`` and return its parsed contents."""
    return _load_yaml(Path(data_dir) / "spec.yaml")


@lru_cache(maxsize=8)
def load_ui(data_dir: Path) -> dict[str, Any]:
    """Load ``<data_dir>/ui.yaml`` and return its parsed contents."""
    return _load_yaml(Path(data_dir) / "ui.yaml")


@lru_cache(maxsize=64)
def load_i18n(data_dir: Path, locale: str) -> dict[str, Any]:
    """Load ``<data_dir>/i18n/<locale>.yaml``.

    :raises UnsupportedLocaleError: if the file does not exist.
    """
    path = Path(data_dir) / "i18n" / f"{locale}.yaml"
    if not path.is_file():
        raise UnsupportedLocaleError(locale=locale)
    return _load_yaml(path)


def _load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fp:
        data = yaml.safe_load(fp)
    if not isinstance(data, dict):
        raise ValueError(f"expected mapping at top level of {path}, got {type(data).__name__}")
    return data
