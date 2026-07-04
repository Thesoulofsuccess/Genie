"""Breeze (ICICI Direct) connector + daily session management.

Breeze session_tokens expire every trading day. The flow:
  1. User opens `login_url`, logs in, and is redirected to
     {redirect_url}?apisession=XXXXXX  -> copy that apisession value.
  2. Call `connect(session_token=XXXXXX)` (or set BREEZE_SESSION_TOKEN in .env).
  3. The token is cached to data/.breeze.session so same-day restarts reuse it.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from config.settings import DATA_DIR, get_settings  # noqa: E402

_SESSION_CACHE = DATA_DIR / ".breeze.session"


def _load_cached_token() -> str | None:
    if not _SESSION_CACHE.exists():
        return None
    try:
        blob = json.loads(_SESSION_CACHE.read_text())
    except (json.JSONDecodeError, OSError):
        return None
    if blob.get("date") == date.today().isoformat():
        return blob.get("token")
    return None  # stale — needs regeneration


def _cache_token(token: str) -> None:
    _SESSION_CACHE.write_text(json.dumps({"date": date.today().isoformat(), "token": token}))


def get_login_url() -> str:
    """URL the user opens to obtain today's apisession token."""
    return get_settings().breeze_login_url


def connect(session_token: str | None = None):
    """Return an authenticated BreezeConnect client.

    Token resolution order: explicit arg -> today's cache -> .env value.
    Raises RuntimeError with the login URL if no valid token is available.
    """
    settings = get_settings()
    if not settings.breeze_ready:
        raise RuntimeError("BREEZE_API_KEY / BREEZE_API_SECRET missing in .env")

    token = session_token or _load_cached_token() or settings.breeze_session_token or None
    if not token:
        raise RuntimeError(
            "No valid Breeze session token for today. Open this URL, log in, "
            f"copy the `apisession` value from the redirect, then retry:\n{get_login_url()}"
        )

    from breeze_connect import BreezeConnect  # imported lazily so scaffold runs without the dep

    breeze = BreezeConnect(api_key=settings.breeze_api_key)
    breeze.generate_session(api_secret=settings.breeze_api_secret, session_token=token)
    _cache_token(token)
    return breeze
