# Genie — Risk/Validation Findings Log

Running log of contract gaps, bugs, and shape mismatches observed by the
RISK/VALIDATION agent. Items are for the **owning agent** to fix — the validation
agent does not modify `src/`. Status: OPEN / NEEDS-INFO / RESOLVED.

Severity: BLOCKER (breaks a frozen contract) / MAJOR (gate can't run) /
MINOR (cosmetic / nice-to-have).

---

## F-DB-1 — `core.db` imports settings at module load, creating data dirs as a side effect
- **Severity:** MINOR
- **Owner:** Architect / core
- **Status:** OPEN (mitigated in tests)
- **Detail:** `genie.core.db` calls `get_settings()` at import time, which (via
  `config.settings.get_settings`) `mkdir`s `data/`, `cache/`, `seed/`. Importing
  models therefore has a filesystem side effect and binds a module-level `engine`
  to the on-disk SQLite from `DB_URL`. The validation harness sidesteps this by
  building its **own** in-memory engine from `Base.metadata` (see
  `tests/conftest.py::memory_session`) rather than using the module `engine`.
- **Ask:** Consider lazy engine creation (factory) so tests/consumers can inject a
  DB URL without triggering disk writes on import. Not blocking.

## F-MODEL-1 — `PortfolioAnalytics` table in ERD §3 is not yet mapped in `models.py`
- **Severity:** MAJOR (audit contract incomplete)
- **Owner:** Architect / core (or Optimizer if owned there)
- **Status:** OPEN
- **Detail:** ERD §3 specifies
  `portfolio_analytics(run_id PK FK, exp_return, volatility, hhi,
  diversification_score, turnover, exp_drawdown)` and ERD §4 lists
  `PortfolioAnalytics` as a frozen optimizer-output shape. `core/models.py`
  currently has no `PortfolioAnalytics` class. The `REBALANCE_RUN 1:1
  PORTFOLIO_ANALYTICS` relationship cannot be persisted/tested until it lands.
- **Test impact:** `tests/integration/test_db_persistence.py::test_portfolio_analytics_model_present`
  skips until the model exists.
- **Ask:** Add the `PortfolioAnalytics` ORM model (run_id PK FK -> rebalance_run.id).

## F-MODEL-2 — Several ERD tables intentionally absent from v1 models (confirm scope)
- **Severity:** MINOR (scope confirmation)
- **Owner:** Architect
- **Status:** NEEDS-INFO
- **Detail:** ERD §3 lists `index`, `index_membership`, `price_bar`,
  `stock_score`, `sector_score`, `regime_transition`, `data_source`, `app_event`.
  `models.py` maps a subset (no `price_bar`, `index*`, `*_score`,
  `regime_transition`, `data_source`, `app_event`). `IngestionLog` also uses a
  plain `source: str` column instead of the ERD's `source_id FK -> data_source`.
- **Test impact:** `test_all_erd_tables_present` only asserts the **core**
  subset needed by Modules A+B so it stays green; the wider set is tracked here.
- **Ask:** Confirm whether these are deferred (Module-specific agents will add
  them) or should be in core now. Update the asserted table set if scope changes.

## F-CONTRACT-1 — A->B regime dict has a minimal vs rich form; confirm which the rebalancer consumes
- **Severity:** MAJOR (interface ambiguity)
- **Owner:** Quant (emit) + Optimizer (consume)
- **Status:** NEEDS-INFO
- **Detail:** ERD §4 freezes the **minimal** contract `{date, regime, confidence}`.
  This task brief and the `regime_state` schema imply a **rich** form
  `{date, regime, confidence, prob_*, risk_on_off, recession_prob}`. The
  rebalancer spec only requires `{regime, confidence}`.
- **Test impact:** Fixtures emit the rich superset; integration tests assert the
  minimal keys are always present. The rebalancer must not *require* the rich keys
  or it breaks the frozen minimal contract.
- **Ask:** Confirm the rebalancer treats `prob_*/risk_on_off/recession_prob` as
  optional. If it requires them, the ERD §4 contract should be updated to match.

## F-OPT-1 — Optimizer output shape (holdings/weights) not yet published
- **Severity:** MAJOR (acceptance gate cannot fully run)
- **Owner:** Optimizer
- **Status:** OPEN
- **Detail:** The constraint acceptance gate
  (`tests/backtests/test_constraint_gates.py`) is fully built and self-tested, but
  it needs the optimizer to return either (a) an iterable of holdings dicts
  exposing `{weight, industry, sector[, symbol]}`, or (b) a documented adapter to
  that shape. Until published, `test_real_optimizer_output_satisfies_all_constraints`
  skips.
- **Ask:** Publish the optimizer's return type / an adapter. The gate validator
  (`tests/backtests/gates.py::check_constraints`) is ready to consume it.

## F-BT-1 — Regime-backtest per-regime return output shape not yet published
- **Severity:** MAJOR (acceptance gate cannot fully run)
- **Owner:** Quant
- **Status:** OPEN
- **Detail:** The regime-separation gate
  (`tests/backtests/test_regime_separation.py`) is self-tested on the synthetic
  fixture. To run against the real `genie.indicators.backtest`, that module must
  expose a per-regime mean-return mapping (or a returns series + regime labels).
- **Ask:** Publish `backtest` output shape (e.g. `dict[regime -> mean_return]` or
  `(regime_series, return_series)`).

## F-NAME-1 — Public-function names for indicators/portfolio modules are inferred
- **Severity:** MINOR (will self-resolve on landing)
- **Owner:** Quant + Optimizer
- **Status:** OPEN
- **Detail:** SKIP-guarded stubs (`test_indicators_stubs.py`,
  `test_portfolio_stubs.py`) try a list of candidate names per module
  (e.g. `compute_lei | composite_lei | build_lei`). If the implementers pick a
  name outside the candidate list, the stub stays skipped instead of testing.
- **Ask:** Either align public names to the first candidate listed, or tell the
  validation agent the chosen names so the candidate lists can be tightened.

## F-ENV-1 — Test dependencies still installing in `.venv`
- **Severity:** INFO
- **Owner:** Architect / env
- **Status:** OPEN
- **Detail:** At harness authoring time, `.venv` had only `PyYAML`; `pandas`,
  `numpy`, `sqlalchemy`, `pydantic`, `pytest` were not yet importable. All tests
  are written to **skip cleanly** (`importorskip` / `requires_*` fixtures) so the
  suite collects and runs mid-install. Re-run once `pip install -e .[dev]`
  completes to convert skips into real pass/fail.

---

---

## Resolutions (integration pass — architect/core)

- **F-MODEL-1 → RESOLVED.** `PortfolioAnalytics` ORM model added to `core/models.py`.
- **F-MODEL-2 → RESOLVED.** Added `RegimeTransition`, `StockScore`, `SectorScore`,
  `PriceBar`, `Index`, `IndexMembership`, `AppEvent`. DB now realizes 20 ERD tables.
  `IngestionLog.source` kept as a string column by design (in-code source registry);
  `data_source` table deferred (no consumer needs it in v1).
- **F-OPT-1 → RESOLVED.** Optimizer output adapter published in
  `tests/integration/test_end_to_end.py::_holdings_from_optimization`; the real
  cvxpy `mean_variance` output now passes the full constraint battery (12 holdings,
  invested 0.80 + cash 0.20, max weight at the 0.10 cap).
- **F-CONTRACT-1 → RESOLVED.** Module B's `RegimeInput.from_contract` requires only
  `{date, regime, confidence}`; the rich `prob_*/risk_on_off/recession_prob` keys are
  optional. Frozen minimal contract intact.
- **Test fixes (architect):** corrected `_compliant_portfolio` (summed to 0.94 → 1.00),
  `test_no_secret_default_values` (assert declared default, not `.env`-loaded value),
  and `test_lei_composite` (aggregate raw panel → 5 category z-scores before `compute_lei`).

Suite status after integration pass: **62 passed, 14 skipped, 0 failed.** Remaining
skips are live-data paths (Breeze/NSE/FRED need keys) and the regime-separation gate
against the real backtest output shape (F-BT-1, still open).

_Last updated: 2026-06-28 (integration pass)._

---

## Phase 1 — "make it true" (honest backtest + real data)

- **Look-ahead → FIXED.** `backtest_regime_returns` gained `signal_lag` (default **1**): the
  regime acted on at *t* is the one knowable `signal_lag` periods earlier (macro prints publish
  late). `lookahead_sensitivity()` quantifies how much edge is pure look-ahead. **Finding:** on
  synthetic macro the Expansion−Contraction spread goes +2.7% (lag 0) → −49.8% (lag 1) — the
  apparent edge is look-ahead. Strongest possible case for wiring real macro (FRED).
- **Survivorship → FLAGGED.** `BacktestResult.caveats` documents the current-universe bias;
  true fix needs point-in-time index constituents (not yet available). Treat absolute returns as
  optimistic; regime *separation* is the robust signal.
- **Costs/taxes → ADDED.** `portfolio/costs.py` (`IndianCostModel`): STT, stamp, exchange, SEBI,
  GST, impact + STCG 20% / LTCG 12.5%. `rebalance_service.latest_analytics` now reports
  `gross_exp_return`, `cost_drag_annual`, `net_exp_return`. 30% monthly turnover → ~836 bps/yr drag.
- **Real macro data:** USDINR + India VIX live via yfinance (no key); FRED India 10Y/repo plumbed
  to auto-activate on `FRED_API_KEY`. PMI/credit/GST still seed/synthetic (no free feed).
- **F-BT-1 → addressable.** The backtest now exposes the honest per-regime output the separation
  gate consumes; separation is intentionally weak on synthetic macro (correct behaviour).

Suite: **67 passed, 14 skipped, 0 failed.**

_Phase-1 honesty pass: 2026-06-28._
