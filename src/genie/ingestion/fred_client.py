"""FRED (St. Louis Fed) connector — global macro series via ``fredapi``.

Requires a free FRED API key in ``.env`` (``FRED_API_KEY``), read through
``config.settings.get_settings()`` — never from the environment directly.

If no key is configured the connector **degrades gracefully**: public functions
return an empty, correctly-typed DataFrame and the reason is surfaced via the
``df.attrs["degraded"]`` message (and the ingestion log), so the LEI pipeline can
proceed on yfinance-only global proxies (ERD §Open items 3).

All fetches route through :func:`registry.cached_fetch` (retry + cache + audit).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from config.settings import get_settings  # noqa: E402

from genie.ingestion.registry import cached_fetch  # noqa: E402

# Convenience aliases: friendly name -> FRED series id (extend as needed).
FRED_SERIES: dict[str, str] = {
    "us_10y": "DGS10",          # 10-Year Treasury constant maturity rate
    "us_2y": "DGS2",            # 2-Year Treasury
    "dxy": "DTWEXBGS",          # Broad USD index
    "fed_funds": "FEDFUNDS",    # Effective federal funds rate
    "us_cpi": "CPIAUCSL",       # US CPI (all urban consumers)
    "vix": "VIXCLS",            # CBOE VIX
    "wti": "DCOILWTICO",        # WTI crude oil spot
    "term_spread": "T10Y2Y",    # 10Y-2Y term spread (recession proxy)
}

_EMPTY_COLUMNS = ["date", "series_id", "value"]


def _has_key() -> bool:
    return bool(get_settings().fred_api_key)


def _import_fredapi():
    """Lazy import so the package imports even before deps are installed."""
    try:
        from fredapi import Fred  # noqa: F401

        return Fred
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            "fredapi is not installed/importable. Install it (`pip install fredapi`) "
            "to fetch FRED series."
        ) from exc


def _degraded_frame(message: str) -> pd.DataFrame:
    """Return an empty, correctly-typed frame carrying a degradation note."""
    df = pd.DataFrame(columns=_EMPTY_COLUMNS)
    df.attrs["degraded"] = message
    return df


def _raw_series(series_id: str, start: str | None, end: str | None) -> pd.DataFrame:
    """Fetch one FRED series and tidy to ``DataFrame[date, series_id, value]``."""
    Fred = _import_fredapi()
    fred = Fred(api_key=get_settings().fred_api_key)
    series = fred.get_series(series_id, observation_start=start, observation_end=end)
    if series is None or len(series) == 0:
        return pd.DataFrame(columns=_EMPTY_COLUMNS)
    out = series.rename("value").reset_index()
    out.columns = ["date", "value"]
    out["date"] = pd.to_datetime(out["date"]).dt.tz_localize(None)
    out["series_id"] = series_id
    return out[["date", "series_id", "value"]]


def fetch_series(
    series_id: str,
    *,
    start: str | None = None,
    end: str | None = None,
    refresh: bool = False,
) -> pd.DataFrame:
    """Fetch a single FRED series by its FRED id (or a :data:`FRED_SERIES` alias).

    Args:
        series_id: FRED series id (e.g. ``"DGS10"``) or a friendly alias key from
            :data:`FRED_SERIES` (e.g. ``"us_10y"``).
        start: Optional ISO observation start date (``YYYY-MM-DD``).
        end: Optional ISO observation end date.
        refresh: Force a fresh pull, ignoring today's cache.

    Returns:
        Tidy ``DataFrame[date, series_id, value]``. If no FRED key is configured,
        returns an **empty** frame with a human-readable note in
        ``df.attrs["degraded"]`` rather than raising.
    """
    resolved = FRED_SERIES.get(series_id, series_id)

    if not _has_key():
        msg = (
            "FRED_API_KEY not set — skipping FRED fetch for "
            f"'{resolved}'. Add a free key to .env or rely on yfinance proxies."
        )
        # Still record the skip in the audit log via cached_fetch's success path.
        return cached_fetch(
            "fred",
            lambda: _degraded_frame(msg),
            params={"series_id": resolved, "start": start, "end": end, "degraded": True},
            refresh=refresh,
        )

    return cached_fetch(
        "fred",
        lambda: _raw_series(resolved, start, end),
        params={"series_id": resolved, "start": start, "end": end},
        refresh=refresh,
    )


def fetch_many(
    series: list[str],
    *,
    start: str | None = None,
    end: str | None = None,
    refresh: bool = False,
) -> pd.DataFrame:
    """Fetch several FRED series and stack into one tidy long DataFrame.

    Args:
        series: List of FRED ids or :data:`FRED_SERIES` aliases.
        start: Optional ISO observation start date.
        end: Optional ISO observation end date.
        refresh: Force a fresh pull, ignoring today's cache.

    Returns:
        Tidy long ``DataFrame[date, series_id, value]`` concatenated across all
        requested series. Degrades to empty (with an ``attrs`` note) if no key.
    """
    frames = [fetch_series(s, start=start, end=end, refresh=refresh) for s in series]
    non_empty = [f for f in frames if not f.empty]
    if not non_empty:
        note = next((f.attrs.get("degraded") for f in frames if f.attrs.get("degraded")), None)
        out = pd.DataFrame(columns=_EMPTY_COLUMNS)
        if note:
            out.attrs["degraded"] = note
        return out
    return pd.concat(non_empty, ignore_index=True)


__all__ = ["FRED_SERIES", "fetch_series", "fetch_many"]
