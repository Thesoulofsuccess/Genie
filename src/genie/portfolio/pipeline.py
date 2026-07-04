"""End-to-end Module B pipeline (glue for the service layer).

Chains the stages in the spec's System Flow::

    regime -> classification -> sector_rotation -> correlation
           -> ranking -> optimizer -> rebalancer (+ analytics)

This is the single function the service/orchestration layer calls. It consumes
the A->B regime contract as a plain mapping and tidy price/factor frames, so the
whole pipeline runs on synthetic data offline.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

import pandas as pd

from genie.portfolio.analytics import compute_analytics
from genie.portfolio.classification import ClassificationMap
from genie.portfolio.config import PortfolioConfig, load_portfolio_config
from genie.portfolio.metrics import daily_returns
from genie.portfolio.optimizer import (
    OptimizationResult,
    covariance_matrix,
    hrp_weights,
    optimize_max_diversification,
    optimize_mean_variance,
    optimize_min_variance,
)
from genie.portfolio.ranking import (
    StockFactorInputs,
    expected_returns_from_scores,
    rank_stocks,
    top_n_per_industry,
)
from genie.portfolio.rebalancer import RebalancePlan, build_plan
from genie.portfolio.regime import RegimeInput

#: Optimizer methods exposed through the pipeline.
OptimizerMethod = str  # "mean_variance" | "min_variance" | "max_diversification" | "hrp"


@dataclass(slots=True)
class PipelineResult:
    """Bundle returned by :func:`run_rebalance`."""

    plan: RebalancePlan
    optimization: OptimizationResult
    ranked: pd.DataFrame
    candidates: list[str]


def run_rebalance(
    regime_payload: Mapping[str, Any] | RegimeInput,
    prices: pd.DataFrame,
    factors: StockFactorInputs,
    cmap: ClassificationMap,
    current_weights: pd.Series | None = None,
    method: OptimizerMethod = "mean_variance",
    top_per_industry: int = 3,
    config: PortfolioConfig | None = None,
) -> PipelineResult:
    """Run the full regime-aware rebalance.

    Args:
        regime_payload: A->B regime contract mapping (or ``RegimeInput``).
        prices: Wide daily price frame for the candidate universe.
        factors: Stock factor inputs (momentum/RS derived from prices if absent).
        cmap: Classification map for the universe.
        current_weights: Existing portfolio weights (for turnover/diff).
        method: Optimizer to use.
        top_per_industry: Pre-filter to the top-N ranked stocks per industry,
            shrinking the optimization to a coherent candidate set.
        config: Portfolio config; loaded from ``weights.yaml`` if omitted.

    Returns:
        A :class:`PipelineResult` with the plan, optimization, and ranking.
    """
    cfg = config or load_portfolio_config()
    regime = RegimeInput.from_contract(regime_payload)
    current = current_weights if current_weights is not None else pd.Series(dtype=float)

    # Step 5: rank, then keep a coherent candidate set per industry.
    ranked = rank_stocks(factors, cmap, prices=prices, config=cfg)
    shortlist = top_n_per_industry(ranked, top_per_industry)
    candidates = list(shortlist.index)

    cand_prices = prices[candidates]
    rets = daily_returns(cand_prices)
    cov = covariance_matrix(rets)
    mu = expected_returns_from_scores(shortlist, cand_prices)

    # Step 6: optimize.
    optimization = _dispatch_optimizer(
        method, mu, cov, rets, shortlist, cmap, current, cfg
    )
    target = optimization.weights

    # Analytics + diff.
    analytics = compute_analytics(
        target, cov, mu, cmap, current_weights=current, returns=rets
    )
    plan = build_plan(current, target, analytics, regime)
    plan.notes["optimizer_method"] = method
    plan.notes["regime"] = regime.regime
    plan.notes["confidence"] = regime.confidence

    return PipelineResult(
        plan=plan, optimization=optimization, ranked=ranked, candidates=candidates
    )


def _dispatch_optimizer(
    method: OptimizerMethod,
    mu: pd.Series,
    cov: pd.DataFrame,
    rets: pd.DataFrame,
    shortlist: pd.DataFrame,
    cmap: ClassificationMap,
    current: pd.Series,
    cfg: PortfolioConfig,
) -> OptimizationResult:
    """Route to the requested optimizer constructor."""
    if method == "mean_variance":
        industry_of = {s: cmap.industry_of(s) for s in shortlist.index}
        sector_of = {s: cmap.sector_of(s) for s in shortlist.index}
        return optimize_mean_variance(
            mu, cov, industry_of, sector_of, prev_weights=current, config=cfg
        )
    if method == "min_variance":
        return optimize_min_variance(cov, config=cfg)
    if method == "max_diversification":
        return optimize_max_diversification(cov, config=cfg)
    if method == "hrp":
        return hrp_weights(rets, config=cfg)
    raise ValueError(f"unknown optimizer method: {method!r}")


def _self_test() -> None:
    from genie.portfolio.classification import synthetic_classification
    from genie.portfolio.metrics import synthetic_prices
    from genie.portfolio.optimizer import _CVXPY_AVAILABLE

    cmap = synthetic_classification(n_sectors=4, industries_per_sector=2, stocks_per_industry=5)
    syms = cmap.symbols
    prices = synthetic_prices(syms, periods=300)
    rng = pd.Series(range(len(syms)), index=syms, dtype=float)
    factors = StockFactorInputs(
        earnings_growth=rng / 20.0,
        quality=(rng % 4).astype(float),
        liquidity=rng * 2.0,
    )
    current = pd.Series(0.0, index=syms)
    current.iloc[:8] = 1.0 / 8.0
    payload = {"date": "2026-06-27", "regime": "Expansion", "confidence": 82}

    # Heuristic methods always runnable.
    for method in ("hrp", "min_variance", "max_diversification"):
        res = run_rebalance(payload, prices, factors, cmap, current_weights=current, method=method)
        assert res.plan.analytics.volatility > 0
        assert len(res.candidates) > 0
        print(f"  {method}: holdings={res.optimization.holdings()} "
              f"turnover={res.plan.total_turnover:.3f}")

    if _CVXPY_AVAILABLE:
        res = run_rebalance(payload, prices, factors, cmap, current_weights=current,
                            method="mean_variance")
        assert res.plan.analytics.exp_return is not None
        print("  mean_variance: holdings=", res.optimization.holdings())
    else:
        print("  mean_variance: SKIPPED (cvxpy not installed)")
    print("pipeline._self_test OK")


if __name__ == "__main__":
    _self_test()
