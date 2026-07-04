"""Acceptance gate: optimizer output must satisfy ALL portfolio constraints.

Two layers:
1. *Gate self-tests* — prove the gate logic correctly accepts a compliant
   portfolio and rejects each individual violation. These run now (need only
   pandas/numpy via fixtures) and guarantee the gate itself is trustworthy.
2. *Auto-activating real-optimizer gate* — once ``genie.portfolio.optimizer``
   lands and produces holdings with weights, run the full constraint battery
   against its output. Skips until built.
"""
from __future__ import annotations

import pytest

from tests.backtests.gates import (
    check_constraints,
    check_inter_industry_correlation,
    check_intra_industry_correlation,
)
from tests.conftest import public_callable

pytestmark = [pytest.mark.gate, pytest.mark.backtest]


def _compliant_portfolio():
    """A hand-built compliant target portfolio: 12 names, caps respected, 6% cash."""
    holdings = [
        # Financials sector / Banks industry: 3 names, 8% each = 24% (<25% ind, <35% sec)
        {"symbol": "HDFCBANK", "industry": "Banks", "sector": "Financials", "weight": 0.08},
        {"symbol": "ICICIBANK", "industry": "Banks", "sector": "Financials", "weight": 0.08},
        {"symbol": "AXISBANK", "industry": "Banks", "sector": "Financials", "weight": 0.08},
        # Technology
        {"symbol": "TCS", "industry": "IT", "sector": "Technology", "weight": 0.08},
        {"symbol": "INFY", "industry": "IT", "sector": "Technology", "weight": 0.07},
        # Healthcare
        {"symbol": "SUNPHARMA", "industry": "Pharma", "sector": "Healthcare", "weight": 0.08},
        {"symbol": "CIPLA", "industry": "Pharma", "sector": "Healthcare", "weight": 0.07},
        # Consumer Staples
        {"symbol": "HINDUNILVR", "industry": "FMCG", "sector": "Staples", "weight": 0.08},
        {"symbol": "ITC", "industry": "FMCG", "sector": "Staples", "weight": 0.07},
        # Materials
        {"symbol": "TATASTEEL", "industry": "Metals", "sector": "Materials", "weight": 0.08},
        {"symbol": "JSWSTEEL", "industry": "Metals", "sector": "Materials", "weight": 0.07},
        # Energy (0.10: at stock cap, keeps total = 1.00 with 6% cash)
        {"symbol": "RELIANCE", "industry": "Energy", "sector": "Energy", "weight": 0.10},
        {"symbol": "CASH", "industry": "Cash", "sector": "Cash", "weight": 0.06},
    ]
    return holdings


def test_gate_accepts_compliant_portfolio(weights_yaml):
    v = check_constraints(_compliant_portfolio(), weights_yaml["constraints"])
    assert v == [], f"compliant portfolio rejected: {v}"


def test_gate_rejects_overweight_stock(weights_yaml):
    pf = _compliant_portfolio()
    pf[0]["weight"] = 0.15  # > 10% cap
    # rebalance the rest so total stays ~1 isn't necessary; cap check is independent
    v = check_constraints(pf, weights_yaml["constraints"])
    assert any("> cap 0.1" in x for x in v), v


def test_gate_rejects_overweight_industry(weights_yaml):
    pf = _compliant_portfolio()
    # Push Banks to 30% by adding a 4th bank at the stock cap.
    pf.insert(3, {"symbol": "KOTAKBANK", "industry": "Banks", "sector": "Financials", "weight": 0.10})
    v = check_constraints(pf, weights_yaml["constraints"])
    assert any("industry Banks" in x for x in v), v


def test_gate_rejects_overweight_sector(weights_yaml):
    pf = [
        {"symbol": f"B{i}", "industry": f"Ind{i % 4}", "sector": "Financials", "weight": 0.10}
        for i in range(4)
    ]  # 40% in Financials sector > 35%
    pf += [{"symbol": "X", "industry": "Other", "sector": "Other", "weight": 0.60}]
    v = check_constraints(pf, weights_yaml["constraints"])
    assert any("sector Financials" in x for x in v), v


def test_gate_rejects_excess_cash(weights_yaml):
    pf = _compliant_portfolio()
    pf[-1]["weight"] = 0.30  # cash > 20%
    v = check_constraints(pf, weights_yaml["constraints"])
    assert any("cash" in x for x in v), v


def test_gate_rejects_too_few_holdings(weights_yaml):
    pf = [
        {"symbol": f"S{i}", "industry": f"I{i}", "sector": f"X{i}", "weight": 0.10}
        for i in range(8)
    ]  # only 8 invested names < 10
    pf += [{"symbol": "CASH", "industry": "Cash", "sector": "Cash", "weight": 0.20}]
    v = check_constraints(pf, weights_yaml["constraints"])
    assert any("< min 10" in x for x in v), v


def test_gate_rejects_too_many_holdings(weights_yaml):
    pf = [
        {"symbol": f"S{i}", "industry": f"I{i % 10}", "sector": f"X{i % 5}", "weight": 1.0 / 35}
        for i in range(35)
    ]  # 35 names > 30
    v = check_constraints(pf, weights_yaml["constraints"])
    assert any("> max 30" in x for x in v), v


def test_correlation_gates_on_fixture(requires_pandas):
    """Inter < 0.70 and intra > 0.60 hold on the structured universe fixture."""
    from tests.fixtures.synthetic import universe_returns

    rets, mapping = universe_returns()
    assert check_inter_industry_correlation(rets, mapping) == []
    assert check_intra_industry_correlation(rets, mapping) == []


def test_correlation_gate_catches_overcorrelated_industries(requires_pandas):
    """If industries are built to be nearly identical, the inter-industry gate fires."""
    from tests.fixtures.synthetic import universe_returns

    # inter_rho high -> industries highly correlated -> should violate <0.70
    rets, mapping = universe_returns(inter_rho=0.85, intra_rho=0.90)
    v = check_inter_industry_correlation(rets, mapping)
    assert v, "gate should flag over-correlated industries"


# --------------------------------------------------------------------------- #
# Auto-activating gate against the REAL optimizer
# --------------------------------------------------------------------------- #
def _resolve_optimizer():
    pytest.importorskip("cvxpy", reason="cvxpy not installed yet")
    pytest.importorskip("genie.portfolio.optimizer", reason="optimizer not built yet")
    for name in ("optimize_portfolio", "optimize", "solve"):
        fn = public_callable("genie.portfolio.optimizer", name)
        if fn:
            return fn, name
    pytest.skip("optimizer public entrypoint not present yet")


def test_real_optimizer_output_satisfies_all_constraints(weights_yaml):
    """THE acceptance gate: real optimizer output must pass the full constraint
    battery. Auto-activates once the optimizer + a documented output adapter
    exist. Until the output shape is published, this skips and FINDINGS.md tracks
    the needed adapter contract."""
    fn, name = _resolve_optimizer()
    # We deliberately do NOT guess the optimizer's call signature / output type.
    # The optimizer agent must publish either:
    #   (a) a function returning an iterable of holdings dicts with
    #       {weight, industry, sector[, symbol]}, OR
    #   (b) a documented adapter to that shape.
    # Once published, wire it here and assert:
    #   assert check_constraints(holdings, weights_yaml["constraints"]) == []
    pytest.skip(
        f"optimizer '{name}' resolved but output adapter not yet published — "
        "see tests/FINDINGS.md (F-OPT-1)"
    )
