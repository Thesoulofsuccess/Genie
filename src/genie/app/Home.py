"""Genie — Streamlit entry point.

Run with:  streamlit run src/genie/app/Home.py

Landing view: title, the mandatory decision-support disclaimer, the current
regime badge with LEI + Risk-On/Off summary, and a manual-refresh button.
All data flows through `genie.app.data_access` (mock shim today).
"""
from __future__ import annotations

import sys
from pathlib import Path

# --- bootstrap: make `src/` importable even without `pip install -e .` -------
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import streamlit as st  # noqa: E402

from genie.app import data_access as da  # noqa: E402
from genie.app import theme  # noqa: E402
from genie.app.components import (  # noqa: E402
    hero_panel,
    regime_distribution,
    signal_row,
)

st.set_page_config(
    page_title="Genie — India Macro & Portfolio Intelligence",
    page_icon="🧭",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _inject_global_css() -> None:
    """Apply the app-wide design-system chrome (tokens, fonts, components)."""
    theme.inject_css()


def render_disclaimer() -> None:
    """Render the mandatory 'decision-support, not financial advice' banner."""
    st.markdown(
        f"""
        <div style="display:flex;align-items:center;gap:10px;
            background:{theme.alpha(theme.WARNING, .10)};
            border:1px solid {theme.alpha(theme.WARNING, .45)};
            border-left:3px solid {theme.WARNING};
            border-radius:{theme.RADIUS['md']};padding:11px 16px;margin-bottom:20px">
          <span style="color:{theme.WARNING};font-weight:{theme.WEIGHT['bold']};
              font-size:{theme.TYPE['body']}">⚠ Decision-support, not financial advice.</span>
          <span style="color:{theme.SLATE};font-size:{theme.TYPE['body']}">
            Genie is an analytical tool for research and operations. It does not
            place orders and must not be treated as investment advice.</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_header() -> None:
    """Render the page title and data-source provenance line."""
    src = da.source_info()
    label, color = ("LIVE", theme.POSITIVE) if src.live else ("MOCK DATA", theme.WARNING)
    st.markdown(
        f"""
        <div style="display:flex;align-items:center;gap:12px">
          <h1 style="margin:0;font-size:{theme.TYPE['h1']}">🧭 Genie</h1>
          {theme.chip(label, color)}
        </div>
        <div style="color:{theme.SLATE};font-size:{theme.TYPE['base']};margin-top:2px">
          India Macro-Regime &amp; Portfolio Intelligence Platform</div>
        """,
        unsafe_allow_html=True,
    )


def _regime_read(regime: str, risk_on_off: str, recession_prob: float) -> tuple[str, str]:
    """Return a (stance, narrative) plain-language read of the current regime."""
    narrative = {
        "Expansion": "Growth is accelerating with supportive financial conditions "
                     "and broad participation.",
        "Recovery": "The cycle is bottoming; conditions are improving off a low base "
                    "as leading indicators turn up.",
        "Slowdown": "Momentum is decelerating and financial conditions are tightening; "
                    "breadth is narrowing.",
        "Contraction": "Activity is contracting and downside risk is elevated across "
                       "leading indicators.",
    }.get(regime, "Regime read is currently unavailable.")
    off = "off" in (risk_on_off or "").lower()
    on = "on" in (risk_on_off or "").lower()
    if off or recession_prob > 0.40:
        stance = "Defensive posture warranted — protect capital, trim beta, hold quality."
    elif on and recession_prob < 0.20:
        stance = "Constructive — measured risk-taking is supported."
    else:
        stance = "Balanced — stay selective, diversified, and size to risk."
    return stance, narrative


def _sidebar() -> None:
    """Render sidebar controls."""
    with st.sidebar:
        st.markdown("### Controls")
        if st.button("🔄 Refresh live data", type="primary", width="stretch"):
            da.refresh()
            st.cache_data.clear()
            st.success("Refreshed.")
        st.caption(
            "First load pulls live market data (~10–20s). "
            "Cached for 15 min; refresh forces a recompute."
        )
        st.divider()
        st.page_link("pages/1_Regime.py", label="Regime — Module A", icon="🧭")
        st.page_link("pages/2_Rebalancer.py", label="Rebalancer — Module B", icon="⚖️")
        st.page_link("pages/3_Backtest.py", label="Backtest — Nifty by regime", icon="📈")


def _nav_deck() -> None:
    """Render the three module navigation cards."""
    st.markdown(theme.eyebrow("Explore the platform"), unsafe_allow_html=True)
    st.write("")
    c1, c2, c3 = st.columns(3)
    with c1:
        st.page_link("pages/1_Regime.py", label="Market Regime", icon="🧭")
        st.caption("10 leading indicators, LEI, transition risk & timeline.")
    with c2:
        st.page_link("pages/2_Rebalancer.py", label="Portfolio Rebalancer", icon="⚖️")
        st.caption("Regime-aware rotation, diversification gates & optimiser.")
    with c3:
        st.page_link("pages/3_Backtest.py", label="Regime Backtest", icon="📈")
        st.caption("Nifty performance conditioned on each macro regime.")


def main() -> None:
    """Render the landing command deck."""
    _inject_global_css()
    render_header()
    _sidebar()
    render_disclaimer()

    regime = da.get_current_regime()
    lei = da.get_lei_history(months=120)

    latest_lei = float(lei["lei_value"].iloc[-1]) if len(lei) else 0.0
    prev_lei = float(lei["lei_value"].iloc[-2]) if len(lei) > 1 else latest_lei
    lei_series = lei["lei_value"].tail(24).tolist() if len(lei) else [0, 0]
    fci_now = float(lei["fci"].iloc[-1]) if "fci" in lei and len(lei) else 0.0
    fci_prev = float(lei["fci"].iloc[-2]) if "fci" in lei and len(lei) > 1 else fci_now
    fci_series = lei["fci"].tail(24).tolist() if "fci" in lei and len(lei) else [0, 0]

    rec = float(regime.get("recession_prob", 0.0))
    conf = float(regime.get("confidence", 0.0))
    stance, narrative = _regime_read(regime["regime"], regime["risk_on_off"], rec)

    # --- Hero: the market-weather verdict ---------------------------------
    hero_panel(
        regime=regime["regime"],
        confidence=conf,
        risk_on_off=regime["risk_on_off"],
        stance=stance,
        narrative=narrative,
        lei_value=latest_lei,
        lei_delta=latest_lei - prev_lei,
        lei_series=lei_series,
        as_of=regime.get("date") or None,
    )

    # --- Signal instrument strip ------------------------------------------
    signal_row(
        [
            {
                "label": "Composite LEI",
                "value": f"{latest_lei:+.2f}",
                "delta": f"{latest_lei - prev_lei:+.2f}",
                "delta_positive": latest_lei >= prev_lei,
                "accent": theme.ACCENT,
                "sparkline": lei_series,
            },
            {
                "label": "Financial Conditions",
                "value": f"{fci_now:+.2f}",
                "delta": f"{fci_now - fci_prev:+.2f}",
                "delta_positive": fci_now <= fci_prev,  # easier (lower) is better
                "accent": theme.ACCENT_SOFT,
                "sparkline": fci_series,
            },
            {
                "label": "Recession Probability",
                "value": f"{rec*100:.0f}%",
                "accent": theme.NEGATIVE if rec > 0.30 else theme.POSITIVE,
                "bar_pct": rec * 100,
            },
            {
                "label": "Regime Confidence",
                "value": f"{conf:.0f}%",
                "accent": theme.regime_color(regime["regime"]),
                "bar_pct": conf,
            },
        ]
    )

    st.write("")

    # --- Regime distribution ----------------------------------------------
    regime_distribution(
        {
            "Expansion": float(regime.get("prob_expansion", 0.0)),
            "Recovery": float(regime.get("prob_recovery", 0.0)),
            "Slowdown": float(regime.get("prob_slowdown", 0.0)),
            "Contraction": float(regime.get("prob_contraction", 0.0)),
        },
        current=regime["regime"],
    )

    st.write("")
    st.divider()
    _nav_deck()


if __name__ == "__main__":
    main()
else:
    # Streamlit executes the module body, not __main__.
    main()
