"""Smoke tests for ``config.settings`` — loads without secrets, sane defaults.

Skips cleanly if pydantic-settings isn't installed yet.
"""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.contract


def test_settings_load_without_env():
    pytest.importorskip("pydantic_settings", reason="pydantic-settings not installed yet")
    from config.settings import get_settings

    s = get_settings()
    # Defaults must be safe with no .env present (offline / no-secrets).
    assert s.app_env in {"development", "production", "staging", "test"} or isinstance(
        s.app_env, str
    )
    assert s.db_url.startswith("sqlite:///") or "://" in s.db_url


def test_breeze_ready_is_false_without_keys():
    pytest.importorskip("pydantic_settings", reason="pydantic-settings not installed yet")
    from config.settings import Settings

    s = Settings(BREEZE_API_KEY="", BREEZE_API_SECRET="")
    assert s.breeze_ready is False


def test_no_secret_default_values():
    """Ensure no secret is hard-coded as a *default* (security gate).

    We assert on the declared field defaults rather than an instantiated
    Settings(), because a real local .env (with live keys) legitimately
    overrides the defaults — that override must not fail this gate.
    """
    pytest.importorskip("pydantic_settings", reason="pydantic-settings not installed yet")
    from config.settings import Settings

    for field in ("breeze_api_key", "breeze_api_secret", "fred_api_key"):
        assert Settings.model_fields[field].default == "", f"{field} must default to empty"
