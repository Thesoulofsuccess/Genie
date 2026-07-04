"""Risk-On / Risk-Off signal engine + India Financial Conditions Index (FCI).

The FCI (Regime spec §"Financial Conditions Index") aggregates five market-based
stress gauges into a single standardized index, oriented so that **higher FCI =>
tighter/riskier conditions => Risk-Off**:

    FCI components (each z-scored, sign-oriented to 'tightening'):
      + USDINR            (rupee weakness = tightening)
      + India VIX         (higher vol = tightening)
      + Corporate spread  (wider credit spread = tightening)
      + G-Sec yield       (higher yields = tightening)
      - Nifty (level)     (equity strength = easing) -> we feed Nifty drawdown,
                           where a deeper drawdown = tightening.

The composite is the (optionally weighted) mean of the oriented z-scores. The
Risk-On/Off label is thresholded on the FCI level with a small dead-band so the
signal doesn't flip-flop around zero.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np
import pandas as pd

from genie.indicators.transforms import drawdown, rolling_zscore

# FCI component orientation: +1 means "higher raw value => tighter conditions".
FCI_ORIENTATION: Final[dict[str, int]] = {
    "usdinr": +1,
    "india_vix": +1,
    "corp_spread": +1,
    "gsec_yield": +1,
    "nifty": -1,  # higher Nifty = easier; we convert to drawdown internally
}
FCI_COMPONENTS: Final[tuple[str, ...]] = tuple(FCI_ORIENTATION)

# Risk label dead-band around the FCI threshold (in FCI z-units).
RISK_OFF_THRESHOLD: Final[float] = 0.5     # FCI above => Risk-Off
RISK_ON_THRESHOLD: Final[float] = -0.5     # FCI below => Risk-On
RISK_ON: Final[str] = "Risk-On"
RISK_OFF: Final[str] = "Risk-Off"
RISK_NEUTRAL: Final[str] = "Neutral"


@dataclass(frozen=True)
class FCIResult:
    """FCI time series, latest value, and the derived Risk-On/Off label."""

    fci: pd.Series                      # composite index over time
    components_z: pd.DataFrame          # oriented per-component z-scores
    latest_value: float
    signal: str                         # Risk-On / Risk-Off / Neutral


def compute_fci(
    panel: pd.DataFrame,
    *,
    window_years: float = 5.0,
    weights: dict[str, float] | None = None,
) -> FCIResult:
    """Build the India FCI from a wide panel of the five component series.

    Parameters
    ----------
    panel:
        Date-indexed DataFrame containing some/all of :data:`FCI_COMPONENTS` as
        raw levels (``usdinr``, ``india_vix``, ``corp_spread``, ``gsec_yield``,
        ``nifty``). ``nifty`` is converted to drawdown internally before z-scoring.
    window_years:
        Rolling z-score window (years).
    weights:
        Optional per-component weights; defaults to equal weight over the
        components actually present.

    Returns
    -------
    FCIResult
    """
    present = [c for c in FCI_COMPONENTS if c in panel.columns]
    if not present:
        raise ValueError(f"panel has none of {FCI_COMPONENTS}; got {list(panel.columns)}")

    oriented: dict[str, pd.Series] = {}
    for comp in present:
        raw = panel[comp].astype(float)
        if comp == "nifty":
            # Convert price to drawdown (<=0); deeper drawdown -> tighter.
            # Orientation -1 * drawdown makes "deeper => larger positive z".
            series = drawdown(raw)
        else:
            series = raw
        z = rolling_zscore(series, window_years)
        oriented[comp] = FCI_ORIENTATION[comp] * z

    comp_z = pd.DataFrame(oriented, index=panel.index)

    if weights:
        w = pd.Series({c: weights.get(c, 0.0) for c in present}, dtype=float)
        w = w / w.sum() if w.sum() != 0 else w
        fci = comp_z[present].mul(w, axis=1).sum(axis=1, min_count=1)
    else:
        fci = comp_z[present].mean(axis=1)

    fci = fci.rename("fci")
    latest = float(fci.dropna().iloc[-1]) if not fci.dropna().empty else float("nan")
    return FCIResult(
        fci=fci,
        components_z=comp_z,
        latest_value=latest,
        signal=classify_risk(latest),
    )


def classify_risk(fci_value: float) -> str:
    """Threshold an FCI value into a Risk-On / Risk-Off / Neutral label."""
    if np.isnan(fci_value):
        return RISK_NEUTRAL
    if fci_value >= RISK_OFF_THRESHOLD:
        return RISK_OFF
    if fci_value <= RISK_ON_THRESHOLD:
        return RISK_ON
    return RISK_NEUTRAL


def _self_test() -> None:
    rng = np.random.default_rng(42)
    idx = pd.date_range("2015-01-31", periods=120, freq="ME")
    base = np.linspace(0, 1, len(idx))
    # Engineer a stress spike at the end (rupee, vix, spreads up; nifty down).
    panel = pd.DataFrame(
        {
            "usdinr": 75 + base * 5 + rng.normal(0, 0.3, len(idx)),
            "india_vix": 14 + rng.normal(0, 1.0, len(idx)),
            "corp_spread": 1.0 + rng.normal(0, 0.1, len(idx)),
            "gsec_yield": 6.5 + rng.normal(0, 0.1, len(idx)),
            "nifty": 10000 + np.cumsum(rng.normal(20, 60, len(idx))),
        },
        index=idx,
    )
    # Inject a sharp risk-off shock in the final 4 months.
    panel.iloc[-4:, panel.columns.get_loc("india_vix")] += 18
    panel.iloc[-4:, panel.columns.get_loc("corp_spread")] += 1.5
    panel.iloc[-4:, panel.columns.get_loc("nifty")] *= 0.80

    res = compute_fci(panel)
    assert set(res.components_z.columns) <= set(FCI_COMPONENTS)
    assert res.signal in {RISK_ON, RISK_OFF, RISK_NEUTRAL}
    assert res.latest_value > 0, "engineered stress should push FCI positive"
    assert res.signal == RISK_OFF, f"expected Risk-Off, got {res.signal} ({res.latest_value:.2f})"
    print("risk_on_off._self_test OK", {"fci": round(res.latest_value, 3), "signal": res.signal})


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    _self_test()
