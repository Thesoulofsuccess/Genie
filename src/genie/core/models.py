"""ORM models — the physical realization of ERD.md §3.

Kept intentionally close to the ERD so the data contract is auditable.
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from genie.core.db import Base


# ---------- Reference / classification ----------
class Sector(Base):
    __tablename__ = "sector"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String, unique=True)
    industries: Mapped[list["Industry"]] = relationship(back_populates="sector")


class Industry(Base):
    __tablename__ = "industry"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String, unique=True)
    sector_id: Mapped[int] = mapped_column(ForeignKey("sector.id"))
    gics_code: Mapped[str | None] = mapped_column(String, nullable=True)
    nse_code: Mapped[str | None] = mapped_column(String, nullable=True)
    sector: Mapped[Sector] = relationship(back_populates="industries")


class Security(Base):
    __tablename__ = "security"
    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String, unique=True, index=True)
    isin: Mapped[str | None] = mapped_column(String, nullable=True)
    name: Mapped[str | None] = mapped_column(String, nullable=True)
    industry_id: Mapped[int | None] = mapped_column(ForeignKey("industry.id"), nullable=True)
    mcap: Mapped[float | None] = mapped_column(Float, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


# ---------- Macro / regime (Module A) ----------
class Indicator(Base):
    __tablename__ = "indicator"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String, unique=True, index=True)
    name: Mapped[str] = mapped_column(String)
    category: Mapped[str] = mapped_column(String)  # financial/pmi/credit/consumption/external
    weight: Mapped[float] = mapped_column(Float, default=0.0)
    z_window_years: Mapped[int] = mapped_column(Integer, default=5)


class IndicatorValue(Base):
    __tablename__ = "indicator_value"
    indicator_id: Mapped[int] = mapped_column(ForeignKey("indicator.id"), primary_key=True)
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    raw_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    zscore: Mapped[float | None] = mapped_column(Float, nullable=True)


class LEISnapshot(Base):
    __tablename__ = "lei_snapshot"
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    lei_value: Mapped[float] = mapped_column(Float)
    fin_z: Mapped[float | None] = mapped_column(Float, nullable=True)
    pmi_z: Mapped[float | None] = mapped_column(Float, nullable=True)
    credit_z: Mapped[float | None] = mapped_column(Float, nullable=True)
    consumption_z: Mapped[float | None] = mapped_column(Float, nullable=True)
    external_z: Mapped[float | None] = mapped_column(Float, nullable=True)
    fci: Mapped[float | None] = mapped_column(Float, nullable=True)


class RegimeState(Base):
    __tablename__ = "regime_state"
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    regime: Mapped[str] = mapped_column(String)  # Expansion/Slowdown/Contraction/Recovery
    confidence: Mapped[float] = mapped_column(Float)
    prob_expansion: Mapped[float | None] = mapped_column(Float, nullable=True)
    prob_slowdown: Mapped[float | None] = mapped_column(Float, nullable=True)
    prob_contraction: Mapped[float | None] = mapped_column(Float, nullable=True)
    prob_recovery: Mapped[float | None] = mapped_column(Float, nullable=True)
    risk_on_off: Mapped[str | None] = mapped_column(String, nullable=True)
    recession_prob: Mapped[float | None] = mapped_column(Float, nullable=True)


# ---------- Portfolio (Module B) ----------
class Portfolio(Base):
    __tablename__ = "portfolio"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String)
    as_of_date: Mapped[date] = mapped_column(Date)
    cash_pct: Mapped[float] = mapped_column(Float, default=0.0)
    positions: Mapped[list["Position"]] = relationship(back_populates="portfolio")


class Position(Base):
    __tablename__ = "position"
    id: Mapped[int] = mapped_column(primary_key=True)
    portfolio_id: Mapped[int] = mapped_column(ForeignKey("portfolio.id"))
    security_id: Mapped[int] = mapped_column(ForeignKey("security.id"))
    weight: Mapped[float] = mapped_column(Float)
    qty: Mapped[float | None] = mapped_column(Float, nullable=True)
    portfolio: Mapped[Portfolio] = relationship(back_populates="positions")


class RebalanceRun(Base):
    __tablename__ = "rebalance_run"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    regime_state_date: Mapped[date | None] = mapped_column(
        ForeignKey("regime_state.date"), nullable=True
    )
    portfolio_id: Mapped[int | None] = mapped_column(ForeignKey("portfolio.id"), nullable=True)
    lambda_var: Mapped[float] = mapped_column(Float, default=1.0)
    lambda_turnover: Mapped[float] = mapped_column(Float, default=1.0)
    lambda_conc: Mapped[float] = mapped_column(Float, default=1.0)
    recommendations: Mapped[list["Recommendation"]] = relationship(back_populates="run")


class Recommendation(Base):
    __tablename__ = "recommendation"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("rebalance_run.id"))
    security_id: Mapped[int] = mapped_column(ForeignKey("security.id"))
    action: Mapped[str] = mapped_column(String)  # buy/sell/increase/reduce/hold
    current_wt: Mapped[float] = mapped_column(Float, default=0.0)
    target_wt: Mapped[float] = mapped_column(Float, default=0.0)
    delta_wt: Mapped[float] = mapped_column(Float, default=0.0)
    run: Mapped[RebalanceRun] = relationship(back_populates="recommendations")


# ---------- Ops / audit ----------
class IngestionLog(Base):
    __tablename__ = "ingestion_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String, default="running")  # running/ok/error
    rows: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(String, nullable=True)

    __table_args__ = (UniqueConstraint("source", "started_at", name="uq_ingest_source_ts"),)


# ---------- ERD completion: tables flagged by the build agents ----------
class RegimeTransition(Base):
    """Quant: transitions.persist_transitions writes here (F-MODEL-2)."""

    __tablename__ = "regime_transition"
    id: Mapped[int] = mapped_column(primary_key=True)
    from_regime: Mapped[str] = mapped_column(String)
    to_regime: Mapped[str] = mapped_column(String)
    date: Mapped[date] = mapped_column(Date)
    probability: Mapped[float] = mapped_column(Float)


class PortfolioAnalytics(Base):
    """Optimizer/Frontend: 1:1 with a rebalance_run (F-MODEL-1)."""

    __tablename__ = "portfolio_analytics"
    run_id: Mapped[int] = mapped_column(ForeignKey("rebalance_run.id"), primary_key=True)
    exp_return: Mapped[float | None] = mapped_column(Float, nullable=True)
    volatility: Mapped[float | None] = mapped_column(Float, nullable=True)
    hhi: Mapped[float | None] = mapped_column(Float, nullable=True)
    diversification_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    turnover: Mapped[float | None] = mapped_column(Float, nullable=True)
    exp_drawdown: Mapped[float | None] = mapped_column(Float, nullable=True)


class StockScore(Base):
    __tablename__ = "stock_score"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("rebalance_run.id"))
    security_id: Mapped[int] = mapped_column(ForeignKey("security.id"))
    momentum: Mapped[float | None] = mapped_column(Float, nullable=True)
    earnings_growth: Mapped[float | None] = mapped_column(Float, nullable=True)
    rel_strength: Mapped[float | None] = mapped_column(Float, nullable=True)
    quality: Mapped[float | None] = mapped_column(Float, nullable=True)
    liquidity: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    rank_in_industry: Mapped[int | None] = mapped_column(Integer, nullable=True)


class SectorScore(Base):
    __tablename__ = "sector_score"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("rebalance_run.id"))
    sector_id: Mapped[int] = mapped_column(ForeignKey("sector.id"))
    rel_momentum: Mapped[float | None] = mapped_column(Float, nullable=True)
    earnings_rev: Mapped[float | None] = mapped_column(Float, nullable=True)
    rel_strength: Mapped[float | None] = mapped_column(Float, nullable=True)
    vol_trend: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_score: Mapped[float | None] = mapped_column(Float, nullable=True)


class PriceBar(Base):
    __tablename__ = "price_bar"
    security_id: Mapped[int] = mapped_column(ForeignKey("security.id"), primary_key=True)
    date: Mapped[date] = mapped_column(Date, primary_key=True)
    open: Mapped[float | None] = mapped_column(Float, nullable=True)
    high: Mapped[float | None] = mapped_column(Float, nullable=True)
    low: Mapped[float | None] = mapped_column(Float, nullable=True)
    close: Mapped[float | None] = mapped_column(Float, nullable=True)
    volume: Mapped[float | None] = mapped_column(Float, nullable=True)


class Index(Base):
    __tablename__ = "index"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String, unique=True)


class IndexMembership(Base):
    __tablename__ = "index_membership"
    id: Mapped[int] = mapped_column(primary_key=True)
    index_id: Mapped[int] = mapped_column(ForeignKey("index.id"))
    security_id: Mapped[int] = mapped_column(ForeignKey("security.id"))
    from_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    to_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    weight: Mapped[float | None] = mapped_column(Float, nullable=True)


class AppEvent(Base):
    """Generic audit trail (ERD §3)."""

    __tablename__ = "app_event"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    kind: Mapped[str] = mapped_column(String)
    payload_json: Mapped[str | None] = mapped_column(String, nullable=True)
