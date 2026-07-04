"""Yahoo Finance connector — OHLCV history and global macro proxies.

Used for:
* price history of the equity universe (Nifty 100 / Midcap 150 / Smallcap 250),
* global macro proxies that have no free Indian feed — US 10Y yield, the US
  Dollar Index (DXY) and crude oil — used as ``external`` LEI inputs (BRD §7).

All public functions route through :func:`registry.cached_fetch` (retry + parquet
cache + ingestion-log audit) and return tidy long-format DataFrames.
"""
from __future__ import annotations

import pandas as pd

from genie.ingestion.registry import cached_fetch

# Friendly name -> Yahoo ticker for the global macro proxies we track.
GLOBAL_PROXIES: dict[str, str] = {
    "us_10y": "^TNX",      # CBOE 10-Year Treasury yield (x10, i.e. 42.0 == 4.20%)
    "dxy": "DX-Y.NYB",     # US Dollar Index
    "crude": "CL=F",       # WTI crude oil front-month future
    "brent": "BZ=F",       # Brent crude oil front-month future
    "gold": "GC=F",        # Gold front-month future
    "vix": "^VIX",         # CBOE volatility index
}


def _import_yfinance():
    """Lazy import so the package imports even before deps are installed."""
    try:
        import yfinance as yf  # noqa: F401

        return yf
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            "yfinance is not installed/importable. Install it (`pip install yfinance`) "
            "to fetch price history and global macro proxies."
        ) from exc


def _tidy_history(raw: "pd.DataFrame", symbol: str) -> pd.DataFrame:
    """Normalise a yfinance OHLCV frame to long tidy rows for one symbol."""
    if raw is None or raw.empty:
        return pd.DataFrame(
            columns=["date", "symbol", "open", "high", "low", "close", "volume"]
        )
    df = raw.reset_index()
    # yfinance may name the index 'Date' or 'Datetime' depending on interval.
    date_col = "Date" if "Date" in df.columns else ("Datetime" if "Datetime" in df.columns else df.columns[0])
    rename = {
        date_col: "date",
        "Open": "open",
        "High": "high",
        "Low": "low",
        "Close": "close",
        "Adj Close": "adj_close",
        "Volume": "volume",
    }
    df = df.rename(columns={k: v for k, v in rename.items() if k in df.columns})
    df["symbol"] = symbol
    df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None)
    keep = ["date", "symbol", "open", "high", "low", "close", "adj_close", "volume"]
    return df[[c for c in keep if c in df.columns]]


def _raw_ohlcv(symbols: list[str], period: str, interval: str, auto_adjust: bool) -> pd.DataFrame:
    """Download OHLCV for one or more symbols and stack into long format."""
    yf = _import_yfinance()
    frames: list[pd.DataFrame] = []
    for sym in symbols:
        try:
            ticker = yf.Ticker(sym)
            hist = ticker.history(period=period, interval=interval, auto_adjust=auto_adjust)
            frames.append(_tidy_history(hist, sym))
        except Exception as exc:  # noqa: BLE001 - one bad symbol shouldn't kill the batch
            # Emit an empty placeholder so the symbol is visibly absent, not silent.
            placeholder = _tidy_history(None, sym)
            placeholder.attrs["error"] = f"{type(exc).__name__}: {exc}"
            frames.append(placeholder)
    if not frames:
        return pd.DataFrame(columns=["date", "symbol", "open", "high", "low", "close", "volume"])
    return pd.concat(frames, ignore_index=True)


def fetch_ohlcv(
    symbols: str | list[str],
    *,
    period: str = "5y",
    interval: str = "1d",
    auto_adjust: bool = True,
    yahoo_suffix: str | None = ".NS",
    refresh: bool = False,
) -> pd.DataFrame:
    """Fetch OHLCV price history for one or more symbols.

    Args:
        symbols: A single symbol or list of symbols. NSE equity symbols are
            suffixed with ``yahoo_suffix`` (``.NS``) automatically unless they
            already contain a ``.`` or ``^`` / ``=`` (i.e. already Yahoo-native).
        period: yfinance period string (e.g. ``"1y"``, ``"5y"``, ``"max"``).
        interval: yfinance interval (e.g. ``"1d"``, ``"1wk"``, ``"1mo"``).
        auto_adjust: Adjust OHLC for splits/dividends.
        yahoo_suffix: Exchange suffix applied to bare equity symbols; pass
            ``None`` to disable (e.g. when already passing Yahoo tickers).
        refresh: Force a fresh pull, ignoring today's cache.

    Returns:
        Tidy long ``DataFrame[date, symbol, open, high, low, close, (adj_close),
        volume]`` — one row per (symbol, date). ``symbol`` is the *input* symbol,
        not the suffixed Yahoo ticker.
    """
    if isinstance(symbols, str):
        symbols = [symbols]
    symbols = [s.strip().upper() for s in symbols if s and s.strip()]

    # Map input symbol -> Yahoo ticker, preserving the original for the output.
    def _yahoo(sym: str) -> str:
        if yahoo_suffix and not any(ch in sym for ch in (".", "^", "=")):
            return f"{sym}{yahoo_suffix}"
        return sym

    yahoo_map = {sym: _yahoo(sym) for sym in symbols}

    def _fetch() -> pd.DataFrame:
        df = _raw_ohlcv(list(yahoo_map.values()), period, interval, auto_adjust)
        if df.empty:
            return df
        # Re-map Yahoo tickers back to the caller's input symbols.
        inverse = {v: k for k, v in yahoo_map.items()}
        df["symbol"] = df["symbol"].map(lambda y: inverse.get(y, y))
        return df

    return cached_fetch(
        "yfinance",
        _fetch,
        params={
            "endpoint": "ohlcv",
            "symbols": sorted(symbols),
            "period": period,
            "interval": interval,
            "auto_adjust": auto_adjust,
        },
        refresh=refresh,
    )


def fetch_global_proxies(
    proxies: list[str] | None = None,
    *,
    period: str = "5y",
    interval: str = "1d",
    refresh: bool = False,
) -> pd.DataFrame:
    """Fetch global macro proxies (US 10Y, DXY, crude, ...) as tidy long data.

    Args:
        proxies: Subset of :data:`GLOBAL_PROXIES` keys to fetch; ``None`` fetches
            the core trio (``us_10y``, ``dxy``, ``crude``).
        period: yfinance period string.
        interval: yfinance interval.
        refresh: Force a fresh pull, ignoring today's cache.

    Returns:
        Tidy long ``DataFrame[date, name, ticker, close]`` — one row per
        (proxy, date), where ``name`` is the friendly key (e.g. ``"us_10y"``).

    Raises:
        KeyError: if an unknown proxy key is requested.
    """
    keys = proxies or ["us_10y", "dxy", "crude"]
    unknown = [k for k in keys if k not in GLOBAL_PROXIES]
    if unknown:
        raise KeyError(f"Unknown global proxy keys: {unknown}. Known: {sorted(GLOBAL_PROXIES)}")

    tickers = {k: GLOBAL_PROXIES[k] for k in keys}

    def _fetch() -> pd.DataFrame:
        raw = _raw_ohlcv(list(tickers.values()), period, interval, auto_adjust=False)
        if raw.empty:
            return pd.DataFrame(columns=["date", "name", "ticker", "close"])
        inverse = {v: k for k, v in tickers.items()}
        out = raw[["date", "symbol", "close"]].copy()
        out = out.rename(columns={"symbol": "ticker"})
        out["name"] = out["ticker"].map(lambda t: inverse.get(t, t))
        return out[["date", "name", "ticker", "close"]]

    return cached_fetch(
        "yfinance",
        _fetch,
        params={"endpoint": "global_proxies", "proxies": sorted(keys),
                "period": period, "interval": interval},
        refresh=refresh,
    )


__all__ = ["GLOBAL_PROXIES", "fetch_ohlcv", "fetch_global_proxies"]
