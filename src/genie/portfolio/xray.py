"""Portfolio X-Ray — read a user's book through the macro regime.

Turns normalised holdings + the current regime into (a) a structured read
(concentration, sector tilt, cap breaches, regime-fit, coverage) and (b) a
ranked set of plain-language **directives**. The heavy metrics reuse
``genie.portfolio.analytics``; the caps and favoured-sector map come from the
:class:`~genie.markets.profile.MarketProfile`, so this logic is market-agnostic.

Directives are framed as *scenarios and education* — never imperatives — to sit
inside SEBI decision-support norms.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from genie.markets.profile import MarketProfile
from genie.portfolio import analytics
from genie.portfolio.ingest_user import ParsedHoldings

# Severity → (rank, semantic role for the UI).
_SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2, "good": 3}


@dataclass(slots=True)
class Directive:
    """One plain-language, ranked portfolio directive."""

    tag: str            # Concentration | Sector | Regime | Diversification | Coverage | Aligned
    severity: str       # high | medium | low | good
    title: str          # the headline directive
    detail: str         # the "why", in plain language
    metric: str | None = None   # optional number chip, e.g. "-8%"


@dataclass(slots=True)
class XRay:
    """Structured read of a portfolio against the regime."""

    market: str
    currency: str
    regime: str
    regime_confidence: float
    n_holdings: int
    weights: dict[str, float]
    hhi: float
    effective_n: float
    diversification_score: float
    top_name: tuple[str, str, float] | None          # (symbol, name, weight)
    over_cap_names: list[tuple[str, str, float]]      # names above stock cap
    sector_exposure: dict[str, float]
    industry_exposure: dict[str, float]
    sector_breaches: list[tuple[str, float]]
    industry_breaches: list[tuple[str, float]]
    favoured_sectors: list[str]
    favoured_weight: float
    regime_fit_score: float
    underweight_favoured: list[str]
    overweight_unfavoured: list[tuple[str, float]]
    unknown: list[str]
    unknown_weight: float
    verdict: str = ""
    brief: list[str] = field(default_factory=list)
    directives: list[Directive] = field(default_factory=list)


def compute_xray(
    parsed: ParsedHoldings,
    profile: MarketProfile,
    regime_payload: dict[str, Any],
) -> XRay:
    """Compute the full X-Ray read for a parsed book under the current regime."""
    weights = pd.Series(parsed.weights, dtype=float)
    regime = str(regime_payload.get("regime", ""))
    conf = float(regime_payload.get("confidence", 0.0))

    sector_of = {s: profile.sector_of(s) for s in weights.index}
    industry_of = {s: profile.industry_of(s) for s in weights.index}

    hhi = analytics.herfindahl_index(weights)
    eff_n = (1.0 / hhi) if hhi > 0 else 0.0
    div = analytics.diversification_score(weights)

    top_sym = weights.idxmax() if len(weights) else None
    top_name = (top_sym, profile.name_of(top_sym), float(weights[top_sym])) if top_sym else None

    over_cap = sorted(
        [
            (s, profile.name_of(s), float(w))
            for s, w in weights.items()
            if w > profile.max_stock_weight + 1e-9
        ],
        key=lambda t: t[2],
        reverse=True,
    )

    sector_exp = analytics.group_exposure(weights, sector_of)
    industry_exp = analytics.group_exposure(weights, industry_of)
    sec_breach = [(k, v) for k, v in sector_exp.items() if v > profile.max_sector_weight + 1e-9]
    ind_breach = [(k, v) for k, v in industry_exp.items() if v > profile.max_industry_weight + 1e-9]

    fav_set = profile.favoured_sector_set(regime)
    fav_list = profile.favoured_sectors(regime)
    fav_weight = float(sum(v for k, v in sector_exp.items() if k in fav_set))
    # Fit: share of book in favoured sectors, benchmarked to a 60% "well-tilted" bar.
    fit = round(min(100.0, fav_weight / 0.60 * 100.0), 0) if fav_set else 50.0
    underweight_fav = [s for s in fav_set if sector_exp.get(s, 0.0) < 0.05]
    over_unfav = sorted(
        [(k, v) for k, v in sector_exp.items() if k not in fav_set and v >= 0.15 and fav_set],
        key=lambda t: t[1],
        reverse=True,
    )

    xray = XRay(
        market=profile.name,
        currency=profile.currency,
        regime=regime,
        regime_confidence=conf,
        n_holdings=len(weights),
        weights=parsed.weights,
        hhi=hhi,
        effective_n=eff_n,
        diversification_score=div,
        top_name=top_name,
        over_cap_names=over_cap,
        sector_exposure=sector_exp,
        industry_exposure=industry_exp,
        sector_breaches=sec_breach,
        industry_breaches=ind_breach,
        favoured_sectors=fav_list,
        favoured_weight=fav_weight,
        regime_fit_score=fit,
        underweight_favoured=underweight_fav,
        overweight_unfavoured=over_unfav,
        unknown=parsed.unknown,
        unknown_weight=parsed.unknown_weight,
    )
    xray.directives = generate_directives(xray, profile)
    xray.verdict = _verdict(xray)
    xray.brief = build_regime_brief(xray, profile, float(regime_payload.get("recession_prob", 0.0)))
    return xray


# ---------------------------------------------------------------------------
# The macro -> your-book bridge (the Interpreter's heart). Plain sentences that
# connect the live regime to the user's actual sectors. Rule-based (no LLM) so
# it is deterministic and can't hallucinate — every clause is grounded in data.
# ---------------------------------------------------------------------------
_BACKDROP = {
    "Expansion": "India's leading indicators point to <b>Expansion</b> — growth is "
                 "firm and financial conditions are broadly supportive.",
    "Recovery": "The cycle is turning up from a low base — a <b>Recovery</b>, where "
                "conditions are improving but still early.",
    "Slowdown": "Momentum is fading into a <b>Slowdown</b> — growth is decelerating "
                "and financial conditions are tightening.",
    "Contraction": "Activity is contracting — a defensive, <b>risk-off</b> environment "
                   "where preserving capital matters most.",
}


def build_regime_brief(xray: XRay, profile: MarketProfile, recession_prob: float) -> list[str]:
    """Return 2–3 plain sentences translating the regime for *this* book."""
    regime = xray.regime
    fav_set = profile.favoured_sector_set(regime)
    fav_list = xray.favoured_sectors
    tops = list(xray.sector_exposure.items())[:2]

    # S1 — the backdrop, in plain English.
    s1 = _BACKDROP.get(regime, f"The market regime is currently <b>{regime}</b>.")
    if recession_prob > 0.40:
        s1 += f" Recession risk is elevated (~{recession_prob*100:.0f}%), so the emphasis is defensive."

    # S2 — your book, and whether it fits.
    if tops:
        held = " and ".join(f"<b>{s} ({_pct(w)})</b>" for s, w in tops)
        s2 = f"Your book leans on {held}."
        top_sectors = {s for s, _ in tops}
        if fav_set and not (top_sectors & fav_set):
            s2 += (f" In {_art(regime)} {regime}, leadership has historically favoured "
                   f"<b>{', '.join(fav_list)}</b> — which you hold little of "
                   f"({_pct(xray.favoured_weight)}).")
        elif fav_set and (top_sectors & fav_set):
            aligned = ", ".join(sorted(top_sectors & fav_set))
            s2 += f" That tilt actually fits — <b>{aligned}</b> has tended to lead in {_art(regime)} {regime}."
    else:
        s2 = "We couldn't map your holdings to sectors yet."

    # S3 — the "so what": why the directives are what they are.
    if xray.over_cap_names:
        sym, name, w = xray.over_cap_names[0]
        s3 = (f"But the bigger risk here isn't the market — it's <b>concentration</b>: "
              f"{name} alone is {_pct(w)}. The actions below trim your overweights first, "
              f"then align the mix to the regime.")
    elif xray.regime_fit_score < 50 and fav_set:
        s3 = ("So the actions below nudge your mix toward the sectors that fit this "
              "regime, without churning the book.")
    else:
        s3 = "Your book is broadly aligned, so only minor tilts follow below."

    return [s1, s2, s3]


def _pct(x: float) -> str:
    return f"{x*100:.0f}%"


def _art(word: str) -> str:
    """Return 'an' before a vowel-initial word, else 'a' (e.g. 'an Expansion')."""
    return "an" if word[:1].lower() in "aeiou" else "a"


def generate_directives(xray: XRay, profile: MarketProfile) -> list[Directive]:
    """Produce ranked, SEBI-safe directives from an X-Ray read."""
    out: list[Directive] = []
    cap_s = profile.max_stock_weight
    cap_sec = profile.max_sector_weight

    # 1) Single-name concentration (largest offenders first).
    for sym, name, w in xray.over_cap_names[:2]:
        trim = (w - cap_s) * 100
        sev = "high" if w > 1.5 * cap_s else "medium"
        out.append(Directive(
            tag="Concentration",
            severity=sev,
            title=f"{name} is {_pct(w)} of your book — above the {_pct(cap_s)} single-name guide",
            detail=(
                f"Concentrated portfolios carry more idiosyncratic risk. Books like yours "
                f"typically cap any single stock near {_pct(cap_s)}; a ~{trim:.0f}% trim would "
                f"bring {name} into line."
            ),
            metric=f"-{trim:.0f}%",
        ))

    # 2) Sector concentration.
    for sec, w in sorted(xray.sector_breaches, key=lambda t: t[1], reverse=True)[:2]:
        trim = (w - cap_sec) * 100
        out.append(Directive(
            tag="Sector",
            severity="medium",
            title=f"{sec} is {_pct(w)} of your equity — above the {_pct(cap_sec)} sector guide",
            detail=(
                f"Heavy single-sector exposure moves your book with one theme. Reducing "
                f"{sec} by ~{trim:.0f}% and redeploying across sectors improves diversification."
            ),
            metric=f"-{trim:.0f}%",
        ))

    # 3) Regime alignment.
    if xray.favoured_sectors:
        fav = ", ".join(xray.favoured_sectors)
        if xray.regime_fit_score < 50:
            out.append(Directive(
                tag="Regime",
                severity="medium",
                title=f"Light on {xray.regime}-regime leaders",
                detail=(
                    f"In a {xray.regime} regime, leadership has historically favoured "
                    f"{fav}. Your book holds only {_pct(xray.favoured_weight)} there — tilting "
                    f"toward these sectors has tended to align better with the environment."
                ),
                metric=f"fit {xray.regime_fit_score:.0f}",
            ))
        for sec, w in xray.overweight_unfavoured[:1]:
            out.append(Directive(
                tag="Regime",
                severity="low",
                title=f"{sec} ({_pct(w)}) is out of favour for a {xray.regime} regime",
                detail=(
                    f"{sec} has historically lagged in {xray.regime} phases. This isn't a sell "
                    f"signal — but rotating some weight toward {fav} would fit the regime better."
                ),
            ))

    # 4) Diversification breadth.
    if xray.n_holdings < profile.min_holdings or xray.effective_n < profile.min_holdings * 0.6:
        out.append(Directive(
            tag="Diversification",
            severity="medium" if xray.n_holdings < profile.min_holdings else "low",
            title=(
                f"{xray.n_holdings} names, effective breadth {xray.effective_n:.1f}"
                if xray.n_holdings else "No covered holdings"
            ),
            detail=(
                f"Effective breadth counts concentration, not just the number of tickers. "
                f"A {profile.min_holdings}–{profile.max_holdings}-name book with balanced "
                f"weights lowers single-name risk without over-diworsifying."
            ),
        ))

    # 5) Coverage honesty.
    if xray.unknown_weight > 0.005:
        shown = ", ".join(xray.unknown[:6]) + ("…" if len(xray.unknown) > 6 else "")
        out.append(Directive(
            tag="Coverage",
            severity="low",
            title=f"{_pct(xray.unknown_weight)} of your book isn't assessed yet",
            detail=(
                f"These sit outside the large-cap set we currently classify ({shown}). "
                f"They were excluded from the read above — broader coverage is on the roadmap."
            ),
        ))

    # 6) Nothing material — reassure (don't invent problems).
    if not any(d.severity in {"high", "medium"} for d in out):
        out.insert(0, Directive(
            tag="Aligned",
            severity="good",
            title="Your book is broadly diversified and regime-aligned",
            detail=(
                f"No single name or sector breaches the guides, and your tilt is reasonable "
                f"for a {xray.regime} regime. Only minor optimisation remains."
            ),
        ))

    out.sort(key=lambda d: _SEVERITY_RANK.get(d.severity, 9))
    return out[:5]


def _verdict(xray: XRay) -> str:
    """One-line headline stance derived from the worst directive."""
    if not xray.directives:
        return "Portfolio read unavailable."
    worst = xray.directives[0].severity
    art = _art(xray.regime)
    if worst == "high":
        return f"Concentrated for {art} {xray.regime} regime — rebalancing recommended."
    if worst == "medium":
        return f"A few tilts to address for {art} {xray.regime} regime."
    if worst == "good":
        return f"Broadly aligned for {art} {xray.regime} regime — minor tweaks only."
    return f"Largely sound — a couple of refinements for {art} {xray.regime} regime."
