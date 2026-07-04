"""Step 5 - Stock Ranking Engine (prompt Step 5, FR-B5).

Composite Stock Score::

    Stock Score = 0.35 * Momentum
                + 0.25 * Earnings Growth
                + 0.20 * Relative Strength
                + 0.10 * Quality
                + 0.10 * Liquidity

Each factor is z-scored cross-sectionally before weighting (so raw units are
irrelevant), then stocks are ranked *within their industry* (prompt Step 5).
Factor inputs arrive as tidy frames/series; momentum and relative strength can
be derived from a price panel when not supplied, keeping the stage testable.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from genie.portfolio.classification import ClassificationMap
from genie.portfolio.config import PortfolioConfig, load_portfolio_config
from genie.portfolio.metrics import (
    annualized_volatility,
    daily_returns,
    momentum,
    relative_strength,
    zscore,
)

#: Default momentum/RS lookback in trading days (~6 months).
DEFAULT_MOMENTUM_LOOKBACK = 126


@dataclass(slots=True)
class StockFactorInputs:
    """Cross-sectional factor inputs for stock ranking.

    Series are indexed by symbol. ``momentum`` and ``rel_strength`` may be left
    ``None`` and derived from ``prices`` + ``benchmark``.

    Attributes:
        earnings_growth: Trailing/forward earnings growth per symbol.
        quality: Quality composite (e.g. ROE, low leverage) per symbol.
        liquidity: Liquidity proxy (e.g. ADV / turnover) per symbol.
        momentum: Optional precomputed momentum; derived if ``None``.
        rel_strength: Optional precomputed relative strength; derived if ``None``.
    """

    earnings_growth: pd.Series
    quality: pd.Series
    liquidity: pd.Series
    momentum: pd.Series | None = None
    rel_strength: pd.Series | None = None


def _derive_price_factors(
    prices: pd.DataFrame,
    benchmark: pd.Series | None,
    lookback: int,
) -> tuple[pd.Series, pd.Series]:
    """Derive (momentum, relative_strength) from a price panel."""
    mom = momentum(prices, lookback)
    bench = benchmark if benchmark is not None else prices.mean(axis=1)
    rs = relative_strength(prices, bench, lookback)
    return mom, rs


def rank_stocks(
    factors: StockFactorInputs,
    cmap: ClassificationMap,
    prices: pd.DataFrame | None = None,
    benchmark: pd.Series | None = None,
    lookback: int = DEFAULT_MOMENTUM_LOOKBACK,
    config: PortfolioConfig | None = None,
) -> pd.DataFrame:
    """Compute Stock Scores and within-industry ranks.

    Args:
        factors: Cross-sectional factor inputs.
        cmap: Classification map (symbol -> industry/sector).
        prices: Wide price frame; required if momentum/RS not pre-supplied.
        benchmark: Benchmark price series for relative strength; defaults to the
            cross-sectional mean of ``prices``.
        lookback: Momentum/RS lookback in trading days.
        config: Portfolio config; loaded from ``weights.yaml`` if omitted.

    Returns:
        DataFrame indexed by symbol with columns ``[industry, sector,
        z_momentum, z_earnings_growth, z_rel_strength, z_quality, z_liquidity,
        total_score, rank_in_industry, rank_overall]`` sorted by total_score
        descending.
    """
    cfg = config or load_portfolio_config()
    w = cfg.score_weights

    mom = factors.momentum
    rs = factors.rel_strength
    if mom is None or rs is None:
        if prices is None:
            raise ValueError("prices required to derive momentum/relative strength")
        derived_mom, derived_rs = _derive_price_factors(prices, benchmark, lookback)
        mom = derived_mom if mom is None else mom
        rs = derived_rs if rs is None else rs

    symbols = sorted(
        set(factors.earnings_growth.index)
        | set(factors.quality.index)
        | set(factors.liquidity.index)
        | set(mom.index)
        | set(rs.index)
    )
    # Restrict to classified symbols (universe discipline).
    symbols = [s for s in symbols if cmap.industry_of(s) is not None]

    frame = pd.DataFrame(index=pd.Index(symbols, name="symbol"))
    frame["industry"] = [cmap.industry_of(s) for s in symbols]
    frame["sector"] = [cmap.sector_of(s) for s in symbols]
    frame["z_momentum"] = zscore(mom.reindex(symbols).fillna(0.0))
    frame["z_earnings_growth"] = zscore(factors.earnings_growth.reindex(symbols).fillna(0.0))
    frame["z_rel_strength"] = zscore(rs.reindex(symbols).fillna(0.0))
    frame["z_quality"] = zscore(factors.quality.reindex(symbols).fillna(0.0))
    frame["z_liquidity"] = zscore(factors.liquidity.reindex(symbols).fillna(0.0))

    frame["total_score"] = (
        w.stock_momentum * frame["z_momentum"]
        + w.stock_earnings_growth * frame["z_earnings_growth"]
        + w.stock_rel_strength * frame["z_rel_strength"]
        + w.stock_quality * frame["z_quality"]
        + w.stock_liquidity * frame["z_liquidity"]
    )

    frame = frame.sort_values("total_score", ascending=False)
    frame["rank_overall"] = range(1, len(frame) + 1)
    frame["rank_in_industry"] = (
        frame.groupby("industry")["total_score"].rank(ascending=False, method="first").astype(int)
    )
    return frame


def top_n_per_industry(ranked: pd.DataFrame, n: int) -> pd.DataFrame:
    """Keep the top ``n`` stocks by score within each industry."""
    return ranked[ranked["rank_in_industry"] <= n].copy()


def expected_returns_from_scores(
    ranked: pd.DataFrame,
    prices: pd.DataFrame,
    blend: float = 0.5,
    horizon_days: int = 21,
    periods_per_year: int = 252,
) -> pd.Series:
    """Translate scores into an expected-return vector for the optimizer.

    Blends a score-implied tilt with realized trailing drift so the optimizer
    receives a sane, score-aware ``mu``. Output is annualized.

    Args:
        ranked: Output of :func:`rank_stocks`.
        prices: Wide price frame (for trailing drift + volatility scaling).
        blend: Weight on the score-implied component in [0, 1].
        horizon_days: Trailing window for the realized-drift component.
        periods_per_year: Annualization factor.

    Returns:
        Annualized expected-return Series indexed by symbol.
    """
    symbols = list(ranked.index)
    rets = daily_returns(prices)
    vol = annualized_volatility(rets, periods_per_year).reindex(symbols).fillna(0.0)

    # Score component: standardized score scaled by each name's volatility.
    score_z = zscore(ranked["total_score"])
    score_mu = score_z * vol

    # Realized component: annualized trailing drift.
    trailing = prices.sort_index().tail(horizon_days + 1)
    realized = (trailing.iloc[-1] / trailing.iloc[0] - 1.0) * (periods_per_year / horizon_days)
    realized_mu = realized.reindex(symbols).fillna(0.0)

    mu = blend * score_mu + (1.0 - blend) * realized_mu
    mu.name = "expected_return"
    return mu


def _self_test() -> None:
    from genie.portfolio.classification import synthetic_classification
    from genie.portfolio.metrics import synthetic_prices

    cmap = synthetic_classification(n_sectors=2, industries_per_sector=2, stocks_per_industry=5)
    syms = cmap.symbols
    prices = synthetic_prices(syms, periods=300)
    rng = pd.Series(range(len(syms)), index=syms, dtype=float)
    factors = StockFactorInputs(
        earnings_growth=rng / 10.0,
        quality=(rng % 3).astype(float),
        liquidity=(rng * 1.5),
    )
    ranked = rank_stocks(factors, cmap, prices=prices)
    assert "rank_in_industry" in ranked.columns
    # Within-industry ranks are contiguous 1..k.
    for ind, grp in ranked.groupby("industry"):
        assert sorted(grp["rank_in_industry"]) == list(range(1, len(grp) + 1))
    top2 = top_n_per_industry(ranked, 2)
    assert (top2["rank_in_industry"] <= 2).all()
    mu = expected_returns_from_scores(ranked, prices)
    assert mu.notna().all() and len(mu) == len(ranked)
    print("ranking._self_test OK:", ranked.shape, "| top2:", top2.shape)


if __name__ == "__main__":
    _self_test()
