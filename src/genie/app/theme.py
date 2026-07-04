"""Institutional design system — single source of truth for the Genie UI.

A muted, BlackRock-adjacent visual language: deep slate ink, restrained
accent blues, semantic regime colours, and a disciplined set of **scale tokens**
(space, radius, shadow, type) so every component renders on the same rhythm.

Token architecture (three layers):
  1. Primitives   — raw palette + numeric scales (INK, SPACE, RADIUS, SHADOW…).
  2. Semantic     — role-based aliases (TEXT, SURFACE, BORDER, POSITIVE…).
  3. Component    — builders that assemble the above into ready CSS
                    (``card_style``, ``chip``, ``global_css``, ``inject_css``).

Every chart and component imports from here so the look stays consistent, and
page chrome is injected once via :func:`inject_css` instead of being hand-rolled
per page.
"""
from __future__ import annotations

from typing import Final

# ============================================================================
# 1. PRIMITIVES — palette
# ============================================================================

# --- Core neutrals ---------------------------------------------------------
INK: Final[str] = "#1A2330"          # primary text / dark surfaces
SLATE: Final[str] = "#42526B"        # secondary text
MUTED: Final[str] = "#8593A8"        # tertiary / gridlines text
HAIRLINE: Final[str] = "#E3E8EF"     # gridlines, borders
SURFACE: Final[str] = "#FFFFFF"      # card / paper background
CANVAS: Final[str] = "#F5F7FB"       # page background (a touch cooler for lift)
SUNKEN: Final[str] = "#EEF2F8"       # recessed wells / table stripes

# --- Accents (restrained) --------------------------------------------------
ACCENT: Final[str] = "#2C5F8A"       # primary accent blue
ACCENT_SOFT: Final[str] = "#7FA6C9"  # secondary accent
ACCENT_DEEP: Final[str] = "#214A6E"  # pressed / hover-dark accent
GOLD: Final[str] = "#B08A3E"         # highlight / emphasis

# --- Semantic status --------------------------------------------------------
POSITIVE: Final[str] = "#2E7D5B"     # gains / risk-on / buy
NEGATIVE: Final[str] = "#B04A3F"     # losses / risk-off / sell
WARNING: Final[str] = "#C08A2E"      # caution / reduce

# --- Regime colours (semantic, colour-blind-mindful) ------------------------
REGIME_COLORS: Final[dict[str, str]] = {
    "Expansion": "#2E7D5B",    # green — growth accelerating
    "Recovery": "#3E7CB1",     # blue — bottoming / improving
    "Slowdown": "#C08A2E",     # amber — decelerating
    "Contraction": "#B04A3F",  # red — falling / risk
}
REGIME_ORDER: Final[list[str]] = ["Recovery", "Expansion", "Slowdown", "Contraction"]

# Sequential ramp for heatmaps (low → high), muted blues/greys.
HEATMAP_DIVERGING: Final[str] = "RdBu_r"   # correlations: -1..+1
HEATMAP_SEQUENTIAL: Final[list[list]] = [
    [0.0, "#F5F7FB"],
    [0.5, "#7FA6C9"],
    [1.0, "#2C5F8A"],
]

# Categorical palette for multi-series charts (sectors, etc.) — muted.
CATEGORICAL: Final[list[str]] = [
    "#2C5F8A", "#2E7D5B", "#B08A3E", "#7E6699",
    "#B04A3F", "#3E8E8A", "#8593A8", "#C08A2E",
    "#5B7A9A", "#6B8E4E",
]

# ============================================================================
# 1. PRIMITIVES — scales (the tokens the old code was missing)
# ============================================================================

FONT_FAMILY: Final[str] = "Inter, 'Segoe UI', system-ui, sans-serif"
MONO_FAMILY: Final[str] = "'JetBrains Mono', 'SF Mono', ui-monospace, monospace"

# Spacing scale (px) — a 4pt-derived rhythm. Reference as SPACE["md"].
SPACE: Final[dict[str, str]] = {
    "xs": "4px", "sm": "8px", "md": "12px", "lg": "16px",
    "xl": "22px", "2xl": "32px", "3xl": "48px",
}

# Corner radii (px).
RADIUS: Final[dict[str, str]] = {
    "sm": "6px", "md": "10px", "lg": "14px", "pill": "999px",
}

# Elevation — soft, low-contrast shadows tuned for a light institutional canvas.
SHADOW: Final[dict[str, str]] = {
    "none": "none",
    "sm": "0 1px 2px rgba(26,35,48,.06)",
    "md": "0 2px 8px rgba(26,35,48,.07), 0 1px 2px rgba(26,35,48,.05)",
    "lg": "0 8px 24px rgba(26,35,48,.10), 0 2px 6px rgba(26,35,48,.06)",
    "accent": "0 6px 18px rgba(44,95,138,.22)",
}

# Type scale (px) and weights — one ladder for the whole app.
TYPE: Final[dict[str, str]] = {
    "caption": "11px", "small": "12px", "body": "13px", "base": "14px",
    "lead": "16px", "h3": "18px", "h2": "22px", "h1": "28px", "display": "34px",
}
WEIGHT: Final[dict[str, int]] = {
    "regular": 400, "medium": 500, "semibold": 600, "bold": 700,
}
TRACKING: Final[str] = ".06em"   # uppercase eyebrow / label letter-spacing

# ============================================================================
# 2. SEMANTIC aliases (role-based names the components should prefer)
# ============================================================================

TEXT: Final[str] = INK
TEXT_SUBTLE: Final[str] = SLATE
TEXT_FAINT: Final[str] = MUTED
BORDER: Final[str] = HAIRLINE


# ============================================================================
# Colour helpers
# ============================================================================

def regime_color(regime: str) -> str:
    """Return the semantic colour for a regime name (defaulting to slate)."""
    return REGIME_COLORS.get(regime, SLATE)


def _rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def alpha(hex_color: str, a: float = 0.18) -> str:
    """Return an ``rgba()`` string for a hex colour at the given alpha."""
    r, g, b = _rgb(hex_color)
    return f"rgba({r},{g},{b},{a})"


def darken(hex_color: str, factor: float = 0.78) -> str:
    """Return a darkened variant of a hex colour (for gradients / hovers)."""
    r, g, b = _rgb(hex_color)
    return f"#{int(r*factor):02x}{int(g*factor):02x}{int(b*factor):02x}"


# Backwards-compatible private alias (old components import ``theme._tint``).
def _tint(hex_color: str, alpha_: float = 0.18) -> str:
    """Deprecated: use :func:`alpha`. Kept for existing call sites."""
    return alpha(hex_color, alpha_)


# ============================================================================
# 3. COMPONENT builders
# ============================================================================

def card_style(
    *,
    accent: str | None = None,
    pad: str = "lg",
    radius: str = "md",
    shadow: str = "md",
    full_height: bool = True,
) -> str:
    """Return a consistent card CSS declaration string.

    Centralises the surface + border + elevation + padding contract so no
    component hand-rolls magic numbers. Use inside an inline ``style="..."``.

    Args:
        accent: Optional hex colour for a 3px left accent rail.
        pad: Key into :data:`SPACE` for interior padding (v) / +4 (h).
        radius: Key into :data:`RADIUS`.
        shadow: Key into :data:`SHADOW`.
        full_height: Stretch to the column height (for KPI rows).
    """
    rail = f"border-left:3px solid {accent};" if accent else ""
    pv = SPACE.get(pad, pad)
    return (
        f"background:{SURFACE};"
        f"border:1px solid {BORDER};{rail}"
        f"border-radius:{RADIUS.get(radius, radius)};"
        f"box-shadow:{SHADOW.get(shadow, shadow)};"
        f"padding:{pv} {SPACE['lg']};"
        f"{'height:100%;' if full_height else ''}"
        f"transition:box-shadow .15s ease, transform .15s ease;"
    )


def chip(text: str, color: str, *, filled: bool = False, size: str = "caption") -> str:
    """Return HTML for a small status pill/chip.

    Args:
        text: Chip label.
        color: Base hex colour.
        filled: Solid background (True) vs. soft tint (False).
        size: Key into :data:`TYPE`.
    """
    if filled:
        bg, fg, bd = color, "#FFFFFF", color
    else:
        bg, fg, bd = alpha(color, 0.12), color, color
    return (
        f"<span style=\"display:inline-block;background:{bg};color:{fg};"
        f"border:1px solid {bd};border-radius:{RADIUS['pill']};"
        f"padding:2px 11px;font-size:{TYPE.get(size, size)};"
        f"font-weight:{WEIGHT['bold']};letter-spacing:{TRACKING};"
        f"line-height:1.6;white-space:nowrap\">{text}</span>"
    )


def eyebrow(text: str) -> str:
    """Return HTML for a small uppercase section eyebrow/label."""
    return (
        f"<div style=\"color:{TEXT_FAINT};font-size:{TYPE['caption']};"
        f"letter-spacing:{TRACKING};text-transform:uppercase;"
        f"font-weight:{WEIGHT['semibold']}\">{text}</div>"
    )


# ============================================================================
# Global page chrome — inject once per page (replaces per-page _css()).
# ============================================================================

def global_css() -> str:
    """Return the full ``<style>`` block carrying app-wide chrome + tokens.

    Emits an Inter/JetBrains-Mono font import, a ``:root`` custom-property map
    (so raw HTML can reference tokens), and refined Streamlit chrome: canvas,
    sidebar, headings, buttons, dividers, tables, and a slim scrollbar.
    """
    return f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

    :root {{
      --ink:{INK}; --slate:{SLATE}; --muted:{MUTED}; --hairline:{HAIRLINE};
      --surface:{SURFACE}; --canvas:{CANVAS}; --sunken:{SUNKEN};
      --accent:{ACCENT}; --accent-deep:{ACCENT_DEEP}; --gold:{GOLD};
      --pos:{POSITIVE}; --neg:{NEGATIVE}; --warn:{WARNING};
      --radius-md:{RADIUS['md']}; --shadow-md:{SHADOW['md']};
    }}

    .stApp {{ background:{CANVAS}; }}
    html, body, [class*="css"] {{ font-family:{FONT_FAMILY}; }}

    .block-container {{ padding-top:2.0rem; padding-bottom:3rem; max-width:1400px; }}

    /* Typographic ladder */
    h1, h2, h3, h4 {{ color:{INK}; font-weight:{WEIGHT['bold']};
        letter-spacing:-.01em; }}
    h1 {{ font-size:{TYPE['h1']}; }}
    h2 {{ font-size:{TYPE['h2']}; }}
    h3 {{ font-size:{TYPE['h3']}; }}
    p, li, .stMarkdown {{ color:{SLATE}; }}
    [data-testid="stCaptionContainer"], .stCaption {{ color:{MUTED}; }}

    /* Sidebar */
    [data-testid="stSidebar"] {{
        background:{SURFACE}; border-right:1px solid {HAIRLINE}; }}
    [data-testid="stSidebar"] .block-container {{ padding-top:1.5rem; }}

    /* Buttons — primary accent, tokenised radius + hover lift */
    .stButton > button, .stDownloadButton > button {{
        border-radius:{RADIUS['sm']}; border:1px solid {HAIRLINE};
        background:{SURFACE}; color:{INK}; font-weight:{WEIGHT['semibold']};
        font-size:{TYPE['body']}; padding:.42rem .9rem;
        transition:all .15s ease; box-shadow:{SHADOW['sm']}; }}
    .stButton > button:hover, .stDownloadButton > button:hover {{
        border-color:{ACCENT}; color:{ACCENT}; box-shadow:{SHADOW['md']};
        transform:translateY(-1px); }}
    .stButton > button[kind="primary"] {{
        background:{ACCENT}; color:#fff; border-color:{ACCENT};
        box-shadow:{SHADOW['accent']}; }}
    .stButton > button[kind="primary"]:hover {{
        background:{ACCENT_DEEP}; border-color:{ACCENT_DEEP}; color:#fff; }}

    /* Navigation cards — style st.page_link as clickable cards */
    [data-testid="stPageLink"] a {{
        display:flex; align-items:center; gap:10px;
        background:{SURFACE}; border:1px solid {HAIRLINE};
        border-radius:{RADIUS['md']}; padding:14px 16px; box-shadow:{SHADOW['sm']};
        transition:all .15s ease; font-weight:{WEIGHT['semibold']}; color:{INK}; }}
    [data-testid="stPageLink"] a:hover {{
        border-color:{ACCENT}; box-shadow:{SHADOW['md']};
        transform:translateY(-2px); color:{ACCENT}; }}
    [data-testid="stPageLink"] p {{ font-size:{TYPE['base']}; font-weight:{WEIGHT['semibold']}; }}

    /* Dividers + tabs */
    hr, [data-testid="stDivider"] {{ border-color:{HAIRLINE} !important; }}
    .stTabs [data-baseweb="tab-list"] {{ gap:4px; border-bottom:1px solid {HAIRLINE}; }}
    .stTabs [aria-selected="true"] {{ color:{ACCENT}; }}

    /* Dataframes — quieter chrome */
    [data-testid="stDataFrame"] {{ border:1px solid {HAIRLINE};
        border-radius:{RADIUS['md']}; overflow:hidden; }}

    /* Slim scrollbar */
    ::-webkit-scrollbar {{ width:10px; height:10px; }}
    ::-webkit-scrollbar-thumb {{ background:{alpha(MUTED, .5)};
        border-radius:{RADIUS['pill']}; }}
    ::-webkit-scrollbar-thumb:hover {{ background:{MUTED}; }}
    ::-webkit-scrollbar-track {{ background:transparent; }}
    </style>
    """


def inject_css() -> None:
    """Inject :func:`global_css` into the current Streamlit page.

    Call once near the top of each page in place of a hand-rolled ``_css()``.
    """
    import streamlit as st

    st.markdown(global_css(), unsafe_allow_html=True)


# ============================================================================
# Plotly house style
# ============================================================================

def base_layout(title: str | None = None, height: int = 360) -> dict:
    """Return a Plotly layout dict carrying the institutional house style.

    Args:
        title: Optional chart title rendered top-left in the house style.
        height: Pixel height of the figure.

    Returns:
        A dict suitable for ``fig.update_layout(**base_layout(...))``.
    """
    layout: dict = {
        "height": height,
        "paper_bgcolor": SURFACE,
        "plot_bgcolor": SURFACE,
        "font": {"family": FONT_FAMILY, "color": INK, "size": 12},
        "margin": {"l": 56, "r": 24, "t": 58 if title else 20, "b": 40},
        "xaxis": {
            "gridcolor": HAIRLINE,
            "linecolor": HAIRLINE,
            "zerolinecolor": HAIRLINE,
            "tickfont": {"color": SLATE, "size": 11},
        },
        "yaxis": {
            "gridcolor": HAIRLINE,
            "linecolor": HAIRLINE,
            "zerolinecolor": HAIRLINE,
            "tickfont": {"color": SLATE, "size": 11},
        },
        # Legend sits top-right, opposite the left-aligned title, so the two
        # never overlap; nudged above the plot into the top margin.
        "legend": {
            "bgcolor": "rgba(0,0,0,0)",
            "font": {"color": SLATE, "size": 10},
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.03,
            "xanchor": "right",
            "x": 1.0,
        },
        "hoverlabel": {"font": {"family": FONT_FAMILY, "size": 11}},
    }
    if title:
        layout["title"] = {
            "text": title,
            "x": 0.0,
            "xanchor": "left",
            "font": {"size": 14, "color": INK},
        }
    return layout
