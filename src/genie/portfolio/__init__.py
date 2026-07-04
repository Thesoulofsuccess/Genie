"""Module B - Regime-aware Portfolio Rebalancer (project Genie).

Pipeline (per ``Indian_Portfolio_Rebalancer_Prompt.md``)::

    regime input -> classification -> sector_rotation -> correlation
                 -> ranking -> optimizer -> rebalancer -> analytics

Design contracts (ERD.md sec.4):
- The regime arrives as a plain mapping ``{"date", "regime", "confidence"}``.
  This package never imports Module A directly; see :class:`RegimeInput`.
- Price / return history arrives as tidy ``pandas.DataFrame`` objects supplied
  by the data layer, so every stage is testable with synthetic data.
- All tunable parameters (sector maps, lambdas, constraints, correlation gates,
  score weights) come from ``config/weights.yaml`` - no magic numbers in code.

Each module ships a ``_self_test()`` runnable with synthetic data, e.g.::

    python -m genie.portfolio.optimizer
"""
from __future__ import annotations

from genie.portfolio.config import (
    Constraints,
    CorrelationGates,
    Lambdas,
    PortfolioConfig,
    load_portfolio_config,
)
from genie.portfolio.regime import RegimeInput

__all__ = [
    "RegimeInput",
    "PortfolioConfig",
    "Constraints",
    "CorrelationGates",
    "Lambdas",
    "load_portfolio_config",
]
