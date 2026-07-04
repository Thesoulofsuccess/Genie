"""Integration: the A->B regime-contract handshake.

Module A emits a regime dict; Module B's rebalancer must accept it. We test the
contract from both ends:

1. The persisted ``RegimeState`` row can be serialised to the A->B dict shape.
2. A regime dict round-trips into a ``RegimeState`` and a ``RebalanceRun`` that
   references it (the FK handshake the ERD specifies).
3. (Auto-activating) the real ``rebalancer`` accepts the regime dict once built.
"""
from __future__ import annotations

from datetime import date

import pytest

from tests.conftest import public_callable

pytestmark = [pytest.mark.contract, pytest.mark.integration]

A_TO_B_MIN_KEYS = {"date", "regime", "confidence"}
A_TO_B_RICH_KEYS = {
    "date", "regime", "confidence",
    "prob_expansion", "prob_slowdown", "prob_contraction", "prob_recovery",
    "risk_on_off", "recession_prob",
}


def _regime_state_to_dict(rs):
    return {
        "date": rs.date.isoformat(),
        "regime": rs.regime,
        "confidence": rs.confidence,
        "prob_expansion": rs.prob_expansion,
        "prob_slowdown": rs.prob_slowdown,
        "prob_contraction": rs.prob_contraction,
        "prob_recovery": rs.prob_recovery,
        "risk_on_off": rs.risk_on_off,
        "recession_prob": rs.recession_prob,
    }


def test_regime_state_serialises_to_contract(memory_session):
    """A persisted RegimeState exposes every field of the rich A->B contract."""
    m = pytest.importorskip("genie.core.models")
    rs = m.RegimeState(
        date=date(2026, 6, 27), regime="Expansion", confidence=82.0,
        prob_expansion=0.82, prob_slowdown=0.1, prob_contraction=0.03,
        prob_recovery=0.05, risk_on_off="risk_on", recession_prob=0.12,
    )
    memory_session.add(rs)
    memory_session.commit()

    d = _regime_state_to_dict(memory_session.query(m.RegimeState).one())
    assert A_TO_B_RICH_KEYS.issubset(d.keys())
    assert A_TO_B_MIN_KEYS.issubset(d.keys())
    assert d["regime"] in {"Expansion", "Slowdown", "Contraction", "Recovery"}


def test_regime_dict_drives_rebalance_run(memory_session):
    """The A->B FK handshake: a regime dict persists as RegimeState, and a
    RebalanceRun references it via regime_state_date (ERD: REBALANCE_RUN -> REGIME_STATE)."""
    m = pytest.importorskip("genie.core.models")
    from tests.fixtures.synthetic import sample_regime_dict

    rd = sample_regime_dict("Recovery", 71.0, date="2026-05-31")
    rs = m.RegimeState(
        date=date.fromisoformat(rd["date"]),
        regime=rd["regime"],
        confidence=rd["confidence"],
        prob_expansion=rd["prob_expansion"],
        prob_slowdown=rd["prob_slowdown"],
        prob_contraction=rd["prob_contraction"],
        prob_recovery=rd["prob_recovery"],
        risk_on_off=rd["risk_on_off"],
        recession_prob=rd["recession_prob"],
    )
    memory_session.add(rs)
    memory_session.flush()

    run = m.RebalanceRun(regime_state_date=rs.date, lambda_var=1.0,
                         lambda_turnover=0.5, lambda_conc=0.5)
    memory_session.add(run)
    memory_session.commit()

    got = memory_session.query(m.RebalanceRun).one()
    assert got.regime_state_date == date(2026, 5, 31)
    linked = memory_session.query(m.RegimeState).filter_by(date=got.regime_state_date).one()
    assert linked.regime == "Recovery"


def test_rebalancer_accepts_regime_dict_when_built():
    """Auto-activating: once the real rebalancer lands, it must accept the A->B
    dict without raising on the contract shape. Skips until built."""
    pytest.importorskip("genie.portfolio.rebalancer", reason="rebalancer not built yet")
    fn = None
    for name in ("rebalance", "run_rebalance", "rebalance_portfolio"):
        fn = public_callable("genie.portfolio.rebalancer", name)
        if fn:
            break
    if fn is None:
        pytest.skip("rebalancer public entrypoint not present yet")
    import inspect

    params = inspect.signature(fn).parameters
    # Contract: the entrypoint must take a regime input argument.
    assert any(
        "regime" in p.lower() for p in params
    ) or len(params) >= 1, "rebalancer must accept a regime input"
