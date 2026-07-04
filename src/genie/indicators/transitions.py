"""Regime transition-probability matrix estimated from a regime history.

Given a date-ordered sequence of regime labels, count first-order transitions and
normalise into a row-stochastic matrix ``P[i, j] = P(next=j | current=i)``. This
feeds the dashboard's "regime transition risk" panel and persists rows to
:class:`RegimeTransition`-style records (via :func:`persist_transitions`, deferred import).

Includes Laplace smoothing so unobserved transitions get a small non-zero prior
rather than a hard zero (important early in the history when data is sparse).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Final

import numpy as np
import pandas as pd

from genie.indicators import REGIMES

DEFAULT_SMOOTHING: Final[float] = 0.5  # Laplace/additive prior per cell


@dataclass(frozen=True)
class TransitionResult:
    """Estimated transition matrix plus the current-regime forecast."""

    matrix: pd.DataFrame                 # rows=from, cols=to, row-stochastic
    counts: pd.DataFrame                 # raw observed counts (pre-smoothing)
    next_regime_probs: dict[str, float]  # P(next | current regime), current = last in history
    expected_persistence: float          # P(stay in current regime)


def transition_matrix(
    history: pd.Series,
    *,
    smoothing: float = DEFAULT_SMOOTHING,
    regimes: tuple[str, ...] = REGIMES,
) -> TransitionResult:
    """Estimate a first-order Markov transition matrix from a regime label series.

    Parameters
    ----------
    history:
        Date-indexed (or simply ordered) Series of regime labels.
    smoothing:
        Additive prior added to every count before normalising.
    regimes:
        Canonical regime ordering for the matrix axes.

    Returns
    -------
    TransitionResult
    """
    labels = list(history.dropna().astype(str))
    idx = pd.Index(regimes, name="from")
    cols = pd.Index(regimes, name="to")
    counts = pd.DataFrame(0.0, index=idx, columns=cols)

    for cur, nxt in zip(labels[:-1], labels[1:]):
        if cur in regimes and nxt in regimes:
            counts.loc[cur, nxt] += 1.0

    smoothed = counts + smoothing
    matrix = smoothed.div(smoothed.sum(axis=1), axis=0)

    current = labels[-1] if labels else regimes[0]
    if current not in regimes:
        current = regimes[0]
    next_probs = {r: float(matrix.loc[current, r]) for r in regimes}
    persistence = float(matrix.loc[current, current])

    return TransitionResult(
        matrix=matrix,
        counts=counts,
        next_regime_probs=next_probs,
        expected_persistence=persistence,
    )


def blend_transition_priors(
    empirical: pd.DataFrame,
    hmm_transmat: pd.DataFrame | None,
    *,
    weight_hmm: float = 0.5,
) -> pd.DataFrame:
    """Blend the empirical matrix with the HMM's learned transition matrix.

    The HMM transition matrix is itself a model of regime persistence; blending it
    with the count-based estimate stabilises the forecast when history is short.
    """
    if hmm_transmat is None:
        return empirical
    aligned = hmm_transmat.reindex(index=empirical.index, columns=empirical.columns).fillna(0.0)
    blended = (1.0 - weight_hmm) * empirical + weight_hmm * aligned
    return blended.div(blended.sum(axis=1), axis=0)


def persist_transitions(result: TransitionResult, as_of: date, *, session=None) -> int:
    """Persist transition rows for ``as_of``. Deferred DB import.

    Writes one row per (from, to) pair with its probability. Tolerant of the
    ``RegimeTransition`` model not yet existing (returns 0 in that case).
    """
    try:
        from genie.core.db import session_scope  # deferred
        from genie.core.models import RegimeTransition  # type: ignore  # deferred
    except Exception:
        return 0

    def _write(s) -> int:
        n = 0
        for frm in result.matrix.index:
            for to in result.matrix.columns:
                s.add(
                    RegimeTransition(
                        from_regime=str(frm),
                        to_regime=str(to),
                        date=as_of,
                        probability=float(result.matrix.loc[frm, to]),
                    )
                )
                n += 1
        return n

    if session is not None:
        return _write(session)
    with session_scope() as s:
        return _write(s)


def _self_test() -> None:
    rng = np.random.default_rng(42)
    # Build a sticky chain (high persistence) to verify diagonal dominance.
    seq, cur = [], "Expansion"
    order = list(REGIMES)
    for _ in range(300):
        seq.append(cur)
        if rng.random() < 0.85:
            pass  # stay
        else:
            cur = order[(order.index(cur) + 1) % len(order)]
    hist = pd.Series(seq, index=pd.date_range("2000-01-31", periods=len(seq), freq="ME"))

    res = transition_matrix(hist)
    assert np.allclose(res.matrix.sum(axis=1), 1.0)
    assert abs(sum(res.next_regime_probs.values()) - 1.0) < 1e-9
    # Diagonal should dominate given the sticky generator.
    assert all(res.matrix.loc[r, r] > 0.5 for r in REGIMES)
    print(
        "transitions._self_test OK",
        {"persistence": round(res.expected_persistence, 3)},
    )


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    _self_test()
