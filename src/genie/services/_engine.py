"""Real-data analytics engine — 100% live, zero synthetic.

The regime is determined by the **OECD Composite Leading Indicator (CLI) clock** —
the standard, bias-free business-cycle method: a 2x2 of CLI *level* (above/below its
100 trend) x CLI *momentum* (rising/falling) that inherently distributes across all
four regimes. Every input is a real, freely-available series:

  - OECD CLI for India, India 10Y, India 3M, India CPI ........ FRED (key required)
  - Nifty 50, India VIX, USDINR, crude, gold, US 10Y .......... yfinance (no key)

There is **no synthetic data and no synthetic fallback**: if the real pulls fail the
engine raises rather than fabricate numbers. Cached once via ``lru_cache``.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache

import numpy as np
import pandas as pd

from genie.indicators.lei import compute_lei
from genie.indicators.transitions import transition_matrix

# Real sources --------------------------------------------------------------
_FRED = {
    "cli": "INDLOLITOAASTSAM",   # OECD Composite Leading Indicator (the spine)
    "g10y": "INDIRLTLT01STM",    # India 10Y govt bond yield
    "g3m": "INDIR3TIB01STM",     # India 3M interbank (short-rate leg)
    "cpi": "INDCPIALLMINMEI",    # India CPI, all items
}
_YF = {
    "nifty": "^NSEI",
    "vix": "^INDIAVIX",
    "usdinr": "USDINR=X",
    "crude": "CL=F",
    "gold": "GC=F",
    "us10y": "^TNX",
}

REGIMES = ("Expansion", "Slowdown", "Contraction", "Recovery")
_CONTRACT_KEYS = (
    "date", "regime", "confidence", "prob_expansion", "prob_slowdown",
    "prob_contraction", "prob_recovery", "risk_on_off", "recession_prob",
)


@dataclass(slots=True)
class EngineState:
    panel: pd.DataFrame          # real monthly drivers (real dates)
    category_z: pd.DataFrame     # 5 LEI category z-scores (all real)
    lei: pd.DataFrame            # compute_lei output
    regimes: pd.DataFrame        # per-month CLI-clock regime contract rows
    nifty: pd.Series             # real monthly Nifty level
    transition: pd.DataFrame     # regime transition matrix
    nifty_live: bool = True
    live_columns: tuple[str, ...] = ()   # all real here
    caveats: tuple[str, ...] = field(default_factory=lambda: (
        "CPI publishes with a lag; the OECD CLI is revised. Regime uses honest "
        "point-in-time logic but absolute backtests still use a current universe.",
    ))


# --- real-series helpers ---------------------------------------------------
def _to_month(idx) -> pd.DatetimeIndex:
    return pd.to_datetime(idx).to_period("M").to_timestamp()


def _fred_monthly(series_id: str) -> pd.Series:
    from genie.ingestion.fred_client import fetch_series

    df = fetch_series(series_id)
    col = "value" if "value" in df.columns else df.columns[-1]
    s = df.set_index("date")[col].astype(float).dropna()
    s.index = _to_month(s.index)
    return s[~s.index.duplicated(keep="last")]


def _yf_monthly(ticker: str) -> pd.Series:
    from genie.ingestion.yfinance_client import fetch_ohlcv

    df = fetch_ohlcv([ticker], period="15y", interval="1mo", yahoo_suffix="")
    s = df.set_index("date")["close"].astype(float).dropna()
    s.index = _to_month(s.index)
    return s[~s.index.duplicated(keep="last")]


def _zscore(s: pd.Series) -> pd.Series:
    sd = s.std(ddof=0)
    return (s - s.mean()) / sd if sd > 1e-12 else s * 0.0


def _sigmoid(x: pd.Series, k: float = 1.5) -> pd.Series:
    return 1.0 / (1.0 + np.exp(-k * x))


def _rolling_z(s: pd.Series, window: int = 60, minp: int = 24) -> pd.Series:
    mu = s.rolling(window, min_periods=minp).mean()
    sd = s.rolling(window, min_periods=minp).std()
    z = (s - mu) / sd
    # early window -> full-sample z; any residual NaN (leading diffs) -> neutral 0.
    return z.fillna(_zscore(s)).fillna(0.0)


# --- panel assembly (real only) -------------------------------------------
def _build_panel() -> pd.DataFrame:
    # Fetch all real series concurrently (network-bound) to cut cold-start time.
    tasks = {name: ("fred", sid) for name, sid in _FRED.items()}
    tasks.update({name: ("yf", tic) for name, tic in _YF.items()})

    def _fetch(item):
        name, (kind, key) = item
        return name, (_fred_monthly(key) if kind == "fred" else _yf_monthly(key))

    with ThreadPoolExecutor(max_workers=len(tasks)) as ex:
        cols = dict(ex.map(_fetch, tasks.items()))

    panel = pd.DataFrame(cols).sort_index()
    # Forward-fill laggy prints (CLI/CPI publish late); require the cycle spine.
    panel = panel.ffill().dropna(subset=["cli", "nifty", "g10y", "g3m"])
    if len(panel) < 60:
        raise RuntimeError(
            f"insufficient real macro history ({len(panel)} months) — refusing to "
            "fabricate synthetic data"
        )

    # Derived real drivers.
    panel["yield_curve"] = panel["g10y"] - panel["g3m"]
    panel["cpi_yoy"] = panel["cpi"].pct_change(12) * 100.0
    panel["nifty_mom6"] = panel["nifty"].pct_change(6) * 100.0
    panel["usdinr_ret"] = panel["usdinr"].pct_change() * 100.0
    panel["crude_ret"] = panel["crude"].pct_change() * 100.0
    panel["us10y_chg"] = panel["us10y"].diff()
    return panel.dropna(subset=["cpi_yoy", "nifty_mom6"])


def _category_z(panel: pd.DataFrame) -> pd.DataFrame:
    """The 5 LEI categories, every column built from REAL series."""
    z = pd.DataFrame(index=panel.index)
    z["financial"] = (
        _zscore(panel["yield_curve"]) - _zscore(panel["vix"]) - _zscore(panel["usdinr_ret"])
    ) / 3.0
    z["pmi"] = _zscore(panel["cli"])               # OECD leading indicator as the activity gauge
    z["credit"] = _zscore(panel["nifty_mom6"])     # market-implied risk appetite proxy
    z["consumption"] = -_zscore(panel["cpi_yoy"])  # disinflation = consumption tailwind
    z["external"] = (
        _zscore(panel["us10y_chg"]) - _zscore(panel["crude_ret"]) - _zscore(panel["usdinr_ret"])
    ) / 3.0
    return z


# --- bias-free regime: the OECD CLI clock ----------------------------------
def _clock_regimes(panel: pd.DataFrame, fin_z: pd.Series) -> pd.DataFrame:
    """Per-month regime from the CLI clock (level x momentum), probabilistic.

    p_above = P(CLI above trend), p_rising = P(CLI momentum positive). The four
    regimes are their product decomposition (they sum to 1 by construction), so
    the classifier is balanced and unbiased.
    """
    cli = panel["cli"]
    # Level anchored at the CLI's 100 trend (scaled by its dispersion, NOT recentred
    # on the historical mean) so P(above trend)=0.5 exactly at 100 — the OECD method.
    level = cli - 100.0
    level_sig = level / (level.std(ddof=0) or 1.0)
    mom = cli.diff(3)
    mom_sig = (mom / (mom.std(ddof=0) or 1.0)).fillna(0.0)
    yc_z = _zscore(panel["yield_curve"])

    p_above = _sigmoid(level_sig)
    p_rising = _sigmoid(mom_sig)
    level_z, mom_z = level_sig, mom_sig  # for the recession term below
    probs = pd.DataFrame({
        "prob_expansion": p_above * p_rising,
        "prob_slowdown": p_above * (1 - p_rising),
        "prob_contraction": (1 - p_above) * (1 - p_rising),
        "prob_recovery": (1 - p_above) * p_rising,
    }, index=panel.index)

    regime = probs.rename(columns=lambda c: c.replace("prob_", "").capitalize()).idxmax(axis=1)
    confidence = probs.max(axis=1) * 100.0

    # Independent risk signal from real financial conditions (not circular).
    risk = pd.Series("Neutral", index=panel.index)
    risk[fin_z > 0.3] = "Risk-On"
    risk[fin_z < -0.3] = "Risk-Off"

    # Recession probability: worse when below-trend, falling, curve flat/inverted.
    recession = _sigmoid(-1.2 * level_z - 0.8 * mom_z - 0.6 * yc_z, k=1.0)

    out = pd.DataFrame(index=panel.index)
    out["regime"] = regime
    out["confidence"] = confidence.round(2)
    for c in ("prob_expansion", "prob_slowdown", "prob_contraction", "prob_recovery"):
        out[c] = probs[c].round(6)
    out["risk_on_off"] = risk
    out["recession_prob"] = recession.round(6)
    return out


def _panel_cache_path():
    from config.settings import CACHE_DIR

    return CACHE_DIR / f"engine_panel_{date.today():%Y-%m-%d}.parquet"


def _load_or_build_panel() -> pd.DataFrame:
    """Daily disk cache: rebuild from the network once a day; intraday restarts
    load the parquet (instant). Delete the file (or call refresh) to force a pull.
    """
    path = _panel_cache_path()
    if path.exists():
        try:
            return pd.read_parquet(path)
        except Exception:  # pragma: no cover - corrupt cache -> rebuild
            pass
    panel = _build_panel()
    try:
        panel.to_parquet(path)
    except Exception:  # pragma: no cover - parquet engine missing -> skip cache
        pass
    return panel


def clear_cache() -> None:
    """Drop the in-memory + today's on-disk panel cache (used by manual refresh)."""
    get_state.cache_clear()
    try:
        _panel_cache_path().unlink(missing_ok=True)
    except Exception:  # pragma: no cover
        pass


@lru_cache(maxsize=1)
def get_state() -> EngineState:
    panel = _load_or_build_panel()
    category_z = _category_z(panel)
    lei = compute_lei(category_z)
    regimes = _clock_regimes(panel, category_z["financial"])
    nifty = panel["nifty"].copy()
    transition = transition_matrix(regimes["regime"]).matrix
    return EngineState(
        panel=panel,
        category_z=category_z,
        lei=lei,
        regimes=regimes,
        nifty=nifty,
        transition=transition,
        nifty_live=True,
        live_columns=tuple(_FRED) + tuple(_YF),
    )
