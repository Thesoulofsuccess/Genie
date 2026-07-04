"""Institutional acceptance gates — reusable validators.

These encode the BRD/spec acceptance criteria as pure functions so they can be
applied to *any* optimizer output (real or synthetic) regardless of the
implementation's internal types. Each returns a list of violation strings;
an empty list means the gate passed.

Gates encoded
-------------
* Portfolio constraints (FR-B7): stock<=10%, industry<=25%, sector<=35%,
  cash 0-20%, holdings 10-30.
* Correlation gates (FR-B4): inter-industry avg corr < 0.70,
  intra-industry avg corr > 0.60.
* Regime separation (FR-A6 / BRD goal): regime-conditioned Nifty returns must
  separate meaningfully (Expansion mean > Contraction mean, monotone-ish).

A "holding" here is a dict/row exposing at least: ``weight``, ``industry``,
``sector``. ``symbol`` optional. Cash is identified by ``industry == 'Cash'`` or
``symbol == 'CASH'``.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Iterable, Mapping

# Default gate values mirror config/weights.yaml; callers should pass the loaded
# config to stay single-source-of-truth.
DEFAULT_CONSTRAINTS = {
    "max_stock_weight": 0.10,
    "max_industry_weight": 0.25,
    "max_sector_weight": 0.35,
    "cash_min": 0.00,
    "cash_max": 0.20,
    "min_holdings": 10,
    "max_holdings": 30,
}
DEFAULT_CORR = {"inter_industry_max": 0.70, "intra_industry_min": 0.60}

_CASH_KEYS = {"cash"}


def _is_cash(h: Mapping) -> bool:
    return (
        str(h.get("industry", "")).lower() in _CASH_KEYS
        or str(h.get("symbol", "")).lower() == "cash"
        or str(h.get("sector", "")).lower() in _CASH_KEYS
    )


def check_constraints(
    holdings: Iterable[Mapping],
    constraints: Mapping = DEFAULT_CONSTRAINTS,
    *,
    tol: float = 1e-6,
) -> list[str]:
    """Return a list of constraint-violation messages (empty == pass)."""
    holdings = list(holdings)
    violations: list[str] = []
    c = constraints

    invested = [h for h in holdings if not _is_cash(h)]
    cash_w = sum(float(h["weight"]) for h in holdings if _is_cash(h))

    total = sum(float(h["weight"]) for h in holdings)
    if abs(total - 1.0) > 1e-3:
        violations.append(f"weights sum to {total:.4f}, expected 1.0")

    # Holdings count (invested names only)
    n = len(invested)
    if n < c["min_holdings"]:
        violations.append(f"holdings {n} < min {c['min_holdings']}")
    if n > c["max_holdings"]:
        violations.append(f"holdings {n} > max {c['max_holdings']}")

    # Cash band
    if cash_w < c["cash_min"] - tol:
        violations.append(f"cash {cash_w:.4f} < min {c['cash_min']}")
    if cash_w > c["cash_max"] + tol:
        violations.append(f"cash {cash_w:.4f} > max {c['cash_max']}")

    # Per-stock cap
    for h in invested:
        w = float(h["weight"])
        if w > c["max_stock_weight"] + tol:
            violations.append(
                f"stock {h.get('symbol', '?')} weight {w:.4f} > cap {c['max_stock_weight']}"
            )

    # Industry cap
    ind_w: dict[str, float] = defaultdict(float)
    for h in invested:
        ind_w[h["industry"]] += float(h["weight"])
    for ind, w in ind_w.items():
        if w > c["max_industry_weight"] + tol:
            violations.append(f"industry {ind} weight {w:.4f} > cap {c['max_industry_weight']}")

    # Sector cap
    sec_w: dict[str, float] = defaultdict(float)
    for h in invested:
        sec_w[h["sector"]] += float(h["weight"])
    for sec, w in sec_w.items():
        if w > c["max_sector_weight"] + tol:
            violations.append(f"sector {sec} weight {w:.4f} > cap {c['max_sector_weight']}")

    return violations


def check_inter_industry_correlation(
    returns_df, industry_map: Mapping[str, str], corr: Mapping = DEFAULT_CORR
) -> list[str]:
    """Average correlation between distinct industries must be < inter_industry_max.

    ``returns_df`` is a wide return matrix (columns = symbols). Industry-level
    return series are the equal-weight mean of their members, then pairwise corr
    between industries is averaged.
    """
    import pandas as pd

    violations: list[str] = []
    by_ind: dict[str, list[str]] = defaultdict(list)
    for sym in returns_df.columns:
        by_ind[industry_map[sym]].append(sym)

    ind_series = {
        ind: returns_df[cols].mean(axis=1) for ind, cols in by_ind.items() if cols
    }
    inds = list(ind_series)
    pair_corrs = []
    for i in range(len(inds)):
        for j in range(i + 1, len(inds)):
            cval = ind_series[inds[i]].corr(ind_series[inds[j]])
            if cval is not None and not pd.isna(cval):
                pair_corrs.append(cval)
    if pair_corrs:
        avg = sum(pair_corrs) / len(pair_corrs)
        if avg >= corr["inter_industry_max"]:
            violations.append(
                f"avg inter-industry corr {avg:.3f} >= max {corr['inter_industry_max']}"
            )
    return violations


def check_intra_industry_correlation(
    returns_df, industry_map: Mapping[str, str], corr: Mapping = DEFAULT_CORR
) -> list[str]:
    """Average pairwise correlation *within* each multi-member industry must be
    > intra_industry_min (cohesion requirement, FR-B4 / Rebalancer Step 4)."""
    import pandas as pd

    violations: list[str] = []
    by_ind: dict[str, list[str]] = defaultdict(list)
    for sym in returns_df.columns:
        by_ind[industry_map[sym]].append(sym)

    for ind, cols in by_ind.items():
        if len(cols) < 2:
            continue
        cm = returns_df[cols].corr()
        vals = [
            cm.iloc[i, j]
            for i in range(len(cols))
            for j in range(i + 1, len(cols))
            if not pd.isna(cm.iloc[i, j])
        ]
        if vals:
            avg = sum(vals) / len(vals)
            if avg <= corr["intra_industry_min"]:
                violations.append(
                    f"industry {ind} intra corr {avg:.3f} <= min {corr['intra_industry_min']}"
                )
    return violations


def regime_return_separation(regimes, returns) -> dict[str, float]:
    """Mean return per regime. Used by the separation gate."""
    return returns.groupby(regimes).mean().to_dict()
