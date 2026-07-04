"""Plotly chart library for Genie.

Pure presentation: every function takes already-shaped data (the contracts
from `data_access`) and returns a styled ``plotly.graph_objects.Figure``. No
data fetching, no Streamlit calls here — that keeps charts reusable across
pages and the export pipeline.

Module A (regime):  lei_over_time, economic_cycle_clock, yield_curve,
    pmi_trend, credit_growth, market_breadth, sector_rotation,
    financial_conditions_index, regime_probability_bars,
    historical_regime_timeline.
Module B (portfolio): correlation_heatmap, exposure_bar, weight_drift.
Backtest: nifty_by_regime_bar, nifty_equity_curve.
"""
from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.graph_objects as go

from genie.app import theme


# ===========================================================================
# MODULE A — Regime / macro (the 10 charts)
# ===========================================================================
def lei_over_time(lei: pd.DataFrame) -> go.Figure:
    """Composite LEI line with a shaded neutral band (chart 1).

    Args:
        lei: DataFrame indexed by date with a ``lei_value`` column.
    """
    fig = go.Figure()
    fig.add_hrect(y0=-0.25, y1=0.25, fillcolor=theme.HAIRLINE, opacity=0.5, line_width=0)
    fig.add_trace(
        go.Scatter(
            x=lei.index,
            y=lei["lei_value"],
            mode="lines",
            line={"color": theme.ACCENT, "width": 2},
            fill="tozeroy",
            fillcolor="rgba(44,95,138,0.08)",
            name="India LEI",
        )
    )
    fig.add_hline(y=0, line={"color": theme.MUTED, "width": 1, "dash": "dot"})
    fig.update_layout(**theme.base_layout("Composite Leading Economic Index", height=340))
    fig.update_yaxes(title_text="LEI (z)")
    return fig


def economic_cycle_clock(point: dict[str, float]) -> go.Figure:
    """Economic-cycle clock: growth (x) vs inflation (y) quadrants (chart 2).

    Args:
        point: {'growth': z, 'inflation': z}.
    """
    fig = go.Figure()
    quadrants = [
        (1, 1, "Expansion", theme.REGIME_COLORS["Expansion"]),
        (-1, 1, "Slowdown", theme.REGIME_COLORS["Slowdown"]),
        (-1, -1, "Contraction", theme.REGIME_COLORS["Contraction"]),
        (1, -1, "Recovery", theme.REGIME_COLORS["Recovery"]),
    ]
    for sx, sy, label, color in quadrants:
        fig.add_shape(
            type="rect",
            x0=0 if sx > 0 else -3,
            x1=3 if sx > 0 else 0,
            y0=0 if sy > 0 else -3,
            y1=3 if sy > 0 else 0,
            fillcolor=color,
            opacity=0.10,
            line_width=0,
        )
        fig.add_annotation(
            x=sx * 1.9, y=sy * 2.4, text=label, showarrow=False,
            font={"color": color, "size": 12},
        )
    fig.add_hline(y=0, line={"color": theme.MUTED, "width": 1})
    fig.add_vline(x=0, line={"color": theme.MUTED, "width": 1})
    fig.add_trace(
        go.Scatter(
            x=[point["growth"]], y=[point["inflation"]],
            mode="markers",
            marker={"size": 16, "color": theme.INK, "line": {"color": "white", "width": 2}},
            name="Now",
        )
    )
    fig.update_layout(**theme.base_layout("Economic Cycle Clock", height=380))
    fig.update_xaxes(title_text="Growth (z)", range=[-3, 3], showgrid=False)
    fig.update_yaxes(title_text="Inflation (z)", range=[-3, 3], showgrid=False)
    fig.update_layout(showlegend=False)
    return fig


def yield_curve(curve: pd.DataFrame) -> go.Figure:
    """Sovereign yield curve (chart 3).

    Args:
        curve: DataFrame with ['tenor','yield'].
    """
    fig = go.Figure(
        go.Scatter(
            x=curve["tenor"], y=curve["yield"],
            mode="lines+markers",
            line={"color": theme.ACCENT, "width": 2},
            marker={"size": 8, "color": theme.ACCENT},
            name="Yield",
        )
    )
    fig.update_layout(**theme.base_layout("Sovereign Yield Curve", height=320))
    fig.update_yaxes(title_text="Yield (%)")
    fig.update_layout(showlegend=False)
    return fig


def pmi_trend(pmi: pd.DataFrame) -> go.Figure:
    """Real OECD Composite Leading Indicator (CLI) vs its 100 trend (chart 4).

    Args:
        pmi: DataFrame indexed by date with ['cli','cli_trend'].
    """
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=pmi.index, y=pmi["cli"], mode="lines",
        line={"color": theme.ACCENT, "width": 2}, name="OECD CLI"))
    if "cli_trend" in pmi:
        fig.add_trace(go.Scatter(
            x=pmi.index, y=pmi["cli_trend"], mode="lines",
            line={"color": theme.GOLD, "width": 1, "dash": "dot"}, name="12M trend"))
    fig.add_hline(y=100, line={"color": theme.NEGATIVE, "width": 1, "dash": "dash"},
                  annotation_text="Trend 100", annotation_position="bottom right")
    fig.update_layout(**theme.base_layout("OECD Leading Indicator (CLI)", height=320))
    fig.update_yaxes(title_text="CLI (100 = trend)")
    return fig


def credit_growth(credit: pd.DataFrame) -> go.Figure:
    """Real rate & liquidity conditions (chart 5).

    Args:
        credit: DataFrame indexed by date with ['real_rate','yield_curve','us_10y'].
    """
    fig = go.Figure()
    palette = {"real_rate": theme.ACCENT, "yield_curve": theme.ACCENT_SOFT, "us_10y": theme.GOLD}
    labels = {"real_rate": "India real rate (10Y − CPI)", "yield_curve": "Yield curve (10Y − 3M)",
              "us_10y": "US 10Y"}
    for col, color in palette.items():
        if col in credit:
            fig.add_trace(go.Scatter(
                x=credit.index, y=credit[col], mode="lines",
                line={"color": color, "width": 2}, name=labels[col]))
    fig.add_hline(y=0, line={"color": theme.NEGATIVE, "width": 1, "dash": "dash"})
    fig.update_layout(**theme.base_layout("Rate & Liquidity Conditions", height=320))
    fig.update_yaxes(title_text="%")
    return fig


def market_breadth(breadth: pd.DataFrame) -> go.Figure:
    """Market breadth: % above 200DMA + advance/decline (chart 6).

    Args:
        breadth: DataFrame indexed by date with breadth columns.
    """
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=breadth.index, y=breadth["pct_above_200dma"], mode="lines",
        line={"color": theme.ACCENT, "width": 2}, name="% Above 200DMA"))
    fig.add_trace(go.Scatter(
        x=breadth.index, y=breadth["pct_52w_high"], mode="lines",
        line={"color": theme.POSITIVE, "width": 1.5, "dash": "dot"}, name="% at 52w High"))
    fig.add_hline(y=50, line={"color": theme.MUTED, "width": 1, "dash": "dot"})
    fig.update_layout(**theme.base_layout("Market Breadth", height=320))
    fig.update_yaxes(title_text="% of universe")
    return fig


def sector_rotation(rotation: pd.DataFrame) -> go.Figure:
    """Sector rotation: horizontal bars of trailing returns (chart 7).

    Args:
        rotation: DataFrame with ['sector','ret_1m','ret_3m','ret_6m'].
    """
    df = rotation.sort_values("ret_3m")
    colors = [theme.POSITIVE if v >= 0 else theme.NEGATIVE for v in df["ret_3m"]]
    fig = go.Figure(go.Bar(
        x=df["ret_3m"], y=df["sector"], orientation="h",
        marker={"color": colors}, name="3M Return",
        hovertemplate="%{y}: %{x:.1f}%<extra></extra>"))
    fig.add_vline(x=0, line={"color": theme.MUTED, "width": 1})
    fig.update_layout(**theme.base_layout("Sector Rotation — 3M Return", height=380))
    fig.update_xaxes(title_text="% Return")
    fig.update_layout(showlegend=False)
    return fig


def financial_conditions_index(lei: pd.DataFrame) -> go.Figure:
    """Financial Conditions Index — tighter (positive) vs easier (chart 8).

    Args:
        lei: DataFrame indexed by date with an ``fci`` column.
    """
    fci = lei["fci"]
    colors = [theme.NEGATIVE if v > 0 else theme.POSITIVE for v in fci]
    fig = go.Figure(go.Bar(
        x=lei.index, y=fci, marker={"color": colors}, name="FCI",
        hovertemplate="%{x|%b %Y}: %{y:.2f}<extra></extra>"))
    fig.add_hline(y=0, line={"color": theme.MUTED, "width": 1})
    fig.update_layout(**theme.base_layout("Financial Conditions Index", height=320))
    fig.update_yaxes(title_text="Tighter ▲ / Easier ▼")
    fig.update_layout(showlegend=False)
    return fig


def regime_probability_bars(regime: dict[str, Any]) -> go.Figure:
    """Probability of each regime as colour-coded bars (chart 9).

    Args:
        regime: regime dict with ``prob_*`` keys.
    """
    mapping = {
        "Recovery": regime.get("prob_recovery", 0.0),
        "Expansion": regime.get("prob_expansion", 0.0),
        "Slowdown": regime.get("prob_slowdown", 0.0),
        "Contraction": regime.get("prob_contraction", 0.0),
    }
    names = theme.REGIME_ORDER
    vals = [mapping[n] * 100 for n in names]
    colors = [theme.regime_color(n) for n in names]
    fig = go.Figure(go.Bar(
        x=names, y=vals, marker={"color": colors},
        text=[f"{v:.0f}%" for v in vals], textposition="outside",
        hovertemplate="%{x}: %{y:.1f}%<extra></extra>"))
    fig.update_layout(**theme.base_layout("Regime Probabilities", height=320))
    fig.update_yaxes(title_text="Probability (%)", range=[0, max(vals) * 1.2 + 5])
    fig.update_layout(showlegend=False)
    return fig


def historical_regime_timeline(history: pd.DataFrame) -> go.Figure:
    """Historical regime timeline as a coloured ribbon (chart 10).

    Args:
        history: DataFrame indexed by date with a ``regime`` column.
    """
    fig = go.Figure()
    regimes = history["regime"]
    # Build contiguous coloured segments.
    start = history.index[0]
    prev = regimes.iloc[0]
    for i in range(1, len(history)):
        if regimes.iloc[i] != prev or i == len(history) - 1:
            end = history.index[i]
            fig.add_trace(go.Scatter(
                x=[start, end], y=[1, 1], mode="lines",
                line={"color": theme.regime_color(prev), "width": 22},
                name=prev, showlegend=False,
                hovertemplate=f"{prev}<extra></extra>"))
            start = end
            prev = regimes.iloc[i]
    # Legend proxies.
    for name in theme.REGIME_ORDER:
        fig.add_trace(go.Scatter(
            x=[None], y=[None], mode="lines",
            line={"color": theme.regime_color(name), "width": 10}, name=name))
    fig.update_layout(**theme.base_layout("Historical Regime Timeline", height=200))
    fig.update_yaxes(visible=False, range=[0.5, 1.5])
    return fig


# ===========================================================================
# MODULE B — Portfolio
# ===========================================================================
def correlation_heatmap(corr: pd.DataFrame, title: str = "Correlation Matrix") -> go.Figure:
    """Correlation heatmap (-1..1 diverging).

    Args:
        corr: square symmetric correlation DataFrame.
        title: chart title.
    """
    fig = go.Figure(go.Heatmap(
        z=corr.values, x=list(corr.columns), y=list(corr.index),
        zmin=-1, zmax=1, colorscale=theme.HEATMAP_DIVERGING,
        colorbar={"title": "ρ", "thickness": 12},
        hovertemplate="%{y} / %{x}: %{z:.2f}<extra></extra>"))
    fig.update_layout(**theme.base_layout(title, height=440))
    fig.update_layout(showlegend=False)
    return fig


def exposure_bar(current: pd.DataFrame, proposed: pd.DataFrame,
                 title: str = "Exposure") -> go.Figure:
    """Grouped current-vs-proposed exposure bars.

    Args:
        current: DataFrame with ['label','weight'] for the current portfolio.
        proposed: DataFrame with ['label','weight'] for the proposed portfolio.
        title: chart title.
    """
    labels = list(dict.fromkeys(list(proposed["label"]) + list(current["label"])))
    cur_map = dict(zip(current["label"], current["weight"]))
    prop_map = dict(zip(proposed["label"], proposed["weight"]))
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=labels, y=[cur_map.get(l, 0) * 100 for l in labels],
        name="Current", marker={"color": theme.MUTED}))
    fig.add_trace(go.Bar(
        x=labels, y=[prop_map.get(l, 0) * 100 for l in labels],
        name="Proposed", marker={"color": theme.ACCENT}))
    fig.update_layout(**theme.base_layout(title, height=360))
    fig.update_layout(barmode="group")
    fig.update_yaxes(title_text="Weight (%)")
    return fig


def weight_drift(drift: pd.DataFrame) -> go.Figure:
    """Per-holding weight drift (target − current) diverging bars.

    Args:
        drift: DataFrame with ['symbol','delta_wt'].
    """
    df = drift.sort_values("delta_wt")
    colors = [theme.POSITIVE if v >= 0 else theme.NEGATIVE for v in df["delta_wt"]]
    fig = go.Figure(go.Bar(
        x=df["delta_wt"] * 100, y=df["symbol"], orientation="h",
        marker={"color": colors},
        hovertemplate="%{y}: %{x:+.1f}%<extra></extra>"))
    fig.add_vline(x=0, line={"color": theme.MUTED, "width": 1})
    fig.update_layout(**theme.base_layout("Weight Drift (Target − Current)", height=440))
    fig.update_xaxes(title_text="Δ Weight (%)")
    fig.update_layout(showlegend=False)
    return fig


# ===========================================================================
# Backtest
# ===========================================================================
def nifty_by_regime_bar(stats: pd.DataFrame) -> go.Figure:
    """Annualized Nifty return by regime.

    Args:
        stats: DataFrame indexed by regime with an ``ann_return`` column.
    """
    df = stats.reindex([r for r in theme.REGIME_ORDER if r in stats.index])
    colors = [theme.regime_color(r) for r in df.index]
    fig = go.Figure(go.Bar(
        x=df.index, y=df["ann_return"] * 100, marker={"color": colors},
        text=[f"{v*100:.1f}%" for v in df["ann_return"]], textposition="outside",
        hovertemplate="%{x}: %{y:.1f}%<extra></extra>"))
    fig.add_hline(y=0, line={"color": theme.MUTED, "width": 1})
    fig.update_layout(**theme.base_layout("Nifty Annualized Return by Regime", height=340))
    fig.update_yaxes(title_text="Ann. Return (%)")
    fig.update_layout(showlegend=False)
    return fig


def nifty_equity_curve(curve: pd.DataFrame) -> go.Figure:
    """Nifty equity curve shaded by the active regime.

    Args:
        curve: DataFrame indexed by date with ['nifty','regime'].
    """
    fig = go.Figure()
    # Shade regime bands.
    start = curve.index[0]
    prev = curve["regime"].iloc[0]
    ymax = curve["nifty"].max() * 1.05
    for i in range(1, len(curve)):
        if curve["regime"].iloc[i] != prev or i == len(curve) - 1:
            fig.add_vrect(
                x0=start, x1=curve.index[i],
                fillcolor=theme.regime_color(prev), opacity=0.08, line_width=0)
            start = curve.index[i]
            prev = curve["regime"].iloc[i]
    fig.add_trace(go.Scatter(
        x=curve.index, y=curve["nifty"], mode="lines",
        line={"color": theme.INK, "width": 2}, name="Nifty"))
    fig.update_layout(**theme.base_layout("Nifty Equity Curve (regime-shaded)", height=360))
    fig.update_yaxes(title_text="Index (rebased 100)", range=[curve["nifty"].min() * 0.95, ymax])
    fig.update_layout(showlegend=False)
    return fig
