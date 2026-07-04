"""Shared return / factor helpers for Module B.

Pure-pandas/numpy utilities reused by sector_rotation, ranking, correlation and
analytics. Keeping them here avoids duplicating return math and keeps each
stage focused on its scoring logic.

Price input convention: a tidy *wide* price frame indexed by date, one column
per symbol (close prices). All helpers tolerate missing data via pandas NaN
handling.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

#: Trading periods per year for daily and weekly bars (annualization factors).
TRADING_DAYS_PER_YEAR = 252
TRADING_WEEKS_PER_YEAR = 52


def daily_returns(prices: pd.DataFrame) -> pd.DataFrame:
    """Simple period-over-period returns from a wide price frame."""
    return prices.sort_index().pct_change().dropna(how="all")


def weekly_returns(prices: pd.DataFrame) -> pd.DataFrame:
    """Weekly (W-FRI) returns from a wide daily price frame (prompt Step 3)."""
    weekly_px = prices.sort_index().resample("W-FRI").last()
    return weekly_px.pct_change().dropna(how="all")


def momentum(prices: pd.DataFrame, lookback: int) -> pd.Series:
    """Trailing total return over ``lookback`` periods, per column.

    Args:
        prices: Wide price frame.
        lookback: Number of trailing periods (e.g. 126 ~ 6 months daily).

    Returns:
        Series indexed by symbol; NaN where insufficient history.
    """
    px = prices.sort_index()
    if len(px) <= lookback:
        return pd.Series(np.nan, index=px.columns, dtype=float)
    return px.iloc[-1] / px.iloc[-1 - lookback] - 1.0


def relative_strength(prices: pd.DataFrame, benchmark: pd.Series, lookback: int) -> pd.Series:
    """Excess trailing return of each column over a ``benchmark`` series.

    Relative strength = asset momentum - benchmark momentum over ``lookback``.
    """
    asset_mom = momentum(prices, lookback)
    bench_mom = momentum(benchmark.to_frame("__bench__"), lookback).iloc[0]
    return asset_mom - bench_mom


def annualized_volatility(returns: pd.DataFrame, periods_per_year: int) -> pd.Series:
    """Annualized volatility per column from a returns frame."""
    return returns.std(ddof=1) * np.sqrt(periods_per_year)


def volume_trend(volume: pd.DataFrame, short: int, long: int) -> pd.Series:
    """Short/long average-volume ratio minus 1 (>0 means rising volume)."""
    vol = volume.sort_index()
    short_avg = vol.tail(short).mean()
    long_avg = vol.tail(long).mean()
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = short_avg / long_avg.replace(0.0, np.nan)
    return ratio - 1.0


def zscore(series: pd.Series) -> pd.Series:
    """Cross-sectional z-score; constant input -> all zeros (no div-by-zero)."""
    clean = series.astype(float)
    std = clean.std(ddof=0)
    if std == 0 or np.isnan(std):
        return pd.Series(0.0, index=clean.index)
    return (clean - clean.mean()) / std


def minmax_scale(series: pd.Series) -> pd.Series:
    """Scale to [0, 1]; degenerate range -> 0.5 everywhere."""
    clean = series.astype(float)
    lo, hi = clean.min(), clean.max()
    if hi == lo or np.isnan(hi) or np.isnan(lo):
        return pd.Series(0.5, index=clean.index)
    return (clean - lo) / (hi - lo)


def synthetic_prices(
    symbols: list[str],
    periods: int = 400,
    seed: int = 7,
    start: str = "2024-01-01",
    annual_drift: float = 0.10,
    annual_vol: float = 0.20,
) -> pd.DataFrame:
    """Deterministic geometric-Brownian-motion price panel for self-tests."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(start=start, periods=periods)
    dt = 1.0 / TRADING_DAYS_PER_YEAR
    mu = annual_drift
    sigma = annual_vol
    out: dict[str, np.ndarray] = {}
    # A shared market factor induces realistic cross-sectional correlation.
    market = rng.normal(mu * dt, sigma * np.sqrt(dt), size=periods)
    for j, sym in enumerate(symbols):
        idio = rng.normal(0.0, sigma * 0.5 * np.sqrt(dt), size=periods)
        beta = 0.6 + 0.4 * ((j % 5) / 4.0)
        rets = beta * market + idio
        prices = 100.0 * np.exp(np.cumsum(rets))
        out[sym] = prices
    return pd.DataFrame(out, index=dates)


def _self_test() -> None:
    px = synthetic_prices(["A", "B", "C"], periods=300)
    assert px.shape == (300, 3)
    dr = daily_returns(px)
    wr = weekly_returns(px)
    assert not dr.empty and not wr.empty
    mom = momentum(px, lookback=126)
    assert mom.notna().all()
    bench = px.mean(axis=1)
    rs = relative_strength(px, bench, lookback=126)
    assert rs.notna().all()
    z = zscore(mom)
    assert abs(z.mean()) < 1e-9
    mm = minmax_scale(mom)
    assert mm.min() >= 0.0 and mm.max() <= 1.0
    # constant series guards
    assert (zscore(pd.Series([5.0, 5.0, 5.0])) == 0.0).all()
    assert (minmax_scale(pd.Series([5.0, 5.0])) == 0.5).all()
    print("metrics._self_test OK")


if __name__ == "__main__":
    _self_test()
