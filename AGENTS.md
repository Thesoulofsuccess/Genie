# AGENTS.md — Genie (India macro-regime & portfolio intelligence)

Context for AI coding agents (omp, Claude Code, etc.) working in this repo.
Read this before editing. Keep changes consistent with the conventions below.

## What this project is
An institutional-grade, **decision-support** platform for the Indian market with two
**independent** modules coupled by a single contract:

1. **Module A — Market Regime** (`src/genie/indicators/`): classifies the economy into
   Expansion / Slowdown / Contraction / Recovery via a composite LEI + a rules+HMM ensemble;
   emits Risk-On/Off and recession probability.
2. **Module B — Portfolio Rebalancer** (`src/genie/portfolio/`): takes the regime as its
   **only** input from Module A and produces a diversified, constraint-satisfying target
   portfolio (sector rotation → ranking → cvxpy optimizer → buy/sell/increase/reduce).

> The two modules share nothing except the A→B contract dict
> `{date, regime, confidence, prob_*, risk_on_off, recession_prob}`. Module B never imports
> Module A — it receives the dict as a plain argument. **Do not couple them any further.**

> ⚠️ This is **decision-support / education, NOT investment advice** (SEBI RIA constraint).
> Never add imperative "buy now" advice; frame as scenarios, base rates, analytics.

## Environment
- **OS:** Windows 11. **Shell:** PowerShell. Use PowerShell syntax.
- **Python:** 3.11 in a venv at `.venv/` (NOT system Python 3.14 — cvxpy/hmmlearn lack 3.14 wheels).
- **Interpreter for all commands:** `.\.venv\Scripts\python.exe`

## Common commands
```powershell
.\.venv\Scripts\Activate.ps1                      # activate venv
.\.venv\Scripts\python.exe -m pytest -q           # run tests (expect: 62 passed, 14 skipped)
.\.venv\Scripts\python.exe scripts\init_db.py     # (re)create the 20-table SQLite schema
streamlit run src\genie\app\Home.py             # launch the dashboard
.\.venv\Scripts\python.exe -m genie.services.orchestrator   # end-to-end A->B smoke (needs PYTHONPATH=src)
```
Set `PYTHONPATH=src` when running modules directly (or use `pytest`, which is configured).

## Layout (source of truth: ERD.md)
```
config/           settings.py (pydantic, loads .env), weights.yaml (LEI weights, sector maps, λ, constraints)
src/genie/
  core/           db.py (SQLAlchemy engine/session), models.py (20 ORM tables)
  ingestion/      Breeze/NSE/yfinance/FRED/RBI connectors + cache + audit log
  indicators/     MODULE A: transforms, lei, regime_rules, regime_hmm, ensemble (A->B entry: ensemble.regime)
  portfolio/      MODULE B: sector_rotation, ranking, correlation, optimizer, rebalancer, pipeline (entry: run_rebalance)
  services/       _engine.py (runs Module A live), regime_service.py, rebalance_service.py, orchestrator.py
  app/            Streamlit: Home.py + pages/, charts.py, data_access.py (the ONLY frontend->services boundary)
tests/            unit / integration / backtests (acceptance gates). See tests/FINDINGS.md for known gaps.
scripts/          init_db.py, etc.
```

## Conventions
- **No magic numbers.** All weights, caps, λ, sector maps live in `config/weights.yaml`.
- **Contracts are frozen.** `core/models.py` (ORM), `config/weights.yaml`, and the A→B regime dict
  (`ensemble.CONTRACT_KEYS`) are shared contracts — changing them ripples everywhere.
- **`app/data_access.py` is the only boundary** between the dashboard and the services layer;
  keep return shapes identical to its docstrings.
- **Deferred DB/heavy imports** inside functions (so modules import without a DB/network).
- Type hints + docstrings on public functions. snake_case (Python).
- **Tests must stay green.** Live-data tests use `importorskip` / skip cleanly offline.

## Data sources — live vs. synthetic (current state)
| Data | Source | Status |
|---|---|---|
| Nifty 50, 24-name universe prices | yfinance (no key) | LIVE |
| USDINR, India VIX | yfinance (no key) | LIVE (feed the LEI financial block) |
| India 10Y, repo rate | FRED | plumbed — activates when `FRED_API_KEY` is in `.env` |
| PMI / credit / GST / consumption | RBI/MOSPI | seed/synthetic (no free feed) — `data/seed/*.csv` |
| ICICI holdings/intraday | Breeze | keys in `.env`; needs a daily session token |

The dashboard footer badge reports live coverage (e.g. "live-market (2 macro live; rest seed/synthetic)").

## Secrets
- All secrets in `.env` (gitignored). Never hardcode. Access only via `config.settings.get_settings()`.
- `.env` holds Breeze key/secret (verify against the ICICI portal) and an optional `FRED_API_KEY`.

## Current state / roadmap
- **Done (M0–M4):** scaffold, ingestion, Module A, Module B, dashboard, services orchestrator, live prices.
- **Phase 1 (in progress) — "make it true":** real macro data (USDINR/VIX live; FRED plumbed) and an
  **honest backtest** (fix look-ahead/survivorship/costs — see tests/FINDINGS.md and the Bridgewater critique).
- **Phase 2 — "make it big":** retail co-pilot (PRD_Retail_Copilot.md): news-as-context, conversational AI,
  behavioural guardrails, multi-asset/risk-parity diversification, distribution + SEBI wrapper.

## Gotchas
- Use Python 3.11 venv, not 3.14.
- Live pulls (yfinance) add first-call latency; results are cached (`functools.lru_cache` + parquet).
- The macro/LEI layer is still partly synthetic — don't present its output as fully real.
- `Advanced_Option_Chain.exe` is a black-box binary; do not try to read/extend it. Options module is Phase 2+.
