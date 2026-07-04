# Business Requirements Document (BRD)
## Project "Genie" — India Macro-Regime & Portfolio Intelligence Platform

| | |
|---|---|
| **Owner** | Vikash Rajan |
| **Vision** | An institutional-grade platform for the Indian market: detect the macro regime, translate it into sector/stock views, and produce a diversified, turnover-aware portfolio with full risk analytics. |
| **Version** | 1.0 (draft for approval) |
| **Date** | 2026-06-27 |
| **Status** | Pre-build — contract for the multi-agent build |

---

## 1. Purpose & Background
Build a modular, production-grade decision-support system (NOT financial advice) that:
1. Classifies the Indian economy into one of four regimes (Expansion, Slowdown, Contraction, Recovery).
2. Produces a composite India Leading Economic Index (LEI) and Risk-On/Risk-Off signal.
3. Feeds that regime into a portfolio rebalancer that outputs buy/sell/increase/reduce actions across the Nifty 500 universe.
4. (Later) Adds an options/derivatives analytics layer using the Breeze API and NSE data.

## 2. Goals & Success Criteria
| Goal | Measure of success |
|---|---|
| Accurate regime detection | HMM + rules agree on current regime; backtest shows regime-conditioned Nifty returns separate meaningfully |
| Actionable rebalancing | Generates a constraint-satisfying target portfolio (10–30 holdings, caps respected) with turnover < user threshold |
| Institutional UX | Single-pane Streamlit dashboard, all 10 charts per module, export to PDF/HTML |
| Reliability | Runs offline with cached/mock data; degrades gracefully when a data source is down |
| Auditability | Every signal traceable to its inputs; regime history and rebalancing history persisted |

## 3. Scope
### In scope — v1
- **Module A — Regime Dashboard:** indicators → z-scores → weighted LEI → HMM/rules regime → probabilities → Risk-On/Off → charts → history. Monthly auto-update + manual refresh.
- **Module B — Portfolio Rebalancer:** regime input → sector rotation → industry/stock ranking → correlation/diversification → cvxpy optimization → buy/sell/increase/reduce → analytics & heatmaps.
- **Shared:** data ingestion layer (Breeze + NSE scrape + yfinance + FRED + RBI/MOSPI CSV), storage, config, auth-less single-user app, manual/CSV override for non-API indicators.

### Out of scope — v1 (backlog)
- Options/derivatives module (rebuild of `NSE_Option_Chain_V9.py`, greeks, IV surface) — **Phase 2**.
- Live order placement / execution — **explicitly out** (decision-support only).
- Multi-user auth, RBAC, hosted multi-tenant deployment — **Phase 3**.
- Tax-aware & Black-Litterman overlays — **Phase 2 enhancement**.

## 4. Users & Personas
- **Primary:** Vikash — power user / portfolio operator. Wants leverage, transparency, speed.
- **Secondary (future):** colleagues / LPs viewing read-only dashboards.

## 5. Functional Requirements (summary — full detail in module specs)
| ID | Requirement | Source spec |
|---|---|---|
| FR-A1 | Compute rolling z-scores (5–10y window) for all macro indicators | Regime spec §LEI |
| FR-A2 | Weighted composite LEI (Fin 35 / PMI 25 / Credit 20 / Consumption 10 / External 10) | Regime spec |
| FR-A3 | Regime classification via rules + Hidden Markov Model | Regime spec §Advanced |
| FR-A4 | Regime transition probabilities + recession probability model | Regime spec |
| FR-A5 | Risk-On/Risk-Off signal engine | Regime spec |
| FR-A6 | Backtest Nifty performance per regime | Regime spec |
| FR-A7 | 10 dashboard charts + regime timeline + export | Regime spec §Charts |
| FR-B1 | Accept external regime input `{regime, confidence}` | Rebalancer spec |
| FR-B2 | Sector rotation scoring per regime | Rebalancer §Step1 |
| FR-B3 | Industry classification (NSE/GICS/Nifty) | Rebalancer §Step2 |
| FR-B4 | Inter-industry (<0.70) & intra-industry (>0.60) correlation constraints | Rebalancer §3–4 |
| FR-B5 | Stock ranking (momentum/earnings/RS/quality/liquidity) | Rebalancer §Step5 |
| FR-B6 | cvxpy optimization: max return − λ·(variance+turnover+concentration) | Rebalancer §Step6 |
| FR-B7 | Constraints: stock≤10%, industry≤25%, sector≤35%, cash 0–20%, holdings 10–30 | Rebalancer |
| FR-B8 | Buy/Sell/Increase/Reduce engine + analytics + heatmaps + history | Rebalancer |

## 6. Non-Functional Requirements
- **Modularity:** clean module/agent boundaries; each module independently testable.
- **Resilience:** retry + cache on every external source; manual CSV override for PMI/GST/e-way/auto.
- **Performance:** dashboard refresh < 10s on cached data; full data pull async/background.
- **Portability:** storage abstracted (SQLAlchemy) so SQLite → Postgres/TimescaleDB is config-only.
- **Security:** secrets only in `.env` (gitignored); Breeze daily session auto-refresh helper.
- **Auditability:** persist every regime read and rebalance run with inputs + timestamp.
- **Compliance:** prominent "decision-support, not financial advice" disclaimer.

## 7. Data Sources & Dependencies
| Source | Used for | Key | Risk |
|---|---|---|---|
| Breeze (ICICI Direct) | Quotes, historical, holdings, options | ✅ Held (verify) | Daily session expiry |
| NSE web (nsepython) | Index constituents, option chain | None (scrape) | Anti-bot / layout changes |
| yfinance | Price history, global proxies | None | Rate limits |
| FRED | Global macro | ⛔ Need free key | — |
| RBI DBIE / MOSPI | Rates, IIP, CPI, liquidity | None (CSV) | Manual cadence |
| PMI / GST / e-way / SIAM | Activity indicators | None / manual | No free feed → CSV override |

## 8. Assumptions
- Single-user, local-first v1; institutional features phased.
- ICICI Direct account with Breeze API access is active (CONFIRM).
- Some alt-data indicators are entered/uploaded manually each month.

## 9. Risks & Mitigations
| Risk | Mitigation |
|---|---|
| Breeze session expires daily | Auto-login/refresh helper; cache last good data |
| NSE scraping breaks | Abstract behind interface; fallback to Breeze/yfinance |
| Alt-data has no API | CSV override ingestion; never block LEI on a single input |
| Secret leaked via screenshot | Regenerate secret post-setup; `.env` gitignored |
| Over-fitting regime model | Walk-forward backtest; rules + HMM ensemble |

## 10. Milestones (build phases)
1. **M0 Scaffold** — repo structure, config, storage, env, base interfaces.
2. **M1 Data layer** — ingestion connectors + cache + seed data.
3. **M2 Module A** — LEI + regime + signals + charts.
4. **M3 Module B** — rotation + ranking + optimizer + analytics.
5. **M4 Integration** — A→B wiring, dashboard shell, exports.
6. **M5 Validation** — backtests, tests, risk review, hardening.
7. **Phase 2** — Options module, BL/tax overlays, server deploy.

## 11. Approval
Sign-off on this BRD + the ERD freezes the contracts the build agents work against.
