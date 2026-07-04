"""Typed loader for ``config/weights.yaml`` (portfolio section only).

Every numeric knob the rebalancer needs is sourced here so that no module
hard-codes a magic number. The dataclasses below mirror the ``sector_rotation``,
``lambdas``, ``constraints`` and ``correlation`` blocks of ``weights.yaml``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

# Resolve config/weights.yaml relative to repo root: src/genie/portfolio -> repo
_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_WEIGHTS_PATH = _REPO_ROOT / "config" / "weights.yaml"


@dataclass(frozen=True, slots=True)
class Lambdas:
    """Penalty coefficients for the optimizer objective (``weights.yaml:lambdas``)."""

    variance: float
    turnover: float
    concentration: float


@dataclass(frozen=True, slots=True)
class Constraints:
    """Hard portfolio constraints (``weights.yaml:constraints``)."""

    max_stock_weight: float
    max_industry_weight: float
    max_sector_weight: float
    cash_min: float
    cash_max: float
    min_holdings: int
    max_holdings: int


@dataclass(frozen=True, slots=True)
class CorrelationGates:
    """Correlation diversification gates (``weights.yaml:correlation``)."""

    inter_industry_max: float
    intra_industry_min: float


@dataclass(frozen=True, slots=True)
class ScoreWeights:
    """Composite-score component weights.

    The spec fixes these (Step 1 sector score, Step 5 stock score). They are
    kept here as named, validated constants rather than scattered literals so a
    future move into ``weights.yaml`` is a one-line change.
    """

    # Sector Score (prompt Step 1).
    sector_rel_momentum: float = 0.40
    sector_earnings_rev: float = 0.30
    sector_rel_strength: float = 0.20
    sector_vol_trend: float = 0.10
    # Stock Score (prompt Step 5).
    stock_momentum: float = 0.35
    stock_earnings_growth: float = 0.25
    stock_rel_strength: float = 0.20
    stock_quality: float = 0.10
    stock_liquidity: float = 0.10

    def __post_init__(self) -> None:
        sector_sum = (
            self.sector_rel_momentum
            + self.sector_earnings_rev
            + self.sector_rel_strength
            + self.sector_vol_trend
        )
        stock_sum = (
            self.stock_momentum
            + self.stock_earnings_growth
            + self.stock_rel_strength
            + self.stock_quality
            + self.stock_liquidity
        )
        if abs(sector_sum - 1.0) > 1e-9:
            raise ValueError(f"Sector score weights must sum to 1.0, got {sector_sum}")
        if abs(stock_sum - 1.0) > 1e-9:
            raise ValueError(f"Stock score weights must sum to 1.0, got {stock_sum}")


@dataclass(frozen=True, slots=True)
class PortfolioConfig:
    """Aggregated, validated configuration for Module B."""

    sector_rotation: dict[str, list[str]]
    lambdas: Lambdas
    constraints: Constraints
    correlation: CorrelationGates
    score_weights: ScoreWeights = field(default_factory=ScoreWeights)

    def favoured_sectors(self, regime: str) -> list[str]:
        """Sectors favoured by ``regime`` (case-insensitive); ``[]`` if unknown."""
        for name, sectors in self.sector_rotation.items():
            if name.lower() == regime.lower():
                return list(sectors)
        return []


def _coerce_constraints(raw: dict[str, float]) -> Constraints:
    return Constraints(
        max_stock_weight=float(raw["max_stock_weight"]),
        max_industry_weight=float(raw["max_industry_weight"]),
        max_sector_weight=float(raw["max_sector_weight"]),
        cash_min=float(raw["cash_min"]),
        cash_max=float(raw["cash_max"]),
        min_holdings=int(raw["min_holdings"]),
        max_holdings=int(raw["max_holdings"]),
    )


@lru_cache(maxsize=4)
def load_portfolio_config(path: str | Path | None = None) -> PortfolioConfig:
    """Load and validate the portfolio config block from ``weights.yaml``.

    Args:
        path: Optional override path to a YAML file. Defaults to the repo's
            ``config/weights.yaml``.

    Returns:
        A fully-typed, validated :class:`PortfolioConfig`.

    Raises:
        FileNotFoundError: If the YAML file is missing.
        KeyError: If a required block/key is absent.
    """
    cfg_path = Path(path) if path is not None else _DEFAULT_WEIGHTS_PATH
    if not cfg_path.exists():
        raise FileNotFoundError(f"weights config not found: {cfg_path}")

    with cfg_path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh) or {}

    lam = raw["lambdas"]
    corr = raw["correlation"]
    return PortfolioConfig(
        sector_rotation={k: list(v) for k, v in raw["sector_rotation"].items()},
        lambdas=Lambdas(
            variance=float(lam["variance"]),
            turnover=float(lam["turnover"]),
            concentration=float(lam["concentration"]),
        ),
        constraints=_coerce_constraints(raw["constraints"]),
        correlation=CorrelationGates(
            inter_industry_max=float(corr["inter_industry_max"]),
            intra_industry_min=float(corr["intra_industry_min"]),
        ),
    )


def _self_test() -> None:
    cfg = load_portfolio_config()
    assert cfg.constraints.max_stock_weight == 0.10
    assert cfg.constraints.min_holdings == 10
    assert cfg.correlation.inter_industry_max == 0.70
    assert cfg.favoured_sectors("Expansion") == ["Industrials", "Metals", "Energy", "Midcaps"]
    assert cfg.favoured_sectors("expansion") == cfg.favoured_sectors("Expansion")
    assert cfg.favoured_sectors("Nonsense") == []
    assert cfg.lambdas.variance == 1.0
    _ = ScoreWeights()  # validates weight sums
    print("config._self_test OK:", cfg.sector_rotation.keys())


if __name__ == "__main__":
    _self_test()
