"""Recession-probability model for India.

A transparent, logistic-style scoring model that maps leading-indicator stress
onto a 0-1 recession probability. We deliberately avoid an opaque black box: each
driver contributes a signed, weighted term to a logit, so the probability is fully
attributable (auditability requirement, BRD §6).

Drivers (each oriented so that *higher term => higher recession risk*):

- yield_curve   : 10Y - repo spread. Inversion (<0) is the canonical recession lead.
- lei           : composite LEI level (low/negative => risk).
- lei_slope     : LEI momentum (falling => risk).
- pmi           : composite PMI (<50 => risk).
- credit_growth : credit momentum (contracting => risk).
- nifty_drawdown: Nifty drawdown from peak (deep drawdown => risk).

Coefficients are sensible priors (not fitted to avoid over-fitting on short Indian
history per BRD risk register); they can be recalibrated once enough labelled
recession episodes are available.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np

# Logit intercept + per-driver coefficients (positive => raises recession prob).
INTERCEPT: Final[float] = -1.20
COEF: Final[dict[str, float]] = {
    "curve_inversion": 1.40,   # applied to max(0, -yield_curve) scaled
    "lei_level": 0.90,         # applied to max(0, -lei)
    "lei_fall": 0.80,          # applied to max(0, -lei_slope) scaled
    "pmi_below_50": 0.06,      # applied to max(0, 50 - pmi)
    "credit_contraction": 1.10,  # applied to max(0, -credit_growth) scaled
    "drawdown": 1.60,          # applied to max(0, -nifty_drawdown) i.e. depth
}
# Scale factors to bring raw drivers onto a comparable ~unit scale.
CURVE_SCALE: Final[float] = 1.0    # spread already in %-points
SLOPE_SCALE: Final[float] = 5.0    # LEI slope is small; amplify
CREDIT_SCALE: Final[float] = 10.0  # credit growth in fraction (0.05 = 5%)


@dataclass(frozen=True)
class RecessionInputs:
    """Scalar leading-indicator inputs for the recession model."""

    yield_curve: float
    lei: float
    lei_slope: float
    pmi: float
    credit_growth: float
    nifty_drawdown: float  # <= 0


@dataclass(frozen=True)
class RecessionResult:
    probability: float                 # 0-1
    logit: float
    contributions: dict[str, float]    # per-driver logit contribution (attribution)


def _sigmoid(x: float) -> float:
    return float(1.0 / (1.0 + np.exp(-x)))


def recession_probability(inp: RecessionInputs) -> RecessionResult:
    """Compute recession probability and its per-driver attribution."""
    terms = {
        "curve_inversion": COEF["curve_inversion"] * max(0.0, -inp.yield_curve) * CURVE_SCALE,
        "lei_level": COEF["lei_level"] * max(0.0, -inp.lei),
        "lei_fall": COEF["lei_fall"] * max(0.0, -inp.lei_slope) * SLOPE_SCALE,
        "pmi_below_50": COEF["pmi_below_50"] * max(0.0, 50.0 - inp.pmi),
        "credit_contraction": COEF["credit_contraction"] * max(0.0, -inp.credit_growth) * CREDIT_SCALE,
        "drawdown": COEF["drawdown"] * max(0.0, -inp.nifty_drawdown),
    }
    logit = INTERCEPT + sum(terms.values())
    return RecessionResult(
        probability=_sigmoid(logit),
        logit=logit,
        contributions=terms,
    )


def _self_test() -> None:
    benign = RecessionInputs(yield_curve=0.8, lei=1.0, lei_slope=0.1, pmi=56,
                             credit_growth=0.06, nifty_drawdown=-0.02)
    stressed = RecessionInputs(yield_curve=-0.4, lei=-1.3, lei_slope=-0.2, pmi=45,
                               credit_growth=-0.05, nifty_drawdown=-0.25)
    p_benign = recession_probability(benign)
    p_stress = recession_probability(stressed)
    assert 0.0 <= p_benign.probability <= 1.0
    assert p_stress.probability > p_benign.probability, "stress must raise prob"
    assert p_benign.probability < 0.35 and p_stress.probability > 0.65
    # Attribution sums (plus intercept) reconstruct the logit.
    assert abs((INTERCEPT + sum(p_stress.contributions.values())) - p_stress.logit) < 1e-9
    print(
        "recession._self_test OK",
        {"benign": round(p_benign.probability, 3), "stressed": round(p_stress.probability, 3)},
    )


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    _self_test()
