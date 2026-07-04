# Project "Genie" — Readiness Assessment & Go/No-Go

> **Vision:** An institutional-grade platform for the Indian market —
> macro regime detection + risk engine + regime-aware portfolio construction/rebalancing,
> with an options/derivatives layer.
> **Status of this doc:** Pre-build gate. Created in Plan Mode before ERD/BRD and before the ship.
> **Date:** 2026-06-27

---

## 1. What we have (assets in folder)

| Asset | Type | Usable as-is? |
|---|---|---|
| `Indian_Market_Regime_Dashboard_Prompt.md` | Detailed spec | ✅ Yes — becomes Module A spec |
| `Indian_Portfolio_Rebalancer_Prompt.md` | Detailed spec | ✅ Yes — becomes Module B spec |
| `NSE_Option_Chain_V9.py` | **Empty (0 bytes)** | ❌ No source — rebuild |
| `Advanced_Option_Chain.exe` | 162 MB compiled binary | ⚠️ Black box — cannot read/extend; treat as reference only |
| `breeze_source.cpython-314.pyc` | Compiled Breeze connector | ⚠️ Scaffolding only — no real source, no keys |
| `ID.jpg` | Image | n/a |

## 2. API & data access — the real blockers

### 2.1 Breeze (ICICI Direct) — REQUIRED, NOT PRESENT
- The `.pyc` shows the connection pattern only: `api_key`, `api_secret`, `session_token`, `generate_session`.
- **No credential values are stored anywhere.** Placeholders only (`"..."`).
- **You must provide:**
  1. `BREEZE_API_KEY` — from https://api.icicidirect.com (ICICI Direct API portal)
  2. `BREEZE_API_SECRET` — same portal
  3. **Daily `session_token`** — Breeze sessions expire daily; must be regenerated via the login URL each trading day (this needs a small auto-login/refresh helper).
- **Account requirement:** an active ICICI Direct demat/trading account with API access enabled.

### 2.2 "NSE API" — DOES NOT EXIST AS A KEYED API
- NSE has **no official public API and no API key**.
- Option-chain / index / constituent data is obtained by scraping NSE web endpoints with browser cookies + headers (`nsepython` / `jugaad-data` libraries).
- **Action:** no key to acquire; we build a resilient scraper layer (cookie warm-up, retry, rate-limit) — or source the same data via Breeze where available.

### 2.3 Other data sources referenced in the specs (no keys held yet)
| Source | Needed for | Key required? |
|---|---|---|
| yfinance | Index/price history, global proxies | No |
| FRED | Global macro (US 10Y, DXY, etc.) | Free API key (easy) |
| RBI database (DBIE) | Repo, T-bill, liquidity, M3, FX reserves | No key (scrape/CSV) |
| MOSPI | IIP, CPI | No key (scrape/CSV) |
| PMI (S&P Global) | Manufacturing/Services PMI | Paid / manual entry |
| GST / E-way / Auto (SIAM) / Power / Railways | Activity indicators | Mostly manual/CSV ingestion |

> **Reality check for institutional grade:** several "alternative data" indicators (PMI, GST, e-way, SIAM auto) have **no free programmatic feed**. We design a manual/CSV-override ingestion path for these so the LEI never breaks.

## 3. Go / No-Go checklist (the "ship" gate)

| # | Item | Status | Owner |
|---|---|---|---|
| 1 | Module A spec (Regime Dashboard) | ✅ Have | — |
| 2 | Module B spec (Rebalancer) | ✅ Have | — |
| 3 | Breeze API key + secret | ❌ **Blocker** | Vikash |
| 4 | Breeze daily session refresh approach | ⛔ To build | Build |
| 5 | ICICI Direct account w/ API access | ❓ Confirm | Vikash |
| 6 | FRED API key (global macro) | ❌ Need (5 min) | Vikash |
| 7 | Decision: rebuild options module vs. wrap `.exe` | ❓ Decide | Vikash |
| 8 | Decision: deployment target (local Streamlit vs. server vs. cloud) | ❓ Decide | Vikash |
| 9 | Decision: data storage (SQLite vs. Postgres/TimescaleDB) | ❓ Decide | Vikash |
| 10 | ERD (data model) | ⛔ Next step | Build |
| 11 | BRD (business requirements) | ⛔ Next step | Build |

**Verdict:** We have enough to **plan, write the BRD/ERD, and scaffold** the architecture and all logic that doesn't need live keys. We do **NOT** have enough to run live data end-to-end until Breeze keys (#3) + FRED key (#6) are supplied. We can build offline-first with mock/cached data and slot keys in later.

## 4. Do we need a multi-agent build? — YES

This is too large and too cross-domain for a single linear build. Recommended agent topology (hierarchical, queen-coordinated):

```
                 [Orchestrator / Architect]
                          |
   ┌──────────┬──────────┼───────────┬─────────────┐
   │          │          │           │             │
[Data       [Regime/   [Rebalancer/ [Options/    [Frontend/
 Engineer]   ML Quant]   Optimizer]   Derivatives] Dashboard]
   │          │          │           │             │
 ingestion  HMM/LEI    sector rot.  NSE/Breeze   Streamlit/Plotly
 schemas    regime     cvxpy opt.   chain+greeks  charts/UX
 Breeze     classifier turnover     IV surface
 connector  backtest   HRP/BL
                          |
                   [Risk & Validation]  ← cross-cutting reviewer
```

**Why multi-agent:** five genuinely separable workstreams (data, quant/ML, optimization, derivatives, UI) plus a cross-cutting risk/validation reviewer. They share contracts (the ERD + API schemas) but can be built in parallel once those contracts are frozen. **This is exactly why ERD + BRD come first — they are the contracts the agents build against.**

> Agents will only be spawned **after you approve the plan and the ship begins** — not before.

## 5. Proposed sequence (your stated flow)

1. ✅ **Readiness check** (this doc)
2. ⬜ **Agree** on the open decisions (#5, #7, #8, #9) + you obtain keys (#3, #6)
3. ⬜ **BRD** — business requirements (scope, users, success criteria, non-functionals)
4. ⬜ **ERD** — data model / database schema (the shared contract)
5. ⬜ **Ship** — spin up the multi-agent build against the ERD/BRD contracts

---

### Open questions I need you to answer before BRD/ERD
1. **Options module:** rebuild `NSE_Option_Chain_V9.py` from scratch, or keep the `.exe` as a standalone tool and just consume its output? (I can't read/extend the `.exe`.)
2. **Deployment:** local Streamlit for you only, or a server others can access?
3. **Storage:** SQLite (simple, single-user) or Postgres/TimescaleDB (institutional, time-series heavy)?
4. **Do you already have an ICICI Direct account with Breeze API enabled?** (Yes/No)
5. **Scope of v1:** all three modules (Regime + Rebalancer + Options) at once, or Regime → Rebalancer first, Options later?
