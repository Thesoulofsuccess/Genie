"""Page 1 — Module A: Indian Market Regime Dashboard.

Renders all 10 regime charts plus probabilities, transition risk, and the
historical timeline. Data via `genie.app.data_access`; export via
`genie.app.export`.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import streamlit as st  # noqa: E402

from genie.app import charts, data_access as da, export, theme  # noqa: E402
from genie.app.components import kpi_row, metric_table, regime_badge, risk_on_off_pill  # noqa: E402

st.set_page_config(page_title="Genie — Regime", page_icon="🧭", layout="wide")


def _css() -> None:
    theme.inject_css()


def main() -> None:
    """Render the Module A regime dashboard."""
    _css()
    st.markdown("## 🧭 Market Regime — Module A")
    st.caption("Leading-indicator regime detection · decision-support, not financial advice.")

    regime = da.get_current_regime()
    lei = da.get_lei_history(months=120)
    history = da.get_regime_history(months=120)

    # --- Header band: badge + key reads -----------------------------------
    c1, c2 = st.columns([1, 2.4])
    with c1:
        regime_badge(regime["regime"], regime["confidence"], as_of=regime["date"])
        st.write("")
        risk_on_off_pill(regime["risk_on_off"])
    with c2:
        kpi_row(
            [
                {"label": "Composite LEI", "value": f"{lei['lei_value'].iloc[-1]:+.2f}",
                 "accent": theme.ACCENT},
                {"label": "FCI", "value": f"{lei['fci'].iloc[-1]:+.2f}",
                 "accent": theme.SLATE,
                 "help_text": "Tighter ▲ / Easier ▼"},
                {"label": "Recession Prob.", "value": f"{regime['recession_prob']*100:.0f}%",
                 "accent": theme.NEGATIVE if regime["recession_prob"] > 0.3 else theme.POSITIVE},
            ]
        )
        st.plotly_chart(charts.regime_probability_bars(regime), width="stretch",
                        config={"displayModeBar": False})

    st.divider()

    # --- Core macro charts (1-2) ------------------------------------------
    r1c1, r1c2 = st.columns(2)
    with r1c1:
        st.plotly_chart(charts.lei_over_time(lei), width="stretch",
                        config={"displayModeBar": False})
    with r1c2:
        st.plotly_chart(charts.economic_cycle_clock(da.get_economic_cycle_point()),
                        width="stretch", config={"displayModeBar": False})

    # --- Financial indicators (3, 8) --------------------------------------
    r2c1, r2c2 = st.columns(2)
    with r2c1:
        st.plotly_chart(charts.yield_curve(da.get_yield_curve()), width="stretch",
                        config={"displayModeBar": False})
    with r2c2:
        st.plotly_chart(charts.financial_conditions_index(lei), width="stretch",
                        config={"displayModeBar": False})

    # --- Activity indicators (4, 5) ---------------------------------------
    r3c1, r3c2 = st.columns(2)
    with r3c1:
        st.plotly_chart(charts.pmi_trend(da.get_pmi_history()), width="stretch",
                        config={"displayModeBar": False})
    with r3c2:
        st.plotly_chart(charts.credit_growth(da.get_credit_growth()), width="stretch",
                        config={"displayModeBar": False})

    # --- Market-based indicators (6, 7) -----------------------------------
    r4c1, r4c2 = st.columns(2)
    with r4c1:
        st.plotly_chart(charts.market_breadth(da.get_market_breadth()),
                        width="stretch", config={"displayModeBar": False})
    with r4c2:
        st.plotly_chart(charts.sector_rotation(da.get_sector_rotation()),
                        width="stretch", config={"displayModeBar": False})

    st.divider()

    # --- Transition risk + timeline (9 already above, 10 here) ------------
    st.markdown("### Regime Transition Risk")
    tcol1, tcol2 = st.columns([1.4, 1])
    with tcol1:
        tm = da.get_transition_matrix()
        st.plotly_chart(
            charts.correlation_heatmap(tm, title="Transition Probabilities (from → to)"),
            width="stretch", config={"displayModeBar": False},
        )
    with tcol2:
        cur = regime["regime"]
        row = da.get_transition_matrix().loc[cur]
        rows = [(f"→ {to}", f"{p*100:.0f}%") for to, p in row.sort_values(ascending=False).items()]
        metric_table(rows, title=f"Next-state odds from {cur}")

    st.markdown("### Historical Regime Timeline")
    st.plotly_chart(charts.historical_regime_timeline(history), width="stretch",
                    config={"displayModeBar": False})

    # --- Export -----------------------------------------------------------
    st.divider()
    _render_export(regime, lei, history)


def _render_export(regime, lei, history) -> None:
    """Offer HTML/PDF export of the regime view."""
    st.markdown("### Export")
    figures = [
        charts.lei_over_time(lei),
        charts.regime_probability_bars(regime),
        charts.economic_cycle_clock(da.get_economic_cycle_point()),
        charts.yield_curve(da.get_yield_curve()),
        charts.pmi_trend(da.get_pmi_history()),
        charts.credit_growth(da.get_credit_growth()),
        charts.market_breadth(da.get_market_breadth()),
        charts.sector_rotation(da.get_sector_rotation()),
        charts.financial_conditions_index(lei),
        charts.historical_regime_timeline(history),
    ]
    summary = [
        ("Regime", regime["regime"]),
        ("Confidence", f"{regime['confidence']:.0f}%"),
        ("Composite LEI", f"{lei['lei_value'].iloc[-1]:+.2f}"),
        ("Risk Signal", regime["risk_on_off"]),
        ("Recession Prob.", f"{regime['recession_prob']*100:.0f}%"),
    ]
    col1, col2 = st.columns(2)
    with col1:
        st.download_button(
            "⬇ Download HTML report",
            data=export.html_bytes("Regime Dashboard", figures,
                                   summary_rows=summary, subtitle="Module A"),
            file_name="genie_regime.html",
            mime="text/html",
            width="stretch",
        )
    with col2:
        pdf = export.pdf_bytes("Regime Dashboard", figures, summary_rows=summary,
                               subtitle="Module A")
        if pdf:
            st.download_button("⬇ Download PDF report", data=pdf,
                               file_name="genie_regime.pdf", mime="application/pdf",
                               width="stretch")
        else:
            st.button("PDF unavailable (install weasyprint)", disabled=True,
                      width="stretch")


main()
