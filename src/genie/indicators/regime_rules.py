"""Rules-based regime classifier (Expansion / Slowdown / Contraction / Recovery).

Encodes the Regime spec's economic logic as transparent, auditable rules over a
small set of leading signals, then scores each of the four regimes and returns
the best fit plus a soft probability vector (so it can be reconciled with the HMM).

Signals consumed (all scalar, "as of date"):

- ``lei``            : composite LEI level.
- ``lei_slope``      : recent change in LEI (rising vs falling) — distinguishes
                       Contraction (LEI low & falling) from Recovery (LEI low & rising).
- ``pmi``            : composite PMI level (>50 expansion / <50 contraction).
- ``credit_growth``  : credit-growth momentum (rising vs falling).
- ``yield_curve``    : 10Y - repo (or 10Y - 91D) spread; steepening = pro-cyclical.
- ``nifty_vs_200dma``: Nifty close / 200DMA - 1 (above/below trend).

The spec gives two worked examples (Expansion, Contraction); the four-regime
scoring below generalises them and adds Slowdown / Recovery by the standard
business-cycle quadrant logic (growth direction × growth level).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final

import numpy as np

from genie.indicators import REGIMES

# --- Rule thresholds (no inline magics; tuned to spec language) ---
PMI_NEUTRAL: Final[float] = 50.0
LEI_ZERO: Final[float] = 0.0
LEI_WEAK: Final[float] = -1.0  # below this = outright contraction territory
SLOPE_EPS: Final[float] = 1e-3  # |slope| below this is treated as flat
CURVE_FLAT: Final[float] = 0.0  # spread <= 0 => flat/inverted (recession risk)
NIFTY_TREND_EPS: Final[float] = 0.0  # >0 => above 200DMA


@dataclass(frozen=True)
class RegimeSignals:
    """Scalar inputs to the rules engine, all 'as of' a single date."""

    lei: float
    lei_slope: float
    pmi: float
    credit_growth: float
    yield_curve: float
    nifty_vs_200dma: float


@dataclass(frozen=True)
class RuleResult:
    """Output of the rules engine: hard label + soft scores."""

    regime: str
    confidence: float  # 0-100
    probabilities: dict[str, float]  # keys == REGIMES, sums to 1
    rationale: list[str] = field(default_factory=list)


def _score_expansion(s: RegimeSignals) -> tuple[float, list[str]]:
    """Growth accelerating, above trend, risk-on. Spec Expansion example."""
    score, why = 0.0, []
    if s.lei > LEI_ZERO:
        score += 1; why.append("LEI>0")
    if s.lei_slope > SLOPE_EPS:
        score += 1; why.append("LEI rising")
    if s.pmi > PMI_NEUTRAL:
        score += 1; why.append("PMI>50")
    if s.credit_growth > SLOPE_EPS:
        score += 1; why.append("credit rising")
    if s.yield_curve > CURVE_FLAT:
        score += 1; why.append("curve steep/positive")
    if s.nifty_vs_200dma > NIFTY_TREND_EPS:
        score += 1; why.append("Nifty>200DMA")
    return score, why


def _score_slowdown(s: RegimeSignals) -> tuple[float, list[str]]:
    """Growth decelerating from a still-positive level; defensives lead."""
    score, why = 0.0, []
    if s.lei > LEI_WEAK:  # not yet outright contraction
        score += 1; why.append("LEI>-1")
    if s.lei_slope < -SLOPE_EPS:
        score += 1; why.append("LEI falling")
    if s.pmi > PMI_NEUTRAL:  # still expanding but cooling
        score += 0.5; why.append("PMI>50 but cooling")
    if s.credit_growth < SLOPE_EPS:
        score += 1; why.append("credit decelerating")
    if s.yield_curve <= CURVE_FLAT:
        score += 1; why.append("curve flattening")
    return score, why


def _score_contraction(s: RegimeSignals) -> tuple[float, list[str]]:
    """GDP falling, credit contracting, breadth deteriorating. Spec Contraction example."""
    score, why = 0.0, []
    if s.lei < LEI_ZERO:
        score += 1; why.append("LEI<0")
    if s.lei_slope < -SLOPE_EPS:
        score += 1; why.append("LEI falling")
    if s.lei < LEI_WEAK:
        score += 1; why.append("LEI<-1")
    if s.pmi < PMI_NEUTRAL:
        score += 1; why.append("PMI<50")
    if s.credit_growth < -SLOPE_EPS:
        score += 1; why.append("credit contracting")
    if s.yield_curve <= CURVE_FLAT:
        score += 0.5; why.append("curve flat/inverted")
    if s.nifty_vs_200dma <= NIFTY_TREND_EPS:
        score += 1; why.append("Nifty<200DMA")
    return score, why


def _score_recovery(s: RegimeSignals) -> tuple[float, list[str]]:
    """Growth bottoming, liquidity/credit improving, cyclicals turning up."""
    score, why = 0.0, []
    if s.lei < LEI_ZERO:  # still below trend...
        score += 1; why.append("LEI<0")
    if s.lei_slope > SLOPE_EPS:  # ...but turning up
        score += 2; why.append("LEI rising off lows")
    if s.pmi < PMI_NEUTRAL:
        score += 0.5; why.append("PMI<50 but improving")
    if s.credit_growth > -SLOPE_EPS:
        score += 1; why.append("credit stabilising")
    if s.yield_curve > CURVE_FLAT:
        score += 1; why.append("curve re-steepening")
    if s.nifty_vs_200dma > NIFTY_TREND_EPS:
        score += 1; why.append("Nifty reclaiming 200DMA")
    return score, why


_SCORERS: Final[dict] = {
    "Expansion": _score_expansion,
    "Slowdown": _score_slowdown,
    "Contraction": _score_contraction,
    "Recovery": _score_recovery,
}


def classify(signals: RegimeSignals, *, temperature: float = 1.0) -> RuleResult:
    """Score all four regimes and return the best fit with soft probabilities.

    Raw rule scores are turned into a probability vector via a softmax (the
    ``temperature`` sharpens/softens it). Confidence is the winning probability
    on a 0-100 scale. The softmax makes the rules output directly comparable to
    the HMM's posterior in :mod:`genie.indicators.ensemble`.
    """
    raw: dict[str, float] = {}
    rationale: dict[str, list[str]] = {}
    for name in REGIMES:
        score, why = _SCORERS[name](signals)
        raw[name] = score
        rationale[name] = why

    scores = np.array([raw[r] for r in REGIMES], dtype=float)
    # Softmax over scores (temperature-scaled). Stable form.
    z = scores / max(temperature, 1e-6)
    z -= z.max()
    exp = np.exp(z)
    probs_arr = exp / exp.sum()
    probs = {r: float(p) for r, p in zip(REGIMES, probs_arr)}

    winner = max(probs, key=probs.get)
    return RuleResult(
        regime=winner,
        confidence=round(float(probs[winner]) * 100.0, 2),
        probabilities=probs,
        rationale=rationale[winner],
    )


def _self_test() -> None:
    """Deterministic synthetic self-test covering all four regimes."""
    cases = {
        "Expansion": RegimeSignals(lei=0.8, lei_slope=0.1, pmi=55, credit_growth=0.05,
                                   yield_curve=0.6, nifty_vs_200dma=0.08),
        "Contraction": RegimeSignals(lei=-1.4, lei_slope=-0.15, pmi=46, credit_growth=-0.04,
                                     yield_curve=-0.1, nifty_vs_200dma=-0.12),
        "Recovery": RegimeSignals(lei=-0.6, lei_slope=0.2, pmi=49, credit_growth=0.0,
                                  yield_curve=0.3, nifty_vs_200dma=0.02),
        "Slowdown": RegimeSignals(lei=0.3, lei_slope=-0.12, pmi=52, credit_growth=-0.01,
                                  yield_curve=-0.05, nifty_vs_200dma=-0.01),
    }
    for expected, sig in cases.items():
        res = classify(sig)
        assert abs(sum(res.probabilities.values()) - 1.0) < 1e-9
        assert res.regime == expected, f"expected {expected}, got {res.regime} ({res.probabilities})"
    print("regime_rules._self_test OK", {k: classify(v).regime for k, v in cases.items()})


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    _self_test()
