"""Portfolio Analytics (prompt "Portfolio Analytics", FR-B8).

Computes the risk/structure metrics the dashboard and the
``portfolio_analytics`` row require:

- Portfolio volatility (annualized)
- Herfindahl-Hirschman Index (HHI) concentration
- Diversification score (effective-number-of-stocks based)
- Turnover estimate (vs a previous portfolio)
- Expected drawdown (parametric, from vol)
- Expected return (mu^T w)
- Sector / industry exposure
- Correlation matrix of holdings

All metrics derive from inputs supplied by upstream stages (weights, mu, cov,
classification), so this module is fully testable with synthetic data and never
touches the DB itself.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from genie.portfolio.classification import ClassificationMap

#: z-score for a one-sided 95% parametric drawdown estimate.
_DRAWDOWN_Z_95 = 1.645


@dataclass(slots=True)
class PortfolioAnalytics:
    """Computed analytics for one portfolio / rebalance run.

    Field names mirror the ERD ``portfolio_analytics`` table so persistence is a
    direct mapping.
    """

    exp_return: float
    volatility: float
    hhi: float
    diversification_score: float
    turnover: float
    exp_drawdown: float
    sector_exposure: dict[str, float] = field(default_factory=dict)
    industry_exposure: dict[str, float] = field(default_factory=dict)
    correlation_matrix: pd.DataFrame | None = None

    def as_record(self) -> dict[str, float]:
        """Scalar metrics as a dict (for the ``portfolio_analytics`` row)."""
        return {
            "exp_return": self.exp_return,
            "volatility": self.volatility,
            "hhi": self.hhi,
            "diversification_score": self.diversification_score,
            "turnover": self.turnover,
            "exp_drawdown": self.exp_drawdown,
        }


def herfindahl_index(weights: pd.Series) -> float:
    """HHI = sum of squared weights (invested portion only)."""
    w = weights[weights > 0].astype(float)
    return float((w**2).sum())


def diversification_score(weights: pd.Series) -> float:
    """Effective number of holdings normalized to [0, 1].

    ``1/HHI`` is the effective number of names; dividing by the actual count
    gives a 0-1 score (1 = perfectly equal-weighted).
    """
    w = weights[weights > 0]
    if w.empty:
        return 0.0
    hhi = herfindahl_index(w)
    if hhi == 0:
        return 0.0
    effective_n = 1.0 / hhi
    return float(effective_n / len(w))


def portfolio_volatility(weights: pd.Series, cov: pd.DataFrame) -> float:
    """Annualized portfolio volatility ``sqrt(w^T Sigma w)``."""
    symbols = list(weights.index)
    w = weights.to_numpy(dtype=float)
    sigma = cov.reindex(index=symbols, columns=symbols).fillna(0.0).to_numpy(dtype=float)
    var = float(w @ sigma @ w)
    return float(np.sqrt(max(var, 0.0)))


def portfolio_expected_return(weights: pd.Series, expected_returns: pd.Series) -> float:
    """Portfolio expected return ``mu^T w``."""
    mu = expected_returns.reindex(weights.index).fillna(0.0)
    return float((weights * mu).sum())


def turnover(current: pd.Series, target: pd.Series) -> float:
    """One-way turnover = 0.5 * sum |target - current| over the union of names."""
    idx = current.index.union(target.index)
    c = current.reindex(idx).fillna(0.0)
    t = target.reindex(idx).fillna(0.0)
    return float(0.5 * (t - c).abs().sum())


def expected_drawdown(volatility: float, z: float = _DRAWDOWN_Z_95) -> float:
    """Parametric expected drawdown proxy = z * annualized volatility.

    A simple, transparent stand-in for a full max-drawdown simulation; returned
    as a positive magnitude.
    """
    return float(z * volatility)


def group_exposure(weights: pd.Series, group_of: dict[str, str | None]) -> dict[str, float]:
    """Aggregate weights by group label (sector or industry)."""
    out: dict[str, float] = {}
    for sym, wt in weights.items():
        g = group_of.get(sym)
        if g is None:
            continue
        out[g] = out.get(g, 0.0) + float(wt)
    return dict(sorted(out.items(), key=lambda kv: kv[1], reverse=True))


def holdings_correlation(returns: pd.DataFrame, weights: pd.Series) -> pd.DataFrame:
    """Correlation matrix restricted to currently-held symbols."""
    held = [s for s in weights.index[weights > 0] if s in returns.columns]
    if not held:
        return pd.DataFrame()
    return returns[held].corr()


def compute_analytics(
    target_weights: pd.Series,
    cov: pd.DataFrame,
    expected_returns: pd.Series,
    cmap: ClassificationMap,
    current_weights: pd.Series | None = None,
    returns: pd.DataFrame | None = None,
) -> PortfolioAnalytics:
    """Compute the full analytics bundle for a target portfolio.

    Args:
        target_weights: Proposed weights per symbol.
        cov: Annualized covariance matrix.
        expected_returns: Expected-return vector (annualized).
        cmap: Classification map for sector/industry exposure.
        current_weights: Existing portfolio (for turnover); defaults to zero.
        returns: Optional returns frame for the holdings correlation matrix.

    Returns:
        A populated :class:`PortfolioAnalytics`.
    """
    current = current_weights if current_weights is not None else pd.Series(dtype=float)
    vol = portfolio_volatility(target_weights, cov)
    sector_of = {s: cmap.sector_of(s) for s in target_weights.index}
    industry_of = {s: cmap.industry_of(s) for s in target_weights.index}

    return PortfolioAnalytics(
        exp_return=portfolio_expected_return(target_weights, expected_returns),
        volatility=vol,
        hhi=herfindahl_index(target_weights),
        diversification_score=diversification_score(target_weights),
        turnover=turnover(current, target_weights),
        exp_drawdown=expected_drawdown(vol),
        sector_exposure=group_exposure(target_weights, sector_of),
        industry_exposure=group_exposure(target_weights, industry_of),
        correlation_matrix=(
            holdings_correlation(returns, target_weights) if returns is not None else None
        ),
    )


def _self_test() -> None:
    from genie.portfolio.classification import synthetic_classification
    from genie.portfolio.metrics import daily_returns, synthetic_prices
    from genie.portfolio.optimizer import covariance_matrix

    cmap = synthetic_classification(n_sectors=3, industries_per_sector=2, stocks_per_industry=3)
    syms = cmap.symbols
    prices = synthetic_prices(syms, periods=300)
    rets = daily_returns(prices)
    cov = covariance_matrix(rets)
    mu = prices.iloc[-1] / prices.iloc[-126] - 1.0

    # Equal-weight 12 names, 0.04 each (invested 0.48) -> rest implied cash.
    target = pd.Series(0.0, index=syms)
    target.iloc[:12] = 1.0 / 12.0
    current = pd.Series(0.0, index=syms)
    current.iloc[:8] = 1.0 / 8.0

    a = compute_analytics(target, cov, mu, cmap, current_weights=current, returns=rets)
    assert 0.0 <= a.hhi <= 1.0
    assert 0.0 <= a.diversification_score <= 1.0
    assert a.volatility > 0
    assert 0.0 <= a.turnover <= 1.0
    assert abs(sum(a.sector_exposure.values()) - target.sum()) < 1e-9
    assert a.correlation_matrix is not None and not a.correlation_matrix.empty
    # equal-weight 12 -> diversification score == 1.0
    assert abs(a.diversification_score - 1.0) < 1e-9
    print("analytics._self_test OK:", a.as_record())


if __name__ == "__main__":
    _self_test()
