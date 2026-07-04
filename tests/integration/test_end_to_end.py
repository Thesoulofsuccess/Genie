"""End-to-end integration + the F-OPT-1 acceptance gate on the REAL optimizer.

Runs the actual Module A ensemble -> Module B pipeline through the frozen A->B
contract (no mocks) and asserts the optimizer output satisfies the full
institutional constraint battery (FR-B7). This closes the adapter gap tracked in
tests/FINDINGS.md F-OPT-1.
"""
from __future__ import annotations

import pytest

from tests.backtests.gates import check_constraints

pytestmark = [pytest.mark.integration, pytest.mark.gate]


def _holdings_from_optimization(opt, cmap):
    """Adapter: optimizer weights (+ cash) -> the gate's holdings-dict shape."""
    holdings = [
        {
            "symbol": sym,
            "weight": float(w),
            "industry": cmap.industry_of(sym),
            "sector": cmap.sector_of(sym),
        }
        for sym, w in opt.weights.items()
        if float(w) > 1e-6
    ]
    holdings.append(
        {"symbol": "CASH", "industry": "Cash", "sector": "Cash", "weight": float(opt.cash)}
    )
    return holdings


def test_a_to_b_runs_end_to_end():
    """Module A -> Module B chain resolves and yields a valid plan."""
    cvxpy = pytest.importorskip("cvxpy", reason="cvxpy not installed")
    from genie.services.orchestrator import synthetic_demo

    res = synthetic_demo(method="mean_variance")

    # Module A emitted the frozen contract.
    assert res.regime["regime"] in {"Expansion", "Slowdown", "Contraction", "Recovery"}
    assert 0 <= res.regime["confidence"] <= 100
    # Module B produced a plan with recommendations.
    assert res.rebalance.plan is not None
    assert len(res.rebalance.candidates) > 0


def test_real_optimizer_output_satisfies_all_constraints(weights_yaml):
    """THE acceptance gate (FR-B7): real cvxpy optimizer output passes every
    portfolio constraint — stock<=10%, industry<=25%, sector<=35%, cash 0-20%,
    holdings 10-30, weights sum to 1."""
    pytest.importorskip("cvxpy", reason="cvxpy not installed")
    from genie.services.orchestrator import synthetic_demo

    res = synthetic_demo(method="mean_variance")
    holdings = _holdings_from_optimization(
        res.rebalance.optimization, _cmap_from_result(res)
    )
    violations = check_constraints(holdings, weights_yaml["constraints"])
    assert violations == [], f"optimizer output violated constraints: {violations}"


def _cmap_from_result(res):
    """Rebuild the same synthetic classification map the demo used."""
    from genie.portfolio.classification import synthetic_classification

    return synthetic_classification(
        n_sectors=4, industries_per_sector=2, stocks_per_industry=5
    )
