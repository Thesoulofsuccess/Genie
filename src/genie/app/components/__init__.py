"""Reusable Streamlit UI components for Genie.

Exposes KPI cards, the regime badge, and signal gauges. Components render
HTML/Streamlit directly and carry the institutional house style from
`genie.app.theme`.
"""
from __future__ import annotations

from genie.app.components.cards import kpi_card, kpi_row, metric_table
from genie.app.components.regime_badge import regime_badge, risk_on_off_pill
from genie.app.components.gauges import signal_gauge, confidence_gauge
from genie.app.components.hero import (
    brief_panel,
    directive_card,
    exposure_bars,
    hero_panel,
    regime_distribution,
    signal_row,
    signal_tile,
    sparkline_svg,
    verdict_banner,
)

__all__ = [
    "kpi_card",
    "kpi_row",
    "metric_table",
    "regime_badge",
    "risk_on_off_pill",
    "signal_gauge",
    "confidence_gauge",
    "hero_panel",
    "regime_distribution",
    "signal_row",
    "signal_tile",
    "sparkline_svg",
    "directive_card",
    "verdict_banner",
    "exposure_bars",
    "brief_panel",
]
