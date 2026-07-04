# Design System — Genie (India) 🪔

> Visual contract for the Streamlit dashboard. Companion to `BRD.md` / `ERD.md`.
> Source of truth is **`src/genie/app/theme.py`** — this doc is the rationale.

## Design language
Muted, **BlackRock-adjacent** institutional look: deep slate ink,
restrained accent blue, semantic regime colours, low-contrast elevation on a
cool light canvas. Calm and evidence-first — matching the product's *defense-first,
not-financial-advice* stance. Never loud, never "fintech neon."

## Token architecture (three layers)
1. **Primitives** — raw palette + numeric scales: `INK/SLATE/MUTED/HAIRLINE/
   SURFACE/CANVAS/SUNKEN`, accents, `SPACE`, `RADIUS`, `SHADOW`, `TYPE`, `WEIGHT`.
2. **Semantic** — role aliases: `TEXT`, `TEXT_SUBTLE`, `TEXT_FAINT`, `BORDER`.
3. **Component builders** — `card_style()`, `chip()`, `eyebrow()`, `global_css()`,
   `inject_css()`, `base_layout()` (Plotly house style).

Components consume tokens/builders — **no hardcoded `8px` / `#hex` in component code.**

## Scales
| Token | Values |
|---|---|
| `SPACE` | xs 4 · sm 8 · md 12 · lg 16 · xl 22 · 2xl 32 · 3xl 48 (px) |
| `RADIUS` | sm 6 · md 10 · lg 14 · pill 999 |
| `SHADOW` | sm · md · lg · accent (soft, low-contrast) |
| `TYPE` | caption 11 → display 34 |
| `WEIGHT` | 400 / 500 / 600 / 700 |

## Colour
- Neutrals: `INK #1A2330`, `SLATE #42526B`, `MUTED #8593A8`, `HAIRLINE #E3E8EF`,
  `SURFACE #FFFFFF`, `CANVAS #F5F7FB`, `SUNKEN #EEF2F8`.
- Accent: `#2C5F8A` (deep `#214A6E`), soft `#7FA6C9`; `GOLD #B08A3E`.
- Status: `POSITIVE #2E7D5B` · `NEGATIVE #B04A3F` · `WARNING #C08A2E`.
- Regime (colour-blind-mindful): Expansion green · Recovery blue · Slowdown amber ·
  Contraction red. Use `regime_color()`.

## Type
Inter (JetBrains Mono for numerics), loaded via `global_css()`. Uppercase eyebrows
at `TRACKING .06em`; headings `-.01em`, bold.

## Decisions (this redesign)
- **Added the missing scale tokens** — the old `theme.py` had colour only;
  `radius:8px` / `padding:14px 16px` were duplicated across every component.
- **Introduced elevation** — soft shadows lift cards off the (slightly cooler)
  canvas; flat-border-on-flat-bg read cheap. KPI cards get a hover lift.
- **Centralised chrome** — every page's identical hand-rolled `_css()` now
  delegates to `theme.inject_css()`; fonts, buttons, sidebar, tabs, scrollbar
  all styled once.
- **Component refresh** — KPI delta → tinted arrow chip; regime badge → depth +
  inset highlight + confidence micro-bar; risk pill → shared `chip()`.
- **Backward-compatible** — all prior constants and `theme._tint` retained;
  charts/gauges untouched.

## Landing page — the command deck
`Home.py` is a market-risk cockpit, not a default Streamlit stack:
- **Hero band** (`hero.hero_panel`) — dark gradient with a regime glow, the regime
  verdict + Risk-On/Off chip, a plain-language **stance + narrative** (`_regime_read`),
  a confidence bar, and a live **inline-SVG LEI sparkline** (no Plotly).
- **Signal strip** (`hero.signal_row`) — four instruments (LEI, FCI, recession prob,
  confidence) with sparklines or gauge bars.
- **Regime distribution** (`hero.regime_distribution`) — stacked probability bar.
- **Nav deck** — `st.page_link`s styled as clickable cards via `global_css()`.

## ⚠ HTML-injection gotcha (cost us a render bug)
`st.markdown(html, unsafe_allow_html=True)` treats a **blank line** as the end of an
HTML block and any **4-space-indented line** as a code block — either turns your
markup into escaped text on screen. Always pass multi-line HTML through
`hero._html()` (dedents every line to column 0, drops blank lines, keeps newlines
as separators). Never inject indented/blank-line-separated HTML raw.

## Conventions
- New surface? Use `card_style(...)`, never inline the recipe.
- New status pill? Use `chip(text, color, filled=?)`.
- New page? `theme.inject_css()` once at top; wrap content in tokenised cards.
- Every screen carries the **decision-support disclaimer** (regulatory, §10 PRD).
