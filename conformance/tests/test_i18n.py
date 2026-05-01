"""Conformance tests for the `i18n` command."""

from __future__ import annotations

import pytest

from .schemas import assert_valid


@pytest.mark.parametrize("locale", ["en", "de"])
def test_i18n_returns_valid_response_for_supported_locale(session, locale: str) -> None:
    """
    GIVEN a compliant container in an active session
    WHEN the `i18n` command is sent with a supported locale
    THEN STDOUT contains a JSON object validating against i18n.schema.json
      AND the response's `locale` field equals the requested locale
    """
    response = session.send({"type": "i18n", "locale": locale}).response
    assert_valid("i18n.schema.json", response)
    assert response["locale"] == locale


def test_i18n_key_sets_match_across_supported_locales(session) -> None:
    """
    GIVEN a compliant container declaring at least two locales
    WHEN i18n is sent for each on the same session
    THEN the set of keys in `strings` is identical across locales (no missing
      translations on either side)
    """
    en = session.send({"type": "i18n", "locale": "en"}).response["strings"]
    de = session.send({"type": "i18n", "locale": "de"}).response["strings"]
    assert set(en.keys()) == set(de.keys())


def test_i18n_unsupported_locale_returns_per_message_error(session) -> None:
    """
    GIVEN a compliant container in an active session that does not declare French
    WHEN the `i18n` command is sent with locale `fr`
    THEN the response is a per-message error envelope with type:"error",
      code:"UNSUPPORTED_LOCALE", and details.locale:"fr"
      AND the response payload (sans the type discriminator) validates against error.schema.json
      AND the container does NOT exit; a subsequent valid command is processed
    """
    response = session.send({"type": "i18n", "locale": "fr"}).response
    assert response.get("type") == "error", f"expected type:error, got {response!r}"
    assert response["code"] == "UNSUPPORTED_LOCALE"
    assert response.get("details", {}).get("locale") == "fr"
    assert_valid("error.schema.json", _strip_type(response))

    # Session continues — a follow-up command must succeed.
    follow_up = session.send({"type": "i18n", "locale": "en"}).response
    assert follow_up["locale"] == "en"


def _strip_type(response: dict) -> dict:
    """Drop the type:"error" discriminator before validating against error.schema.json.

    error.schema.json itself does not declare `type` (it predates the
    discriminator). We strip it for schema validation but assert it
    separately so both contracts are checked.
    """
    return {k: v for k, v in response.items() if k != "type"}
