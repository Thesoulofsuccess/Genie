"""End-to-end orchestration: Module A (regime) -> Module B (rebalance).

This is the integration seam the dashboard's services layer calls. It wires the
*real* Module A ensemble and Module B pipeline through the frozen A->B contract
(``ensemble.regime`` emits the dict; ``portfolio.pipeline.run_rebalance`` consumes
it), so the whole system runs offline on synthetic data and online once the
ingestion layer is fed live keys.

Two entrypoints:
- :func:`compute_regime` — Module A only, returns the A->B contract dict.
- :func:`run_end_to_end`  — Module A then Module B, returns a combined result.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

import pandas as pd

from genie.indicators.ensemble import RegimeInputs, regime
from genie.portfolio.classification import ClassificationMap, synthetic_classification
from genie.portfolio.metrics import synthetic_prices
from genie.portfolio.pipeline import PipelineResult, run_rebalance
from genie.portfolio.ranking import StockFactorInputs


@dataclass(slots=True)
class EndToEndResult:
    """Combined output of a full regime -> rebalance run."""

    regime: dict[str, Any]
    rebalance: PipelineResult


def compute_regime(inputs: RegimeInputs, *, persist: bool = False) -> dict[str, Any]:
    """Module A: reconcile rules + HMM into the frozen A->B contract dict."""
    return regime(inputs, persist=persist)


def run_end_to_end(
    regime_inputs: RegimeInputs,
    prices: pd.DataFrame,
    factors: StockFactorInputs,
    cmap: ClassificationMap,
    *,
    current_weights: pd.Series | None = None,
    method: str = "mean_variance",
    persist: bool = False,
) -> EndToEndResult:
    """Run the real Module A -> Module B chain through the A->B contract.

    The regime dict produced by Module A is passed verbatim into Module B's
    ``run_rebalance`` — the only coupling between the two modules is the frozen
    contract, exactly as specified in ERD §4.
    """
    regime_payload = compute_regime(regime_inputs, persist=persist)
    rebalance = run_rebalance(
        regime_payload,
        prices,
        factors,
        cmap,
        current_weights=current_weights,
        method=method,
    )
    return EndToEndResult(regime=regime_payload, rebalance=rebalance)


def synthetic_demo(method: str = "hrp") -> EndToEndResult:
    """Self-contained end-to-end demo on synthetic data (no live keys needed).

    Used by the integration test and as a smoke-runnable example:
        python -m genie.services.orchestrator
    """
    cmap = synthetic_classification(n_sectors=4, industries_per_sector=2, stocks_per_industry=5)
    syms = cmap.symbols
    prices = synthetic_prices(syms, periods=300)
    rank = pd.Series(range(len(syms)), index=syms, dtype=float)
    factors = StockFactorInputs(
        earnings_growth=rank / 20.0,
        quality=(rank % 4).astype(float),
        liquidity=rank * 2.0,
    )
    current = pd.Series(0.0, index=syms)
    current.iloc[:8] = 1.0 / 8.0

    regime_inputs = RegimeInputs(
        as_of=date(2026, 6, 27),
        lei=0.9, lei_slope=0.12, pmi=55, credit_growth=0.05,
        yield_curve=0.7, nifty_vs_200dma=0.06,
        risk_on_off="Risk-On", nifty_drawdown=-0.02,
        hmm_probs={"Expansion": 0.70, "Slowdown": 0.15, "Recovery": 0.10, "Contraction": 0.05},
    )
    return run_end_to_end(
        regime_inputs, prices, factors, cmap, current_weights=current, method=method
    )


if __name__ == "__main__":
    res = synthetic_demo()
    print("REGIME:", res.regime["regime"], f"({res.regime['confidence']}%)",
          "| Risk:", res.regime["risk_on_off"])
    print("HOLDINGS:", res.rebalance.optimization.holdings(),
          "| turnover:", round(res.rebalance.plan.total_turnover, 3))
    print("orchestrator synthetic_demo OK")
