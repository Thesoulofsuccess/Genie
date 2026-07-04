"""Regime badge and Risk-On/Off pill components."""
from __future__ import annotations

import streamlit as st

from genie.app import theme


def regime_badge(regime: str, confidence: float, *, as_of: str | None = None) -> None:
    """Render a large, colour-coded regime badge.

    Args:
        regime: One of Expansion/Slowdown/Contraction/Recovery.
        confidence: Confidence percentage (0..100).
        as_of: Optional ISO date string shown as a caption.
    """
    color = theme.regime_color(regime)
    pct = max(0.0, min(100.0, float(confidence)))
    as_of_html = (
        f"<div style='color:rgba(255,255,255,.72);font-size:{theme.TYPE['caption']};"
        f"margin-top:10px'>as of {as_of}</div>"
        if as_of
        else ""
    )
    st.markdown(
        f"""
        <div style="
            position:relative;overflow:hidden;
            background:linear-gradient(150deg,{color} 0%,{_darken(color)} 100%);
            border-radius:{theme.RADIUS['lg']};padding:20px 22px;color:white;
            box-shadow:{theme.SHADOW['lg']};">
          <div style="position:absolute;inset:0;border-radius:inherit;
              box-shadow:inset 0 1px 0 rgba(255,255,255,.22);pointer-events:none"></div>
          <div style="font-size:{theme.TYPE['caption']};letter-spacing:.08em;
                      text-transform:uppercase;opacity:.85;
                      font-weight:{theme.WEIGHT['semibold']}">Current Regime</div>
          <div style="font-size:{theme.TYPE['display']};font-weight:{theme.WEIGHT['bold']};
                      line-height:1.05;margin-top:3px;letter-spacing:-.02em">{regime}</div>
          <div style="display:flex;justify-content:space-between;align-items:baseline;
                      font-size:{theme.TYPE['small']};margin-top:14px;opacity:.95">
            <span>Confidence</span><span style="font-weight:{theme.WEIGHT['semibold']}">
            {pct:.0f}%</span></div>
          <div style="height:5px;border-radius:{theme.RADIUS['pill']};margin-top:5px;
              background:rgba(255,255,255,.22)">
            <div style="width:{pct:.0f}%;height:100%;border-radius:inherit;
                background:rgba(255,255,255,.92)"></div></div>
          {as_of_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def risk_on_off_pill(signal: str) -> None:
    """Render a Risk-On / Risk-Off / Neutral pill.

    Args:
        signal: "Risk-On", "Risk-Off", or "Neutral".
    """
    norm = (signal or "Neutral").lower()
    if "on" in norm:
        color, label = theme.POSITIVE, "Risk-On"
    elif "off" in norm:
        color, label = theme.NEGATIVE, "Risk-Off"
    else:
        color, label = theme.MUTED, "Neutral"
    st.markdown(theme.chip(f"● {label}", color, size="base"), unsafe_allow_html=True)


def _darken(hex_color: str, factor: float = 0.78) -> str:
    """Return a darkened variant of a hex colour for gradients."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return f"#{int(r*factor):02x}{int(g*factor):02x}{int(b*factor):02x}"


def _alpha(hex_color: str, alpha: float) -> str:
    """Return an rgba() string for a hex colour at the given alpha."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha})"
