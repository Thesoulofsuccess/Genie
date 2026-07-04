"""SKIP-guarded stubs for the DATA agent (``genie.ingestion``).

The registry (``cached_fetch`` + ``DataSource``) already exists. Connector tests
are marked ``live`` and skipped by default — they hit network/secrets. The
contract every connector must honour: return a tidy ``DataFrame[date, value(s)]``.
"""
from __future__ import annotations

import pytest

from tests.conftest import public_callable

pytestmark = pytest.mark.contract


def test_registry_datasource_exists():
    pytest.importorskip("pandas", reason="pandas not installed yet")
    mod = pytest.importorskip("genie.ingestion.registry", reason="registry not importable yet")
    assert hasattr(mod, "DataSource"), "registry must expose DataSource"


def test_registry_cached_fetch_exists():
    pytest.importorskip("pandas", reason="pandas not installed yet")
    mod = pytest.importorskip("genie.ingestion.registry", reason="registry not importable yet")
    fn = public_callable("genie.ingestion.registry", "cached_fetch")
    if fn is None:
        pytest.skip("cached_fetch not present yet")
    assert callable(fn)


@pytest.mark.live
def test_yfinance_returns_tidy_frame():
    """LIVE: yfinance connector returns DataFrame[date, value(s)]. Skipped by default."""
    pytest.importorskip("genie.ingestion.yfinance_client", reason="connector not built yet")
    pytest.skip("live data test — run explicitly with -m live")


@pytest.mark.live
def test_nse_constituents_live():
    """LIVE: NSE constituents scrape. Skipped by default (anti-bot / network)."""
    pytest.importorskip("genie.ingestion.nse_client", reason="connector not built yet")
    pytest.skip("live data test — run explicitly with -m live")


@pytest.mark.live
def test_breeze_session_live():
    """LIVE: Breeze session/quotes. Skipped — requires daily session + secrets."""
    pytest.importorskip("genie.ingestion.breeze_client", reason="connector not built yet")
    pytest.skip("live data test — requires Breeze secrets")


def test_csv_override_callable():
    """Manual alt-data CSV override ingestion (no network)."""
    pytest.importorskip("pandas", reason="pandas not installed yet")
    pytest.importorskip("genie.ingestion.csv_override", reason="csv_override not built yet")
    fn = public_callable("genie.ingestion.csv_override", "load_csv_override")
    if fn is None:
        fn = public_callable("genie.ingestion.csv_override", "ingest_csv")
    if fn is None:
        pytest.skip("csv_override public function not present yet")
    assert callable(fn)
