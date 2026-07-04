"""Pure-function transforms over tidy time-series — the numerical bedrock of Module A.

Every function takes a pandas ``Series`` indexed by date (or a ``DataFrame`` for
panel/breadth helpers) and returns a new object; nothing here touches the DB,
config, or global state, so it is trivially unit-testable with synthetic data.

Conventions
-----------
- A "tidy" indicator is a ``Series`` whose index is a ``DatetimeIndex`` and whose
  values are the raw observations. This matches the ingestion contract
  ``DataFrame[date, value]`` once you ``.set_index("date")["value"]``.
- Windows are expressed in *years* (z-score) or *months* (momentum) and converted
  to observation counts via the inferred series frequency, so the same function
  works on daily, weekly, or monthly data.
- No magic numbers: trading-day / period constants are module-level and overridable.
"""
from __future__ import annotations

from typing import Final

import numpy as np
import pandas as pd

# --- Period constants (overridable per call; centralised so there are no inline magics) ---
TRADING_DAYS_PER_YEAR: Final[int] = 252
CALENDAR_DAYS_PER_YEAR: Final[float] = 365.25
WEEKS_PER_YEAR: Final[int] = 52
MONTHS_PER_YEAR: Final[int] = 12
DMA_DEFAULT_WINDOW: Final[int] = 200
MIN_PERIODS_FRACTION: Final[float] = 0.5  # need >=50% of a window populated to emit a value


def _periods_per_year(series: pd.Series) -> int:
    """Infer how many observations make up one year for ``series``.

    Falls back to monthly cadence when frequency cannot be inferred, which is the
    safe default for macro indicators (PMI, credit, GST are monthly).
    """
    if not isinstance(series.index, pd.DatetimeIndex) or len(series) < 3:
        return MONTHS_PER_YEAR
    # Median spacing in days -> implied periods/year. Robust to gaps & holidays.
    deltas = series.index.to_series().diff().dropna().dt.days
    if deltas.empty:
        return MONTHS_PER_YEAR
    median_days = float(deltas.median())
    if median_days <= 0:
        return MONTHS_PER_YEAR
    return max(1, round(CALENDAR_DAYS_PER_YEAR / median_days))


def rolling_zscore(
    series: pd.Series,
    window_years: float = 5.0,
    *,
    periods_per_year: int | None = None,
    min_periods: int | None = None,
    ddof: int = 0,
) -> pd.Series:
    """Rolling z-score over a window expressed in *years*.

    ``z_t = (x_t - mean(x[t-w:t])) / std(x[t-w:t])`` per the Regime spec, using a
    5y/10y trailing window so the indicator adapts to India's structural breaks
    (GST, COVID, etc.) rather than the full sample.

    Parameters
    ----------
    series:
        Tidy indicator series, date-indexed.
    window_years:
        Trailing window length in years (spec default 5; 10 also supported).
    periods_per_year:
        Override the inferred cadence (e.g. force 252 for daily price series).
    min_periods:
        Minimum populated observations before a z-score is emitted. Defaults to
        ``MIN_PERIODS_FRACTION`` of the window.
    ddof:
        Delta degrees of freedom for the rolling std (0 = population, matches the
        ``(x-μ)/σ`` definition in the spec).

    Returns
    -------
    pd.Series
        Z-scores aligned to ``series.index``; leading values are ``NaN`` until the
        window has enough data. A zero-variance window yields ``0.0`` (not ``inf``).
    """
    ppy = periods_per_year or _periods_per_year(series)
    window = max(2, int(round(window_years * ppy)))
    mp = min_periods if min_periods is not None else max(2, int(window * MIN_PERIODS_FRACTION))

    roll = series.rolling(window=window, min_periods=mp)
    mean = roll.mean()
    std = roll.std(ddof=ddof)
    z = (series - mean) / std.replace(0.0, np.nan)
    # Zero-variance windows -> centred (0), not NaN/inf, so downstream weighting is stable.
    z = z.where(std.ne(0.0), other=0.0)
    return z.where(std.notna(), other=np.nan).rename(_suffix(series, "z"))


def zscore_latest(series: pd.Series, window_years: float = 5.0, **kwargs: object) -> float:
    """Scalar convenience: the most recent finite rolling z-score, or ``nan``."""
    z = rolling_zscore(series, window_years, **kwargs).dropna()  # type: ignore[arg-type]
    return float(z.iloc[-1]) if not z.empty else float("nan")


def momentum(
    series: pd.Series,
    months: int = 6,
    *,
    periods_per_year: int | None = None,
    log_return: bool = False,
) -> pd.Series:
    """Trailing price/level momentum over ``months`` months (3 / 6 / 12 per spec).

    Returns simple percentage change ``x_t / x_{t-k} - 1`` (or log return) where
    ``k`` is the number of observations spanning ``months`` months.
    """
    ppy = periods_per_year or _periods_per_year(series)
    k = max(1, int(round(months / MONTHS_PER_YEAR * ppy)))
    if log_return:
        mom = np.log(series / series.shift(k))
    else:
        mom = series / series.shift(k) - 1.0
    return mom.rename(_suffix(series, f"mom{months}m"))


def yoy_growth(series: pd.Series, *, periods_per_year: int | None = None) -> pd.Series:
    """Year-on-year growth — ``momentum`` with a 12-month lookback."""
    return momentum(series, months=MONTHS_PER_YEAR, periods_per_year=periods_per_year).rename(
        _suffix(series, "yoy")
    )


def moving_average(series: pd.Series, window: int = DMA_DEFAULT_WINDOW) -> pd.Series:
    """Simple moving average (e.g. 200-DMA on a daily close series)."""
    return series.rolling(window=window, min_periods=max(2, window // 2)).mean().rename(
        _suffix(series, f"ma{window}")
    )


def pct_above_ma(
    prices: pd.DataFrame,
    window: int = DMA_DEFAULT_WINDOW,
) -> pd.Series:
    """Breadth: fraction of names trading above their own ``window``-day MA.

    ``prices`` is a wide panel ``DataFrame[date x symbol]`` of closes. Returns a
    Series in ``[0, 1]`` — the classic "% above 200DMA" breadth gauge.
    """
    if prices.empty:
        return pd.Series(dtype=float, name="pct_above_ma")
    ma = prices.rolling(window=window, min_periods=max(2, window // 2)).mean()
    above = prices.gt(ma)
    valid = ma.notna()
    count_above = above.where(valid).sum(axis=1)
    count_valid = valid.sum(axis=1).replace(0, np.nan)
    return (count_above / count_valid).rename(f"pct_above_{window}dma")


def breadth_advance_decline(prices: pd.DataFrame) -> pd.Series:
    """Advance/decline line: cumulative (#advancers - #decliners) per period.

    ``prices`` is a wide panel of closes. A rising A/D line confirms broad
    participation; divergence from the index flags deteriorating breadth.
    """
    if prices.empty:
        return pd.Series(dtype=float, name="advance_decline")
    chg = prices.diff()
    net = chg.gt(0).sum(axis=1) - chg.lt(0).sum(axis=1)
    return net.cumsum().rename("advance_decline")


def drawdown(series: pd.Series) -> pd.Series:
    """Running drawdown from the trailing peak: ``x_t / cummax(x) - 1`` (<= 0)."""
    return (series / series.cummax() - 1.0).rename(_suffix(series, "drawdown"))


def zscore_panel(
    panel: pd.DataFrame,
    window_years: float = 5.0,
    **kwargs: object,
) -> pd.DataFrame:
    """Column-wise :func:`rolling_zscore` over a wide indicator panel.

    Produces the standardized feature matrix the HMM consumes. Each column is
    z-scored independently against its own trailing window.
    """
    out = {col: rolling_zscore(panel[col], window_years, **kwargs) for col in panel.columns}  # type: ignore[arg-type]
    return pd.DataFrame(out, index=panel.index)


def winsorize(series: pd.Series, lower: float = 0.01, upper: float = 0.99) -> pd.Series:
    """Clip a series to its ``[lower, upper]`` quantiles to tame fat tails."""
    lo, hi = series.quantile(lower), series.quantile(upper)
    return series.clip(lower=lo, upper=hi)


def _suffix(series: pd.Series, tag: str) -> str:
    """Build a readable output name like ``nifty_z`` / ``credit_mom6m``."""
    base = series.name if series.name is not None else "x"
    return f"{base}_{tag}"


def _self_test() -> None:
    """Deterministic synthetic-data smoke test (no live data required)."""
    rng = np.random.default_rng(42)
    idx = pd.date_range("2015-01-31", periods=120, freq="ME")  # 10y monthly
    trend = np.linspace(-1, 2, len(idx))
    s = pd.Series(trend + rng.normal(0, 0.3, len(idx)), index=idx, name="pmi")

    z = rolling_zscore(s, window_years=5)
    assert z.dropna().abs().max() < 8, "z-scores should be sane"
    assert abs(zscore_latest(s, 5) - z.dropna().iloc[-1]) < 1e-9

    mom6 = momentum(s, 6)
    assert len(mom6) == len(s)
    assert np.isnan(mom6.iloc[0])

    # Wide price panel for breadth helpers.
    days = pd.date_range("2020-01-01", periods=300, freq="B")
    prices = pd.DataFrame(
        {f"S{i}": 100 + np.cumsum(rng.normal(0.05, 1.0, len(days))) for i in range(20)},
        index=days,
    )
    breadth = pct_above_ma(prices, 200)
    assert breadth.dropna().between(0, 1).all(), "breadth must be a fraction"
    ad = breadth_advance_decline(prices)
    assert len(ad) == len(days)
    dd = drawdown(prices["S0"])
    assert dd.max() <= 1e-9, "drawdown is non-positive"

    panel_z = zscore_panel(prices.resample("ME").last(), window_years=5)
    assert panel_z.shape[1] == prices.shape[1]
    print("transforms._self_test OK", {"z_last": round(zscore_latest(s, 5), 3)})


if __name__ == "__main__":
    _self_test()
