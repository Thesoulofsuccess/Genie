"""Steps 3 & 4 - Correlation & Diversification gates (FR-B4).

Rolling correlations are computed from *weekly* returns (prompt Step 3) over a
configurable window (default ~1y / ~2y of weekly bars). Two gates from
``weights.yaml:correlation``:

- **Inter-industry** (Step 3): average pairwise correlation *between* industry
  return series must be ``< inter_industry_max`` (default 0.70). Highly
  correlated industries are flagged for lower combined weight.
- **Intra-industry** (Step 4): average pairwise correlation *within* an
  industry must be ``> intra_industry_min`` (default 0.60), confirming the
  group co-moves and is a coherent bucket.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

import numpy as np
import pandas as pd

from genie.portfolio.classification import ClassificationMap
from genie.portfolio.config import PortfolioConfig, load_portfolio_config
from genie.portfolio.metrics import weekly_returns

#: Weekly bars in a one-/two-year correlation window (prompt Step 3).
WEEKS_1Y = 52
WEEKS_2Y = 104


@dataclass(frozen=True, slots=True)
class IndustryCorrelationReport:
    """Result of the inter-/intra-industry correlation analysis.

    Attributes:
        inter_industry_matrix: Industry x industry average correlation matrix.
        intra_industry_avg: Mean intra-industry pairwise correlation per industry.
        intra_pass: Industries meeting the ``> intra_industry_min`` gate.
        inter_violations: ``(industry_a, industry_b, corr)`` pairs breaching the
            ``< inter_industry_max`` gate.
        window_weeks: Correlation window used (weekly bars).
    """

    inter_industry_matrix: pd.DataFrame
    intra_industry_avg: pd.Series
    intra_pass: dict[str, bool]
    inter_violations: list[tuple[str, str, float]]
    window_weeks: int


def _avg_pairwise_correlation(returns: pd.DataFrame) -> float:
    """Mean of the off-diagonal entries of a correlation matrix.

    Returns NaN if fewer than two usable columns.
    """
    usable = returns.dropna(axis=1, how="all")
    if usable.shape[1] < 2:
        return float("nan")
    corr = usable.corr()
    n = corr.shape[0]
    if n < 2:
        return float("nan")
    mask = ~np.eye(n, dtype=bool)
    vals = corr.to_numpy()[mask]
    vals = vals[~np.isnan(vals)]
    return float(vals.mean()) if vals.size else float("nan")


def industry_return_series(
    prices: pd.DataFrame,
    cmap: ClassificationMap,
    window_weeks: int = WEEKS_1Y,
) -> pd.DataFrame:
    """Equal-weighted weekly industry return series.

    Args:
        prices: Wide daily price frame (symbols as columns).
        cmap: Classification map (symbol -> industry).
        window_weeks: Trailing weekly bars to keep.

    Returns:
        Wide frame: index=week, columns=industry, values=mean weekly return.
    """
    wk = weekly_returns(prices).tail(window_weeks)
    groups: dict[str, list[str]] = {}
    for sym in wk.columns:
        ind = cmap.industry_of(sym)
        if ind is not None:
            groups.setdefault(ind, []).append(sym)
    data = {ind: wk[cols].mean(axis=1) for ind, cols in groups.items()}
    return pd.DataFrame(data)


def analyze_correlations(
    prices: pd.DataFrame,
    cmap: ClassificationMap,
    window_weeks: int = WEEKS_1Y,
    config: PortfolioConfig | None = None,
) -> IndustryCorrelationReport:
    """Run the inter- and intra-industry correlation gates.

    Args:
        prices: Wide daily price frame.
        cmap: Classification map.
        window_weeks: Weekly window (use :data:`WEEKS_1Y` or :data:`WEEKS_2Y`).
        config: Portfolio config; loaded from ``weights.yaml`` if omitted.

    Returns:
        An :class:`IndustryCorrelationReport`.
    """
    cfg = config or load_portfolio_config()
    gates = cfg.correlation

    ind_returns = industry_return_series(prices, cmap, window_weeks)
    inter_matrix = ind_returns.corr() if ind_returns.shape[1] >= 2 else pd.DataFrame()

    inter_violations: list[tuple[str, str, float]] = []
    if not inter_matrix.empty:
        for a, b in combinations(inter_matrix.columns, 2):
            c = inter_matrix.loc[a, b]
            if pd.notna(c) and c >= gates.inter_industry_max:
                inter_violations.append((a, b, float(c)))
        inter_violations.sort(key=lambda t: t[2], reverse=True)

    wk = weekly_returns(prices).tail(window_weeks)
    intra_avg: dict[str, float] = {}
    for industry in sorted({cmap.industry_of(s) for s in wk.columns} - {None}):
        members = [s for s in wk.columns if cmap.industry_of(s) == industry]
        intra_avg[industry] = _avg_pairwise_correlation(wk[members])
    intra_series = pd.Series(intra_avg, name="intra_avg_corr")
    intra_pass = {
        ind: bool(pd.notna(v) and v > gates.intra_industry_min)
        for ind, v in intra_series.items()
    }

    return IndustryCorrelationReport(
        inter_industry_matrix=inter_matrix,
        intra_industry_avg=intra_series,
        intra_pass=intra_pass,
        inter_violations=inter_violations,
        window_weeks=window_weeks,
    )


def correlation_penalty_weights(report: IndustryCorrelationReport) -> pd.Series:
    """Multiplier in (0, 1] per industry: lower for highly inter-correlated ones.

    Used by the optimizer/rebalancer to shrink combined weight on industries
    that breach the inter-industry gate (prompt Step 3 guidance).
    """
    matrix = report.inter_industry_matrix
    if matrix.empty:
        return pd.Series(dtype=float)
    n = matrix.shape[0]
    mask = ~np.eye(n, dtype=bool)
    avg_offdiag = pd.Series(
        np.nanmean(np.where(mask, matrix.to_numpy(), np.nan), axis=1),
        index=matrix.index,
    )
    # Map average correlation in [-1, 1] to a penalty: higher corr -> lower weight.
    return (1.0 - avg_offdiag.clip(lower=0.0)).clip(lower=0.1)


def _self_test() -> None:
    from genie.portfolio.classification import synthetic_classification
    from genie.portfolio.metrics import synthetic_prices

    cmap = synthetic_classification(n_sectors=2, industries_per_sector=2, stocks_per_industry=4)
    prices = synthetic_prices(cmap.symbols, periods=520)
    report = analyze_correlations(prices, cmap, window_weeks=WEEKS_1Y)
    assert not report.inter_industry_matrix.empty
    assert report.intra_industry_avg.notna().any()
    assert set(report.intra_pass) == set(report.intra_industry_avg.index)
    pen = correlation_penalty_weights(report)
    assert (pen <= 1.0).all() and (pen >= 0.1).all()
    print("correlation._self_test OK")
    print("  intra avg corr:\n", report.intra_industry_avg.round(3).to_dict())
    print("  inter violations:", len(report.inter_violations))


if __name__ == "__main__":
    _self_test()
