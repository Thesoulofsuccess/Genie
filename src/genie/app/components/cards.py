"""KPI cards and metric tables."""
from __future__ import annotations

from typing import Sequence

import streamlit as st

from genie.app import theme


def kpi_card(
    label: str,
    value: str,
    *,
    delta: str | None = None,
    delta_positive: bool | None = None,
    accent: str | None = None,
    help_text: str | None = None,
) -> None:
    """Render a single KPI card with optional delta and left accent bar.

    Args:
        label: Small uppercase caption above the value.
        value: The headline metric (already formatted).
        delta: Optional secondary line (e.g. "+1.2% MoM").
        delta_positive: Colour the delta green (True) / red (False) / muted (None).
        accent: Hex colour for the left accent bar (defaults to theme accent).
        help_text: Optional tooltip-style caption below the value.
    """
    accent = accent or theme.ACCENT
    if delta_positive is True:
        delta_color, arrow = theme.POSITIVE, "▲"
    elif delta_positive is False:
        delta_color, arrow = theme.NEGATIVE, "▼"
    else:
        delta_color, arrow = theme.MUTED, "•"
    delta_html = (
        f"<div style='display:inline-flex;align-items:center;gap:4px;margin-top:6px;"
        f"background:{theme.alpha(delta_color, .10)};border-radius:{theme.RADIUS['sm']};"
        f"padding:1px 7px;color:{delta_color};font-size:{theme.TYPE['small']};"
        f"font-weight:{theme.WEIGHT['semibold']}'>{arrow} {delta}</div>"
        if delta
        else ""
    )
    help_html = (
        f"<div style='color:{theme.MUTED};font-size:{theme.TYPE['caption']};"
        f"margin-top:8px'>{help_text}</div>"
        if help_text
        else ""
    )
    st.markdown(
        f"""
        <div class="ald-kpi" style="{theme.card_style(accent=accent, pad='md')}">
          {theme.eyebrow(label)}
          <div style="color:{theme.INK};font-size:{theme.TYPE['h1']};
                      font-weight:{theme.WEIGHT['semibold']};margin-top:3px;
                      line-height:1.05;letter-spacing:-.01em">{value}</div>
          {delta_html}{help_html}
        </div>
        <style>.ald-kpi:hover{{box-shadow:{theme.SHADOW['lg']};
               transform:translateY(-2px)}}</style>
        """,
        unsafe_allow_html=True,
    )


def kpi_row(cards: Sequence[dict]) -> None:
    """Render a horizontal row of KPI cards.

    Args:
        cards: A sequence of kwargs dicts, each passed to :func:`kpi_card`.
    """
    cols = st.columns(len(cards))
    for col, card in zip(cols, cards):
        with col:
            kpi_card(**card)


def metric_table(rows: Sequence[tuple[str, str]], title: str | None = None) -> None:
    """Render a compact two-column label/value table inside a card.

    Args:
        rows: Sequence of (label, value) string pairs.
        title: Optional card title.
    """
    title_html = (
        f"<div style='color:{theme.INK};font-weight:{theme.WEIGHT['semibold']};"
        f"font-size:{theme.TYPE['body']};margin-bottom:10px'>{title}</div>"
        if title
        else ""
    )
    n = len(rows)
    body = "".join(
        f"<div style='display:flex;justify-content:space-between;align-items:center;"
        f"padding:6px 0;{'' if i == n - 1 else f'border-bottom:1px solid {theme.HAIRLINE};'}'>"
        f"<span style='color:{theme.SLATE};font-size:{theme.TYPE['small']}'>{label}</span>"
        f"<span style='color:{theme.INK};font-size:{theme.TYPE['small']};"
        f"font-weight:{theme.WEIGHT['semibold']}'>{value}</span></div>"
        for i, (label, value) in enumerate(rows)
    )
    st.markdown(
        f"""<div style="{theme.card_style(pad='md', full_height=False)}">"""
        f"""{title_html}{body}</div>""",
        unsafe_allow_html=True,
    )
