"""NSE India connector — index constituents and option chain (via ``nsepython``).

NSE has no official public API and frequently changes payload layout / anti-bot
behaviour (BRD §7 risk). This module therefore:

* isolates all ``nsepython`` calls behind small functions,
* validates the shape of every response and raises a clear, actionable error if
  the layout has drifted, and
* returns tidy ``pandas`` DataFrames so downstream code never sees raw NSE JSON.

Public functions route through :func:`registry.cached_fetch` so results are
retried, cached to parquet for the day, and audited in ``ingestion_log``.

Index names accepted by :func:`fetch_index_constituents` (aliases resolved):
    "NIFTY 100", "NIFTY MIDCAP 150", "NIFTY SMALLCAP 250"  (and common shorthands).
"""
from __future__ import annotations

from typing import Any

import pandas as pd

from genie.ingestion.registry import cached_fetch

# Canonical NSE index names keyed by user-friendly aliases.
_INDEX_ALIASES: dict[str, str] = {
    "nifty100": "NIFTY 100",
    "nifty 100": "NIFTY 100",
    "nifty_100": "NIFTY 100",
    "midcap150": "NIFTY MIDCAP 150",
    "nifty midcap 150": "NIFTY MIDCAP 150",
    "nifty_midcap_150": "NIFTY MIDCAP 150",
    "smallcap250": "NIFTY SMALLCAP 250",
    "nifty smallcap 250": "NIFTY SMALLCAP 250",
    "nifty_smallcap_250": "NIFTY SMALLCAP 250",
}


class NSELayoutError(RuntimeError):
    """Raised when an NSE response is missing the fields we expect.

    Signals that NSE changed its payload layout (or returned an anti-bot / error
    page) so callers can fall back to Breeze/yfinance per the BRD resilience plan.
    """


def _resolve_index(name: str) -> str:
    """Map a user alias to NSE's canonical index name (pass-through if unknown)."""
    return _INDEX_ALIASES.get(name.strip().lower(), name.strip().upper())


def _import_nsepython():
    """Lazy import so the package imports even before deps are installed."""
    try:
        import nsepython  # noqa: F401

        return nsepython
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            "nsepython is not installed/importable. Install it (`pip install nsepython`) "
            "to fetch NSE constituents and option chains."
        ) from exc


# --------------------------------------------------------------------------- #
# Index constituents
# --------------------------------------------------------------------------- #
def _raw_index_constituents(index_name: str) -> pd.DataFrame:
    """Fetch raw constituents for one NSE index and tidy them.

    Returns DataFrame[date, symbol, name, last_price, weight, index].
    """
    nse = _import_nsepython()
    # nsepython exposes the equity-stock-indices endpoint under a couple of names
    # across versions; try the known ones and fail loudly if none exist.
    fetcher = (
        getattr(nse, "nse_get_index_quote", None)
        or getattr(nse, "nse_eq_get_index", None)
        or getattr(nse, "index_data", None)
    )
    if fetcher is None:
        # Fall back to the generic indices-constituents helper if present.
        fetcher = getattr(nse, "nse_get_index_list", None)

    payload: Any
    # Preferred path: the equities-by-index endpoint returns {"data": [...]}.
    get_index = getattr(nse, "nse_get_index_quote", None)
    if get_index is not None:
        payload = get_index(index_name)
    elif fetcher is not None:
        payload = fetcher(index_name)
    else:
        raise NSELayoutError(
            "nsepython exposes no recognised index-constituents function; "
            "the library API may have changed."
        )

    rows = _extract_rows(payload)
    if not rows:
        raise NSELayoutError(
            f"No constituent rows parsed for index '{index_name}'. "
            "NSE layout may have changed or the response was an anti-bot page."
        )

    today = pd.Timestamp.today().normalize()
    records = []
    for r in rows:
        sym = r.get("symbol") or r.get("Symbol")
        if not sym or str(sym).upper() in {"NIFTY 100", index_name.upper()}:
            continue  # skip the index summary row itself
        records.append(
            {
                "date": today,
                "symbol": str(sym).strip().upper(),
                "name": r.get("meta", {}).get("companyName")
                if isinstance(r.get("meta"), dict)
                else r.get("companyName") or r.get("name"),
                "last_price": _to_float(r.get("lastPrice") or r.get("last_price")),
                "weight": _to_float(r.get("weight") or r.get("indexWeight")),
                "index": index_name,
            }
        )
    if not records:
        raise NSELayoutError(f"Parsed 0 usable constituents for '{index_name}'.")
    return pd.DataFrame.from_records(records)


def _extract_rows(payload: Any) -> list[dict]:
    """Pull the list of constituent dicts out of various nsepython return shapes."""
    if payload is None:
        return []
    if isinstance(payload, pd.DataFrame):
        return payload.to_dict("records")
    if isinstance(payload, dict):
        for key in ("data", "constituents", "records"):
            val = payload.get(key)
            if isinstance(val, list):
                return val
        return []
    if isinstance(payload, list):
        return payload
    return []


def fetch_index_constituents(
    index_name: str,
    *,
    refresh: bool = False,
) -> pd.DataFrame:
    """Fetch the constituents of an NSE index as a tidy DataFrame.

    Args:
        index_name: Index name or alias, e.g. ``"NIFTY 100"``, ``"midcap150"``,
            ``"NIFTY SMALLCAP 250"``.
        refresh: Force a fresh pull, ignoring today's cache.

    Returns:
        ``DataFrame[date, symbol, name, last_price, weight, index]`` with one row
        per constituent.

    Raises:
        NSELayoutError: if the NSE payload shape is unrecognised / empty.
        RuntimeError: if ``nsepython`` is not importable.
    """
    canonical = _resolve_index(index_name)
    return cached_fetch(
        "nse",
        lambda: _raw_index_constituents(canonical),
        params={"endpoint": "index_constituents", "index": canonical},
        refresh=refresh,
    )


# --------------------------------------------------------------------------- #
# Option chain
# --------------------------------------------------------------------------- #
def _raw_option_chain(symbol: str, is_index: bool) -> pd.DataFrame:
    """Fetch and tidy an option chain for an index or equity underlying.

    Returns a long DataFrame with one row per (strike, option_type).
    """
    nse = _import_nsepython()
    if is_index:
        fn = getattr(nse, "nse_optionchain_scrapper", None) or getattr(
            nse, "option_chain", None
        )
    else:
        fn = getattr(nse, "nse_optionchain_scrapper", None) or getattr(
            nse, "option_chain", None
        )
    if fn is None:
        raise NSELayoutError("nsepython exposes no option-chain function.")

    payload = fn(symbol)
    records = _parse_option_chain(payload, symbol)
    if not records:
        raise NSELayoutError(
            f"No option-chain rows parsed for '{symbol}'. NSE layout may have changed."
        )
    return pd.DataFrame.from_records(records)


def _parse_option_chain(payload: Any, symbol: str) -> list[dict]:
    """Flatten NSE option-chain JSON into long (strike, type) records."""
    if not isinstance(payload, dict):
        return []
    records_root = payload.get("records") or {}
    data = records_root.get("data") if isinstance(records_root, dict) else None
    if not isinstance(data, list):
        return []

    today = pd.Timestamp.today().normalize()
    out: list[dict] = []
    underlying = (
        records_root.get("underlyingValue") if isinstance(records_root, dict) else None
    )
    for row in data:
        if not isinstance(row, dict):
            continue
        strike = _to_float(row.get("strikePrice"))
        expiry = row.get("expiryDate")
        for opt_type, key in (("CE", "CE"), ("PE", "PE")):
            leg = row.get(key)
            if not isinstance(leg, dict):
                continue
            out.append(
                {
                    "date": today,
                    "symbol": symbol.upper(),
                    "expiry": expiry,
                    "strike": strike,
                    "option_type": opt_type,
                    "underlying": _to_float(underlying),
                    "last_price": _to_float(leg.get("lastPrice")),
                    "oi": _to_float(leg.get("openInterest")),
                    "chg_oi": _to_float(leg.get("changeinOpenInterest")),
                    "volume": _to_float(leg.get("totalTradedVolume")),
                    "iv": _to_float(leg.get("impliedVolatility")),
                    "bid": _to_float(leg.get("bidprice")),
                    "ask": _to_float(leg.get("askPrice")),
                }
            )
    return out


def fetch_option_chain(
    symbol: str,
    *,
    is_index: bool = True,
    refresh: bool = False,
) -> pd.DataFrame:
    """Fetch a tidy long-format option chain for an underlying.

    Args:
        symbol: Underlying symbol, e.g. ``"NIFTY"``, ``"BANKNIFTY"`` (index) or
            ``"RELIANCE"`` (equity).
        is_index: Whether ``symbol`` is an index (vs an equity). Passed through to
            the appropriate nsepython scraper.
        refresh: Force a fresh pull, ignoring today's cache.

    Returns:
        ``DataFrame[date, symbol, expiry, strike, option_type, underlying,
        last_price, oi, chg_oi, volume, iv, bid, ask]`` — one row per
        (strike, option_type).

    Raises:
        NSELayoutError: if the NSE payload shape is unrecognised / empty.
        RuntimeError: if ``nsepython`` is not importable.
    """
    sym = symbol.strip().upper()
    return cached_fetch(
        "nse",
        lambda: _raw_option_chain(sym, is_index),
        params={"endpoint": "option_chain", "symbol": sym, "is_index": is_index},
        refresh=refresh,
    )


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _to_float(value: Any) -> float | None:
    """Coerce NSE's mixed string/number fields to float; ``None`` on failure."""
    if value is None or value == "" or value == "-":
        return None
    try:
        return float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return None


__all__ = [
    "NSELayoutError",
    "fetch_index_constituents",
    "fetch_option_chain",
]
