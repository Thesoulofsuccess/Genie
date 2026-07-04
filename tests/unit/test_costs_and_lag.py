"""Phase-1 honesty controls: Indian cost/tax model + backtest publication lag."""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.contract


def test_cost_model_buy_dearer_than_sell(requires_pandas):
    from genie.portfolio.costs import IndianCostModel

    m = IndianCostModel()
    # Buy side carries stamp duty, so it must cost more than the sell side.
    assert m.buy_cost_bps() > m.sell_cost_bps() > 0


def test_rebalance_cost_positive_and_annualises(requires_pandas):
    from genie.portfolio.costs import annualized_drag, rebalance_cost

    per = rebalance_cost(0.30)
    yr = annualized_drag(0.30, rebalances_per_year=12)
    assert per.transaction_cost > 0 and per.tax_drag > 0
    assert per.total == pytest.approx(per.transaction_cost + per.tax_drag)
    assert yr.total == pytest.approx(per.total * 12)
    # Zero turnover -> zero cost.
    assert rebalance_cost(0.0).total == 0.0


def test_backtest_signal_lag_changes_attribution(requires_pandas):
    """The honest (lagged) backtest must differ from the look-ahead (lag 0) one."""
    import numpy as np
    import pandas as pd

    from genie.indicators.backtest import backtest_regime_returns

    idx = pd.date_range("2016-01-31", periods=90, freq="ME")
    regimes = pd.Series(
        (["Expansion"] * 25 + ["Slowdown"] * 20 + ["Contraction"] * 20 + ["Recovery"] * 25),
        index=idx,
    )
    rng = np.random.default_rng(7)
    nifty = pd.Series(100 * np.cumprod(1 + rng.normal(0.004, 0.03, 90)), index=idx)

    oracle = backtest_regime_returns(regimes, nifty, signal_lag=0)
    honest = backtest_regime_returns(regimes, nifty, signal_lag=1)
    assert oracle.signal_lag == 0 and honest.signal_lag == 1
    # Lagging shifts which returns map to which regime -> stats move.
    assert not oracle.by_regime["mean"].equals(honest.by_regime["mean"])
    # Default is the honest (lagged) case.
    assert backtest_regime_returns(regimes, nifty).signal_lag == 1


def test_lookahead_sensitivity_shape(requires_pandas):
    import numpy as np
    import pandas as pd

    from genie.indicators.backtest import lookahead_sensitivity

    idx = pd.date_range("2016-01-31", periods=80, freq="ME")
    regimes = pd.Series(np.resize(["Expansion", "Contraction"], 80), index=idx)
    nifty = pd.Series(100 * np.cumprod(1 + np.random.default_rng(1).normal(0.003, 0.03, 80)), index=idx)

    sens = lookahead_sensitivity(regimes, nifty, lags=(0, 1, 2))
    assert list(sens.index) == [0, 1, 2]
    assert "exp_minus_con" in sens.columns


def test_rebalance_service_reports_net_of_costs():
    """Net expected return must be gross minus a positive cost+tax drag."""
    pytest.importorskip("cvxpy")
    from genie.services import rebalance_service

    a = rebalance_service.latest_analytics()
    assert {"gross_exp_return", "cost_drag_annual", "net_exp_return"} <= set(a)
    assert a["cost_drag_annual"] >= 0
    assert a["net_exp_return"] == pytest.approx(a["gross_exp_return"] - a["cost_drag_annual"])
    if a["turnover"] > 0:
        assert a["net_exp_return"] < a["gross_exp_return"]
