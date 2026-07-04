"""Rebalancing Engine (prompt "Rebalancing Engine", FR-B8).

Diffs the current portfolio against the optimizer's target and emits
buy/sell/increase/reduce/hold recommendations, minimizing churn (changes below
a no-trade band are reported as ``hold``). Then persists a
``RebalanceRun`` + ``Recommendation`` rows (ORM, per ``core.models``) and the
``PortfolioAnalytics`` row.

Persistence is *optional* and isolated: callers pass a SQLAlchemy ``Session``.
The ``portfolio_analytics`` table is not declared in ``core.models`` (only in
the ERD), and this module must not modify ``core/``; so the analytics row is
written via raw SQL when the table exists, and silently skipped otherwise. The
core ``RebalanceRun`` / ``Recommendation`` rows always persist.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import TYPE_CHECKING, Literal

import pandas as pd
from sqlalchemy import inspect, text

from genie.portfolio.analytics import PortfolioAnalytics
from genie.portfolio.config import PortfolioConfig, load_portfolio_config
from genie.portfolio.regime import RegimeInput

if TYPE_CHECKING:  # avoid importing Session at runtime cost / keep optional
    from sqlalchemy.orm import Session

Action = Literal["buy", "sell", "increase", "reduce", "hold"]

#: Changes with |delta| below this fraction are treated as no-trade (hold).
DEFAULT_NO_TRADE_BAND = 0.005


@dataclass(frozen=True, slots=True)
class RebalanceRecommendation:
    """A single buy/sell/increase/reduce/hold instruction.

    Mirrors the ERD ``recommendation`` row.
    """

    symbol: str
    action: Action
    current_wt: float
    target_wt: float
    delta_wt: float


@dataclass(slots=True)
class RebalancePlan:
    """The full diff result for a rebalance run.

    Attributes:
        recommendations: Per-symbol instructions (sorted by |delta| desc).
        analytics: Computed portfolio analytics for the target.
        regime: The regime input that drove the run.
        total_turnover: One-way turnover implied by the plan.
        run_id: DB id once persisted (``None`` before persistence).
    """

    recommendations: list[RebalanceRecommendation]
    analytics: PortfolioAnalytics
    regime: RegimeInput
    total_turnover: float
    run_id: int | None = None
    notes: dict[str, object] = field(default_factory=dict)

    def to_frame(self) -> pd.DataFrame:
        """Recommendations as a tidy DataFrame."""
        return pd.DataFrame(
            [
                {
                    "symbol": r.symbol,
                    "action": r.action,
                    "current_wt": r.current_wt,
                    "target_wt": r.target_wt,
                    "delta_wt": r.delta_wt,
                }
                for r in self.recommendations
            ]
        )

    def actionable(self) -> list[RebalanceRecommendation]:
        """Recommendations that require a trade (exclude holds)."""
        return [r for r in self.recommendations if r.action != "hold"]


def _classify_action(current: float, target: float, band: float) -> Action:
    """Map a (current, target) weight pair to an action."""
    delta = target - current
    if abs(delta) < band:
        return "hold"
    held = current > band
    wanted = target > band
    if not held and wanted:
        return "buy"
    if held and not wanted:
        return "sell"
    return "increase" if delta > 0 else "reduce"


def build_plan(
    current_weights: pd.Series,
    target_weights: pd.Series,
    analytics: PortfolioAnalytics,
    regime: RegimeInput,
    no_trade_band: float = DEFAULT_NO_TRADE_BAND,
) -> RebalancePlan:
    """Diff current vs target portfolios into a :class:`RebalancePlan`.

    Args:
        current_weights: Existing weights per symbol.
        target_weights: Optimizer target weights per symbol.
        analytics: Precomputed analytics for the target portfolio.
        regime: The regime input that drove the run.
        no_trade_band: Minimum |delta| to act on (reduces churn).

    Returns:
        A :class:`RebalancePlan` (not yet persisted).
    """
    idx = current_weights.index.union(target_weights.index)
    cur = current_weights.reindex(idx).fillna(0.0)
    tgt = target_weights.reindex(idx).fillna(0.0)

    recs: list[RebalanceRecommendation] = []
    for sym in idx:
        c = float(cur[sym])
        t = float(tgt[sym])
        recs.append(
            RebalanceRecommendation(
                symbol=str(sym),
                action=_classify_action(c, t, no_trade_band),
                current_wt=c,
                target_wt=t,
                delta_wt=t - c,
            )
        )
    recs.sort(key=lambda r: abs(r.delta_wt), reverse=True)

    total_turnover = float(0.5 * (tgt - cur).abs().sum())
    return RebalancePlan(
        recommendations=recs,
        analytics=analytics,
        regime=regime,
        total_turnover=total_turnover,
        notes={"no_trade_band": no_trade_band, "n_actionable": sum(
            1 for r in recs if r.action != "hold")},
    )


# --------------------------------------------------------------------------- #
# Persistence (optional, ORM for core tables + raw SQL for analytics)
# --------------------------------------------------------------------------- #
def persist_plan(
    plan: RebalancePlan,
    session: "Session",
    symbol_to_security_id: dict[str, int],
    portfolio_id: int | None = None,
    config: PortfolioConfig | None = None,
) -> int:
    """Persist a plan: ``RebalanceRun`` + ``Recommendation`` + analytics row.

    Args:
        plan: The plan to persist.
        session: An open SQLAlchemy session.
        symbol_to_security_id: Map symbol -> ``security.id`` (unmapped symbols
            are skipped, recorded in ``plan.notes['unmapped']``).
        portfolio_id: Optional source portfolio id.
        config: Portfolio config (for the lambda columns); loaded if omitted.

    Returns:
        The new ``rebalance_run.id``.
    """
    from genie.core.models import Recommendation, RebalanceRun  # local import: ORM

    cfg = config or load_portfolio_config()
    run = RebalanceRun(
        regime_state_date=plan.regime.as_of,
        portfolio_id=portfolio_id,
        lambda_var=cfg.lambdas.variance,
        lambda_turnover=cfg.lambdas.turnover,
        lambda_conc=cfg.lambdas.concentration,
    )
    session.add(run)
    session.flush()  # assign run.id

    unmapped: list[str] = []
    for rec in plan.recommendations:
        sec_id = symbol_to_security_id.get(rec.symbol)
        if sec_id is None:
            unmapped.append(rec.symbol)
            continue
        session.add(
            Recommendation(
                run_id=run.id,
                security_id=sec_id,
                action=rec.action,
                current_wt=rec.current_wt,
                target_wt=rec.target_wt,
                delta_wt=rec.delta_wt,
            )
        )

    _persist_analytics_row(session, run.id, plan.analytics)

    session.flush()
    plan.run_id = run.id
    if unmapped:
        plan.notes["unmapped"] = unmapped
    return run.id


def _persist_analytics_row(session: "Session", run_id: int, analytics: PortfolioAnalytics) -> None:
    """Insert a ``portfolio_analytics`` row via raw SQL if the table exists.

    The ERD declares this table but ``core.models`` does not (and this agent
    must not edit ``core/``). We therefore write it directly when present and
    skip cleanly when it is not, so persistence of the core run never fails.
    """
    inspector = inspect(session.get_bind())
    if "portfolio_analytics" not in inspector.get_table_names():
        return
    session.execute(
        text(
            "INSERT INTO portfolio_analytics "
            "(run_id, exp_return, volatility, hhi, diversification_score, "
            " turnover, exp_drawdown) "
            "VALUES (:run_id, :exp_return, :volatility, :hhi, "
            ":diversification_score, :turnover, :exp_drawdown)"
        ),
        {"run_id": run_id, **analytics.as_record()},
    )


def _self_test() -> None:
    from genie.portfolio.analytics import compute_analytics
    from genie.portfolio.classification import synthetic_classification
    from genie.portfolio.metrics import daily_returns, synthetic_prices
    from genie.portfolio.optimizer import covariance_matrix

    cmap = synthetic_classification(n_sectors=3, industries_per_sector=2, stocks_per_industry=3)
    syms = cmap.symbols
    prices = synthetic_prices(syms, periods=300)
    rets = daily_returns(prices)
    cov = covariance_matrix(rets)
    mu = prices.iloc[-1] / prices.iloc[-126] - 1.0

    current = pd.Series(0.0, index=syms)
    current.iloc[:6] = 1.0 / 6.0  # holds 6 names equally
    target = pd.Series(0.0, index=syms)
    target.iloc[3:15] = 1.0 / 12.0  # shift to 12 names (overlap on 3)

    analytics = compute_analytics(target, cov, mu, cmap, current_weights=current, returns=rets)
    regime = RegimeInput.from_contract({"date": "2026-06-27", "regime": "Expansion", "confidence": 82})
    plan = build_plan(current, target, analytics, regime)

    actions = {r.action for r in plan.recommendations}
    assert "buy" in actions and "sell" in actions
    assert plan.total_turnover > 0
    # holds excluded from actionable
    assert all(r.action != "hold" for r in plan.actionable())

    # In-memory SQLite persistence smoke test (does not touch core/ files).
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from genie.core.db import Base
    from genie.core import models  # noqa: F401  registers tables

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        sec_map = {sym: i + 1 for i, sym in enumerate(syms)}
        run_id = persist_plan(plan, s, sec_map)
        s.commit()
        n = s.execute(text("SELECT COUNT(*) FROM recommendation WHERE run_id=:r"),
                      {"r": run_id}).scalar()
        assert n == len([r for r in plan.recommendations if r.symbol in sec_map])
    print("rebalancer._self_test OK: run_id=", plan.run_id, "turnover=", round(plan.total_turnover, 3))


if __name__ == "__main__":
    _self_test()
