"""Live rebalance service — runs the REAL Module B pipeline on a curated NSE
universe and exposes the shapes the dashboard's data_access layer consumes.

The optimizer, ranking, correlation and analytics are all the genuine
``genie.portfolio`` code; only the price history is synthetic (deterministic)
until the ingestion layer is fed live Breeze/NSE data. Swap ``_prices`` for an
``genie.ingestion`` pull and nothing else changes.
"""
from __future__ import annotations

from datetime import date
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd

from genie.portfolio.classification import ClassificationMap
from genie.portfolio.config import load_portfolio_config
from genie.portfolio.pipeline import run_rebalance
from genie.portfolio.ranking import StockFactorInputs
from genie.services import regime_service

# Curated investable universe: (symbol, name, sector, industry).
_UNIVERSE: list[tuple[str, str, str, str]] = [
    ("HDFCBANK", "HDFC Bank", "Financials", "Private Banks"),
    ("ICICIBANK", "ICICI Bank", "Financials", "Private Banks"),
    ("AXISBANK", "Axis Bank", "Financials", "Private Banks"),
    ("KOTAKBANK", "Kotak Mahindra Bank", "Financials", "Private Banks"),
    ("TCS", "Tata Consultancy", "IT", "IT Services"),
    ("INFY", "Infosys", "IT", "IT Services"),
    ("WIPRO", "Wipro", "IT", "IT Services"),
    ("MARUTI", "Maruti Suzuki", "Auto", "Auto OEM"),
    ("TATAMOTORS", "Tata Motors", "Auto", "Auto OEM"),
    ("M&M", "Mahindra & Mahindra", "Auto", "Auto OEM"),
    ("HINDUNILVR", "Hindustan Unilever", "FMCG", "Household"),
    ("ITC", "ITC", "FMCG", "Tobacco & Foods"),
    ("NESTLEIND", "Nestle India", "FMCG", "Packaged Foods"),
    ("SUNPHARMA", "Sun Pharma", "Pharma", "Pharma"),
    ("CIPLA", "Cipla", "Pharma", "Pharma"),
    ("DRREDDY", "Dr Reddy's", "Pharma", "Pharma"),
    ("TATASTEEL", "Tata Steel", "Metals", "Steel"),
    ("JSWSTEEL", "JSW Steel", "Metals", "Steel"),
    ("RELIANCE", "Reliance Industries", "Energy", "Refining"),
    ("ONGC", "ONGC", "Energy", "Oil & Gas"),
    ("LT", "Larsen & Toubro", "Industrials", "Capital Goods"),
    ("SIEMENS", "Siemens", "Industrials", "Capital Goods"),
    ("DLF", "DLF", "Realty", "Realty"),
    ("POWERGRID", "Power Grid", "Utilities", "Power"),
]
_NAME = {sym: name for sym, name, _, _ in _UNIVERSE}


def _universe_frame() -> pd.DataFrame:
    return pd.DataFrame(
        [{"symbol": s, "sector": sec, "industry": ind} for s, _, sec, ind in _UNIVERSE]
    )


# Built-in demo book — used only if data/holdings.csv is absent.
_DEMO_HOLDINGS = {
    "HDFCBANK": 0.10, "ICICIBANK": 0.09, "TCS": 0.11, "INFY": 0.08,
    "MARUTI": 0.07, "HINDUNILVR": 0.09, "NESTLEIND": 0.06, "SUNPHARMA": 0.07,
    "RELIANCE": 0.10, "POWERGRID": 0.06,
}
#: True once real holdings were loaded from data/holdings.csv (drives provenance).
HOLDINGS_REAL: bool = False


def _load_holdings() -> dict[str, float] | None:
    """Read the user's real holdings from data/holdings.csv (symbol, weight)."""
    from config.settings import DATA_DIR

    path = DATA_DIR / "holdings.csv"
    if not path.exists():
        return None
    try:
        h = pd.read_csv(path, comment="#")
        h.columns = [c.strip().lower() for c in h.columns]
        out = {
            str(r["symbol"]).strip(): float(r["weight"])
            for _, r in h.iterrows()
            if str(r.get("symbol", "")).strip() and pd.notna(r.get("weight"))
        }
        return out or None
    except Exception:  # pragma: no cover - tolerate a malformed file
        return None


def _current_weights(symbols: list[str]) -> pd.Series:
    """Current portfolio: real holdings from data/holdings.csv, else the demo book.

    Only symbols within the rebalancer universe are applied; others are ignored
    (the universe is the 24 curated names — dynamic-universe support is future work).
    """
    global HOLDINGS_REAL
    real = _load_holdings()
    HOLDINGS_REAL = real is not None
    held = real or _DEMO_HOLDINGS
    w = pd.Series(0.0, index=symbols)
    for k, v in held.items():
        if k in w.index:
            w[k] = v
    return w


#: Set True once a live-price pull succeeds (drives the dashboard provenance badge).
PRICES_LIVE: bool = False


def _live_prices(symbols: list[str]):
    """Real daily closes + avg turnover for the universe via yfinance (.NS).

    Returns (close_wide, liquidity_series) or (None, None) if the pull fails / too
    few symbols resolve. ``liquidity`` is real avg daily turnover (close x volume).
    """
    try:
        from genie.ingestion.yfinance_client import fetch_ohlcv

        df = fetch_ohlcv(symbols, period="2y", interval="1d")
        close = df.pivot(index="date", columns="symbol", values="close").astype(float)
        close = close.dropna(axis=1, thresh=int(len(close) * 0.8)).ffill().dropna()
        if close.shape[1] < 12 or len(close) < 60:
            return None, None
        vol = (df.pivot(index="date", columns="symbol", values="volume")
               .astype(float).reindex(columns=close.columns).ffill())
        liquidity = (close * vol).tail(63).mean()   # real avg daily turnover
        return close, liquidity
    except Exception:  # pragma: no cover - network/offline guard
        return None, None


@lru_cache(maxsize=1)
def _run():
    """Run the real Module B pipeline once against the curated universe.

    Prices are pulled LIVE from yfinance; if unavailable, deterministic synthetic
    prices are used so the pipeline always resolves offline.
    """
    global PRICES_LIVE
    all_syms = [s for s, *_ in _UNIVERSE]

    close, liquidity = _live_prices(all_syms)
    if close is None:
        raise RuntimeError(
            "live universe prices unavailable (yfinance) — refusing to fabricate "
            "synthetic prices for the rebalancer"
        )
    PRICES_LIVE = True
    syms = list(close.columns)
    prices = close

    uni = _universe_frame()
    cmap = ClassificationMap.from_frame(uni[uni["symbol"].isin(syms)])

    # Real price-derived factors (no fabricated ranks). Fundamentals (earnings)
    # have no free feed, so growth is proxied by trailing price trend.
    daily = prices.pct_change()
    n = len(prices)
    mom6 = prices.iloc[-1] / prices.iloc[-min(126, n - 1)] - 1.0
    mom12 = prices.iloc[-1] / prices.iloc[-min(252, n - 1)] - 1.0
    annvol = daily.tail(min(252, n)).std() * np.sqrt(252)
    if liquidity is None:
        liquidity = prices.tail(63).mean()
    factors = StockFactorInputs(
        earnings_growth=mom12,                    # trailing 12M price trend (growth proxy)
        quality=(-annvol),                        # low realised volatility = quality
        liquidity=liquidity,                      # real avg daily turnover
        momentum=mom6,                            # real 6M momentum
        rel_strength=mom6 - float(mom6.mean()),   # vs universe
    )
    current = _current_weights(syms)
    payload = regime_service.current_regime()
    result = run_rebalance(
        payload, prices, factors, cmap,
        current_weights=current, method="mean_variance", top_per_industry=3,
    )
    rets = np.log(prices / prices.shift(1)).dropna()
    return result, cmap, current, rets, payload


def _action(cur: float, tgt: float) -> str:
    if tgt <= 1e-6 and cur > 1e-6:
        return "sell"
    if tgt > 1e-6 and cur <= 1e-6:
        return "buy"
    if tgt > cur + 1e-4:
        return "increase"
    if tgt < cur - 1e-4:
        return "reduce"
    return "hold"


def latest_recommendations() -> pd.DataFrame:
    result, cmap, current, _rets, _payload = _run()
    target = result.optimization.weights
    syms = sorted(set(target.index) | set(current[current > 0].index))
    rows = []
    for s in syms:
        cur = float(current.get(s, 0.0))
        tgt = float(target.get(s, 0.0))
        if cur <= 1e-6 and tgt <= 1e-6:
            continue
        rows.append({
            "symbol": s, "name": _NAME.get(s, s),
            "sector": cmap.sector_of(s), "industry": cmap.industry_of(s),
            "action": _action(cur, tgt),
            "current_wt": round(cur, 4), "target_wt": round(tgt, 4),
            "delta_wt": round(tgt - cur, 4),
        })
    return pd.DataFrame(rows).sort_values("target_wt", ascending=False).reset_index(drop=True)


def latest_analytics() -> dict[str, float]:
    from genie.portfolio.costs import annualized_drag

    result, *_ = _run()
    a = result.plan.analytics
    g = lambda n, d=0.0: float(getattr(a, n, d) or d)
    turnover = float(getattr(result.plan, "total_turnover", g("turnover")))
    gross = g("exp_return")
    drag = annualized_drag(turnover, rebalances_per_year=12).total  # honest cost+tax drag
    return {
        "exp_return": gross,                 # gross (frontend contract key)
        "volatility": g("volatility"),
        "hhi": g("hhi"),
        "diversification_score": g("diversification_score"),
        "turnover": turnover,
        "exp_drawdown": g("exp_drawdown"),
        # Phase-1 honesty: net of Indian transaction costs + capital-gains tax.
        "gross_exp_return": gross,
        "cost_drag_annual": drag,
        "net_exp_return": gross - drag,
    }


def correlation_matrix(level: str = "sector") -> pd.DataFrame:
    result, cmap, _current, rets, _p = _run()
    held = [s for s in result.optimization.weights.index if result.optimization.weights[s] > 1e-6]
    if level == "holding":
        sub = rets[held]
        return sub.corr().round(3)
    # sector level: equal-weight sector return series, then correlate
    by_sector: dict[str, list[str]] = {}
    for s in held:
        by_sector.setdefault(cmap.sector_of(s), []).append(s)
    sect = pd.DataFrame({sec: rets[cols].mean(axis=1) for sec, cols in by_sector.items()})
    return sect.corr().round(3)


def exposure(kind: str = "sector", portfolio: str = "proposed") -> pd.DataFrame:
    recs = latest_recommendations()
    col = "current_wt" if portfolio == "current" else "target_wt"
    grouped = recs.groupby(kind)[col].sum()
    grouped = grouped[grouped > 0].sort_values(ascending=False)
    return pd.DataFrame({"label": grouped.index, "weight": grouped.values})


def weight_drift() -> pd.DataFrame:
    recs = latest_recommendations()
    return recs[["symbol", "current_wt", "target_wt", "delta_wt"]].copy()


def regime_alignment() -> dict[str, Any]:
    _r, _c, _cur, _rets, payload = _run()
    cfg = load_portfolio_config()
    regime = payload["regime"]
    favored = list(getattr(cfg, "sector_rotation", {}).get(regime, [])) or _favored_fallback(regime)
    recs = latest_recommendations()
    target_in_favored = recs[recs["sector"].isin(favored)]["target_wt"].sum()
    score = round(float(min(100.0, target_in_favored * 100.0 / 0.6)), 1)
    return {
        "score": score, "regime": regime, "favored_sectors": favored,
        "notes": f"{target_in_favored*100:.0f}% of target weight sits in {regime}-favored sectors.",
    }


def _favored_fallback(regime: str) -> list[str]:
    return {
        "Recovery": ["Financials", "Industrials", "Realty", "Auto"],
        "Expansion": ["Industrials", "Metals", "Energy"],
        "Slowdown": ["IT", "FMCG", "Pharma"],
        "Contraction": ["FMCG", "Pharma", "Utilities"],
    }.get(regime, [])


def sector_returns() -> pd.DataFrame:
    """Real sector momentum (1M/3M/6M) from equal-weight real universe prices."""
    _r, cmap, _c, rets, _p = _run()
    syms = list(rets.columns)
    by_sector: dict[str, list[str]] = {}
    for s in syms:
        by_sector.setdefault(cmap.sector_of(s), []).append(s)

    def cum(sr: pd.Series, d: int) -> float:
        return float((np.exp(sr.tail(d).sum()) - 1.0) * 100.0) if len(sr) >= d else float("nan")

    rows = []
    for sec, members in by_sector.items():
        sr = rets[members].mean(axis=1)  # equal-weight sector log-return series (real)
        rows.append({"sector": sec, "ret_1m": round(cum(sr, 21), 2),
                     "ret_3m": round(cum(sr, 63), 2), "ret_6m": round(cum(sr, 126), 2)})
    return pd.DataFrame(rows).sort_values("ret_3m", ascending=False).reset_index(drop=True)


def history(runs: int = 8) -> pd.DataFrame:
    """Audit trail: only REAL runs. No prior runs are persisted yet, so this
    returns the single current run (honest) rather than fabricating a series.
    """
    a = latest_analytics()
    _r, _c, _cur, _rets, payload = _run()
    recs = latest_recommendations()
    return pd.DataFrame([{
        "run_date": pd.Timestamp(payload["date"]),
        "regime": payload["regime"],
        "turnover": round(a["turnover"], 3),
        "exp_return": round(a["gross_exp_return"], 3),
        "volatility": round(a["volatility"], 3),
        "n_holdings": int((recs["target_wt"] > 0).sum()),
    }])
