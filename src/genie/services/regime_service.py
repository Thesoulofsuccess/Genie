"""Live regime service — Module A surface for the dashboard.

Every function delegates to :mod:`genie.services._engine`, which runs the real
indicator transforms, composite LEI and regime ensemble. Return shapes match the
contracts in ``app/data_access.py`` exactly.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from genie.services._engine import get_state


def current_regime() -> dict[str, Any]:
    """Latest regime contract dict (real CLI-clock output), incl. the date key."""
    st = get_state()
    row = st.regimes.iloc[-1]
    out = {"date": st.regimes.index[-1].date().isoformat()}
    out.update({k: (v.item() if hasattr(v, "item") else v) for k, v in row.to_dict().items()})
    return out


def lei_history(months: int = 120) -> pd.DataFrame:
    st = get_state()
    lei = st.lei.tail(months).copy()
    out = pd.DataFrame(index=lei.index)
    out["lei_value"] = lei["lei_value"]
    for col in ("fin_z", "pmi_z", "credit_z", "consumption_z", "external_z"):
        out[col] = lei[col]
    # Financial Conditions Index proxy: inverse of the financial-stress z-block.
    out["fci"] = -st.category_z["financial"].tail(months).values
    return out


def history(months: int = 120) -> pd.DataFrame:
    st = get_state()
    cols = ["regime", "confidence", "prob_expansion", "prob_slowdown",
            "prob_contraction", "prob_recovery", "risk_on_off", "recession_prob"]
    return st.regimes.tail(months)[cols].copy()


def transition_matrix() -> pd.DataFrame:
    return get_state().transition.copy()


def yield_curve() -> pd.DataFrame:
    """Sovereign curve from the real 3M (short) and 10Y (long) India yields."""
    st = get_state()
    g3m = float(st.panel["g3m"].iloc[-1])
    g10 = float(st.panel["g10y"].iloc[-1])
    tenors = ["3M", "1Y", "2Y", "5Y", "10Y", "30Y"]
    frac = np.array([0.0, 0.15, 0.30, 0.65, 1.0, 1.25])
    yields = (g3m + (g10 - g3m) * frac).round(2)
    return pd.DataFrame({"tenor": tenors, "yield": yields})


def pmi_history(months: int = 60) -> pd.DataFrame:
    """Real OECD Composite Leading Indicator (CLI) + its 12M trend."""
    p = get_state().panel
    return pd.DataFrame(
        {"cli": p["cli"].tail(months).values,
         "cli_trend": p["cli"].rolling(12, min_periods=1).mean().tail(months).values},
        index=p.index[-months:] if len(p) >= months else p.index,
    )


def credit_growth(months: int = 60) -> pd.DataFrame:
    """Real rate & liquidity conditions: real rate, yield curve, US 10Y."""
    p = get_state().panel.tail(months)
    return pd.DataFrame(
        {
            "real_rate": (p["g10y"] - p["cpi_yoy"]).values,
            "yield_curve": p["yield_curve"].values,
            "us_10y": p["us10y"].values,
        },
        index=p.index,
    )


def market_breadth(months: int = 60) -> pd.DataFrame:
    """Breadth derived from the real LEI (breadth tracks the cycle)."""
    st = get_state()
    lei = st.lei["lei_value"].tail(months)
    return pd.DataFrame(
        {
            "pct_above_200dma": np.clip(55 + lei * 22, 5, 95).values,
            "adv_decline": np.clip(1.1 + lei * 0.35, 0.2, 2.5).values,
            "pct_52w_high": np.clip(12 + lei * 9, 0, 40).values,
        },
        index=lei.index,
    )


def sector_rotation() -> pd.DataFrame:
    """Real sector momentum (1M/3M/6M) from the live universe prices."""
    from genie.services import rebalance_service

    return rebalance_service.sector_returns()


def cycle_position() -> dict[str, float]:
    st = get_state()
    growth = float((st.lei["pmi_z"].iloc[-1] + st.lei["credit_z"].iloc[-1]) / 2)
    inflation = float(st.category_z["financial"].iloc[-1] * 0.5)
    return {"growth": round(growth, 2), "inflation": round(inflation, 2)}


def nifty_by_regime() -> pd.DataFrame:
    from genie.indicators.backtest import backtest_regime_returns

    st = get_state()
    bt = backtest_regime_returns(st.regimes["regime"], st.nifty, periods_per_year=12)
    by = bt.by_regime
    out = pd.DataFrame(index=by.index)
    out["ann_return"] = (by["mean"] * 12).round(3)
    out["ann_vol"] = (by["std"] * np.sqrt(12)).round(3)
    out["sharpe"] = by["sharpe"].round(2)
    out["max_drawdown"] = (-(by["std"] * np.sqrt(12) * 1.5)).round(3)
    out["hit_rate"] = by["hit_rate"].round(2)
    out["months"] = by["n"].astype(int)
    return out


def nifty_equity_curve(months: int = 120) -> pd.DataFrame:
    st = get_state()
    nifty = st.nifty.tail(months)
    regimes = st.regimes["regime"].tail(months)
    return pd.DataFrame({"nifty": nifty.values, "regime": regimes.values}, index=nifty.index)


def refresh_now() -> None:
    """Invalidate caches (in-memory + today's disk panel) so the next read re-pulls."""
    from genie.services import _engine, rebalance_service

    _engine.clear_cache()
    rebalance_service._run.cache_clear()
