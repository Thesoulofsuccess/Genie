"""Indian equity transaction-cost & tax model (Phase 1 "make it true").

A backtest/rebalance that ignores costs lies — and Indian delivery costs + the
post-2024 capital-gains regime are brutal at high turnover. This module turns a
turnover figure into an honest cost + tax drag so net expected return can be
reported alongside gross.

Defaults model a *discount broker, delivery equity* (e.g. Zerodha) as of 2026:
- STT 0.10% each side; stamp duty 0.015% buy-side; exchange + SEBI charges;
  GST 18% on brokerage+exchange+SEBI; an impact/slippage assumption.
- Capital gains: STCG 20%, LTCG 12.5% (equity, post-Jul-2024 budget).

All inputs are configurable — these are sensible priors, not gospel.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class IndianCostModel:
    """Cost/tax assumptions (basis points unless noted; rates as fractions)."""

    brokerage_bps: float = 0.0        # discount broker delivery = ₹0
    stt_bps: float = 10.0             # 0.10% each side (delivery equity)
    exchange_bps: float = 0.30        # NSE transaction charge ~0.003%
    sebi_bps: float = 0.01            # ₹10 / crore
    stamp_bps_buy: float = 1.5        # 0.015% buy side only
    gst_rate: float = 0.18            # on brokerage + exchange + SEBI
    impact_bps: float = 5.0           # slippage / market impact per side
    stcg_rate: float = 0.20           # short-term capital gains (equity)
    ltcg_rate: float = 0.125          # long-term capital gains (equity)
    assumed_gain_fraction: float = 0.10   # avg unrealised gain on sold positions
    short_term_fraction: float = 1.0      # share of sells taxed at STCG (active = 1.0)

    def _gst_base_bps(self) -> float:
        return self.brokerage_bps + self.exchange_bps + self.sebi_bps

    def buy_cost_bps(self) -> float:
        """Per-rupee buy-side transaction cost (bps), incl. GST + impact."""
        base = self.brokerage_bps + self.stt_bps + self.exchange_bps + self.sebi_bps + self.stamp_bps_buy
        return base + self._gst_base_bps() * self.gst_rate + self.impact_bps

    def sell_cost_bps(self) -> float:
        """Per-rupee sell-side transaction cost (bps), incl. GST + impact (no stamp)."""
        base = self.brokerage_bps + self.stt_bps + self.exchange_bps + self.sebi_bps
        return base + self._gst_base_bps() * self.gst_rate + self.impact_bps

    def blended_tax_rate(self) -> float:
        return (self.short_term_fraction * self.stcg_rate
                + (1.0 - self.short_term_fraction) * self.ltcg_rate)


@dataclass(frozen=True)
class CostBreakdown:
    """Cost as a fraction of portfolio value (e.g. 0.004 == 40 bps)."""

    transaction_cost: float
    tax_drag: float
    total: float
    detail: dict = field(default_factory=dict)


def rebalance_cost(one_way_turnover: float, model: IndianCostModel | None = None) -> CostBreakdown:
    """Cost of ONE rebalance given its one-way turnover.

    ``one_way_turnover`` is the rebalancer's ``total_turnover`` (= 0.5·Σ|Δw|): the
    fraction sold ≈ fraction bought. Transaction cost hits both legs; tax hits the
    realised gain on the sold leg.
    """
    m = model or IndianCostModel()
    t = max(0.0, float(one_way_turnover))

    buy_cost = t * m.buy_cost_bps() / 1e4
    sell_cost = t * m.sell_cost_bps() / 1e4
    transaction = buy_cost + sell_cost

    taxable_gain = t * m.assumed_gain_fraction          # gain realised on the sold leg
    tax = taxable_gain * m.blended_tax_rate()

    return CostBreakdown(
        transaction_cost=transaction,
        tax_drag=tax,
        total=transaction + tax,
        detail={
            "one_way_turnover": t,
            "buy_cost_bps": m.buy_cost_bps(),
            "sell_cost_bps": m.sell_cost_bps(),
            "transaction_bps": transaction * 1e4,
            "tax_bps": tax * 1e4,
        },
    )


def annualized_drag(
    one_way_turnover: float,
    *,
    rebalances_per_year: int = 12,
    model: IndianCostModel | None = None,
) -> CostBreakdown:
    """Annualised cost+tax drag = per-rebalance cost × rebalance frequency.

    Subtract ``.total`` from a gross expected annual return to get the net.
    """
    per = rebalance_cost(one_way_turnover, model)
    k = max(1, int(rebalances_per_year))
    return CostBreakdown(
        transaction_cost=per.transaction_cost * k,
        tax_drag=per.tax_drag * k,
        total=per.total * k,
        detail={**per.detail, "rebalances_per_year": k},
    )


def _self_test() -> None:
    m = IndianCostModel()
    one = rebalance_cost(0.30, m)        # 30% one-way turnover
    yr = annualized_drag(0.30, rebalances_per_year=12, model=m)
    assert one.total > 0 and yr.total > one.total
    assert one.transaction_cost > 0 and one.tax_drag > 0
    # Buy side dearer than sell (stamp duty).
    assert m.buy_cost_bps() > m.sell_cost_bps()
    print("costs._self_test OK",
          {"per_rebalance_bps": round(one.total * 1e4, 1),
           "annual_drag_bps": round(yr.total * 1e4, 1)})


if __name__ == "__main__":
    _self_test()
