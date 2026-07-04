"""Source registry + shared fetch wrapper (retry + parquet cache + audit log).

This is the spine of the ingestion layer. Every connector in this package routes
its network calls through :func:`cached_fetch`, which gives, for free:

* **Retry** — transient network/HTTP failures are retried with exponential
  backoff via ``tenacity`` (configurable per call).
* **Parquet cache** — successful responses are cached to ``data/cache/`` keyed by
  ``source + params + date`` (day-grained by default). A same-day re-run is served
  from disk and never touches the network. This is what lets the whole app
  "run offline with cached data" (BRD §NFR / FR-Reliability).
* **Audit** — every fetch writes an :class:`~genie.core.models.IngestionLog`
  row (``running`` -> ``ok`` / ``error``) via ``core.db.session_scope``, recording
  row count and any error string.

Connectors should expose tidy ``DataFrame[date, value(s)]`` public functions and
delegate the actual I/O to ``cached_fetch``.
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from config.settings import CACHE_DIR, get_settings  # noqa: E402

from genie.core.db import session_scope  # noqa: E402
from genie.core.models import IngestionLog  # noqa: E402


# --------------------------------------------------------------------------- #
# Source registry
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class DataSource:
    """Static description of an external data source.

    Attributes:
        name: Stable identifier, used as the ``IngestionLog.source`` value and the
            cache-key prefix. Keep it short and filesystem-safe (e.g. ``"nse"``).
        kind: Category for humans/dashboards ("scrape", "rest", "csv", "broker").
        requires_key: Whether the source needs a secret/API key to function.
        description: One-line human description.
    """

    name: str
    kind: str
    requires_key: bool = False
    description: str = ""


# The canonical set of sources this ingestion layer knows about. Other modules
# can read this for UI/diagnostics; connectors reference their own source by name.
REGISTRY: dict[str, DataSource] = {
    s.name: s
    for s in [
        DataSource("breeze", "broker", True, "ICICI Direct Breeze: quotes, history, holdings."),
        DataSource("nse", "scrape", False, "NSE India: index constituents + option chain."),
        DataSource("yfinance", "rest", False, "Yahoo Finance: OHLCV history + global macro proxies."),
        DataSource("fred", "rest", True, "FRED (St. Louis Fed): global macro series."),
        DataSource("rbi_mospi", "csv", False, "RBI DBIE / MOSPI: rates, IIP, CPI, liquidity."),
        DataSource("csv_override", "csv", False, "Manual alt-data ingestion (PMI/GST/e-way/auto)."),
    ]
}


def get_source(name: str) -> DataSource:
    """Return the registered :class:`DataSource`, or a permissive default.

    Unknown names are tolerated (returned as an ad-hoc ``rest`` source) so a new
    connector can log before it is formally registered — we never want auditing
    to be the thing that blocks a fetch.
    """
    if name in REGISTRY:
        return REGISTRY[name]
    return DataSource(name, "rest", False, "(unregistered source)")


# --------------------------------------------------------------------------- #
# Cache keying
# --------------------------------------------------------------------------- #
def _stable_params(params: Mapping[str, Any] | None) -> str:
    """Serialize params to a stable, hashable string (order-independent)."""
    if not params:
        return "{}"
    # default=str so dates/enums/etc. serialize deterministically.
    return json.dumps(params, sort_keys=True, default=str)


def cache_key(source: str, params: Mapping[str, Any] | None, day: str) -> str:
    """Build the cache key/filename stem for ``source + params + date``."""
    digest = hashlib.sha1(_stable_params(params).encode("utf-8")).hexdigest()[:12]
    return f"{source}__{day}__{digest}"


def _cache_path(source: str, params: Mapping[str, Any] | None, day: str) -> Path:
    return CACHE_DIR / f"{cache_key(source, params, day)}.parquet"


def _read_cache(path: Path) -> pd.DataFrame | None:
    """Return a cached DataFrame if present and readable, else ``None``.

    Parquet read failures (missing pyarrow, corrupt file) degrade to a cache miss
    rather than raising — the network path will be tried instead.
    """
    if not path.exists():
        return None
    try:
        return pd.read_parquet(path)
    except Exception:  # noqa: BLE001 - any read failure -> treat as cache miss
        return None


def _write_cache(path: Path, df: pd.DataFrame) -> None:
    """Best-effort parquet write; never let a cache failure break a fetch."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(path, index=False)
    except Exception:  # noqa: BLE001 - missing parquet engine etc. -> skip caching
        pass


# --------------------------------------------------------------------------- #
# Ingestion-log audit
# --------------------------------------------------------------------------- #
@dataclass
class _LogHandle:
    """Mutable accumulator for one ingestion-log row."""

    source: str
    started_at: datetime
    rows: int = 0
    status: str = "running"
    error: str | None = None
    extras: dict[str, Any] = field(default_factory=dict)


def _persist_log(handle: _LogHandle) -> None:
    """Write the finished log row. Audit must never crash the caller."""
    try:
        with session_scope() as s:
            s.add(
                IngestionLog(
                    source=handle.source,
                    started_at=handle.started_at,
                    finished_at=datetime.utcnow(),
                    status=handle.status,
                    rows=handle.rows,
                    error=(handle.error[:1000] if handle.error else None),
                )
            )
    except Exception:  # noqa: BLE001 - DB not initialised / locked -> swallow
        # Auditing is best-effort: a missing genie.db must not stop ingestion.
        pass


# --------------------------------------------------------------------------- #
# The shared fetch wrapper
# --------------------------------------------------------------------------- #
def cached_fetch(
    source: str,
    fetch_fn: Callable[[], pd.DataFrame],
    *,
    params: Mapping[str, Any] | None = None,
    day: str | None = None,
    use_cache: bool = True,
    refresh: bool = False,
    max_attempts: int = 3,
) -> pd.DataFrame:
    """Run ``fetch_fn`` with retry + parquet cache + ingestion-log audit.

    Args:
        source: Registered source name (cache-key prefix + ``IngestionLog.source``).
        fetch_fn: Zero-arg callable that performs the actual (network) fetch and
            returns a tidy ``DataFrame``. Wrap your connector's I/O in a closure.
        params: Parameters that uniquely identify this request. Folded into the
            cache key so different params cache independently.
        day: Cache day-stamp (``YYYY-MM-DD``). Defaults to today, giving a fresh
            pull each calendar day while serving same-day re-runs from disk.
        use_cache: If ``False``, bypass reading and writing the cache entirely.
        refresh: If ``True``, ignore any existing cache entry but still write the
            fresh result back (force-refresh).
        max_attempts: Tenacity retry attempts on network/transient errors.

    Returns:
        Tidy ``DataFrame`` — from cache on a hit, otherwise from ``fetch_fn``.

    Raises:
        Whatever ``fetch_fn`` raises after retries are exhausted. The failure is
        recorded in ``ingestion_log`` (status="error") before re-raising.
    """
    day = day or date.today().isoformat()
    path = _cache_path(source, params, day)

    if use_cache and not refresh:
        cached = _read_cache(path)
        if cached is not None:
            # Cache hit: record a lightweight "ok" audit row (rows from cache).
            handle = _LogHandle(source=source, started_at=datetime.utcnow())
            handle.rows = int(len(cached))
            handle.status = "ok"
            _persist_log(handle)
            return cached

    @retry(
        reraise=True,
        stop=stop_after_attempt(max(1, max_attempts)),
        wait=wait_exponential(multiplier=0.8, min=0.8, max=12),
        retry=retry_if_exception_type((ConnectionError, TimeoutError, OSError)),
    )
    def _run() -> pd.DataFrame:
        return fetch_fn()

    handle = _LogHandle(source=source, started_at=datetime.utcnow())
    try:
        df = _run()
        if df is None:  # defensive: a connector returning None
            df = pd.DataFrame()
        handle.rows = int(len(df))
        handle.status = "ok"
        if use_cache:
            _write_cache(path, df)
        return df
    except Exception as exc:  # noqa: BLE001 - log every failure, then re-raise
        handle.status = "error"
        handle.error = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        _persist_log(handle)


__all__ = [
    "DataSource",
    "REGISTRY",
    "get_source",
    "cache_key",
    "cached_fetch",
]
