"""Core ORM contract: create + round-trip every frozen entity via in-memory SQLite.

Uses the project's real ``Base`` and mapped classes (``genie.core.models``) so
this validates the actual schema, not a copy. Skips cleanly until SQLAlchemy
lands. These are the contracts Modules A and B both depend on.
"""
from __future__ import annotations

from datetime import date, datetime

import pytest

pytestmark = pytest.mark.contract


def _models():
    return pytest.importorskip(
        "genie.core.models", reason="sqlalchemy/models not importable yet"
    )


def test_sector_industry_security_hierarchy(memory_session):
    m = _models()
    sec = m.Sector(name="Financials")
    memory_session.add(sec)
    memory_session.flush()
    ind = m.Industry(name="Banks", sector_id=sec.id, nse_code="BANK")
    memory_session.add(ind)
    memory_session.flush()
    s = m.Security(symbol="HDFCBANK", isin="INE040A01034", name="HDFC Bank", industry_id=ind.id)
    memory_session.add(s)
    memory_session.commit()

    got = memory_session.query(m.Security).filter_by(symbol="HDFCBANK").one()
    assert got.industry_id == ind.id
    assert got.active is True  # default
    # hierarchy navigable
    assert memory_session.query(m.Industry).one().sector.name == "Financials"


def test_security_symbol_unique(memory_session):
    m = _models()
    from sqlalchemy.exc import IntegrityError

    memory_session.add(m.Security(symbol="DUP"))
    memory_session.commit()
    memory_session.add(m.Security(symbol="DUP"))
    with pytest.raises(IntegrityError):
        memory_session.commit()


def test_indicator_value_roundtrip(memory_session):
    m = _models()
    ind = m.Indicator(code="MFG_PMI", name="Mfg PMI", category="pmi", weight=0.25)
    memory_session.add(ind)
    memory_session.flush()
    iv = m.IndicatorValue(indicator_id=ind.id, date=date(2026, 1, 31), raw_value=53.2, zscore=0.8)
    memory_session.add(iv)
    memory_session.commit()

    got = memory_session.query(m.IndicatorValue).one()
    assert got.raw_value == pytest.approx(53.2)
    assert got.zscore == pytest.approx(0.8)


def test_lei_snapshot_roundtrip(memory_session):
    m = _models()
    snap = m.LEISnapshot(
        date=date(2026, 1, 31),
        lei_value=0.42,
        fin_z=0.5,
        pmi_z=0.3,
        credit_z=0.1,
        consumption_z=-0.2,
        external_z=0.0,
        fci=0.15,
    )
    memory_session.add(snap)
    memory_session.commit()
    got = memory_session.query(m.LEISnapshot).one()
    assert got.lei_value == pytest.approx(0.42)


def test_regime_state_full_shape(memory_session):
    """RegimeState must carry the rich A->B fields: regime, confidence, prob_*,
    risk_on_off, recession_prob (ERD §3 + the frozen A->B dict)."""
    m = _models()
    rs = m.RegimeState(
        date=date(2026, 6, 27),
        regime="Expansion",
        confidence=82.0,
        prob_expansion=0.82,
        prob_slowdown=0.10,
        prob_contraction=0.03,
        prob_recovery=0.05,
        risk_on_off="risk_on",
        recession_prob=0.12,
    )
    memory_session.add(rs)
    memory_session.commit()
    got = memory_session.query(m.RegimeState).one()
    assert got.regime == "Expansion"
    assert got.confidence == pytest.approx(82.0)
    probs = [got.prob_expansion, got.prob_slowdown, got.prob_contraction, got.prob_recovery]
    assert sum(probs) == pytest.approx(1.0, abs=1e-6)
    assert got.risk_on_off == "risk_on"


def test_rebalance_run_recommendation_relationship(memory_session):
    """RebalanceRun -> Recommendation cascade and the action enum domain."""
    m = _models()
    rs = m.RegimeState(date=date(2026, 6, 27), regime="Expansion", confidence=80.0)
    sec = m.Security(symbol="INFY")
    memory_session.add_all([rs, sec])
    memory_session.flush()

    run = m.RebalanceRun(
        regime_state_date=rs.date,
        lambda_var=1.0,
        lambda_turnover=0.5,
        lambda_conc=0.5,
    )
    memory_session.add(run)
    memory_session.flush()

    rec = m.Recommendation(
        run_id=run.id,
        security_id=sec.id,
        action="buy",
        current_wt=0.0,
        target_wt=0.05,
        delta_wt=0.05,
    )
    memory_session.add(rec)
    memory_session.commit()

    got_run = memory_session.query(m.RebalanceRun).one()
    assert len(got_run.recommendations) == 1
    assert got_run.recommendations[0].action == "buy"
    assert got_run.regime_state_date == date(2026, 6, 27)


@pytest.mark.parametrize("action", ["buy", "sell", "increase", "reduce", "hold"])
def test_recommendation_action_domain(memory_session, action):
    """All five action labels from the spec must persist (string domain check)."""
    m = _models()
    run = m.RebalanceRun()
    sec = m.Security(symbol=f"SYM_{action}")
    memory_session.add_all([run, sec])
    memory_session.flush()
    memory_session.add(
        m.Recommendation(run_id=run.id, security_id=sec.id, action=action,
                         current_wt=0.05, target_wt=0.05, delta_wt=0.0)
    )
    memory_session.commit()
    assert memory_session.query(m.Recommendation).filter_by(action=action).count() == 1


def test_portfolio_position_relationship(memory_session):
    m = _models()
    pf = m.Portfolio(name="Current", as_of_date=date(2026, 6, 27), cash_pct=0.06)
    sec = m.Security(symbol="TCS")
    memory_session.add_all([pf, sec])
    memory_session.flush()
    memory_session.add(m.Position(portfolio_id=pf.id, security_id=sec.id, weight=0.08, qty=10))
    memory_session.commit()
    got = memory_session.query(m.Portfolio).one()
    assert len(got.positions) == 1
    assert got.positions[0].weight == pytest.approx(0.08)


def test_ingestion_log_audit_row(memory_session):
    m = _models()
    log = m.IngestionLog(source="nse", status="ok", rows=500, finished_at=datetime.utcnow())
    memory_session.add(log)
    memory_session.commit()
    assert memory_session.query(m.IngestionLog).filter_by(source="nse").one().rows == 500


def test_all_erd_tables_present(memory_session):
    """Guard against schema drift: every ERD core table must be mapped."""
    from genie.core.db import Base

    tables = set(Base.metadata.tables.keys())
    expected = {
        "sector", "industry", "security",
        "indicator", "indicator_value", "lei_snapshot", "regime_state",
        "portfolio", "position", "rebalance_run", "recommendation",
        "ingestion_log",
    }
    missing = expected - tables
    assert not missing, f"ERD tables not mapped in models.py: {sorted(missing)}"
