"""Signal gauges (Plotly indicator dials)."""
from __future__ import annotations

import plotly.graph_objects as go

from genie.app import theme


def signal_gauge(
    value: float,
    title: str,
    *,
    vmin: float = 0.0,
    vmax: float = 100.0,
    suffix: str = "%",
    good_high: bool = True,
) -> go.Figure:
    """Return a gauge dial for a 0..100-style signal.

    Args:
        value: The current value.
        title: Gauge title.
        vmin: Minimum of the dial range.
        vmax: Maximum of the dial range.
        suffix: Number suffix (e.g. "%").
        good_high: If True, high values are green; if False, high values are red
            (used for risk metrics like recession probability).
    """
    span = vmax - vmin
    if good_high:
        steps = [
            {"range": [vmin, vmin + span * 0.4], "color": theme._tint(theme.NEGATIVE)},
            {"range": [vmin + span * 0.4, vmin + span * 0.7], "color": theme._tint(theme.WARNING)},
            {"range": [vmin + span * 0.7, vmax], "color": theme._tint(theme.POSITIVE)},
        ]
    else:
        steps = [
            {"range": [vmin, vmin + span * 0.3], "color": theme._tint(theme.POSITIVE)},
            {"range": [vmin + span * 0.3, vmin + span * 0.6], "color": theme._tint(theme.WARNING)},
            {"range": [vmin + span * 0.6, vmax], "color": theme._tint(theme.NEGATIVE)},
        ]
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=value,
            number={"suffix": suffix, "font": {"size": 26, "color": theme.INK}},
            title={"text": title, "font": {"size": 12, "color": theme.SLATE}},
            gauge={
                "axis": {"range": [vmin, vmax], "tickcolor": theme.MUTED,
                         "tickfont": {"size": 9, "color": theme.MUTED}},
                "bar": {"color": theme.INK, "thickness": 0.25},
                "bgcolor": theme.SURFACE,
                "borderwidth": 0,
                "steps": steps,
            },
        )
    )
    fig.update_layout(
        height=200,
        margin={"l": 20, "r": 20, "t": 40, "b": 10},
        paper_bgcolor=theme.SURFACE,
        font={"family": theme.FONT_FAMILY},
    )
    return fig


def confidence_gauge(confidence: float, title: str = "Regime Confidence") -> go.Figure:
    """Convenience wrapper: a 0..100 confidence gauge (higher is better)."""
    return signal_gauge(confidence, title, vmin=0, vmax=100, suffix="%", good_high=True)
