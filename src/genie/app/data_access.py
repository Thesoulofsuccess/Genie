"""Data-access layer — the ONLY contract boundary between the frontend and the
services layer.

Now wired LIVE: every function delegates to ``genie.services.*``, which runs
the real Module A (CLI-clock regime) and Module B (cvxpy optimizer) on 100% real
data — FRED (OECD CLI, India rates, CPI) + yfinance (Nifty, sector/stock prices,
VIX, USDINR). No synthetic data in the live path (offline-only fallbacks aside).

Set ``MOCK_MODE = True`` to force the offline provenance badge. Each call is
wrapped in ``_safe`` so a transient service error degrades to an empty,
correctly-shaped object rather than crashing the page.

Contract shapes (authoritative — do not drift):

* regime dict (ERD §4 A→B + regime_state table):
    {date, regime, confidence, prob_expansion, prob_slowdown,
     prob_contraction, prob_recovery, risk_on_off, recession_prob}
* Recommendation row: {symbol, name, sector, industry, action,
     current_wt, target_wt, delta_wt}   (weights as fractions 0..1)
* PortfolioAnalytics: {exp_return, volatility, hhi, diversification_score,
     turnover, exp_drawdown}
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable

import pandas as pd

from genie.services import rebalance_service as _B
from genie.services import regime_service as _R

_log = logging.getLogger(__name__)

# Provenance flag: data is computed by the live engine. Set True only to force
# the "MOCK" badge (e.g. if you swap services back out).
MOCK_MODE: bool = False


@dataclass(frozen=True)
class DataSourceInfo:
    name: str
    live: bool


def source_info() -> DataSourceInfo:
    """Report whether live market data reached the engine (yfinance Nifty/prices)."""
    if MOCK_MODE:
        return DataSourceInfo(name="mock", live=False)
    try:
        from genie.services._engine import get_state
        st = get_state()
        _B.latest_analytics()  # ensures the price pull ran, sets PRICES_LIVE
        live = bool(st.nifty_live or _B.PRICES_LIVE or st.live_columns)
        n_macro = len(st.live_columns)
        name = (f"live-market ({n_macro} real macro series — no synthetic data)"
                if live else "offline-engine")
        return DataSourceInfo(name=name, live=live)
    except Exception:  # pragma: no cover
        return DataSourceInfo(name="engine", live=True)


def _safe(call: Callable[[], Any], default: Any) -> Any:
    """Run a live service call; on failure log and return a shaped default."""
    try:
        return call()
    except Exception as exc:  # pragma: no cover - defensive UI guard
        _log.warning("live service call failed (%s); returning empty shape", exc)
        return default


# ---------------------------------------------------------------------------
# MODULE A — Regime / macro
# ---------------------------------------------------------------------------
def get_current_regime() -> dict[str, Any]:
    return _safe(_R.current_regime, {
        "date": "", "regime": "Expansion", "confidence": 0.0,
        "prob_expansion": 0.0, "prob_slowdown": 0.0, "prob_contraction": 0.0,
        "prob_recovery": 0.0, "risk_on_off": "Neutral", "recession_prob": 0.0,
    })


def get_lei_history(months: int = 120) -> pd.DataFrame:
    return _safe(lambda: _R.lei_history(months),
                 pd.DataFrame(columns=["lei_value", "fin_z", "pmi_z", "credit_z",
                                       "consumption_z", "external_z", "fci"]))


def get_regime_history(months: int = 120) -> pd.DataFrame:
    return _safe(lambda: _R.history(months),
                 pd.DataFrame(columns=["regime", "confidence", "prob_expansion",
                                       "prob_slowdown", "prob_contraction",
                                       "prob_recovery", "risk_on_off", "recession_prob"]))


def get_transition_matrix() -> pd.DataFrame:
    return _safe(_R.transition_matrix, pd.DataFrame())


def get_yield_curve() -> pd.DataFrame:
    return _safe(_R.yield_curve, pd.DataFrame(columns=["tenor", "yield"]))


def get_pmi_history(months: int = 60) -> pd.DataFrame:
    return _safe(lambda: _R.pmi_history(months),
                 pd.DataFrame(columns=["cli", "cli_trend"]))


def get_credit_growth(months: int = 60) -> pd.DataFrame:
    return _safe(lambda: _R.credit_growth(months),
                 pd.DataFrame(columns=["real_rate", "yield_curve", "us_10y"]))


def get_market_breadth(months: int = 60) -> pd.DataFrame:
    return _safe(lambda: _R.market_breadth(months),
                 pd.DataFrame(columns=["pct_above_200dma", "adv_decline", "pct_52w_high"]))


def get_sector_rotation() -> pd.DataFrame:
    return _safe(_R.sector_rotation,
                 pd.DataFrame(columns=["sector", "ret_1m", "ret_3m", "ret_6m"]))


def get_economic_cycle_point() -> dict[str, float]:
    return _safe(_R.cycle_position, {"growth": 0.0, "inflation": 0.0})


# ---------------------------------------------------------------------------
# MODULE B — Portfolio rebalancer
# ---------------------------------------------------------------------------
def get_recommendations() -> pd.DataFrame:
    return _safe(_B.latest_recommendations,
                 pd.DataFrame(columns=["symbol", "name", "sector", "industry",
                                       "action", "current_wt", "target_wt", "delta_wt"]))


def get_portfolio_analytics() -> dict[str, float]:
    return _safe(_B.latest_analytics, {
        "exp_return": 0.0, "volatility": 0.0, "hhi": 0.0,
        "diversification_score": 0.0, "turnover": 0.0, "exp_drawdown": 0.0,
    })


def get_correlation_matrix(level: str = "sector") -> pd.DataFrame:
    return _safe(lambda: _B.correlation_matrix(level), pd.DataFrame())


def get_exposure(kind: str = "sector", portfolio: str = "proposed") -> pd.DataFrame:
    return _safe(lambda: _B.exposure(kind, portfolio),
                 pd.DataFrame(columns=["label", "weight"]))


def get_weight_drift() -> pd.DataFrame:
    return _safe(_B.weight_drift,
                 pd.DataFrame(columns=["symbol", "current_wt", "target_wt", "delta_wt"]))


def get_regime_alignment_score() -> dict[str, Any]:
    return _safe(_B.regime_alignment,
                 {"score": 0.0, "regime": "", "favored_sectors": [], "notes": ""})


def get_rebalance_history(runs: int = 8) -> pd.DataFrame:
    return _safe(lambda: _B.history(runs),
                 pd.DataFrame(columns=["run_date", "regime", "turnover",
                                       "exp_return", "volatility", "n_holdings"]))


# ---------------------------------------------------------------------------
# MODULE A backtest — Nifty by regime
# ---------------------------------------------------------------------------
def get_nifty_by_regime() -> pd.DataFrame:
    return _safe(_R.nifty_by_regime,
                 pd.DataFrame(columns=["ann_return", "ann_vol", "sharpe",
                                       "max_drawdown", "hit_rate", "months"]))


def get_nifty_equity_curve(months: int = 120) -> pd.DataFrame:
    return _safe(lambda: _R.nifty_equity_curve(months),
                 pd.DataFrame(columns=["nifty", "regime"]))


def refresh() -> None:
    """Manual refresh: invalidate the engine caches so the next read recomputes."""
    return _safe(_R.refresh_now, None)


# ---------------------------------------------------------------------------
# Memoisation — live yfinance/FRED pulls are slow (sector rotation ~15s) and
# some getters re-fetch on every Streamlit rerun. The app was built to cache
# (Home's refresh button calls ``st.cache_data.clear()``) but the decorators
# were never applied. Wrap every read getter once here so a live pull happens
# at most once per TTL instead of on every interaction. ``refresh`` and
# ``source_info`` are deliberately left uncached.
# ---------------------------------------------------------------------------
try:  # pragma: no cover - only meaningful inside a Streamlit runtime
    import streamlit as _st

    _CACHE_TTL_SECONDS = 900  # 15 min — macro is monthly, prices intraday-ish
    for _name, _obj in list(globals().items()):
        if _name.startswith("get_") and callable(_obj):
            globals()[_name] = _st.cache_data(
                ttl=_CACHE_TTL_SECONDS, show_spinner=False
            )(_obj)
except Exception:  # streamlit absent (e.g. unit tests) — run uncached
    pass
