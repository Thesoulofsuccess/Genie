"""Acceptance gate: regime-conditioned Nifty returns must separate meaningfully.

BRD goal (regime detection) + FR-A6: "backtest shows regime-conditioned Nifty
returns separate meaningfully". We encode this as:

* Expansion mean daily return strictly > Contraction mean daily return.
* The spread (Expansion - Contraction) exceeds a minimum economic threshold.
* Risk-on regimes (Expansion, Recovery) beat risk-off (Slowdown, Contraction)
  on average.

Layer 1 runs on the synthetic regime-conditioned fixture (ground truth) so the
gate is proven. Layer 2 auto-activates against the real backtest module's output
once it lands.
"""
from __future__ import annotations

import pytest

from tests.backtests.gates import regime_return_separation
from tests.conftest import public_callable

pytestmark = [pytest.mark.gate, pytest.mark.backtest]

MIN_SPREAD = 0.0005  # ~5bps/day Expansion-minus-Contraction floor


def test_regime_separation_on_fixture(requires_pandas):
    from tests.fixtures.synthetic import regime_conditioned_returns

    regimes, rets = regime_conditioned_returns()
    means = regime_return_separation(regimes, rets)

    assert means["Expansion"] > means["Contraction"], means
    spread = means["Expansion"] - means["Contraction"]
    assert spread >= MIN_SPREAD, f"Expansion-Contraction spread {spread:.5f} < {MIN_SPREAD}"


def test_risk_on_beats_risk_off_on_fixture(requires_pandas):
    from tests.fixtures.synthetic import regime_conditioned_returns

    regimes, rets = regime_conditioned_returns()
    means = regime_return_separation(regimes, rets)
    risk_on = (means["Expansion"] + means["Recovery"]) / 2
    risk_off = (means["Slowdown"] + means["Contraction"]) / 2
    assert risk_on > risk_off, {"risk_on": risk_on, "risk_off": risk_off}


def test_all_four_regimes_have_observations(requires_pandas):
    from tests.fixtures.synthetic import regime_conditioned_returns

    regimes, _ = regime_conditioned_returns()
    counts = regimes.value_counts().to_dict()
    for r in ("Expansion", "Slowdown", "Contraction", "Recovery"):
        assert counts.get(r, 0) > 0, f"regime {r} has no observations"


# --------------------------------------------------------------------------- #
# Auto-activating gate against the REAL backtest module
# --------------------------------------------------------------------------- #
def test_real_backtest_shows_separation(requires_pandas):
    """Once ``genie.indicators.backtest`` lands, its regime-return output must
    show Expansion > Contraction. Skips until built + output shape published."""
    pytest.importorskip("genie.indicators.backtest", reason="backtest module not built yet")
    fn = None
    for name in ("backtest_regimes", "run_backtest", "backtest"):
        fn = public_callable("genie.indicators.backtest", name)
        if fn:
            break
    if fn is None:
        pytest.skip("backtest public entrypoint not present yet")
    pytest.skip(
        "backtest resolved but per-regime return output shape not yet published — "
        "see tests/FINDINGS.md (F-BT-1)"
    )
