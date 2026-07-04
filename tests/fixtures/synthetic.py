"""Deterministic synthetic fixtures for the Genie validation harness.

Every builder is seeded so runs are byte-reproducible. pandas/numpy are imported
*inside* the functions (not at module top) so this module can be imported during
test collection even before those deps finish installing — the functions simply
won't be called until ``requires_pandas`` has skipped the test otherwise.

Builders
--------
* :func:`macro_panel`          - monthly macro indicator panel (z-scoreable).
* :func:`nifty_prices`         - daily Nifty index OHLCV history.
* :func:`nifty_returns`        - daily/weekly returns derived from prices.
* :func:`sample_portfolio`     - a current portfolio (weights sum ~1, has cash).
* :func:`sample_regime_dict`   - the A->B regime contract dict.
* :func:`regime_series`        - a labelled regime time series for backtests.
* :func:`universe_returns`     - wide return matrix for N synthetic stocks with
                                 a known industry block-correlation structure.

These are intentionally *realistic*: the macro panel trends through a full
cycle, Nifty returns are regime-conditioned (Expansion > Recovery > Slowdown >
Contraction in mean), and the universe has tunable intra/inter-industry
correlation so the optimizer/correlation gates have real signal to test.
"""
from __future__ import annotations

SEED = 20260627  # project date as the canonical seed

FOUR_REGIMES = ["Expansion", "Slowdown", "Contraction", "Recovery"]

# Mean daily return (bps) by regime — Expansion best, Contraction worst.
# Drives the regime-separation acceptance gate.
_REGIME_DAILY_MEAN = {
    "Expansion": 0.0007,
    "Recovery": 0.0004,
    "Slowdown": -0.0001,
    "Contraction": -0.0006,
}
_REGIME_DAILY_VOL = {
    "Expansion": 0.009,
    "Recovery": 0.011,
    "Slowdown": 0.010,
    "Contraction": 0.016,
}


def macro_panel(n_months: int = 120, seed: int = SEED):
    """Monthly macro indicator panel: DatetimeIndex x indicator columns.

    Columns map to the five LEI categories so a real LEI builder can z-score and
    weight them. Values include a deterministic cyclical trend + noise.
    """
    import numpy as np
    import pandas as pd

    rng = np.random.default_rng(seed)
    idx = pd.date_range("2016-01-31", periods=n_months, freq="ME")
    t = np.arange(n_months)
    cycle = np.sin(2 * np.pi * t / 48.0)  # ~4y macro cycle

    def series(amp, base, noise):
        return base + amp * cycle + rng.normal(0, noise, n_months)

    panel = pd.DataFrame(
        {
            # financial
            "g10y_yield": series(0.8, 7.0, 0.15),
            "repo_rate": series(0.5, 6.0, 0.05),
            "india_vix": series(-4.0, 15.0, 1.5),
            "usdinr": series(2.0, 80.0, 0.4),
            # pmi / activity
            "mfg_pmi": series(3.0, 53.0, 0.8),
            "svc_pmi": series(3.5, 54.0, 0.9),
            # credit
            "bank_credit_yoy": series(3.0, 12.0, 0.6),
            "nonfood_credit_yoy": series(3.0, 11.0, 0.6),
            # consumption
            "gst_yoy": series(4.0, 10.0, 1.0),
            "auto_sales_yoy": series(6.0, 5.0, 2.0),
            # external
            "exports_yoy": series(5.0, 4.0, 2.0),
            "baltic_dry": series(400.0, 1500.0, 120.0),
        },
        index=idx,
    )
    panel.index.name = "date"
    return panel


def nifty_prices(n_days: int = 1500, seed: int = SEED, start_price: float = 18000.0):
    """Daily Nifty OHLCV with a gentle drift and realistic intraday ranges."""
    import numpy as np
    import pandas as pd

    rng = np.random.default_rng(seed + 1)
    idx = pd.bdate_range("2018-01-01", periods=n_days)
    rets = rng.normal(0.0004, 0.011, n_days)
    close = start_price * np.cumprod(1 + rets)
    openp = close / (1 + rng.normal(0, 0.003, n_days))
    high = np.maximum(openp, close) * (1 + np.abs(rng.normal(0, 0.004, n_days)))
    low = np.minimum(openp, close) * (1 - np.abs(rng.normal(0, 0.004, n_days)))
    vol = rng.integers(1_000_000, 5_000_000, n_days)
    df = pd.DataFrame(
        {"open": openp, "high": high, "low": low, "close": close, "volume": vol},
        index=idx,
    )
    df.index.name = "date"
    return df


def nifty_returns(n_days: int = 1500, seed: int = SEED, freq: str = "D"):
    """Daily (or weekly) simple returns derived from :func:`nifty_prices`."""
    prices = nifty_prices(n_days=n_days, seed=seed)["close"]
    if freq.upper().startswith("W"):
        prices = prices.resample("W-FRI").last()
    return prices.pct_change().dropna()


def regime_series(n_days: int = 1500, seed: int = SEED):
    """A labelled regime time series (daily) cycling through the four regimes.

    Returns a pandas Series of regime labels indexed by business day. Regimes
    persist in blocks (regimes are sticky in reality) which is what the HMM and
    the backtest separation test rely on.
    """
    import numpy as np
    import pandas as pd

    rng = np.random.default_rng(seed + 2)
    idx = pd.bdate_range("2018-01-01", periods=n_days)
    labels = []
    i = 0
    order = ["Recovery", "Expansion", "Slowdown", "Contraction"]
    k = 0
    while i < n_days:
        block = int(rng.integers(40, 120))  # sticky regime blocks
        labels.extend([order[k % 4]] * block)
        i += block
        k += 1
    s = pd.Series(labels[:n_days], index=idx, name="regime")
    return s


def regime_conditioned_returns(n_days: int = 1500, seed: int = SEED):
    """Return (regime_series, nifty_returns) where returns are drawn *conditional*
    on the regime label, so the separation gate has ground truth to detect.
    """
    import numpy as np
    import pandas as pd

    regimes = regime_series(n_days=n_days, seed=seed)
    rng = np.random.default_rng(seed + 3)
    vals = np.empty(len(regimes))
    for i, r in enumerate(regimes.to_numpy()):
        vals[i] = rng.normal(_REGIME_DAILY_MEAN[r], _REGIME_DAILY_VOL[r])
    rets = pd.Series(vals, index=regimes.index, name="nifty_ret")
    return regimes, rets


def sample_portfolio(seed: int = SEED):
    """A current portfolio as a tidy DataFrame: symbol, industry, sector, weight.

    Weights (incl. cash) sum to 1.0. Holdings count is within the 10-30 gate so
    it is itself a valid starting point.
    """
    import numpy as np
    import pandas as pd

    rng = np.random.default_rng(seed + 4)
    rows = []
    industries = {
        "Banks": "Financials",
        "IT": "Technology",
        "Pharma": "Healthcare",
        "Auto": "Consumer Disc",
        "FMCG": "Consumer Staples",
        "Metals": "Materials",
    }
    symbols_per_ind = {
        "Banks": ["HDFCBANK", "ICICIBANK", "AXISBANK"],
        "IT": ["TCS", "INFY"],
        "Pharma": ["SUNPHARMA", "CIPLA"],
        "Auto": ["MARUTI", "TATAMOTORS"],
        "FMCG": ["HINDUNILVR", "ITC"],
        "Metals": ["TATASTEEL", "JSWSTEEL"],
    }
    flat = [(s, ind, industries[ind]) for ind, syms in symbols_per_ind.items() for s in syms]
    raw = rng.uniform(0.3, 1.0, len(flat))
    cash = 0.06
    w = raw / raw.sum() * (1 - cash)
    for (sym, ind, sec), wt in zip(flat, w):
        rows.append({"symbol": sym, "industry": ind, "sector": sec, "weight": float(wt)})
    rows.append({"symbol": "CASH", "industry": "Cash", "sector": "Cash", "weight": cash})
    df = pd.DataFrame(rows)
    return df


def sample_regime_dict(regime: str = "Expansion", confidence: float = 82.0, date: str = "2026-06-27"):
    """The frozen A->B regime contract dict.

    Superset form: the minimal contract is ``{date, regime, confidence}`` per the
    Rebalancer spec / ERD §4, but Module A emits the richer
    ``{date, regime, confidence, prob_*, risk_on_off, recession_prob}``. We return
    the full shape so consumers can be tested against both the minimal and rich
    contracts.
    """
    assert regime in FOUR_REGIMES, regime
    probs = {
        "prob_expansion": 0.0,
        "prob_slowdown": 0.0,
        "prob_contraction": 0.0,
        "prob_recovery": 0.0,
    }
    probs[f"prob_{regime.lower()}"] = confidence / 100.0
    # distribute remainder across the others
    remainder = 1.0 - probs[f"prob_{regime.lower()}"]
    others = [k for k in probs if probs[k] == 0.0]
    for k in others:
        probs[k] = remainder / len(others)
    return {
        "date": date,
        "regime": regime,
        "confidence": confidence,
        **probs,
        "risk_on_off": "risk_on" if regime in ("Expansion", "Recovery") else "risk_off",
        "recession_prob": 0.12 if regime != "Contraction" else 0.55,
    }


def universe_returns(
    n_industries: int = 5,
    stocks_per_industry: int = 4,
    n_weeks: int = 104,
    intra_rho: float = 0.72,
    inter_rho: float = 0.25,
    seed: int = SEED,
):
    """Wide weekly return matrix with a known block-correlation structure.

    Stocks in the same industry are correlated at ~``intra_rho`` (> 0.60 gate),
    different industries at ~``inter_rho`` (< 0.70 gate). Returns
    (returns_df, mapping) where mapping is {symbol: industry}.
    """
    import numpy as np
    import pandas as pd

    rng = np.random.default_rng(seed + 5)
    market = rng.normal(0, 1, n_weeks)  # common factor -> inter-industry corr
    cols = {}
    mapping = {}
    for i in range(n_industries):
        ind = f"IND{i}"
        ind_factor = rng.normal(0, 1, n_weeks)  # industry factor -> intra corr
        for j in range(stocks_per_industry):
            sym = f"{ind}_S{j}"
            idio = rng.normal(0, 1, n_weeks)
            r = (
                np.sqrt(inter_rho) * market
                + np.sqrt(max(intra_rho - inter_rho, 0)) * ind_factor
                + np.sqrt(max(1 - intra_rho, 0)) * idio
            )
            cols[sym] = r * 0.02  # scale to ~2% weekly vol
            mapping[sym] = ind
    idx = pd.date_range("2024-01-05", periods=n_weeks, freq="W-FRI")
    return pd.DataFrame(cols, index=idx), mapping
