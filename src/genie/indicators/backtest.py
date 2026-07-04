"""Backtest of Nifty returns conditioned on regime.

Aligns a regime-label history with a Nifty price (or return) series and computes
per-regime performance statistics — the evidence the BRD success criterion
("regime-conditioned Nifty returns separate meaningfully") is judged on.

Two honesty controls (Phase 1 "make it true"):

* ``signal_lag`` (default **1**) — India's macro prints publish with a lag (PMI ~T+1
  week, GST/IIP weeks-to-months). You never know month *t*'s regime in real time, so
  the regime you can ACT on at *t* is the one known ``signal_lag`` periods earlier.
  ``signal_lag=0`` is the look-ahead/oracle case; the default lag is the honest one.
  Use :func:`lookahead_sensitivity` to see how much "edge" is pure look-ahead.

* **Survivorship caveat** — this backtests a *current* Nifty/universe series. Index
  membership changes over time; a truly honest backtest needs point-in-time
  constituents (not yet available here). Treat absolute returns as optimistic; the
  regime *separation* is the robust signal. See ``BacktestResult.caveats``.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np
import pandas as pd

from genie.indicators import REGIMES

TRADING_PERIODS_PER_YEAR: Final[int] = 12  # regime cadence is monthly by default
EPS: Final[float] = 1e-12


@dataclass(frozen=True)
class BacktestResult:
    """Per-regime stats plus the aligned forward-return panel."""

    by_regime: pd.DataFrame      # index=regime, cols=[n, mean, std, ann_return, ann_vol, sharpe, hit_rate, cum_return]
    aligned: pd.DataFrame        # date-indexed: regime, fwd_return
    overall_sharpe: float
    signal_lag: int = 1          # publication lag applied to the regime signal
    caveats: tuple[str, ...] = (
        "Returns use a current (survivorship-biased) universe — treat absolute "
        "levels as optimistic; regime separation is the robust signal.",
    )


def _to_returns(nifty: pd.Series, is_return: bool) -> pd.Series:
    """Coerce a price or return series into simple period returns."""
    if is_return:
        return nifty.astype(float)
    return nifty.astype(float).pct_change()


def backtest_regime_returns(
    regime_history: pd.Series,
    nifty: pd.Series,
    *,
    nifty_is_return: bool = False,
    periods_per_year: int = TRADING_PERIODS_PER_YEAR,
    signal_lag: int = 1,
) -> BacktestResult:
    """Compute regime-conditioned forward-return statistics for the Nifty.

    Parameters
    ----------
    regime_history:
        Date-indexed Series of regime labels.
    nifty:
        Date-indexed Nifty price (default) or return series (``nifty_is_return=True``),
        on the same calendar as ``regime_history`` (it is reindexed/aligned).
    periods_per_year:
        Annualisation factor (12 for monthly regimes, 252 for daily).
    signal_lag:
        Publication lag (periods) applied to the regime before trading on it. The
        regime acted on at *t* is the one known ``signal_lag`` periods earlier — the
        honest case (default 1). ``0`` reproduces the look-ahead/oracle backtest.

    Returns
    -------
    BacktestResult
    """
    rets = _to_returns(nifty, nifty_is_return)
    # The regime actionable at t was only KNOWN signal_lag periods earlier
    # (macro prints publish late). Trade that, earn the forward return t -> t+1.
    known = regime_history.shift(signal_lag)
    df = pd.DataFrame({"regime": known})
    df["ret"] = rets.reindex(df.index)
    df["fwd_return"] = df["ret"].shift(-1)  # regime known at t -> return over t..t+1
    aligned = df.dropna(subset=["fwd_return", "regime"]).copy()
    aligned["regime"] = aligned["regime"].astype(str)
    aligned = aligned[["regime", "fwd_return"]]

    rows = []
    for regime in REGIMES:
        seg = aligned.loc[aligned["regime"] == regime, "fwd_return"]
        if seg.empty:
            rows.append(_empty_row(regime))
            continue
        mean = float(seg.mean())
        std = float(seg.std(ddof=1)) if len(seg) > 1 else 0.0
        ann_return = (1.0 + mean) ** periods_per_year - 1.0
        ann_vol = std * np.sqrt(periods_per_year)
        sharpe = (mean / std * np.sqrt(periods_per_year)) if std > EPS else np.nan
        rows.append(
            {
                "regime": regime,
                "n": int(len(seg)),
                "mean": mean,
                "std": std,
                "ann_return": ann_return,
                "ann_vol": ann_vol,
                "sharpe": sharpe,
                "hit_rate": float((seg > 0).mean()),
                "cum_return": float((1.0 + seg).prod() - 1.0),
            }
        )

    by_regime = pd.DataFrame(rows).set_index("regime").reindex(list(REGIMES))

    all_ret = aligned["fwd_return"]
    overall_sharpe = (
        float(all_ret.mean() / all_ret.std(ddof=1) * np.sqrt(periods_per_year))
        if all_ret.std(ddof=1) > EPS
        else float("nan")
    )
    return BacktestResult(
        by_regime=by_regime,
        aligned=aligned,
        overall_sharpe=overall_sharpe,
        signal_lag=signal_lag,
    )


def lookahead_sensitivity(
    regime_history: pd.Series,
    nifty: pd.Series,
    *,
    lags: tuple[int, ...] = (0, 1, 2, 3),
    nifty_is_return: bool = False,
    periods_per_year: int = TRADING_PERIODS_PER_YEAR,
) -> pd.DataFrame:
    """Quantify how much regime "edge" is pure look-ahead.

    Re-runs the backtest at increasing publication lags and reports the
    Expansion-minus-Contraction annualised-return spread (the separation the BRD
    relies on). A spread that collapses from lag 0 -> 1 means the apparent edge
    was look-ahead. Returns a tidy DataFrame indexed by lag.
    """
    rows = []
    for lag in lags:
        res = backtest_regime_returns(
            regime_history, nifty, nifty_is_return=nifty_is_return,
            periods_per_year=periods_per_year, signal_lag=lag,
        )
        exp = res.by_regime.loc["Expansion", "ann_return"]
        con = res.by_regime.loc["Contraction", "ann_return"]
        rows.append({
            "lag": lag,
            "exp_ann_return": float(exp) if pd.notna(exp) else np.nan,
            "con_ann_return": float(con) if pd.notna(con) else np.nan,
            "exp_minus_con": float(exp - con) if pd.notna(exp) and pd.notna(con) else np.nan,
            "overall_sharpe": res.overall_sharpe,
        })
    return pd.DataFrame(rows).set_index("lag")


def regime_risk_profile(
    regime_history: pd.Series,
    nifty: pd.Series,
    *,
    nifty_is_return: bool = False,
    periods_per_year: int = TRADING_PERIODS_PER_YEAR,
    signal_lag: int = 1,
) -> pd.DataFrame:
    """Per-regime RISK stats (not mean return) under honest publication lag.

    Tests the more defensible claim "regime predicts risk": does Contraction carry
    higher forward volatility, deeper losses, and worse drawdowns than Expansion?
    Risk separation is typically more robust and detectable than return separation.

    Columns: n, ann_vol, downside_vol, loss_rate, worst_period, max_drawdown.
    ``max_drawdown`` is computed on the regime's concatenated forward returns (an
    approximation, since a regime's periods are not contiguous).
    """
    rets = _to_returns(nifty, nifty_is_return)
    known = regime_history.shift(signal_lag)
    df = pd.DataFrame({"regime": known})
    df["ret"] = rets.reindex(df.index)
    df["fwd_return"] = df["ret"].shift(-1)
    aligned = df.dropna(subset=["fwd_return", "regime"]).copy()
    aligned["regime"] = aligned["regime"].astype(str)

    rows = []
    for regime in REGIMES:
        seg = aligned.loc[aligned["regime"] == regime, "fwd_return"]
        if seg.empty:
            rows.append({"regime": regime, "n": 0, "ann_vol": np.nan, "downside_vol": np.nan,
                         "loss_rate": np.nan, "worst_period": np.nan, "max_drawdown": np.nan})
            continue
        ann_vol = float(seg.std(ddof=1) * np.sqrt(periods_per_year)) if len(seg) > 1 else 0.0
        neg = seg[seg < 0]
        downside = float(neg.std(ddof=1) * np.sqrt(periods_per_year)) if len(neg) > 1 else 0.0
        eq = (1.0 + seg).cumprod()
        max_dd = float((eq / eq.cummax() - 1.0).min())
        rows.append({
            "regime": regime, "n": int(len(seg)), "ann_vol": ann_vol,
            "downside_vol": downside, "loss_rate": float((seg < 0).mean()),
            "worst_period": float(seg.min()), "max_drawdown": max_dd,
        })
    return pd.DataFrame(rows).set_index("regime").reindex(list(REGIMES))


def _empty_row(regime: str) -> dict:
    return {
        "regime": regime, "n": 0, "mean": np.nan, "std": np.nan,
        "ann_return": np.nan, "ann_vol": np.nan, "sharpe": np.nan,
        "hit_rate": np.nan, "cum_return": np.nan,
    }


def _self_test() -> None:
    rng = np.random.default_rng(42)
    idx = pd.date_range("2010-01-31", periods=240, freq="ME")
    # Regime-dependent return generator so stats should separate clearly.
    mu = {"Expansion": 0.018, "Recovery": 0.012, "Slowdown": 0.000, "Contraction": -0.015}
    regimes, price, p = [], [100.0], 100.0
    cur = "Expansion"
    order = list(REGIMES)
    for _ in range(len(idx)):
        regimes.append(cur)
        r = rng.normal(mu[cur], 0.04)
        p *= (1 + r)
        price.append(p)
        if rng.random() < 0.1:
            cur = order[(order.index(cur) + 1) % len(order)]
    hist = pd.Series(regimes, index=idx)
    nifty = pd.Series(price[1:], index=idx, name="nifty")

    res = backtest_regime_returns(hist, nifty)
    assert list(res.by_regime.index) == list(REGIMES)
    exp_ret = res.by_regime.loc["Expansion", "ann_return"]
    con_ret = res.by_regime.loc["Contraction", "ann_return"]
    assert exp_ret > con_ret, "Expansion should out-return Contraction"
    print(
        "backtest._self_test OK",
        {"Expansion_ann": round(float(exp_ret), 3), "Contraction_ann": round(float(con_ret), 3)},
    )


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    _self_test()
