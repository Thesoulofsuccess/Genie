"""Command-deck hero + signal instruments for the Genie landing page.

These render a dense, institutional "market-weather cockpit": a dark hero band
carrying the regime verdict, plain-language read, and a live LEI sparkline; a
strip of signal tiles; and a regime-probability distribution bar. Pure
HTML/SVG (no Plotly) so the landing paints fast and reads like a terminal.
"""
from __future__ import annotations

from typing import Sequence

import streamlit as st

from genie.app import theme as t


def _html(markup: str) -> str:
    """Flatten indented, multi-line HTML for safe ``st.markdown`` injection.

    Streamlit's markdown treats a blank line as the end of an HTML block and
    any 4-space-indented line as a code block — either turns injected HTML into
    escaped text. Dedent every line to column 0 and drop blank lines (keeping
    newlines as token separators) so the markup always renders as HTML.
    """
    return "\n".join(ln.strip() for ln in markup.splitlines() if ln.strip())


# ---------------------------------------------------------------------------
# Inline SVG sparkline — lightweight trend glyph, no Plotly overhead.
# ---------------------------------------------------------------------------
def sparkline_svg(
    values: Sequence[float],
    *,
    color: str,
    width: int = 132,
    height: int = 38,
    fill: bool = True,
    stroke: float = 1.9,
) -> str:
    """Return an inline ``<svg>`` sparkline for a numeric series."""
    vals = [float(v) for v in values if v == v]  # drop NaN
    if len(vals) < 2:
        return ""
    lo, hi = min(vals), max(vals)
    rng = (hi - lo) or 1.0
    n = len(vals)
    pts = [
        (i / (n - 1) * width, height - (v - lo) / rng * (height - 6) - 3)
        for i, v in enumerate(vals)
    ]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = ""
    if fill:
        poly = f"0,{height} " + line + f" {width},{height}"
        area = f'<polygon points="{poly}" fill="{color}" opacity=".12"/>'
    lx, ly = pts[-1]
    return (
        f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'preserveAspectRatio="none" style="display:block">{area}'
        f'<polyline points="{line}" fill="none" stroke="{color}" '
        f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round"/>'
        f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="2.4" fill="{color}"/></svg>'
    )


# ---------------------------------------------------------------------------
# Hero band — the market-weather verdict.
# ---------------------------------------------------------------------------
def hero_panel(
    *,
    regime: str,
    confidence: float,
    risk_on_off: str,
    stance: str,
    narrative: str,
    lei_value: float,
    lei_delta: float,
    lei_series: Sequence[float],
    as_of: str | None = None,
) -> None:
    """Render the full-width command-deck hero."""
    rc = t.regime_color(regime)
    pct = max(0.0, min(100.0, float(confidence)))
    risk_up = "on" in (risk_on_off or "").lower()
    risk_col = t.POSITIVE if risk_up else (t.NEGATIVE if "off" in (risk_on_off or "").lower() else t.MUTED)
    lei_up = lei_delta >= 0
    lei_col = "#7FBF9B" if lei_up else "#D98B80"  # lightened for dark bg
    spark = sparkline_svg(lei_series, color=lei_col, width=180, height=46)
    as_of_html = (
        f"<span style='color:rgba(255,255,255,.5);font-size:{t.TYPE['caption']}'>"
        f"as of {as_of}</span>" if as_of else ""
    )
    st.markdown(
        _html(f"""
        <div style="position:relative;overflow:hidden;border-radius:{t.RADIUS['lg']};
            background:linear-gradient(135deg,#0E1620 0%,#1A2330 52%,#233250 100%);
            box-shadow:{t.SHADOW['lg']};padding:26px 30px;margin-bottom:18px">
          <div style="position:absolute;top:-40%;right:-6%;width:420px;height:420px;
              border-radius:50%;background:radial-gradient(circle,{t.alpha(rc,.42)} 0%,
              rgba(0,0,0,0) 68%);pointer-events:none"></div>
          <div style="position:relative;display:flex;flex-wrap:wrap;gap:28px;
              justify-content:space-between;align-items:flex-start">

            <div style="flex:1 1 340px;min-width:300px">
              <div style="display:flex;align-items:center;gap:10px">
                <span style="width:9px;height:9px;border-radius:50%;background:{rc};
                    box-shadow:0 0 12px {rc}"></span>
                <span style="color:rgba(255,255,255,.62);font-size:{t.TYPE['caption']};
                    letter-spacing:.14em;text-transform:uppercase;
                    font-weight:{t.WEIGHT['semibold']}">Current Market Regime</span>
              </div>
              <div style="display:flex;align-items:baseline;gap:14px;margin-top:6px">
                <span style="color:#fff;font-size:44px;font-weight:{t.WEIGHT['bold']};
                    line-height:1;letter-spacing:-.02em">{regime}</span>
                {t.chip(('▲ ' if risk_up else '▼ ') + (risk_on_off or 'Neutral'),
                        risk_col, filled=True, size='small')}
              </div>
              <div style="color:rgba(255,255,255,.82);font-size:{t.TYPE['lead']};
                  font-weight:{t.WEIGHT['semibold']};margin-top:14px">{stance}</div>
              <div style="color:rgba(255,255,255,.62);font-size:{t.TYPE['body']};
                  margin-top:4px;max-width:52ch;line-height:1.5">{narrative}</div>
              <div style="display:flex;align-items:center;gap:10px;margin-top:16px;
                  max-width:320px">
                <span style="color:rgba(255,255,255,.55);font-size:{t.TYPE['caption']};
                    letter-spacing:.06em;text-transform:uppercase">Confidence</span>
                <div style="flex:1;height:6px;border-radius:{t.RADIUS['pill']};
                    background:rgba(255,255,255,.14)">
                  <div style="width:{pct:.0f}%;height:100%;border-radius:inherit;
                      background:linear-gradient(90deg,{rc},rgba(255,255,255,.9))"></div>
                </div>
                <span style="color:#fff;font-size:{t.TYPE['small']};
                    font-weight:{t.WEIGHT['semibold']}">{pct:.0f}%</span>
              </div>
            </div>

            <div style="flex:0 0 auto;text-align:right;padding-left:8px;
                border-left:1px solid rgba(255,255,255,.12)">
              <div style="color:rgba(255,255,255,.55);font-size:{t.TYPE['caption']};
                  letter-spacing:.1em;text-transform:uppercase;
                  font-weight:{t.WEIGHT['semibold']}">Composite LEI</div>
              <div style="color:#fff;font-size:38px;font-weight:{t.WEIGHT['bold']};
                  line-height:1.05;margin-top:2px">{lei_value:+.2f}</div>
              <div style="color:{lei_col};font-size:{t.TYPE['small']};
                  font-weight:{t.WEIGHT['semibold']};margin-bottom:6px">
                  {'▲' if lei_up else '▼'} {lei_delta:+.2f} MoM</div>
              <div style="display:flex;justify-content:flex-end">{spark}</div>
              <div style="margin-top:4px">{as_of_html}</div>
            </div>

          </div>
        </div>
        """),
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Signal tile — one instrument in the strip.
# ---------------------------------------------------------------------------
def signal_tile(
    label: str,
    value: str,
    *,
    accent: str,
    delta: str | None = None,
    delta_positive: bool | None = None,
    sparkline: Sequence[float] | None = None,
    bar_pct: float | None = None,
) -> None:
    """Render a single signal instrument tile (value + trend or gauge bar)."""
    if delta_positive is True:
        dcol, arr = t.POSITIVE, "▲"
    elif delta_positive is False:
        dcol, arr = t.NEGATIVE, "▼"
    else:
        dcol, arr = t.MUTED, "•"
    delta_html = (
        f"<span style='color:{dcol};font-size:{t.TYPE['small']};"
        f"font-weight:{t.WEIGHT['semibold']}'>{arr} {delta}</span>" if delta else ""
    )
    if sparkline is not None:
        viz = f"<div style='margin-top:8px'>{sparkline_svg(sparkline, color=accent, width=190, height=34)}</div>"
    elif bar_pct is not None:
        p = max(0.0, min(100.0, float(bar_pct)))
        viz = (
            f"<div style='height:6px;border-radius:{t.RADIUS['pill']};margin-top:12px;"
            f"background:{t.SUNKEN}'><div style='width:{p:.0f}%;height:100%;"
            f"border-radius:inherit;background:{accent}'></div></div>"
        )
    else:
        viz = ""
    st.markdown(
        _html(f"""
        <div class="ald-tile" style="{t.card_style(accent=accent, pad='md')}">
          <div style="display:flex;justify-content:space-between;align-items:baseline">
            {t.eyebrow(label)}{delta_html}
          </div>
          <div style="color:{t.INK};font-size:{t.TYPE['h2']};
              font-weight:{t.WEIGHT['bold']};margin-top:4px;line-height:1">{value}</div>
          {viz}
        </div>
        <style>.ald-tile:hover{{box-shadow:{t.SHADOW['lg']};transform:translateY(-2px)}}</style>
        """),
        unsafe_allow_html=True,
    )


def signal_row(tiles: Sequence[dict]) -> None:
    """Lay out signal tiles in an equal-width row."""
    cols = st.columns(len(tiles))
    for col, tile in zip(cols, tiles):
        with col:
            signal_tile(**tile)


# ---------------------------------------------------------------------------
# Portfolio X-Ray — verdict banner + directive cards.
# ---------------------------------------------------------------------------
_SEVERITY_COLOR = {"high": None, "medium": None, "low": None, "good": None}


def exposure_bars(
    exposure: dict[str, float],
    *,
    title: str,
    cap: float | None = None,
    favoured: set[str] | None = None,
) -> None:
    """Horizontal weight bars per sector; breaches over ``cap`` shown in warning."""
    favoured = favoured or set()
    if not exposure:
        return
    mx = max(exposure.values()) or 1.0
    rows = ""
    for label, w in exposure.items():
        over = cap is not None and w > cap + 1e-9
        color = t.WARNING if over else (t.POSITIVE if label in favoured else t.ACCENT)
        star = " *" if label in favoured else ""
        rows += (
            f"<div style='display:flex;align-items:center;gap:10px;margin:7px 0'>"
            f"<div style='flex:0 0 108px;color:{t.SLATE};font-size:{t.TYPE['small']};"
            f"text-align:right'>{label}{star}</div>"
            f"<div style='flex:1;height:16px;border-radius:{t.RADIUS['sm']};"
            f"background:{t.SUNKEN};overflow:hidden'>"
            f"<div style='width:{w/mx*100:.1f}%;height:100%;background:{color};"
            f"border-radius:inherit'></div></div>"
            f"<div style='flex:0 0 44px;color:{t.INK};font-size:{t.TYPE['small']};"
            f"font-weight:{t.WEIGHT['semibold']}'>{w*100:.0f}%</div></div>"
        )
    cap_note = (
        f"<span style='color:{t.MUTED};font-size:{t.TYPE['caption']}'>guide {cap*100:.0f}% "
        f"&middot; * favoured</span>" if cap is not None else ""
    )
    st.markdown(
        _html(f"""
        <div style="{t.card_style(pad='md', full_height=False)}">
          <div style="display:flex;justify-content:space-between;align-items:baseline;
              margin-bottom:8px">
            <span style="color:{t.INK};font-weight:{t.WEIGHT['semibold']};
                font-size:{t.TYPE['body']}">{title}</span>{cap_note}
          </div>
          {rows}
        </div>
        """),
        unsafe_allow_html=True,
    )


def _sev_color(severity: str) -> str:
    return {
        "high": t.NEGATIVE,
        "medium": t.WARNING,
        "low": t.ACCENT,
        "good": t.POSITIVE,
    }.get(severity, t.SLATE)


def verdict_banner(
    *,
    market: str,
    regime: str,
    verdict: str,
    fit_score: float,
    n_holdings: int,
    top_sector: str,
    n_directives: int,
) -> None:
    """Dark command-deck banner summarising the portfolio verdict."""
    rc = t.regime_color(regime)
    fit = max(0.0, min(100.0, float(fit_score)))
    stat = lambda label, val: (
        f"<div style='text-align:center'>"
        f"<div style='color:#fff;font-size:{t.TYPE['h2']};font-weight:{t.WEIGHT['bold']};"
        f"line-height:1'>{val}</div>"
        f"<div style='color:rgba(255,255,255,.55);font-size:{t.TYPE['caption']};"
        f"letter-spacing:.06em;text-transform:uppercase;margin-top:4px'>{label}</div></div>"
    )
    st.markdown(
        _html(f"""
        <div style="position:relative;overflow:hidden;border-radius:{t.RADIUS['lg']};
            background:linear-gradient(135deg,#0E1620 0%,#1A2330 55%,#233250 100%);
            box-shadow:{t.SHADOW['lg']};padding:24px 28px;margin-bottom:18px">
          <div style="position:absolute;top:-45%;right:-4%;width:380px;height:380px;
              border-radius:50%;background:radial-gradient(circle,{t.alpha(rc,.40)} 0%,
              rgba(0,0,0,0) 68%);pointer-events:none"></div>
          <div style="position:relative;display:flex;flex-wrap:wrap;gap:26px;
              justify-content:space-between;align-items:center">
            <div style="flex:1 1 320px;min-width:280px">
              <div style="color:rgba(255,255,255,.6);font-size:{t.TYPE['caption']};
                  letter-spacing:.14em;text-transform:uppercase;
                  font-weight:{t.WEIGHT['semibold']}">Portfolio X-Ray · {market}</div>
              <div style="color:#fff;font-size:{t.TYPE['h1']};font-weight:{t.WEIGHT['bold']};
                  line-height:1.12;margin-top:8px;max-width:30ch">{verdict}</div>
              <div style="margin-top:12px">{t.chip('Regime · ' + regime, rc, filled=True,
                                                    size='small')}</div>
            </div>
            <div style="flex:0 0 auto;display:flex;gap:30px;padding-left:22px;
                border-left:1px solid rgba(255,255,255,.12)">
              {stat('Regime fit', f'{fit:.0f}')}
              {stat('Holdings', str(n_holdings))}
              {stat('Top sector', top_sector or '—')}
              {stat('Directives', str(n_directives))}
            </div>
          </div>
        </div>
        """),
        unsafe_allow_html=True,
    )


def brief_panel(sentences: list[str], *, regime: str) -> None:
    """The macro→your-book bridge: plain sentences in a regime-accented card."""
    if not sentences:
        return
    rc = t.regime_color(regime)
    body = " ".join(sentences)
    st.markdown(
        _html(f"""
        <div style="{t.card_style(accent=rc, pad='lg', full_height=False)}
            margin-bottom:16px">
          <div style="color:{t.TEXT_FAINT};font-size:{t.TYPE['caption']};
              letter-spacing:{t.TRACKING};text-transform:uppercase;
              font-weight:{t.WEIGHT['semibold']};margin-bottom:8px">
            What this means for your book</div>
          <div style="color:{t.INK};font-size:{t.TYPE['lead']};line-height:1.6">{body}</div>
        </div>
        """),
        unsafe_allow_html=True,
    )


def directive_card(
    *,
    tag: str,
    severity: str,
    title: str,
    detail: str,
    metric: str | None = None,
    index: int | None = None,
) -> None:
    """Render one ranked directive as a card with a severity rail + metric chip."""
    color = _sev_color(severity)
    num = (
        f"<span style='flex:0 0 auto;width:26px;height:26px;border-radius:{t.RADIUS['pill']};"
        f"background:{t.alpha(color,.14)};color:{color};font-weight:{t.WEIGHT['bold']};"
        f"font-size:{t.TYPE['small']};display:flex;align-items:center;justify-content:center'>"
        f"{index}</span>" if index is not None else ""
    )
    metric_html = (
        f"<span style='flex:0 0 auto;background:{color};color:#fff;"
        f"border-radius:{t.RADIUS['sm']};padding:3px 11px;font-weight:{t.WEIGHT['bold']};"
        f"font-size:{t.TYPE['base']};white-space:nowrap'>{metric}</span>" if metric else ""
    )
    st.markdown(
        _html(f"""
        <div style="{t.card_style(accent=color, pad='md', full_height=False)}
            margin-bottom:10px">
          <div style="display:flex;align-items:flex-start;gap:12px">
            {num}
            <div style="flex:1 1 auto">
              <div style="display:flex;align-items:center;gap:8px;margin-bottom:3px">
                {t.chip(tag, color, size='caption')}
              </div>
              <div style="color:{t.INK};font-size:{t.TYPE['lead']};
                  font-weight:{t.WEIGHT['semibold']};line-height:1.3">{title}</div>
              <div style="color:{t.SLATE};font-size:{t.TYPE['body']};margin-top:5px;
                  line-height:1.5">{detail}</div>
            </div>
            {metric_html}
          </div>
        </div>
        """),
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Regime probability distribution — where we are across the 4 states.
# ---------------------------------------------------------------------------
def regime_distribution(probs: dict[str, float], *, current: str) -> None:
    """Render a horizontal stacked bar of regime probabilities."""
    order = t.REGIME_ORDER
    total = sum(max(0.0, probs.get(r, 0.0)) for r in order) or 1.0
    segs = ""
    for r in order:
        p = max(0.0, probs.get(r, 0.0)) / total * 100
        if p < 0.5:
            continue
        rc = t.regime_color(r)
        is_cur = r == current
        seg_label = f"{p:.0f}%" if p >= 9 else ""
        ring = "box-shadow:inset 0 0 0 2px rgba(255,255,255,.35);" if is_cur else ""
        segs += (
            f"<div title='{r} {p:.0f}%' style='width:{p:.2f}%;background:{rc};"
            f"opacity:{1 if is_cur else .5};display:flex;align-items:center;"
            f"justify-content:center;color:#fff;font-size:{t.TYPE['caption']};"
            f"font-weight:{t.WEIGHT['bold']};{ring}'>{seg_label}</div>"
        )
    legend = "".join(
        f"<span style='display:inline-flex;align-items:center;gap:5px;margin-right:14px'>"
        f"<span style='width:9px;height:9px;border-radius:2px;background:{t.regime_color(r)};"
        f"opacity:{1 if r == current else .5}'></span>"
        f"<span style='color:{t.SLATE};font-size:{t.TYPE['small']}'>{r}</span></span>"
        for r in order
    )
    st.markdown(
        _html(f"""
        <div style="{t.card_style(pad='md', full_height=False)}">
          <div style="display:flex;justify-content:space-between;align-items:baseline;
              margin-bottom:10px">
            <span style="color:{t.INK};font-weight:{t.WEIGHT['semibold']};
                font-size:{t.TYPE['body']}">Regime Probability Distribution</span>
            <span style="color:{t.MUTED};font-size:{t.TYPE['caption']}">
                ensemble · rules + HMM</span>
          </div>
          <div style="display:flex;height:34px;border-radius:{t.RADIUS['sm']};
              overflow:hidden;gap:2px">{segs}</div>
          <div style="margin-top:12px">{legend}</div>
        </div>
        """),
        unsafe_allow_html=True,
    )
