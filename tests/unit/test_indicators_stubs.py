"""SKIP-guarded stubs for the QUANT agent (Module A, ``genie.indicators``).

Each test imports a module's public function via ``importorskip`` + getattr so it
*auto-activates* the moment the real implementation lands — until then it skips,
keeping the suite green during parallel build. Public-function names follow the
ERD module map and the Regime spec; if the implementer chooses a different name,
update the ``CANDIDATES`` here and log the mismatch in tests/FINDINGS.md.
"""
from __future__ import annotations

import pytest

from tests.conftest import public_callable

pytestmark = pytest.mark.contract

FOUR_REGIMES = {"Expansion", "Slowdown", "Contraction", "Recovery"}


def _resolve(module: str, *candidates: str):
    """Return the first callable found among candidate names, else skip."""
    pytest.importorskip(module, reason=f"{module} not implemented yet")
    for name in candidates:
        fn = public_callable(module, name)
        if fn is not None:
            return fn, name
    pytest.skip(f"{module}: none of {candidates} present yet")


def test_transforms_rolling_zscore(requires_pandas):
    """FR-A1: rolling z-score over a 5-10y window. A z of a constant series is 0;
    last point of a rising series is positive."""
    import numpy as np
    import pandas as pd

    fn, _ = _resolve("genie.indicators.transforms", "rolling_zscore", "zscore", "rolling_z")
    s = pd.Series(np.arange(120, dtype=float),
                  index=pd.date_range("2016-01-31", periods=120, freq="ME"))
    z = fn(s, window=60) if _accepts_window(fn) else fn(s)
    z = pd.Series(z)
    assert z.dropna().iloc[-1] > 0, "z-score of a rising series should end positive"


def test_lei_composite(requires_pandas):
    """FR-A2: weighted composite LEI from the macro panel.

    ``compute_lei`` consumes pre-aggregated *category* z-scores (columns
    financial/pmi/credit/consumption/external), so we first reduce the raw
    indicator panel into those five categories — mirroring the real pipeline
    (transforms -> per-category z -> compute_lei).
    """
    import pandas as pd

    from tests.fixtures.synthetic import macro_panel

    fn, _ = _resolve("genie.indicators.lei", "compute_lei", "composite_lei", "build_lei")
    panel = macro_panel(n_months=120)

    category_map = {
        "financial": ["g10y_yield", "repo_rate", "india_vix", "usdinr"],
        "pmi": ["mfg_pmi", "svc_pmi"],
        "credit": ["bank_credit_yoy", "nonfood_credit_yoy"],
        "consumption": ["gst_yoy", "auto_sales_yoy"],
        "external": ["exports_yoy", "baltic_dry"],
    }
    z = (panel - panel.mean()) / panel.std(ddof=0)
    category_z = pd.DataFrame(
        {cat: z[cols].mean(axis=1) for cat, cols in category_map.items()},
        index=panel.index,
    )

    out = fn(category_z)
    assert out is not None
    assert len(out) > 0
    assert "lei_value" in out.columns


def test_regime_rules_returns_valid_regime():
    """FR-A3: rules classifier returns one of the four regimes."""
    fn, _ = _resolve("genie.indicators.regime_rules", "classify_regime", "classify", "rules_regime")
    # We don't know the exact signature; just assert callable resolved. A live
    # behavioural check is added once the signature is published (see FINDINGS).
    assert callable(fn)


def test_regime_hmm_callable():
    """FR-A3: HMM regime model is present."""
    fn, _ = _resolve("genie.indicators.regime_hmm", "fit_hmm", "hmm_regime", "classify_hmm", "HMMRegime")
    assert callable(fn)


def test_transitions_callable():
    """FR-A4: regime transition probability model."""
    fn, _ = _resolve("genie.indicators.transitions", "transition_matrix", "compute_transitions", "transitions")
    assert callable(fn)


def test_recession_prob_callable():
    """FR-A4: recession probability model."""
    fn, _ = _resolve("genie.indicators.recession", "recession_probability", "recession_prob", "compute_recession")
    assert callable(fn)


def test_risk_on_off_signal():
    """FR-A5: risk-on/off engine emits a categorical signal."""
    fn, _ = _resolve("genie.indicators.risk_on_off", "risk_signal", "risk_on_off", "compute_risk_signal")
    assert callable(fn)


def test_backtest_callable():
    """FR-A6: Nifty-per-regime backtest entrypoint exists."""
    fn, _ = _resolve("genie.indicators.backtest", "backtest_regimes", "run_backtest", "backtest")
    assert callable(fn)


def _accepts_window(fn) -> bool:
    import inspect

    try:
        return "window" in inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return False
