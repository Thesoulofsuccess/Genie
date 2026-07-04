"""Page 2 — Module B: Regime-Aware Portfolio Rebalancer.

Current vs proposed holdings, sector/industry exposure, correlation heatmaps,
risk metrics, the buy/sell/increase/reduce table, weight drift, and the
regime-alignment score. Data via `genie.app.data_access`.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from genie.app import charts, data_access as da, export, theme  # noqa: E402
from genie.app.components import kpi_row, metric_table  # noqa: E402

st.set_page_config(page_title="Genie — Rebalancer", page_icon="⚖", layout="wide")

_ACTION_COLOR = {
    "buy": theme.POSITIVE,
    "increase": theme.ACCENT,
    "hold": theme.MUTED,
    "reduce": theme.WARNING,
    "sell": theme.NEGATIVE,
}


def _css() -> None:
    theme.inject_css()


def _style_actions(df: pd.DataFrame) -> "pd.io.formats.style.Styler":
    """Return a Styler colouring the action column and formatting weights."""
    def color_action(val: str) -> str:
        return f"color:{_ACTION_COLOR.get(val, theme.INK)};font-weight:600"

    display = df.copy()
    for col in ("current_wt", "target_wt", "delta_wt"):
        display[col] = (display[col] * 100).map(lambda v: f"{v:+.1f}%" if col == "delta_wt"
                                                else f"{v:.1f}%")
    styler = display.style.map(color_action, subset=["action"])
    return styler


def main() -> None:
    """Render the Module B rebalancer dashboard."""
    _css()
    st.markdown("## ⚖ Portfolio Rebalancer — Module B")

    regime = da.get_current_regime()
    align = da.get_regime_alignment_score()
    analytics = da.get_portfolio_analytics()
    recs = da.get_recommendations()

    st.caption(
        f"Regime input: **{regime['regime']}** ({regime['confidence']:.0f}% confidence) · "
        "decision-support, not financial advice."
    )

    # --- Top KPI strip -----------------------------------------------------
    kpi_row(
        [
            {"label": "Expected Return", "value": f"{analytics['exp_return']*100:.1f}%",
             "accent": theme.POSITIVE},
            {"label": "Volatility", "value": f"{analytics['volatility']*100:.1f}%",
             "accent": theme.SLATE},
            {"label": "Diversification", "value": f"{analytics['diversification_score']*100:.0f}",
             "accent": theme.ACCENT, "help_text": "0–100 (higher better)"},
            {"label": "Turnover", "value": f"{analytics['turnover']*100:.0f}%",
             "accent": theme.WARNING, "help_text": "one-way"},
            {"label": "Regime Alignment", "value": f"{align['score']:.0f}",
             "accent": theme.POSITIVE if align["score"] >= 60 else theme.WARNING,
             "help_text": "/100"},
        ]
    )

    st.divider()

    # --- Exposure: current vs proposed ------------------------------------
    st.markdown("### Sector & Industry Exposure")
    e1, e2 = st.columns(2)
    with e1:
        st.plotly_chart(
            charts.exposure_bar(
                da.get_exposure("sector", "current"),
                da.get_exposure("sector", "proposed"),
                title="Sector Exposure — Current vs Proposed",
            ),
            width="stretch", config={"displayModeBar": False},
        )
    with e2:
        st.plotly_chart(
            charts.exposure_bar(
                da.get_exposure("industry", "current"),
                da.get_exposure("industry", "proposed"),
                title="Industry Exposure — Current vs Proposed",
            ),
            width="stretch", config={"displayModeBar": False},
        )

    # --- Correlation heatmaps ---------------------------------------------
    st.markdown("### Correlation")
    h1, h2 = st.columns(2)
    with h1:
        st.plotly_chart(
            charts.correlation_heatmap(da.get_correlation_matrix("sector"),
                                       title="Inter-sector Correlation (<0.70 target)"),
            width="stretch", config={"displayModeBar": False},
        )
    with h2:
        st.plotly_chart(
            charts.correlation_heatmap(da.get_correlation_matrix("holding"),
                                       title="Holding Correlation"),
            width="stretch", config={"displayModeBar": False},
        )

    # --- Weight drift + risk metrics --------------------------------------
    st.markdown("### Weight Drift & Risk")
    d1, d2 = st.columns([2, 1])
    with d1:
        st.plotly_chart(charts.weight_drift(da.get_weight_drift()),
                        width="stretch", config={"displayModeBar": False})
    with d2:
        metric_table(
            [
                ("Expected Return", f"{analytics['exp_return']*100:.1f}%"),
                ("Volatility", f"{analytics['volatility']*100:.1f}%"),
                ("Herfindahl (HHI)", f"{analytics['hhi']:.3f}"),
                ("Diversification", f"{analytics['diversification_score']*100:.0f}/100"),
                ("Turnover", f"{analytics['turnover']*100:.0f}%"),
                ("Exp. Drawdown", f"{analytics['exp_drawdown']*100:.0f}%"),
            ],
            title="Portfolio Analytics",
        )
        st.write("")
        metric_table(
            [("Regime", align["regime"]),
             ("Alignment Score", f"{align['score']:.0f}/100"),
             ("Favored", ", ".join(align["favored_sectors"]))],
            title="Regime Alignment",
        )

    # --- Buy/Sell/Increase/Reduce table -----------------------------------
    st.markdown("### Recommendations")
    counts = recs["action"].value_counts().to_dict()
    st.caption(
        " · ".join(
            f"{a.title()}: {counts.get(a, 0)}"
            for a in ["buy", "increase", "hold", "reduce", "sell"]
        )
    )
    st.dataframe(
        _style_actions(recs[["symbol", "name", "sector", "industry", "action",
                             "current_wt", "target_wt", "delta_wt"]]),
        width="stretch",
        hide_index=True,
    )

    # --- Rebalance history ------------------------------------------------
    st.markdown("### Rebalance History")
    hist = da.get_rebalance_history()
    hist_display = hist.copy()
    hist_display["run_date"] = hist_display["run_date"].dt.strftime("%Y-%m")
    hist_display["turnover"] = (hist_display["turnover"] * 100).map("{:.0f}%".format)
    hist_display["exp_return"] = (hist_display["exp_return"] * 100).map("{:.1f}%".format)
    hist_display["volatility"] = (hist_display["volatility"] * 100).map("{:.1f}%".format)
    st.dataframe(hist_display, width="stretch", hide_index=True)

    # --- Export -----------------------------------------------------------
    st.divider()
    _render_export(recs, analytics, align)


def _render_export(recs, analytics, align) -> None:
    """Offer HTML/PDF export of the rebalancer view."""
    st.markdown("### Export")
    figures = [
        charts.exposure_bar(da.get_exposure("sector", "current"),
                            da.get_exposure("sector", "proposed"),
                            title="Sector Exposure"),
        charts.weight_drift(da.get_weight_drift()),
        charts.correlation_heatmap(da.get_correlation_matrix("sector"),
                                   title="Inter-sector Correlation"),
    ]
    summary = [
        ("Regime", align["regime"]),
        ("Alignment", f"{align['score']:.0f}/100"),
        ("Exp. Return", f"{analytics['exp_return']*100:.1f}%"),
        ("Volatility", f"{analytics['volatility']*100:.1f}%"),
        ("Turnover", f"{analytics['turnover']*100:.0f}%"),
        ("Holdings (target>0)", str((recs["target_wt"] > 0).sum())),
    ]
    col1, col2 = st.columns(2)
    with col1:
        st.download_button(
            "⬇ Download HTML report",
            data=export.html_bytes("Portfolio Rebalancer", figures,
                                   summary_rows=summary, subtitle="Module B"),
            file_name="genie_rebalancer.html",
            mime="text/html",
            width="stretch",
        )
    with col2:
        pdf = export.pdf_bytes("Portfolio Rebalancer", figures, summary_rows=summary,
                               subtitle="Module B")
        if pdf:
            st.download_button("⬇ Download PDF report", data=pdf,
                               file_name="genie_rebalancer.pdf", mime="application/pdf",
                               width="stretch")
        else:
            st.button("PDF unavailable (install weasyprint)", disabled=True,
                      width="stretch")


main()
