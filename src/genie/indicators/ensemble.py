"""Module A ensemble — the A->B entry point.

:func:`regime` is THE contract surface between Module A (regime engine) and
Module B (portfolio rebalancer). It reconciles the rules-based and HMM regime
estimates into a single labelled state with a probability vector, attaches the
Risk-On/Off signal and recession probability, and (optionally) persists a
:class:`RegimeState` row.

Reconciliation logic (rules + HMM)
----------------------------------
Both estimators emit a probability vector over the four regimes:

  - rules : softmax over transparent economic-rule scores (regime_rules.classify).
  - HMM   : posterior P(regime | data) from a GaussianHMM whose latent states are
            mapped to named regimes by mean-LEI ordering (regime_hmm.fit_hmm).

We blend them as a weighted average of the two probability vectors:

      p_ensemble = w_rules * p_rules + w_hmm * p_hmm        (weights sum to 1)

then renormalise. The reported ``regime`` is ``argmax(p_ensemble)`` and
``confidence`` is that max probability on a 0-100 scale. Defaults weight the two
estimators equally (0.5/0.5); when the HMM is unavailable (deps not installed, or
too little history) we fall back to rules-only (w_hmm -> 0) so the contract still
resolves. An ``agreement`` flag records whether the two methods independently
picked the same label — a cheap confidence cross-check for the dashboard.

Emitted schema (frozen by ERD §4 / regime_state table)
------------------------------------------------------
``regime(...)`` returns a dict with EXACTLY these keys::

    {
      "date":               ISO-8601 date string,     # A->B contract key
      "regime":             str,                        # one of REGIMES
      "confidence":         float (0-100),              # A->B contract key
      "prob_expansion":     float (0-1),
      "prob_slowdown":      float (0-1),
      "prob_contraction":   float (0-1),
      "prob_recovery":      float (0-1),
      "risk_on_off":        "Risk-On" | "Risk-Off" | "Neutral",
      "recession_prob":     float (0-1),
    }

The first three keys (``date``, ``regime``, ``confidence``) are the minimal A->B
regime contract in ERD §4; the remaining keys mirror the ``regime_state`` columns
so a row can be persisted verbatim.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Final

import pandas as pd

from genie.indicators import REGIMES
from genie.indicators.recession import RecessionInputs, recession_probability
from genie.indicators.regime_rules import RegimeSignals, RuleResult, classify

# Default ensemble weights (rules vs HMM). Tunable; must be >= 0.
DEFAULT_WEIGHT_RULES: Final[float] = 0.5
DEFAULT_WEIGHT_HMM: Final[float] = 0.5

# Output key order is part of the contract — keep stable.
CONTRACT_KEYS: Final[tuple[str, ...]] = (
    "date",
    "regime",
    "confidence",
    "prob_expansion",
    "prob_slowdown",
    "prob_contraction",
    "prob_recovery",
    "risk_on_off",
    "recession_prob",
)


@dataclass(frozen=True)
class RegimeInputs:
    """Everything the ensemble needs for a single 'as of' date.

    All fields are scalars except ``hmm_probs`` (an optional pre-computed posterior
    from :func:`genie.indicators.regime_hmm.fit_hmm`). Supplying ``hmm_probs``
    keeps this module decoupled from hmmlearn — callers fit the HMM once over the
    panel and pass the latest row in, so :func:`regime` never imports hmmlearn.
    """

    as_of: date
    # Rule signals:
    lei: float
    lei_slope: float
    pmi: float
    credit_growth: float
    yield_curve: float
    nifty_vs_200dma: float
    # Risk / recession:
    risk_on_off: str = "Neutral"
    nifty_drawdown: float = 0.0
    # Optional HMM posterior over REGIMES (None => rules-only):
    hmm_probs: dict[str, float] | None = None


def _blend(
    rules_probs: dict[str, float],
    hmm_probs: dict[str, float] | None,
    w_rules: float,
    w_hmm: float,
) -> dict[str, float]:
    """Weighted-average two regime probability vectors; renormalise to 1."""
    if hmm_probs is None or w_hmm <= 0.0:
        total = sum(rules_probs.values()) or 1.0
        return {r: rules_probs.get(r, 0.0) / total for r in REGIMES}
    blended = {
        r: w_rules * rules_probs.get(r, 0.0) + w_hmm * hmm_probs.get(r, 0.0)
        for r in REGIMES
    }
    total = sum(blended.values()) or 1.0
    return {r: blended[r] / total for r in REGIMES}


def reconcile(
    rule_result: RuleResult,
    hmm_probs: dict[str, float] | None,
    *,
    weight_rules: float = DEFAULT_WEIGHT_RULES,
    weight_hmm: float = DEFAULT_WEIGHT_HMM,
) -> tuple[str, dict[str, float], bool]:
    """Reconcile rules + HMM into (regime, probs, agreement_flag).

    Returns the argmax regime, the blended probability vector, and whether the two
    estimators independently agreed on the top label.
    """
    if hmm_probs is None:
        weight_rules, weight_hmm = 1.0, 0.0
    s = weight_rules + weight_hmm
    weight_rules, weight_hmm = weight_rules / s, weight_hmm / s

    probs = _blend(rule_result.probabilities, hmm_probs, weight_rules, weight_hmm)
    regime = max(probs, key=probs.get)

    hmm_label = max(hmm_probs, key=hmm_probs.get) if hmm_probs else rule_result.regime
    agreement = rule_result.regime == hmm_label
    return regime, probs, agreement


def regime(
    inputs: RegimeInputs,
    *,
    weight_rules: float = DEFAULT_WEIGHT_RULES,
    weight_hmm: float = DEFAULT_WEIGHT_HMM,
    persist: bool = False,
    session: Any = None,
) -> dict[str, Any]:
    """Compute the reconciled regime read and return the A->B contract dict.

    Parameters
    ----------
    inputs:
        Scalar signals + optional HMM posterior for the as-of date.
    weight_rules, weight_hmm:
        Ensemble blend weights (auto-collapsed to rules-only if no HMM posterior).
    persist:
        If True, upsert a :class:`RegimeState` row (deferred DB import).
    session:
        Optional SQLAlchemy session for persistence (else a new scope is opened).

    Returns
    -------
    dict
        Keys exactly :data:`CONTRACT_KEYS` (see module docstring).
    """
    rule_result = classify(
        RegimeSignals(
            lei=inputs.lei,
            lei_slope=inputs.lei_slope,
            pmi=inputs.pmi,
            credit_growth=inputs.credit_growth,
            yield_curve=inputs.yield_curve,
            nifty_vs_200dma=inputs.nifty_vs_200dma,
        )
    )

    label, probs, _agreement = reconcile(
        rule_result,
        inputs.hmm_probs,
        weight_rules=weight_rules,
        weight_hmm=weight_hmm,
    )

    rec = recession_probability(
        RecessionInputs(
            yield_curve=inputs.yield_curve,
            lei=inputs.lei,
            lei_slope=inputs.lei_slope,
            pmi=inputs.pmi,
            credit_growth=inputs.credit_growth,
            nifty_drawdown=inputs.nifty_drawdown,
        )
    )

    confidence = round(float(probs[label]) * 100.0, 2)

    out: dict[str, Any] = {
        "date": inputs.as_of.isoformat(),
        "regime": label,
        "confidence": confidence,
        "prob_expansion": round(float(probs["Expansion"]), 6),
        "prob_slowdown": round(float(probs["Slowdown"]), 6),
        "prob_contraction": round(float(probs["Contraction"]), 6),
        "prob_recovery": round(float(probs["Recovery"]), 6),
        "risk_on_off": inputs.risk_on_off,
        "recession_prob": round(float(rec.probability), 6),
    }
    assert tuple(out.keys()) == CONTRACT_KEYS, "A->B contract key order drifted"

    if persist:
        _persist_regime_state(out, inputs.as_of, session=session)
    return out


def _persist_regime_state(payload: dict[str, Any], as_of: date, *, session=None) -> None:
    """Upsert a RegimeState row from the contract dict. Deferred DB import."""
    from genie.core.db import session_scope  # deferred
    from genie.core.models import RegimeState  # deferred

    def _write(s) -> None:
        row = s.get(RegimeState, as_of)
        if row is None:
            row = RegimeState(date=as_of, regime=payload["regime"], confidence=payload["confidence"])
            s.add(row)
        row.regime = payload["regime"]
        row.confidence = payload["confidence"]
        row.prob_expansion = payload["prob_expansion"]
        row.prob_slowdown = payload["prob_slowdown"]
        row.prob_contraction = payload["prob_contraction"]
        row.prob_recovery = payload["prob_recovery"]
        row.risk_on_off = payload["risk_on_off"]
        row.recession_prob = payload["recession_prob"]

    if session is not None:
        _write(session)
    else:
        with session_scope() as s:
            _write(s)


def _self_test() -> None:
    """Synthetic self-test of reconciliation + contract schema. No DB, no hmmlearn."""
    # Rules clearly point Expansion; HMM agrees strongly.
    inp = RegimeInputs(
        as_of=date(2026, 6, 27),
        lei=0.9, lei_slope=0.12, pmi=55, credit_growth=0.05,
        yield_curve=0.7, nifty_vs_200dma=0.06,
        risk_on_off="Risk-On", nifty_drawdown=-0.02,
        hmm_probs={"Expansion": 0.70, "Slowdown": 0.15, "Recovery": 0.10, "Contraction": 0.05},
    )
    out = regime(inp)
    assert tuple(out.keys()) == CONTRACT_KEYS
    probsum = out["prob_expansion"] + out["prob_slowdown"] + out["prob_contraction"] + out["prob_recovery"]
    assert abs(probsum - 1.0) < 1e-4, f"probs must sum to 1, got {probsum}"
    assert out["regime"] == "Expansion"
    assert 0 <= out["confidence"] <= 100
    assert 0.0 <= out["recession_prob"] <= 1.0

    # Rules-only fallback (no HMM posterior) still resolves the contract.
    inp2 = RegimeInputs(
        as_of=date(2026, 6, 27),
        lei=-1.3, lei_slope=-0.15, pmi=45, credit_growth=-0.05,
        yield_curve=-0.2, nifty_vs_200dma=-0.10,
        risk_on_off="Risk-Off", nifty_drawdown=-0.22,
    )
    out2 = regime(inp2)
    assert out2["regime"] == "Contraction"
    assert out2["recession_prob"] > out["recession_prob"]

    # Disagreement case: rules say Recovery, HMM says Slowdown -> blend decides.
    inp3 = RegimeInputs(
        as_of=date(2026, 6, 27),
        lei=-0.4, lei_slope=0.2, pmi=49, credit_growth=0.0,
        yield_curve=0.3, nifty_vs_200dma=0.02,
        hmm_probs={"Slowdown": 0.55, "Recovery": 0.30, "Expansion": 0.10, "Contraction": 0.05},
    )
    out3 = regime(inp3)
    assert out3["regime"] in REGIMES
    print("ensemble._self_test OK", {
        "case1": (out["regime"], out["confidence"]),
        "case2": (out2["regime"], round(out2["recession_prob"], 2)),
        "case3": out3["regime"],
    })


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    _self_test()
