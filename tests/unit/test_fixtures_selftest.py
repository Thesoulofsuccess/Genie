"""Self-tests for the synthetic fixtures.

A validation harness is only as trustworthy as its fixtures. These assert the
synthetic builders are deterministic, internally consistent (weights sum to 1),
and have the correlation/return structure the downstream gates rely on.
"""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.contract


def test_macro_panel_deterministic(requires_pandas):
    from tests.fixtures.synthetic import macro_panel

    a = macro_panel(n_months=60)
    b = macro_panel(n_months=60)
    assert a.equals(b), "macro_panel must be deterministic for a fixed seed"
    assert list(a.columns), "panel must have indicator columns"
    assert a.index.is_monotonic_increasing


def test_nifty_prices_shape(requires_pandas):
    from tests.fixtures.synthetic import nifty_prices

    df = nifty_prices(n_days=300)
    assert set(df.columns) == {"open", "high", "low", "close", "volume"}
    # OHLC sanity: high >= max(open,close), low <= min(open,close)
    assert (df["high"] >= df[["open", "close"]].max(axis=1) - 1e-6).all()
    assert (df["low"] <= df[["open", "close"]].min(axis=1) + 1e-6).all()
    assert (df["close"] > 0).all()


def test_sample_portfolio_weights_sum_to_one(requires_pandas):
    from tests.fixtures.synthetic import sample_portfolio

    pf = sample_portfolio()
    total = pf["weight"].sum()
    assert total == pytest.approx(1.0, abs=1e-9)
    # Has a cash row within the 0-20% gate.
    cash = pf.loc[pf["symbol"] == "CASH", "weight"].iloc[0]
    assert 0.0 <= cash <= 0.20
    # Holdings count (ex-cash) within 10-30 gate.
    n = (pf["symbol"] != "CASH").sum()
    assert 10 <= n <= 30


def test_sample_regime_dict_contract():
    from tests.fixtures.synthetic import sample_regime_dict

    d = sample_regime_dict("Expansion", 82)
    # Minimal A->B contract keys.
    for k in ("date", "regime", "confidence"):
        assert k in d
    # Rich Module-A keys.
    for k in ("prob_expansion", "prob_slowdown", "prob_contraction",
              "prob_recovery", "risk_on_off", "recession_prob"):
        assert k in d
    assert 0 <= d["confidence"] <= 100
    probs = [d[f"prob_{r}"] for r in ("expansion", "slowdown", "contraction", "recovery")]
    assert sum(probs) == pytest.approx(1.0, abs=1e-6)


def test_universe_returns_correlation_structure(requires_pandas):
    """Intra-industry corr > 0.60 and inter-industry corr < 0.70 on the fixture,
    so the correlation-gate backtest has genuine signal to detect."""
    import numpy as np

    from tests.fixtures.synthetic import universe_returns

    rets, mapping = universe_returns()
    corr = rets.corr()
    intra_vals, inter_vals = [], []
    syms = list(rets.columns)
    for i in range(len(syms)):
        for j in range(i + 1, len(syms)):
            a, b = syms[i], syms[j]
            if mapping[a] == mapping[b]:
                intra_vals.append(corr.loc[a, b])
            else:
                inter_vals.append(corr.loc[a, b])
    assert np.mean(intra_vals) > 0.60, f"intra corr too low: {np.mean(intra_vals):.3f}"
    assert np.mean(inter_vals) < 0.70, f"inter corr too high: {np.mean(inter_vals):.3f}"


def test_regime_conditioned_returns_separate(requires_pandas):
    """Ground-truth: Expansion mean return > Contraction mean return in the
    fixture (the backtest separation gate must be able to recover this)."""
    from tests.fixtures.synthetic import regime_conditioned_returns

    regimes, rets = regime_conditioned_returns()
    by = rets.groupby(regimes).mean()
    assert by["Expansion"] > by["Contraction"], by.to_dict()
