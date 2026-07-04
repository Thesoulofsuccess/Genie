"""Integration: full DB write/read of a rebalance audit trail.

Exercises the persistence chain the BRD requires for auditability
(BRD §6: "persist every regime read and rebalance run with inputs + timestamp"):

    RegimeState  ->  RebalanceRun (FK)  ->  Recommendation(s)

against an in-memory SQLite via the real ORM. Also verifies a PortfolioAnalytics
analogue once that model exists (it is in the ERD but may not be mapped yet — the
test skips and FINDINGS.md logs the gap).
"""
from __future__ import annotations

from datetime import date, datetime

import pytest

pytestmark = [pytest.mark.contract, pytest.mark.integration]


def test_full_rebalance_audit_trail(memory_session):
    m = pytest.importorskip("genie.core.models")

    # Securities
    secs = [m.Security(symbol=s) for s in ("HDFCBANK", "INFY", "SUNPHARMA")]
    memory_session.add_all(secs)

    # Regime read (Module A output persisted)
    rs = m.RegimeState(date=date(2026, 6, 27), regime="Expansion", confidence=80.0,
                       prob_expansion=0.8, prob_slowdown=0.1, prob_contraction=0.05,
                       prob_recovery=0.05, risk_on_off="risk_on", recession_prob=0.1)
    memory_session.add(rs)
    memory_session.flush()

    run = m.RebalanceRun(created_at=datetime(2026, 6, 27, 9, 0),
                         regime_state_date=rs.date,
                         lambda_var=1.0, lambda_turnover=0.5, lambda_conc=0.5)
    memory_session.add(run)
    memory_session.flush()

    recs = [
        m.Recommendation(run_id=run.id, security_id=secs[0].id, action="increase",
                         current_wt=0.05, target_wt=0.09, delta_wt=0.04),
        m.Recommendation(run_id=run.id, security_id=secs[1].id, action="buy",
                         current_wt=0.0, target_wt=0.06, delta_wt=0.06),
        m.Recommendation(run_id=run.id, security_id=secs[2].id, action="reduce",
                         current_wt=0.08, target_wt=0.04, delta_wt=-0.04),
    ]
    memory_session.add_all(recs)
    memory_session.commit()

    # Read back the whole trail
    got_run = memory_session.query(m.RebalanceRun).one()
    assert got_run.regime_state_date == date(2026, 6, 27)
    assert got_run.lambda_var == pytest.approx(1.0)
    assert len(got_run.recommendations) == 3
    actions = {r.action for r in got_run.recommendations}
    assert actions == {"increase", "buy", "reduce"}
    # delta_wt sign matches action direction
    for r in got_run.recommendations:
        if r.action in ("buy", "increase"):
            assert r.delta_wt > 0
        elif r.action in ("sell", "reduce"):
            assert r.delta_wt < 0


def test_regime_history_query(memory_session):
    """Regime history must be queryable in date order (FR-A7 timeline / auditability)."""
    m = pytest.importorskip("genie.core.models")
    for d, reg in [
        (date(2026, 1, 31), "Slowdown"),
        (date(2026, 2, 28), "Contraction"),
        (date(2026, 3, 31), "Recovery"),
    ]:
        memory_session.add(m.RegimeState(date=d, regime=reg, confidence=70.0))
    memory_session.commit()

    rows = memory_session.query(m.RegimeState).order_by(m.RegimeState.date).all()
    assert [r.regime for r in rows] == ["Slowdown", "Contraction", "Recovery"]


def test_portfolio_analytics_model_present(memory_session):
    """ERD §3 specifies portfolio_analytics(run_id PK, exp_return, volatility, hhi,
    diversification_score, turnover, exp_drawdown). If not mapped yet, skip and
    record the gap in FINDINGS.md."""
    m = pytest.importorskip("genie.core.models")
    pa_cls = getattr(m, "PortfolioAnalytics", None)
    if pa_cls is None:
        pytest.skip("PortfolioAnalytics not mapped yet — see tests/FINDINGS.md")
    run = m.RebalanceRun()
    memory_session.add(run)
    memory_session.flush()
    pa = pa_cls(run_id=run.id, exp_return=0.12, volatility=0.18, hhi=0.08,
                diversification_score=0.7, turnover=0.22, exp_drawdown=-0.15)
    memory_session.add(pa)
    memory_session.commit()
    got = memory_session.query(pa_cls).one()
    assert got.volatility == pytest.approx(0.18)
