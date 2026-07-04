# Entity-Relationship Document (ERD) & System Architecture
## Project "Genie" — India Macro-Regime & Portfolio Intelligence Platform

| | |
|---|---|
| **Version** | 1.0 (draft for approval) |
| **Storage** | SQLite (dev) via SQLAlchemy → Postgres/TimescaleDB-portable |
| **Date** | 2026-06-27 |

This document is the **shared contract**: the data model + module boundaries every build
agent compiles against. Freeze this before parallel work begins.

---

## 1. Folder Architecture

```
Alladin/
├─ .env / .env.example / .gitignore        # secrets & ignores (done)
├─ BRD.md / ERD.md / PROJECT_READINESS.md  # contracts
├─ pyproject.toml                          # deps & tooling
├─ README.md
├─ config/
│   ├─ settings.py                         # pydantic settings, loads .env
│   ├─ weights.yaml                        # LEI weights, sector maps, λ params
│   └─ universe.yaml                       # index membership config
├─ data/
│   ├─ genie.db                          # SQLite (gitignored)
│   ├─ cache/                              # parquet response cache
│   ├─ raw/                                # raw pulls
│   └─ seed/                               # committed seed CSVs (sector maps etc.)
├─ src/genie/
│   ├─ core/                               # shared: db, models, logging, errors
│   │   ├─ db.py  models.py  schema.sql  logging.py
│   ├─ ingestion/                          # === DATA AGENT ===
│   │   ├─ breeze_client.py                # Breeze connect + daily session refresh
│   │   ├─ nse_client.py                   # NSE scrape (constituents, option chain)
│   │   ├─ yfinance_client.py  fred_client.py  rbi_mospi_client.py
│   │   ├─ csv_override.py                 # manual alt-data ingestion
│   │   └─ registry.py                     # source registry + retry/cache
│   ├─ indicators/                         # === QUANT AGENT (Module A) ===
│   │   ├─ transforms.py                   # rolling z-score, momentum, breadth
│   │   ├─ lei.py                          # composite LEI
│   │   ├─ regime_rules.py  regime_hmm.py  # rules + HMM ensemble
│   │   ├─ transitions.py  recession.py  risk_on_off.py
│   │   └─ backtest.py
│   ├─ portfolio/                          # === OPTIMIZER AGENT (Module B) ===
│   │   ├─ sector_rotation.py  classification.py
│   │   ├─ correlation.py  ranking.py
│   │   ├─ optimizer.py                    # cvxpy + HRP/min-var/max-div
│   │   ├─ rebalancer.py  analytics.py
│   ├─ options/                            # === DERIVATIVES AGENT (Phase 2) ===
│   │   └─ chain.py  greeks.py  iv_surface.py
│   ├─ services/                           # orchestration: A→B pipeline, jobs
│   │   ├─ regime_service.py  rebalance_service.py  scheduler.py
│   └─ app/                                # === FRONTEND AGENT ===
│       ├─ Home.py                         # Streamlit entry
│       ├─ pages/1_Regime.py 2_Rebalancer.py 3_Backtest.py
│       ├─ components/  charts.py          # Plotly chart library
│       └─ export.py                       # PDF/HTML reports
├─ tests/                                  # === RISK/VALIDATION AGENT ===
│   ├─ unit/  integration/  backtests/  fixtures/
└─ scripts/
    ├─ init_db.py  refresh_data.py  breeze_login.py
```

## 2. Conceptual Model (entities & relationships)

```
INDICATOR ──< INDICATOR_VALUE                 (definition → time series)
INDICATOR_VALUE ──> LEI_SNAPSHOT (aggregated by date, via weights)
LEI_SNAPSHOT ──1:1── REGIME_STATE             (each date: LEI + regime + probs)
REGIME_STATE ──< REGIME_TRANSITION            (from/to regime over time)

SECURITY ──< INDEX_MEMBERSHIP >── INDEX        (many-to-many, time-bounded)
SECURITY ──> INDUSTRY ──> SECTOR               (classification hierarchy)
SECURITY ──< PRICE_BAR                         (OHLCV history)
SECURITY ──< STOCK_SCORE (per ranking run)

PORTFOLIO ──< POSITION                         (current holdings)
REBALANCE_RUN ──> REGIME_STATE (input)         (which regime drove it)
REBALANCE_RUN ──< RECOMMENDATION               (buy/sell/increase/reduce)
REBALANCE_RUN ──1:1── PORTFOLIO_ANALYTICS      (vol, HHI, turnover, exp. return)

DATA_SOURCE ──< INGESTION_LOG                  (audit of every pull)
```

## 3. Logical Schema (core tables)

**Reference / classification**
- `security(id PK, symbol UNIQUE, isin, name, industry_id FK, mcap, listing_date, active)`
- `industry(id PK, name, sector_id FK, gics_code, nse_code)`
- `sector(id PK, name)`
- `index(id PK, name)` ; `index_membership(index_id FK, security_id FK, from_date, to_date, weight)`

**Macro / regime (Module A)**
- `indicator(id PK, code UNIQUE, name, category, source_id FK, weight, z_window_years)`
- `indicator_value(indicator_id FK, date, raw_value, zscore, PRIMARY KEY(indicator_id,date))`
- `lei_snapshot(date PK, lei_value, fin_z, pmi_z, credit_z, consumption_z, external_z, fci)`
- `regime_state(date PK, regime, confidence, prob_expansion, prob_slowdown, prob_contraction, prob_recovery, risk_on_off, recession_prob)`
- `regime_transition(id PK, from_regime, to_regime, date, probability)`

**Prices / scoring**
- `price_bar(security_id FK, date, open, high, low, close, volume, PRIMARY KEY(security_id,date))`
- `stock_score(run_id FK, security_id FK, momentum, earnings_growth, rel_strength, quality, liquidity, total_score, rank_in_industry)`
- `sector_score(run_id FK, sector_id FK, rel_momentum, earnings_rev, rel_strength, vol_trend, total_score)`

**Portfolio (Module B)**
- `portfolio(id PK, name, as_of_date, cash_pct)`
- `position(portfolio_id FK, security_id FK, weight, qty)`
- `rebalance_run(id PK, created_at, regime_state_date FK, portfolio_id FK, lambda_var, lambda_turnover, lambda_conc)`
- `recommendation(run_id FK, security_id FK, action ENUM(buy,sell,increase,reduce,hold), current_wt, target_wt, delta_wt)`
- `portfolio_analytics(run_id PK FK, exp_return, volatility, hhi, diversification_score, turnover, exp_drawdown)`

**Ops / audit**
- `data_source(id PK, name, type, requires_key)`
- `ingestion_log(id PK, source_id FK, started_at, finished_at, status, rows, error)`
- `app_event(id PK, ts, kind, payload_json)`  # generic audit trail

## 4. Key Data Contracts (between modules/agents)
- **A → B regime contract:** `{ "date": ISO, "regime": str, "confidence": 0-100 }` (matches Rebalancer spec).
- **Ingestion → everyone:** all connectors return tidy `DataFrame[date, value(s)]` + write to cache + `ingestion_log`.
- **Optimizer output:** list of `Recommendation` rows + one `PortfolioAnalytics` row per run.
- **Config-driven:** weights, sector maps, λ params live in `config/*.yaml` — no magic numbers in code.

## 5. Multi-Agent Build Mapping
| Agent | Owns | Builds against |
|---|---|---|
| **Architect / Orchestrator** | scaffold, `core/`, config, contracts | this ERD |
| **Data Engineer** | `ingestion/`, `data_source`/`ingestion_log` | source table + cache contract |
| **Quant/ML** | `indicators/`, regime + LEI tables | indicator/regime schema |
| **Optimizer** | `portfolio/`, rebalance tables | A→B regime contract |
| **Frontend** | `app/`, charts, export | service-layer outputs |
| **Risk/Validation** | `tests/`, backtests, review | all of the above (cross-cutting) |

## 6. Open items to confirm before freeze
1. Confirm storage choice (SQLite-first, Postgres-portable) — **default accepted unless vetoed**.
2. Confirm v1 = Modules A+B, Options = Phase 2 — **default accepted unless vetoed**.
3. Provide FRED key (or accept yfinance-only global proxies for v1).
4. Confirm ICICI Direct Breeze access is live so the Data Engineer can integration-test.
