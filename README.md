# Genie (India) 🪔

An institutional-grade decision-support platform for the Indian market: detect the macro
**regime**, generate a composite **Leading Economic Index** and Risk-On/Off signal, and
drive a **regime-aware portfolio rebalancer** across the Nifty 500 universe.

> Decision-support only — **not financial advice.**

## Contracts (read these first)
- [`BRD.md`](BRD.md) — business requirements & scope
- [`ERD.md`](ERD.md) — data model, folder architecture, agent mapping
- [`PROJECT_READINESS.md`](PROJECT_READINESS.md) — go/no-go & API status

## Modules
- **A — Regime Dashboard** (`src/genie/indicators/`) — LEI, HMM, regime, signals.
- **B — Portfolio Rebalancer** (`src/genie/portfolio/`) — rotation, ranking, cvxpy optimizer.
- **Options** (`src/genie/options/`) — Phase 2.

## Quick start (Windows / PowerShell)
```powershell
py -m venv .venv ; .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env    # then fill in keys
python scripts\init_db.py
streamlit run src\genie\app\Home.py
```

## Breeze daily session
Sessions expire daily. Open the login URL (printed by `breeze_client.get_login_url()`),
log in, copy the `apisession` value from the `localhost:3000` redirect, and pass it to
`connect(session_token=...)` or set `BREEZE_SESSION_TOKEN` in `.env`.

## Status
- **M0–M4 complete.** Scaffold, data ingestion, Module A (regime), Module B (rebalancer),
  dashboard, and the `services/` orchestrator are all built and integrated.
- **Tests:** 62 passed, 14 skipped, 0 failed. Real cvxpy optimizer output passes the full
  institutional constraint battery (acceptance gate green).
- **Live data:** the dashboard runs on the live engine; **Nifty 50 + the 24-name NSE
  universe are pulled live from yfinance** (no key needed). Footer badge shows `live-market`.
- **Still synthetic until keys:** the macro/LEI inputs (yields, PMI, credit, GST) use seed
  data. To make them live, add `FRED_API_KEY` to `.env` (global macro) and a daily Breeze
  session token (ICICI holdings/intraday). RBI/MOSPI prints come via seed CSVs or scrapers.
