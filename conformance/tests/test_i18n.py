"""Conformance tests for the `i18n` command."""

from __future__ import annotations

import pytest

from .schemas import assert_valid


@pytest.mark.parametrize("locale", ["en", "de"])
def test_i18n_returns_valid_response_for_supported_locale(run_command, locale: str) -> None:
    """
    GIVEN a compliant container
    WHEN the `i18n` command is invoked with a supported locale
    THEN STDOUT contains a JSON object validating against i18n.schema.json
      AND the response's `locale` field equals the requested locale
      AND the process exits with code 0
    """
    result = run_command({"type": "i18n", "locale": locale})
    assert result.exit_code == 0
    response = result.last_stdout()
    assert_valid("i18n.schema.json", response)
    assert response["locale"] == locale


def test_i18n_key_sets_match_across_supported_locales(run_command) -> None:
    """
    GIVEN a compliant container declaring at least two locales
    WHEN i18n is invoked for each
    THEN the set of keys in `strings` is identical across locales (no missing
      translations on either side)
    """
    en = run_command({"type": "i18n", "locale": "en"}).last_stdout()["strings"]
    de = run_command({"type": "i18n", "locale": "de"}).last_stdout()["strings"]
    assert set(en.keys()) == set(de.keys())


def test_i18n_unsupported_locale_exits_three(run_command) -> None:
    """
    GIVEN a compliant container that does not declare French
    WHEN the `i18n` command is invoked with locale `fr`
    THEN the process exits with code 3
      AND STDERR contains a structured error validating against error.schema.json
    """
    import json

    result = run_command({"type": "i18n", "locale": "fr"})
    assert result.exit_code == 3
    err = json.loads(result.stderr.strip().splitlines()[-1])
    assert_valid("error.schema.json", err)
