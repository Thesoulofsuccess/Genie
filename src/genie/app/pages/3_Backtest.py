"""Page 3 — Nifty performance by regime (backtest view).

Shows how Nifty returns separate across the four regimes plus the regime-shaded
equity curve. Data via `genie.app.data_access`.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from genie.app import charts, data_access as da, export, theme  # noqa: E402
from genie.app.components import kpi_row  # noqa: E402

st.set_page_config(page_title="Genie — Backtest", page_icon="📈", layout="wide")


def _css() -> None:
    theme.inject_css()


def main() -> None:
    """Render the Nifty-by-regime backtest view."""
    _css()
    st.markdown("## 📈 Nifty by Regime — Backtest")
    st.caption(
        "Regime-conditioned Nifty performance · validates that regimes separate "
        "returns meaningfully (BRD §2). Decision-support, not financial advice."
    )

    stats = da.get_nifty_by_regime()
    curve = da.get_nifty_equity_curve(months=120)

    # --- Headline reads per the active regime -----------------------------
    regime = da.get_current_regime()["regime"]
    if regime in stats.index:
        row = stats.loc[regime]
        kpi_row(
            [
                {"label": f"{regime} — Ann. Return", "value": f"{row['ann_return']*100:.1f}%",
                 "accent": theme.regime_color(regime)},
                {"label": "Ann. Volatility", "value": f"{row['ann_vol']*100:.1f}%",
                 "accent": theme.SLATE},
                {"label": "Sharpe", "value": f"{row['sharpe']:.2f}",
                 "accent": theme.ACCENT},
                {"label": "Max Drawdown", "value": f"{row['max_drawdown']*100:.0f}%",
                 "accent": theme.NEGATIVE},
                {"label": "Hit Rate", "value": f"{row['hit_rate']*100:.0f}%",
                 "accent": theme.POSITIVE},
            ]
        )

    st.divider()

    c1, c2 = st.columns([1, 1.3])
    with c1:
        st.plotly_chart(charts.nifty_by_regime_bar(stats), width="stretch",
                        config={"displayModeBar": False})
    with c2:
        st.plotly_chart(charts.nifty_equity_curve(curve), width="stretch",
                        config={"displayModeBar": False})

    # --- Full stats table -------------------------------------------------
    st.markdown("### Regime Statistics")
    display = stats.copy()
    for col in ("ann_return", "ann_vol", "max_drawdown", "hit_rate"):
        display[col] = (display[col] * 100).map("{:.1f}%".format)
    display["sharpe"] = display["sharpe"].map("{:.2f}".format)
    display = display.rename(
        columns={
            "ann_return": "Ann. Return", "ann_vol": "Ann. Vol", "sharpe": "Sharpe",
            "max_drawdown": "Max DD", "hit_rate": "Hit Rate", "months": "Months",
        }
    )
    st.dataframe(display, width="stretch")

    st.divider()
    _render_export(stats, curve)


def _render_export(stats: pd.DataFrame, curve: pd.DataFrame) -> None:
    """Offer HTML/PDF export of the backtest view."""
    st.markdown("### Export")
    figures = [charts.nifty_by_regime_bar(stats), charts.nifty_equity_curve(curve)]
    summary = [
        (f"{r} ann. return", f"{stats.loc[r, 'ann_return']*100:.1f}%")
        for r in stats.index
    ]
    col1, col2 = st.columns(2)
    with col1:
        st.download_button(
            "⬇ Download HTML report",
            data=export.html_bytes("Nifty by Regime", figures,
                                   summary_rows=summary, subtitle="Backtest"),
            file_name="genie_backtest.html",
            mime="text/html",
            width="stretch",
        )
    with col2:
        pdf = export.pdf_bytes("Nifty by Regime", figures, summary_rows=summary,
                               subtitle="Backtest")
        if pdf:
            st.download_button("⬇ Download PDF report", data=pdf,
                               file_name="genie_backtest.pdf", mime="application/pdf",
                               width="stretch")
        else:
            st.button("PDF unavailable (install weasyprint)", disabled=True,
                      width="stretch")


main()
