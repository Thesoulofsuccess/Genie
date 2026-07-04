"""Step 1 - Sector Rotation Engine (prompt Step 1, FR-B2).

Two responsibilities:

1. Translate the regime into a favoured-sector list via
   ``weights.yaml:sector_rotation``.
2. Score every sector with the spec's composite::

       Sector Score = 0.40 * Relative Momentum
                    + 0.30 * Earnings Revisions
                    + 0.20 * Relative Strength
                    + 0.10 * Volume Trend

   then apply a regime tilt that boosts favoured sectors in proportion to the
   regime confidence.

Inputs are tidy frames so the stage is testable without live data.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from genie.portfolio.config import PortfolioConfig, load_portfolio_config
from genie.portfolio.metrics import minmax_scale, zscore
from genie.portfolio.regime import RegimeInput

#: Default extra tilt applied to a favoured sector at full confidence.
_FAVOURED_TILT_AT_FULL_CONFIDENCE = 0.50


@dataclass(frozen=True, slots=True)
class SectorScoreInputs:
    """Per-sector raw factor inputs for the Sector Score.

    Each is a Series indexed by sector name. Components are z-scored
    cross-sectionally before weighting, so raw units do not matter.

    Attributes:
        rel_momentum: Sector momentum vs the broad market.
        earnings_rev: Net earnings-revision breadth (up minus down).
        rel_strength: Trailing relative strength vs benchmark.
        vol_trend: Volume-trend factor (rising participation > 0).
    """

    rel_momentum: pd.Series
    earnings_rev: pd.Series
    rel_strength: pd.Series
    vol_trend: pd.Series

    def sectors(self) -> list[str]:
        """Union of sector labels across all component series."""
        idx = (
            self.rel_momentum.index.union(self.earnings_rev.index)
            .union(self.rel_strength.index)
            .union(self.vol_trend.index)
        )
        return list(idx)


def score_sectors(
    inputs: SectorScoreInputs,
    regime: RegimeInput,
    config: PortfolioConfig | None = None,
) -> pd.DataFrame:
    """Compute regime-tilted Sector Scores.

    Args:
        inputs: Raw per-sector factor series.
        regime: Validated regime signal (drives the favoured-sector tilt).
        config: Portfolio config; loaded from ``weights.yaml`` if omitted.

    Returns:
        DataFrame indexed by sector with columns:
        ``[base_score, favoured, tilt, total_score, rank]`` sorted by
        ``total_score`` descending. ``base_score`` is the pure spec composite;
        ``total_score`` adds the regime tilt.
    """
    cfg = config or load_portfolio_config()
    w = cfg.score_weights
    sectors = inputs.sectors()

    frame = pd.DataFrame(index=pd.Index(sectors, name="sector"))
    frame["z_rel_momentum"] = zscore(inputs.rel_momentum.reindex(sectors).fillna(0.0))
    frame["z_earnings_rev"] = zscore(inputs.earnings_rev.reindex(sectors).fillna(0.0))
    frame["z_rel_strength"] = zscore(inputs.rel_strength.reindex(sectors).fillna(0.0))
    frame["z_vol_trend"] = zscore(inputs.vol_trend.reindex(sectors).fillna(0.0))

    frame["base_score"] = (
        w.sector_rel_momentum * frame["z_rel_momentum"]
        + w.sector_earnings_rev * frame["z_earnings_rev"]
        + w.sector_rel_strength * frame["z_rel_strength"]
        + w.sector_vol_trend * frame["z_vol_trend"]
    )

    favoured = {s.lower() for s in cfg.favoured_sectors(regime.regime)}
    frame["favoured"] = [s.lower() in favoured for s in frame.index]

    # Tilt: scaled [0,1] base lifted for favoured sectors by confidence.
    scaled = minmax_scale(frame["base_score"])
    tilt_strength = _FAVOURED_TILT_AT_FULL_CONFIDENCE * regime.confidence_fraction
    frame["tilt"] = frame["favoured"].astype(float) * tilt_strength
    frame["total_score"] = scaled * (1.0 + frame["tilt"])

    frame = frame.sort_values("total_score", ascending=False)
    frame["rank"] = range(1, len(frame) + 1)
    return frame[
        [
            "base_score",
            "favoured",
            "tilt",
            "total_score",
            "rank",
        ]
    ]


def favoured_sectors(regime: RegimeInput, config: PortfolioConfig | None = None) -> list[str]:
    """Convenience wrapper returning the regime's favoured sectors."""
    cfg = config or load_portfolio_config()
    return cfg.favoured_sectors(regime.regime)


def _self_test() -> None:
    sectors = ["Banks", "IT", "FMCG", "Metals", "Energy", "Pharma"]
    rng_vals = [0.12, 0.03, -0.01, 0.20, 0.15, 0.05]
    inputs = SectorScoreInputs(
        rel_momentum=pd.Series(rng_vals, index=sectors),
        earnings_rev=pd.Series([0.4, 0.1, 0.0, 0.5, 0.3, 0.2], index=sectors),
        rel_strength=pd.Series([0.08, 0.02, -0.02, 0.18, 0.12, 0.04], index=sectors),
        vol_trend=pd.Series([0.1, -0.05, -0.1, 0.25, 0.2, 0.0], index=sectors),
    )
    regime = RegimeInput.from_contract(
        {"date": "2026-06-27", "regime": "Expansion", "confidence": 82}
    )
    scores = score_sectors(inputs, regime)
    assert list(scores.columns) == ["base_score", "favoured", "tilt", "total_score", "rank"]
    # Metals & Energy are favoured under Expansion -> tilt > 0.
    assert scores.loc["Metals", "tilt"] > 0.0
    assert scores.loc["IT", "tilt"] == 0.0
    assert scores["rank"].tolist() == sorted(scores["rank"].tolist())
    assert favoured_sectors(regime) == ["Industrials", "Metals", "Energy", "Midcaps"]
    print("sector_rotation._self_test OK\n", scores.round(3))


if __name__ == "__main__":
    _self_test()
