"""Page 0 — My Portfolio (the decision-first front door).

Paste or upload holdings → an instant regime-aware X-Ray of *your* book and a
ranked set of plain-language directives. This is the product surface: decision
intelligence over data overload. The analytics pages (Regime, Rebalancer,
Backtest) sit behind it as the "why".
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from genie.app import data_access as da, theme  # noqa: E402
from genie.app.components import (  # noqa: E402
    brief_panel,
    directive_card,
    exposure_bars,
    signal_row,
    verdict_banner,
)
from genie.markets import get_profile  # noqa: E402
from genie.portfolio.ingest_user import parse_holdings, save_holdings_csv  # noqa: E402
from genie.portfolio.xray import compute_xray  # noqa: E402
from genie.services.xray_service import build_optimised_plan  # noqa: E402

st.set_page_config(page_title="Genie — My Portfolio", page_icon="🧭", layout="wide")

_SAMPLE = """RELIANCE  11
TCS  16
INFY  12
HCLTECH  8
HDFCBANK  12
ICICIBANK  8
SUNPHARMA  6
MARUTI  6
TITAN  5
DMART  5
ASIANPAINT  5
DABUR  6"""


def _price_lookup(symbols):
    """Best-effort last-close lookup (for quantity → weight)."""
    try:
        from genie.ingestion.yfinance_client import fetch_ohlcv

        df = fetch_ohlcv(list(symbols), period="5d", interval="1d")
        last = df.sort_values("date").groupby("symbol")["close"].last()
        return {str(k): float(v) for k, v in last.items()}
    except Exception:
        return {}


def _header() -> None:
    st.markdown(
        f"""<div style="display:flex;align-items:center;gap:12px">
          <h1 style="margin:0;font-size:{theme.TYPE['h1']}">🧭 My Portfolio</h1>
          {theme.chip('X-RAY', theme.ACCENT)}
        </div>
        <div style="color:{theme.SLATE};font-size:{theme.TYPE['base']};margin-top:2px">
          Paste your holdings — get a regime-aware read and clear directives, not a data dump.
        </div>""",
        unsafe_allow_html=True,
    )


def _input_panel() -> tuple[str, object]:
    st.markdown("#### Add your holdings")
    st.caption(
        "One line per position: **`SYMBOL  QUANTITY`** (e.g. `TCS 50`), "
        "**`SYMBOL  WEIGHT%`** (e.g. `TCS 12%`), or upload a broker CSV. "
        "India (NSE) large-caps supported today."
    )
    if "xray_text" not in st.session_state:
        st.session_state.xray_text = ""
    c1, c2 = st.columns([2, 1])
    with c1:
        text = st.text_area(
            "Paste holdings",
            key="xray_text",
            height=180,
            placeholder="RELIANCE 11\nTCS 16\nHDFCBANK 12\n...",
            label_visibility="collapsed",
        )
    with c2:
        upload = st.file_uploader("…or upload a CSV", type=["csv"])
        st.write("")
        if st.button("Load a sample HNI book", width="stretch"):
            st.session_state.xray_text = _SAMPLE
            st.rerun()
        analyze = st.button("⚡ Analyse my portfolio", type="primary", width="stretch")
    return text, upload, analyze


def _render_rebalance(plan) -> None:
    """Before→after impact + the optimiser's concrete moves."""
    if plan is None or not plan.available:
        return

    def arrow(a: str, b: str) -> str:
        return f"{a} → {b}"

    st.markdown(theme.eyebrow("Proposed rebalance"), unsafe_allow_html=True)
    st.caption(
        f"Regime-aware mean-variance optimiser · ~{plan.turnover*100:.0f}% turnover · "
        "anchored to your book (incremental tilts). Scenarios, not instructions."
    )
    st.write("")
    signal_row([
        {"label": "Diversification", "accent": theme.ACCENT,
         "value": arrow(f"{plan.div_before*100:.0f}", f"{plan.div_after*100:.0f}"),
         "delta": f"{(plan.div_after-plan.div_before)*100:+.0f}",
         "delta_positive": plan.div_after >= plan.div_before},
        {"label": "Est. volatility", "accent": theme.SLATE,
         "value": arrow(f"{plan.vol_before*100:.0f}%", f"{plan.vol_after*100:.0f}%"),
         "delta": f"{(plan.vol_after-plan.vol_before)*100:+.0f}%",
         "delta_positive": plan.vol_after <= plan.vol_before},
        {"label": "Regime fit", "accent": theme.POSITIVE,
         "value": arrow(f"{plan.fit_before:.0f}", f"{plan.fit_after:.0f}"),
         "delta": f"{plan.fit_after-plan.fit_before:+.0f}",
         "delta_positive": plan.fit_after >= plan.fit_before},
        {"label": "Turnover", "accent": theme.WARNING,
         "value": f"{plan.turnover*100:.0f}%", "bar_pct": min(100.0, plan.turnover*100)},
    ])
    st.write("")
    moves = [m for m in plan.moves if abs(m.delta) >= 0.005]
    if moves:
        df = pd.DataFrame([
            {"Name": m.name, "Sector": m.sector, "Action": m.action.title(),
             "Current": f"{m.current*100:.0f}%", "Target": f"{m.target*100:.0f}%",
             "Δ": f"{m.delta*100:+.0f}%"}
            for m in moves
        ])
        st.dataframe(df, width="stretch", hide_index=True)
    st.write("")
    st.divider()


def _render_xray(xray, plan=None) -> None:
    # 1) Verdict banner
    top_sector = next(iter(xray.sector_exposure), "—")
    directives = plan.directives if (plan and plan.available and plan.directives) else xray.directives
    verdict_banner(
        market=xray.market,
        regime=xray.regime,
        verdict=xray.verdict,
        fit_score=xray.regime_fit_score,
        n_holdings=xray.n_holdings,
        top_sector=top_sector,
        n_directives=len([d for d in directives if d.severity != "good"]),
    )

    # 1b) The macro -> your-book bridge (the Interpreter's heart)
    brief_panel(xray.brief, regime=xray.regime)

    # 2) The directives — optimiser-backed when available
    st.markdown(theme.eyebrow("What to do"), unsafe_allow_html=True)
    st.write("")
    for i, d in enumerate(directives, start=1):
        directive_card(
            tag=d.tag, severity=d.severity, title=d.title, detail=d.detail,
            metric=d.metric, index=i if d.severity != "good" else None,
        )

    st.write("")
    st.divider()

    # 2b) The optimiser's proposed rebalance (evidence behind the directives)
    _render_rebalance(plan)

    # 3) The read (the "why" — structure)
    st.markdown(theme.eyebrow("The read"), unsafe_allow_html=True)
    st.write("")
    top = xray.top_name
    signal_row([
        {"label": "Concentration (HHI)", "value": f"{xray.hhi:.2f}",
         "accent": theme.WARNING if xray.hhi > 0.15 else theme.POSITIVE,
         "bar_pct": min(100.0, xray.hhi / 0.25 * 100)},
        {"label": "Effective breadth", "value": f"{xray.effective_n:.1f}",
         "accent": theme.ACCENT, "bar_pct": min(100.0, xray.effective_n / 20 * 100)},
        {"label": "Largest position", "value": (f"{top[2]*100:.0f}%" if top else "—"),
         "accent": theme.NEGATIVE if (top and top[2] > 0.10) else theme.POSITIVE,
         "bar_pct": (min(100.0, top[2] / 0.20 * 100) if top else 0)},
        {"label": f"{xray.regime} fit", "value": f"{xray.regime_fit_score:.0f}",
         "accent": theme.regime_color(xray.regime), "bar_pct": xray.regime_fit_score},
    ])

    st.write("")
    profile = get_profile("IN")
    fav = profile.favoured_sector_set(xray.regime)
    x1, x2 = st.columns([1.2, 1])
    with x1:
        exposure_bars(xray.sector_exposure, title="Sector exposure",
                      cap=profile.max_sector_weight, favoured=fav)
    with x2:
        small = theme.TYPE["small"]
        holdings_rows = "".join(
            f"<div style='display:flex;justify-content:space-between;padding:5px 0;"
            f"border-bottom:1px solid {theme.HAIRLINE}'>"
            f"<span style='color:{theme.SLATE};font-size:{small}'>"
            f"{profile.name_of(s)}</span>"
            f"<span style='color:{theme.INK};font-size:{small};"
            f"font-weight:{theme.WEIGHT['semibold']}'>{w*100:.1f}%</span></div>"
            for s, w in sorted(xray.weights.items(), key=lambda kv: kv[1], reverse=True)
        )
        card = theme.card_style(pad="md", full_height=False)
        title = theme.TYPE["body"]
        st.markdown(
            f"<div style='{card}'>"
            f"<div style='color:{theme.INK};font-weight:{theme.WEIGHT['semibold']};"
            f"font-size:{title};margin-bottom:8px'>Covered holdings "
            f"({xray.n_holdings})</div>{holdings_rows}</div>",
            unsafe_allow_html=True,
        )

    if xray.unknown_weight > 0.005:
        st.caption(
            f"⚠ {xray.unknown_weight*100:.0f}% of your input sits in symbols we don't "
            f"classify yet ({', '.join(xray.unknown[:8])}) — excluded from the read."
        )

    st.write("")
    st.info(
        "Saved to your book — the **Rebalancer** page now runs the full optimiser on these "
        "holdings, and **Regime** explains the macro backdrop behind these directives.",
        icon="➡️",
    )


def main() -> None:
    theme.inject_css()
    _header()

    with st.sidebar:
        st.markdown("### Market")
        st.selectbox("Market", ["India (NSE)"], index=0, label_visibility="collapsed",
                     help="US / global markets are on the roadmap.")
        st.caption(get_profile("IN").regulatory_note)

    # Deep-link: ?demo=1 seeds the sample book and analyses it (onboarding / sharing).
    demo = st.query_params.get("demo") in ("1", "true", "yes")
    if demo and not st.session_state.get("xray_text"):
        st.session_state.xray_text = _SAMPLE

    st.write("")
    text, upload, analyze = _input_panel()

    if analyze or upload is not None or (demo and text):
        profile = get_profile("IN")
        parsed = parse_holdings(
            profile,
            text=text or None,
            csv_bytes=(upload.getvalue() if upload is not None else None),
            price_lookup=_price_lookup,
        )
        if not parsed.ok:
            st.error(
                "Couldn't read any covered holdings. Check the format — one `SYMBOL amount` "
                "per line — and that the tickers are NSE large-caps (e.g. TCS, HDFCBANK)."
            )
            return
        save_holdings_csv(parsed.weights)
        da.refresh()
        st.cache_data.clear()
        regime = da.get_current_regime()
        xray = compute_xray(parsed, profile, regime)
        with st.spinner("Running the regime-aware optimiser on your book…"):
            plan = build_optimised_plan(parsed.weights, profile, regime)
        st.divider()
        _render_xray(xray, plan)
    else:
        st.write("")
        card = theme.card_style(pad="lg", full_height=False)
        st.markdown(
            f"<div style='{card}text-align:center;color:{theme.MUTED}'>"
            f"Paste your holdings above or load the sample, then "
            f"<b style='color:{theme.INK}'>Analyse</b> to see your regime-aware read and "
            f"directives.</div>",
            unsafe_allow_html=True,
        )


main()
