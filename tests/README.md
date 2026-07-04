# Genie Test Harness (RISK/VALIDATION agent)

Validation harness for the multi-agent build. Written to **collect and run even
while deps are installing** — every test that needs an optional dependency or an
unbuilt `src/` module skips cleanly via `importorskip` / `requires_*` fixtures.

## Layout
- `fixtures/synthetic.py` — deterministic pandas fixtures (macro panel, Nifty
  prices/returns, sample portfolio, regime dict, regime-conditioned returns,
  block-correlated universe). Seed = `20260627`.
- `unit/` — config (weights sum to 1, constraints sane), core ORM round-trips
  (in-memory SQLite), settings smoke, fixture self-tests, and SKIP-guarded
  per-module stubs that auto-activate as `indicators/`, `portfolio/`,
  `ingestion/` land.
- `integration/` — A->B regime-contract handshake and the
  RegimeState -> RebalanceRun -> Recommendation audit-trail persistence.
- `backtests/` — institutional acceptance gates:
  - `gates.py` — reusable validators (constraints, inter/intra correlation,
    regime separation).
  - `test_constraint_gates.py` — proves the gate accepts a compliant portfolio
    and rejects every individual violation; auto-activates against the real
    optimizer output once published (F-OPT-1).
  - `test_regime_separation.py` — Expansion > Contraction return separation;
    auto-activates against the real backtest once published (F-BT-1).
- `FINDINGS.md` — running contract-gap / bug log for owning agents.

## Markers (registered in `conftest.py`)
`contract`, `gate`, `backtest`, `live`, `slow`.

## Run
```powershell
# Full suite (skips deferred + live)
.venv\Scripts\python.exe -m pytest

# Just the acceptance gates
.venv\Scripts\python.exe -m pytest tests\backtests -m gate

# Live data tests (network/secrets) — opt in explicitly
.venv\Scripts\python.exe -m pytest -m live
```

`live`-marked tests are skipped by default. No secrets are read by any test.
