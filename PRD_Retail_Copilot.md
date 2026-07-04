# PRD — "Genie for Bharat": A Regime-Aware Risk Co-Pilot for Indian Retail

| | |
|---|---|
| **Working title** | Genie for Bharat (codename: **Sūtradhār** — "the one who holds the threads") |
| **Owner** | Vikash Rajan |
| **Author** | Drafted with Claude |
| **Version** | 0.1 (draft for refinement) |
| **Status** | Vision → MVP scoping |
| **Date** | 2026-06-28 |

> **Disclaimer baked into the product:** decision-support and financial education — **not investment advice** under SEBI regulations (see §10). Every screen carries this.

---

## 1. TL;DR
Give every Indian retail investor the institutional risk brain that hedge funds pay millions for: a co-pilot that knows the **macro regime**, knows **their actual portfolio**, diversifies and risk-manages it, **protects them from their own behaviour**, and explains everything in plain language — with news used to *calm and contextualise*, not to inflame. We have already built the regime engine and the diversification/rebalancing engine; this PRD turns that machinery into a retail product.

## 2. Problem & Opportunity
- **15+ crore demat accounts**, exploding retail participation, yet **SEBI data: ~93% of retail F&O traders lose money** and most equity investors chase tips, momentum, and news.
- Retail's core problem is **not stock-picking — it's risk management, position sizing, and behaviour.**
- Existing options fail them: brokers sell charts + order flow; smallcase sells static baskets; robo-advisors do static asset allocation; finfluencers sell lottery tickets. **Nobody gives a retail investor a regime-aware risk brain that knows their book and coaches their behaviour.**
- **The unmet need = defense.** A product that leads with "when to be careful and how not to blow up," not "what's the next multibagger."

## 3. Target Users (and who we deliberately don't serve)
| Persona | Need | Priority |
|---|---|---|
| **The disciplined SIP/long-term investor** | "Is my portfolio positioned for the current regime? Am I diversified? What should I tweak?" | **Primary** |
| **The serious F&O / active trader** | "What's the regime, where's the risk, am I over-leveraged, what does the news actually mean?" | **Primary** |
| **The anxious holder** | "I'm down 12%, should I panic-sell?" → behavioural circuit-breaker | **Primary** |
| **The pure gambler** | wants 10x lottery tickets | **Explicit non-goal** — we won't feed it |

## 4. Goals & Non-Goals
**Goals**
1. Read any retail portfolio through the **macro regime** and give a plain-language risk verdict.
2. Produce **diversified, risk-managed, tax-aware** rebalancing suggestions sized to the user's risk profile.
3. **Behavioural guardrails** that intercept panic-sells and FOMO-buys with base-rate reality.
4. A **conversational co-pilot** (Claude) that answers "why," sourced and honest about uncertainty.
5. **News-as-context**: filter the firehose to "what actually matters to *your* book," default message = stay calm.

**Non-Goals (v1)**
- No order execution / no broking. (Decision-support only — regulatory + trust.)
- No intraday tips, no "trade the news," no leverage encouragement.
- No personalised advice that breaches SEBI RIA scope (see §10).

## 5. Product Pillars
### P1 — Regime Engine *(built ✅)*
LEI + rules/HMM ensemble → current regime, probabilities, Risk-On/Off, recession probability. The macro backbone everything keys off.

### P2 — Portfolio X-Ray *(adapt from built engine)*
User connects/uploads holdings → instant read: regime fit ("cyclical-heavy into a Slowdown"), concentration, factor tilt, hidden correlations, tax-lot awareness.

### P3 — Diversification & Risk Engine *(built ✅, with roadmap)*
See §6 — this is the heart of "is diversification embedded."

### P4 — Behavioural Guardrails *(new)*
Intercept destructive actions with base rates: *"You're about to sell HDFC down 8%. In the last 4 Slowdowns it recovered in N months. Here's the math."* Nudges, not nags. The single most differentiated feature.

### P5 — Conversational Co-Pilot *(new — Claude)*
Ask anything in Hinglish; get sourced, honest, uncertainty-aware answers grounded in the user's own book and the live regime. Replaces the finfluencer.

### P6 — News-as-Context *(new — see §7)*
LLM-driven event/sentiment layer that contextualises and dampens reactivity, and feeds a daily narrative-sentiment indicator into the regime engine.

## 6. Diversification — what's embedded vs. the target
**Embedded today (intra-equity), live in the rebalancer:**
- Concentration caps: stock ≤10%, industry ≤25%, sector ≤35%; holdings 10–30.
- Correlation gates: inter-industry avg corr **< 0.70**, intra-industry **> 0.60**.
- Diversification metrics: Herfindahl Index, diversification score.
- Diversification-first optimisers: **HRP, min-variance, max-diversification**, alongside mean-variance.

**The honest gap (roadmap, not built):**
- It is **single-asset-class** (Indian equities, INR only). Real diversification — Dalio's "uncorrelated return streams" — needs **multi-asset**: debt/duration (G-Secs, gilt funds), **gold** (sovereign gold bonds / ETFs), international equity (for INR + single-economy hedge), and cash/liquid.
- **Correlation regime-dependence:** today's gates assume static correlations; they spike to ~1 in crashes. Target: crisis-correlation conditioning.
- **Risk-based sizing (risk parity / vol-targeting):** today we cap *capital* weight, not *risk* contribution. Target: balance risk across positions and environments (the All-Weather principle).

> **Verdict for the user's question:** Yes, diversification is genuinely embedded at the portfolio-construction layer — but it diversifies *within* equities. True multi-asset, risk-balanced diversification is the V2 leap that makes this institutional-grade.

## 7. News-as-Context — architecture
**Principle:** news is the #1 cause of retail losses → use it to *calm and contextualise*, never to inflame.
1. **Ingest:** RSS/news APIs + **NSE/BSE corporate announcements** + earnings transcripts + RBI/Budget/regulatory feeds.
2. **Extract (Claude):** event classification, entity linking to the user's holdings, materiality scoring, sentiment.
3. **Two outputs:**
   - **(a) Macro signal:** a daily **narrative-sentiment indicator** feeding the LEI (news moves daily; macro prints monthly — this is genuine leading alt-data).
   - **(b) Personalised "so what":** *"This RBI hold is neutral for your book; your 3 NBFC names care more about the next CPI print."* Default tone = "this is usually priced in; breathe."
4. **Behavioural circuit-breaker:** when a held name spikes on news, surface the base rate, not the headline.

**Cynic's guardrail:** ~70% of news is already in the price by the time retail reads it. We market it as *context + behaviour management*, never as a trading edge.

## 8. Differentiation & Moat
- **Unique combination** (regime + your-book + behaviour + conversation + India) doesn't exist well today.
- **Data flywheel:** aggregated, anonymised retail positioning/behaviour becomes proprietary contrarian alt-data ("retail is 80% net-long smallcaps with falling cash"). More users → better signal → better product. The moat is the **data exhaust and the trust**, not the model.

## 9. Success Metrics
- **Behavioural:** % of flagged panic-sells / FOMO-buys the user *didn't* act on (the core value proof).
- **Engagement:** WAU, co-pilot questions/user, alert open-through rate.
- **Portfolio health:** improvement in diversification score / regime-fit across the base over time.
- **Trust/retention:** M3 retention, NPS, churn after a market drawdown (the real stress test).
- **North star:** *reduction in user drawdown vs. their own pre-product behaviour* (requires linked or shadow tracking).

## 10. Regulatory Constraint (design-defining)
- **SEBI RIA:** personalised investment *advice* in India requires a Registered Investment Adviser licence (with fee/structure rules). This shapes the whole product.
- **Design stance:** ship as **decision-support / education / analytics**, with explicit disclaimers, *or* operate under a licensed RIA entity/partner. No "buy this now" imperatives; frame as scenarios, base rates, and education.
- **This is the thing that quietly kills 80% of such products — architect for it from day one.**

## 11. Data & Tech (what we have vs. need)
| Layer | Have | Need |
|---|---|---|
| Regime engine, rebalancer, dashboard | ✅ built | productionise |
| Prices | ✅ live (yfinance Nifty + universe) | broker/holdings link (Account Aggregator?) |
| Macro (LEI inputs) | 🟡 synthetic | real point-in-time (CMIE/RBI vintages, FRED) |
| News/sentiment | ❌ | ingestion + Claude extraction pipeline |
| Conversational AI | ❌ | Claude-based co-pilot grounded in user book |
| Multi-asset data | ❌ | G-Sec, gold, intl equity feeds |
| Storage/audit | ✅ (20 tables) | scale to multi-user, privacy/PII |

## 12. Phased Roadmap
- **MVP (the wedge):** Portfolio X-Ray + regime read + *defensive* diversification suggestion + tax-aware turnover + daily "what news matters to your book." Built on existing engines. Leads with **defense** (safer regulatorily + behaviourally honest).
- **V1:** Behavioural guardrails + conversational co-pilot + real macro data + broker/holdings linking.
- **V2:** **Multi-asset, risk-parity diversification** (the institutional leap) + crisis-correlation conditioning + stress/scenario engine + data-flywheel alt-data.
- **V3:** Distribution at scale (broker partnership), licensed advisory wrapper, alt-data productisation.

## 13. Risks & Mitigations (cynical)
| Risk | Mitigation |
|---|---|
| SEBI RIA non-compliance kills it | Decision-support framing + licensed partner from day 1 |
| Real data is expensive/fragmented | Phase data spend; start with free (yfinance) + cheap news |
| Zero initial trust ("another AI scam") | Radical transparency on *why*; honest uncertainty; defense-first |
| The users who need it want lottery tickets | Target disciplined investors + serious traders, not gamblers |
| Distribution/CAC, not tech, is the wall | Broker partnership (Zerodha/Groww/Dhan/Angel) over standalone CAC |
| News = noise / hallucination | Use as context only; ground LLM in filings; cite sources |
| Single-asset "diversification" overclaim | Honest labelling now; multi-asset in V2 |

## 14. Open Questions
1. **Distribution:** standalone app, or API/partnership with a broker who owns the user + order flow?
2. **Regulatory wrapper:** pure decision-support, or pursue/partner-with a SEBI RIA?
3. **Holdings linking:** manual upload, broker API, or Account Aggregator framework?
4. **Monetisation:** freemium, subscription, B2B2C via brokers, or alt-data resale?
5. **MVP surface:** web dashboard (what we have) first, or mobile-first (where retail actually is)?
