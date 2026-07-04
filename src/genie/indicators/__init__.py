"""Module A — Indian Market Regime engine (Quant/ML scope).

Public surface (the bits Module B, services, and the app consume):

- :func:`genie.indicators.ensemble.regime` — the A->B entry point. Returns the
  reconciled regime dict whose keys are frozen by ERD §4.
- :mod:`genie.indicators.transforms` — pure pandas transforms (z-score, momentum,
  breadth, % above 200DMA).
- :mod:`genie.indicators.lei` — composite Leading Economic Index.
- :mod:`genie.indicators.regime_rules` / :mod:`genie.indicators.regime_hmm` —
  the two regime estimators the ensemble reconciles.
- :mod:`genie.indicators.transitions`, :mod:`genie.indicators.recession`,
  :mod:`genie.indicators.risk_on_off`, :mod:`genie.indicators.backtest`.

Everything here depends only on the *contract* of the ingestion layer
(tidy ``DataFrame[date, value]``), never its internals, so each module is
testable against synthetic data.
"""
from __future__ import annotations

# Canonical regime vocabulary — single source of truth used everywhere in Module A.
# Ordered by economic "temperature" (worst -> best), which the HMM uses to map
# unlabelled latent states onto these names by mean-LEI ranking.
REGIMES: tuple[str, ...] = ("Contraction", "Recovery", "Slowdown", "Expansion")

# Probability-key suffixes in the A->B contract, aligned to REGIMES order is NOT
# assumed by consumers — they key by name. See ensemble.regime docstring.
PROB_KEYS: tuple[str, ...] = (
    "prob_expansion",
    "prob_slowdown",
    "prob_contraction",
    "prob_recovery",
)

RANDOM_SEED: int = 42

__all__ = ["REGIMES", "PROB_KEYS", "RANDOM_SEED"]
