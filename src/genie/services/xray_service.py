"""Phase 6 — optimiser-backed directives for the Portfolio X-Ray.

Runs the *real* Module B optimiser (``genie.portfolio.pipeline.run_rebalance``)
on the user's actual book against the market profile's universe, then translates
the optimiser's target weights into plain-language, SEBI-safe directives with the
concrete numbers ("Reduce TCS 16% → 9%") and a before→after impact read.

The heavy, user-independent part (universe prices → factors) is cached per
process; only the tiny current-weight-dependent optimisation runs per book.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from functools import lru_cache

import numpy as np
import pandas as pd

from genie.markets.profile import MarketProfile
from genie.portfolio import analytics
from genie.portfolio.classification import ClassificationMap
from genie.portfolio.config import load_portfolio_config
from genie.portfolio.metrics import daily_returns
from genie.portfolio.optimizer import covariance_matrix, optimize_mean_variance
from genie.portfolio.ranking import (
    StockFactorInputs,
    expected_returns_from_scores,
    rank_stocks,
    top_n_per_industry,
)
from genie.portfolio.xray import Directive

_SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2, "good": 3}
#: Turnover penalty for the X-Ray optimiser — deliberately high so directives are
#: incremental *tilts* of the user's book, not a from-scratch rebuild.
_ANCHOR_TURNOVER = 4.0


@dataclass(slots=True)
class Move:
    """One position change the optimiser proposes."""

    symbol: str
    name: str
    sector: str
    action: str        # add | increase | reduce | trim | exit | hold
    current: float
    target: float
    delta: float


@dataclass(slots=True)
class OptimisedPlan:
    """Optimiser output translated for the investor."""

    available: bool
    method: str
    moves: list[Move] = field(default_factory=list)
    directives: list[Directive] = field(default_factory=list)
    # before → after portfolio metrics
    div_before: float = 0.0
    div_after: float = 0.0
    hhi_before: float = 0.0
    hhi_after: float = 0.0
    vol_before: float = 0.0
    vol_after: float = 0.0
    fit_before: float = 0.0
    fit_after: float = 0.0
    n_before: int = 0
    n_after: int = 0
    turnover: float = 0.0
    exp_return: float = 0.0
    reason: str = ""


@dataclass(slots=True)
class _UniverseData:
    prices: pd.DataFrame
    factors: StockFactorInputs
    cmap: ClassificationMap
    rets: pd.DataFrame
    cov_full: pd.DataFrame


@lru_cache(maxsize=2)
def _universe_data(profile_key: str) -> _UniverseData | None:
    """Fetch + derive the (user-independent) universe inputs once per process."""
    from genie.ingestion.yfinance_client import fetch_ohlcv
    from genie.markets.profile import get_profile

    profile = get_profile(profile_key)
    symbols = list(profile.classification)
    try:
        df = fetch_ohlcv(symbols, period="2y", interval="1d")
    except Exception:
        return None
    if df is None or df.empty:
        return None

    close = df.pivot(index="date", columns="symbol", values="close").astype(float)
    close = close.dropna(axis=1, thresh=int(len(close) * 0.8)).ffill().dropna()
    if close.shape[1] < 12 or len(close) < 60:
        return None
    vol = (
        df.pivot(index="date", columns="symbol", values="volume")
        .astype(float).reindex(columns=close.columns).ffill()
    )
    liquidity = (close * vol).tail(63).mean()

    n = len(close)
    daily = close.pct_change()
    mom6 = close.iloc[-1] / close.iloc[-min(126, n - 1)] - 1.0
    mom12 = close.iloc[-1] / close.iloc[-min(252, n - 1)] - 1.0
    annvol = daily.tail(min(252, n)).std() * np.sqrt(252)
    factors = StockFactorInputs(
        earnings_growth=mom12,
        quality=(-annvol),
        liquidity=liquidity,
        momentum=mom6,
        rel_strength=mom6 - float(mom6.mean()),
    )
    rows = [
        {"symbol": s, "sector": profile.sector_of(s), "industry": profile.industry_of(s)}
        for s in close.columns
    ]
    cmap = ClassificationMap.from_frame(pd.DataFrame(rows))
    rets = np.log(close / close.shift(1)).dropna()
    cov_full = rets.cov() * 252.0
    return _UniverseData(close, factors, cmap, rets, cov_full)


def _fit(sector_exposure: dict[str, float], fav: set[str]) -> float:
    w = sum(v for k, v in sector_exposure.items() if k in fav)
    return round(min(100.0, w / 0.60 * 100.0), 0) if fav else 50.0


def _action(cur: float, tgt: float, cap: float) -> str:
    if tgt <= 1e-4 and cur > 1e-4:
        return "exit"
    if tgt > 1e-4 and cur <= 1e-4:
        return "add"
    if tgt > cur + 1e-3:
        return "increase"
    if cur > cap + 1e-9 and tgt < cur - 1e-3:
        return "trim"
    if tgt < cur - 1e-3:
        return "reduce"
    return "hold"


def build_optimised_plan(
    user_weights: dict[str, float],
    profile: MarketProfile,
    regime_payload: dict,
) -> OptimisedPlan:
    """Run the real optimiser on the user's book and return an investor-ready plan."""
    ud = _universe_data(profile.key)
    if ud is None:
        return OptimisedPlan(available=False, method="", reason="live universe prices unavailable")

    syms = list(ud.prices.columns)
    current = pd.Series(0.0, index=syms)
    for s, w in user_weights.items():
        ns = profile.normalise(s)
        if ns in current.index:
            current[ns] = float(w)

    # Anchor the optimiser to the user's book: keep held names in the candidate
    # set and penalise turnover heavily, so the plan is a *tilt* not a rebuild.
    method = "mean_variance"
    turnover_pen = 0.0
    try:
        cfg = load_portfolio_config()
        # High turnover penalty (incremental) + full investment (weights sum to 1,
        # so before/after diversification is a like-for-like structural comparison).
        cfg = replace(
            cfg,
            lambdas=replace(cfg.lambdas, turnover=_ANCHOR_TURNOVER),
            constraints=replace(cfg.constraints, cash_max=0.0),
        )
        turnover_pen = cfg.lambdas.turnover
        ranked = rank_stocks(ud.factors, ud.cmap, prices=ud.prices, config=cfg)
        held = [s for s in current.index if current[s] > 1e-4]
        candidates = sorted(set(top_n_per_industry(ranked, 4).index) | set(held))
        cand_prices = ud.prices[candidates]
        rets = daily_returns(cand_prices)
        cov = covariance_matrix(rets)
        mu = expected_returns_from_scores(ranked.loc[candidates], cand_prices)
        industry_of = {s: ud.cmap.industry_of(s) for s in candidates}
        sector_of = {s: ud.cmap.sector_of(s) for s in candidates}
        opt = optimize_mean_variance(
            mu, cov, industry_of, sector_of,
            prev_weights=current.reindex(candidates).fillna(0.0), config=cfg,
        )
        target = opt.weights.reindex(syms).fillna(0.0)
    except Exception:
        return OptimisedPlan(available=False, method="", reason="optimiser failed")

    cap = profile.max_stock_weight
    fav = profile.favoured_sector_set(str(regime_payload.get("regime", "")))

    # Moves (union of held + targeted), largest change first.
    moves: list[Move] = []
    for s in sorted(set(current[current > 1e-4].index) | set(target[target > 1e-4].index)):
        cur, tgt = float(current.get(s, 0.0)), float(target.get(s, 0.0))
        if cur <= 1e-4 and tgt <= 1e-4:
            continue
        moves.append(Move(
            symbol=s, name=profile.name_of(s), sector=profile.sector_of(s) or "—",
            action=_action(cur, tgt, cap), current=cur, target=tgt, delta=tgt - cur,
        ))
    moves.sort(key=lambda m: abs(m.delta), reverse=True)

    # Before → after metrics on a consistent full-universe covariance.
    cov = ud.cov_full
    cw = current[current > 0]
    tw = target[target > 0]
    sec_before = analytics.group_exposure(current, {s: profile.sector_of(s) for s in current.index})
    sec_after = analytics.group_exposure(target, {s: profile.sector_of(s) for s in target.index})

    plan = OptimisedPlan(
        available=True,
        method=method,
        moves=moves,
        div_before=analytics.diversification_score(current),
        div_after=analytics.diversification_score(target),
        hhi_before=analytics.herfindahl_index(current),
        hhi_after=analytics.herfindahl_index(target),
        vol_before=analytics.portfolio_volatility(cw, cov),
        vol_after=analytics.portfolio_volatility(tw, cov),
        fit_before=_fit(sec_before, fav),
        fit_after=_fit(sec_after, fav),
        n_before=int((current > 1e-4).sum()),
        n_after=int((target > 1e-4).sum()),
        turnover=0.5 * float((target - current).abs().sum()),
        exp_return=float((target.reindex(mu.index).fillna(0.0) * mu).sum()),
    )
    plan.directives = _plan_directives(plan, profile, str(regime_payload.get("regime", "")))
    return plan


def _pct(x: float) -> str:
    return f"{x*100:.0f}%"


def _plan_directives(plan: OptimisedPlan, profile: MarketProfile, regime: str) -> list[Directive]:
    """Translate the optimiser's moves into ranked, plain-language directives."""
    out: list[Directive] = []
    fav = profile.favoured_sector_set(regime)
    cap = profile.max_stock_weight

    # 1) Headline: the impact of rebalancing toward the model.
    div_gain = plan.div_after - plan.div_before
    out.append(Directive(
        tag="Rebalance",
        severity="good" if div_gain >= 0 else "low",
        title=(
            f"Rebalancing toward the model lifts diversification "
            f"{plan.div_before*100:.0f} → {plan.div_after*100:.0f} / 100"
        ),
        detail=(
            f"Applying the optimiser's targets moves ~{_pct(plan.turnover)} of the book and "
            f"changes estimated volatility {_pct(plan.vol_before)} → {_pct(plan.vol_after)} while "
            f"improving {regime}-regime fit {plan.fit_before:.0f} → {plan.fit_after:.0f}. "
            f"The specific moves below are scenarios, not instructions."
        ),
        metric=f"+{div_gain*100:.0f}" if div_gain >= 0 else f"{div_gain*100:.0f}",
    ))

    # 2) Top reductions/exits (largest first).
    cuts = [m for m in plan.moves if m.delta < -0.01][:2]
    for m in cuts:
        why = "sits above the 10% single-name guide" if m.current > cap + 1e-9 else (
            f"lightens {m.sector} concentration" if m.sector not in fav
            else "rebalances toward the target mix")
        out.append(Directive(
            tag="Reduce",
            severity="high" if m.current > 1.4 * cap else "medium",
            title=f"Reduce {m.name} {_pct(m.current)} → {_pct(m.target)}",
            detail=(
                f"The optimiser trims {m.name} by {abs(m.delta)*100:.0f}% because it {why}. "
                f"The freed weight is redeployed into under-represented names."
            ),
            metric=f"{m.delta*100:.0f}%",
        ))

    # 3) Top additions/increases (regime-aligned first).
    adds = [m for m in plan.moves if m.delta > 0.01]
    adds.sort(key=lambda m: (m.sector not in fav, -abs(m.delta)))
    for m in adds[:2]:
        aligned = m.sector in fav
        out.append(Directive(
            tag="Add" if m.action == "add" else "Increase",
            severity="medium" if aligned else "low",
            title=f"{'Add' if m.action == 'add' else 'Increase'} {m.name} {_pct(m.current)} → {_pct(m.target)}",
            detail=(
                f"The optimiser allocates {_pct(m.target)} to {m.name} ({m.sector})"
                + (f" — a {regime}-regime leader." if aligned else " to broaden diversification.")
            ),
            metric=f"+{m.delta*100:.0f}%",
        ))

    out.sort(key=lambda d: _SEVERITY_RANK.get(d.severity, 9))
    return out[:5]
