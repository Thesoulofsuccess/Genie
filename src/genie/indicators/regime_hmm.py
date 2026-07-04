"""Hidden Markov Model regime detector over the standardized indicator panel.

Fits a :class:`hmmlearn.hmm.GaussianHMM` with ``n_states == 4`` to the z-scored
indicator panel, then **maps the unlabelled latent states onto the four named
regimes by economic logic**: rank states by their mean LEI (the model's most
economically meaningful axis) and assign, lowest-LEI-first, to the canonical
order ``Contraction < Recovery < Slowdown < Expansion``.

Why that order? Mean-LEI alone separates "weak" (Contraction/Recovery) from
"strong" (Slowdown/Expansion) halves. Within each half we break ties by LEI
*slope* (rising → the recovering/expanding member, falling → the contracting/
slowing member), which is the same growth-direction logic the rules engine uses.

``hmmlearn`` is imported lazily so this module loads even while deps are still
installing; :func:`fit_hmm` raises a clear error only if actually invoked without it.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np
import pandas as pd

from genie.indicators import RANDOM_SEED, REGIMES

N_STATES: Final[int] = 4
DEFAULT_N_ITER: Final[int] = 200
DEFAULT_COVARIANCE: Final[str] = "diag"
LEI_COLUMN_CANDIDATES: Final[tuple[str, ...]] = ("lei", "lei_value", "financial", "fin_z")


@dataclass
class HMMResult:
    """Fitted-HMM outputs aligned to the input panel's index."""

    states: pd.Series              # hard latent-state label per date (named regime)
    posteriors: pd.DataFrame       # per-date P(regime); columns == REGIMES
    state_to_regime: dict[int, str]
    transition_matrix: pd.DataFrame  # latent transition probs, rows/cols == REGIMES
    means: pd.DataFrame            # per-state feature means (for auditability)
    log_likelihood: float
    model: object | None = None    # the underlying GaussianHMM (None if not retained)

    def latest(self) -> tuple[str, dict[str, float]]:
        """Most recent regime label and its probability vector."""
        last_idx = self.posteriors.index[-1]
        probs = {r: float(self.posteriors.loc[last_idx, r]) for r in REGIMES}
        return self.states.iloc[-1], probs


def _require_hmmlearn():
    """Lazily import GaussianHMM with a helpful error if missing."""
    try:
        from hmmlearn.hmm import GaussianHMM  # type: ignore
    except ImportError as exc:  # pragma: no cover - depends on install state
        raise ImportError(
            "regime_hmm requires 'hmmlearn'. Install it (it is a declared dependency) "
            "before calling fit_hmm()."
        ) from exc
    return GaussianHMM


def _pick_lei_column(panel: pd.DataFrame, lei: pd.Series | None) -> pd.Series:
    """Choose the series used to order states economically (mean-LEI ranking)."""
    if lei is not None:
        return lei.reindex(panel.index)
    for cand in LEI_COLUMN_CANDIDATES:
        if cand in panel.columns:
            return panel[cand]
    # Fallback: equal-weight composite of all features as a crude growth proxy.
    return panel.mean(axis=1)


def _map_states_to_regimes(
    state_seq: np.ndarray,
    lei_series: pd.Series,
) -> dict[int, str]:
    """Assign latent state ids to named regimes by mean-LEI then LEI-slope logic.

    1. mean LEI per state -> sort ascending. The two lowest-LEI states are the
       "weak" half (Contraction / Recovery), the two highest the "strong" half
       (Slowdown / Expansion).
    2. Within each half, the state whose dates have the higher mean LEI *slope*
       (improving growth) takes the forward-looking name (Recovery / Expansion);
       the other takes Contraction / Slowdown.
    """
    df = pd.DataFrame({"state": state_seq, "lei": lei_series.to_numpy()})
    df["slope"] = df["lei"].diff().fillna(0.0)

    stats = df.groupby("state").agg(mean_lei=("lei", "mean"), mean_slope=("slope", "mean"))
    # Ensure all observed states present even if a group is tiny.
    ordered = stats.sort_values("mean_lei")  # ascending: weakest first
    states_sorted = list(ordered.index)

    mapping: dict[int, str] = {}
    if len(states_sorted) >= 4:
        weak = states_sorted[:2]
        strong = states_sorted[2:]
        # weak half: higher slope -> Recovery, lower -> Contraction
        weak_sorted = sorted(weak, key=lambda s: stats.loc[s, "mean_slope"])
        mapping[weak_sorted[0]] = "Contraction"
        mapping[weak_sorted[1]] = "Recovery"
        # strong half: higher slope -> Expansion, lower -> Slowdown
        strong_sorted = sorted(strong, key=lambda s: stats.loc[s, "mean_slope"])
        mapping[strong_sorted[0]] = "Slowdown"
        mapping[strong_sorted[1]] = "Expansion"
    else:
        # Degenerate fit (<4 distinct states): fall back to pure mean-LEI rank
        # against the canonical worst->best ordering.
        for state, regime in zip(states_sorted, REGIMES):
            mapping[state] = regime
    return mapping


def fit_hmm(
    panel: pd.DataFrame,
    *,
    lei: pd.Series | None = None,
    n_states: int = N_STATES,
    n_iter: int = DEFAULT_N_ITER,
    covariance_type: str = DEFAULT_COVARIANCE,
    random_state: int = RANDOM_SEED,
    retain_model: bool = False,
) -> HMMResult:
    """Fit a GaussianHMM to the indicator panel and label states as regimes.

    Parameters
    ----------
    panel:
        Date-indexed z-scored feature matrix (rows = dates, cols = indicators).
        NaNs are forward/back-filled then zero-filled so the fit is well-defined.
    lei:
        Optional explicit LEI series used to economically order the latent states.
        If omitted, a sensible column from ``panel`` is used (see
        :data:`LEI_COLUMN_CANDIDATES`).
    n_states, n_iter, covariance_type, random_state:
        GaussianHMM hyperparameters. ``random_state`` is fixed for determinism.

    Returns
    -------
    HMMResult
        Named-regime state sequence, per-date posteriors, the state->regime map,
        and the (regime-relabelled) transition matrix.
    """
    GaussianHMM = _require_hmmlearn()

    feats = panel.copy().astype(float)
    feats = feats.ffill().bfill().fillna(0.0)
    x = feats.to_numpy()

    model = GaussianHMM(
        n_components=n_states,
        covariance_type=covariance_type,
        n_iter=n_iter,
        random_state=random_state,
    )
    model.fit(x)
    log_lik = float(model.score(x))
    hidden = model.predict(x)
    posterior = model.predict_proba(x)  # shape (T, n_states)

    lei_series = _pick_lei_column(feats, lei)
    state_to_regime = _map_states_to_regimes(hidden, lei_series)

    # Named hard-state sequence.
    states = pd.Series([state_to_regime[s] for s in hidden], index=panel.index, name="regime")

    # Posterior columns relabelled & reordered to canonical REGIMES.
    post_named = pd.DataFrame(index=panel.index)
    for state_id, regime in state_to_regime.items():
        col = post_named.get(regime)
        contrib = posterior[:, state_id]
        post_named[regime] = contrib if col is None else post_named[regime] + contrib
    for r in REGIMES:  # guarantee every regime column exists
        if r not in post_named.columns:
            post_named[r] = 0.0
    post_named = post_named[list(REGIMES)]

    # Transition matrix relabelled to regimes (collapse duplicate names if any).
    tmat = pd.DataFrame(model.transmat_)
    tmat.index = [state_to_regime[i] for i in tmat.index]
    tmat.columns = [state_to_regime[i] for i in tmat.columns]
    tmat = tmat.groupby(level=0).sum().T.groupby(level=0).sum().T
    tmat = tmat.reindex(index=list(REGIMES), columns=list(REGIMES)).fillna(0.0)

    means = pd.DataFrame(model.means_, columns=feats.columns)
    means.index = [state_to_regime.get(i, f"state_{i}") for i in means.index]

    return HMMResult(
        states=states,
        posteriors=post_named,
        state_to_regime=state_to_regime,
        transition_matrix=tmat,
        means=means,
        log_likelihood=log_lik,
        model=model if retain_model else None,
    )


def _synthetic_panel(seed: int = RANDOM_SEED) -> tuple[pd.DataFrame, pd.Series]:
    """Build a 4-regime synthetic z-panel with a clear LEI cycle for testing."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2010-01-31", periods=180, freq="ME")
    # A smooth business cycle drives a latent LEI; features are noisy reflections.
    cycle = 1.5 * np.sin(np.linspace(0, 6 * np.pi, len(idx)))
    lei = pd.Series(cycle + rng.normal(0, 0.15, len(idx)), index=idx, name="lei")
    panel = pd.DataFrame(
        {
            "lei": lei,
            "pmi_z": cycle * 0.9 + rng.normal(0, 0.2, len(idx)),
            "credit_z": np.r_[0, cycle[:-1]] * 0.7 + rng.normal(0, 0.2, len(idx)),
            "curve_z": cycle * 0.5 + rng.normal(0, 0.25, len(idx)),
            "nifty_z": cycle * 1.1 + rng.normal(0, 0.3, len(idx)),
        },
        index=idx,
    )
    return panel, lei


def _self_test() -> None:
    """Synthetic self-test. Skips the actual fit gracefully if hmmlearn absent."""
    panel, lei = _synthetic_panel()
    try:
        res = fit_hmm(panel, lei=lei, retain_model=True)
    except ImportError as exc:
        print(f"regime_hmm._self_test SKIPPED (hmmlearn not installed): {exc}")
        return
    assert set(res.posteriors.columns) == set(REGIMES)
    assert np.allclose(res.posteriors.sum(axis=1), 1.0, atol=1e-6)
    assert set(res.state_to_regime.values()) <= set(REGIMES)
    assert res.transition_matrix.shape == (4, 4)
    label, probs = res.latest()
    print("regime_hmm._self_test OK", {"latest": label, "loglik": round(res.log_likelihood, 1)})


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    _self_test()
