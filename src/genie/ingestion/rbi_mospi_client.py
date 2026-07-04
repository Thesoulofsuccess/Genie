"""RBI DBIE / MOSPI connector — Indian rates, money, and activity series.

Covers the domestic macro inputs to the LEI (BRD §7):

* **RBI DBIE** — repo rate, 91-day T-bill yield, 10-year G-Sec yield, M3 money
  supply, FX reserves, and system liquidity (LAF).
* **MOSPI** — Index of Industrial Production (IIP) and CPI inflation.

RBI's DBIE and MOSPI publish CSV/Excel "data warehouse" extracts rather than a
clean JSON API, and cadence is manual/monthly. This connector therefore reads
from committed seed CSVs in ``data/seed/`` (the operator refreshes them monthly,
exactly like the ``csv_override`` alt-data flow). Each indicator maps to a file
``data/seed/<code>.csv`` in the standard ``date,value`` format.

If/when a programmatic DBIE/MOSPI endpoint is wired in, only :func:`_fetch_series`
needs to change — the public surface and tidy output stay the same.

All public functions return tidy ``DataFrame[date, code, value]`` and route through
:func:`registry.cached_fetch` for retry + cache + audit.
"""
from __future__ import annotations

import pandas as pd

from genie.ingestion.csv_override import CSVOverrideError, read_indicator_csv
from genie.ingestion.registry import cached_fetch

# Indicator code -> (human name, LEI category, seed filename stem).
INDICATORS: dict[str, tuple[str, str, str]] = {
    "repo_rate": ("RBI Repo Rate (%)", "financial", "repo_rate"),
    "tbill_91d": ("91-Day T-Bill Yield (%)", "financial", "tbill_91d"),
    "gsec_10y": ("10-Year G-Sec Yield (%)", "financial", "gsec_10y"),
    "m3": ("M3 Money Supply (Rs cr)", "credit", "m3"),
    "fx_reserves": ("FX Reserves (USD bn)", "external", "fx_reserves"),
    "liquidity_laf": ("System Liquidity / LAF (Rs cr)", "financial", "liquidity_laf"),
    "iip": ("Index of Industrial Production", "pmi", "iip"),
    "cpi": ("CPI Inflation (YoY %)", "consumption", "cpi"),
}


class RBIMOSPIError(RuntimeError):
    """Raised when a requested RBI/MOSPI indicator cannot be resolved."""


def list_indicators() -> pd.DataFrame:
    """Return the catalogue of supported RBI/MOSPI indicators.

    Returns:
        ``DataFrame[code, name, category, seed_file]`` describing every indicator
        this connector can serve.
    """
    rows = [
        {"code": code, "name": name, "category": cat, "seed_file": f"{stem}.csv"}
        for code, (name, cat, stem) in INDICATORS.items()
    ]
    return pd.DataFrame.from_records(rows)


def _fetch_series(code: str) -> pd.DataFrame:
    """Resolve one indicator to tidy ``[date, code, value]``.

    Currently backed by the seed-CSV fallback (no public DBIE/MOSPI API). Swap the
    body here to call a live endpoint when one becomes available; keep the return
    shape identical.
    """
    if code not in INDICATORS:
        raise RBIMOSPIError(
            f"Unknown RBI/MOSPI indicator '{code}'. Known: {sorted(INDICATORS)}."
        )
    _, _, stem = INDICATORS[code]
    try:
        df = read_indicator_csv(stem, code=code)
    except CSVOverrideError as exc:
        raise RBIMOSPIError(
            f"No data feed for '{code}': expected seed file data/seed/{stem}.csv. "
            "RBI DBIE / MOSPI have no free API — drop the monthly CSV there "
            f"(format: date,value). Underlying: {exc}"
        ) from exc
    return df[["date", "code", "value"]]


def fetch_indicator(code: str, *, refresh: bool = False) -> pd.DataFrame:
    """Fetch a single RBI/MOSPI indicator as tidy long data.

    Args:
        code: Indicator code from :data:`INDICATORS` (e.g. ``"repo_rate"``,
            ``"gsec_10y"``, ``"iip"``, ``"cpi"``).
        refresh: Force a re-read, ignoring today's cache.

    Returns:
        Tidy ``DataFrame[date, code, value]`` sorted by date.

    Raises:
        RBIMOSPIError: if the code is unknown or its seed file is missing.
    """
    return cached_fetch(
        "rbi_mospi",
        lambda: _fetch_series(code),
        params={"code": code},
        refresh=refresh,
    )


def fetch_all(
    codes: list[str] | None = None,
    *,
    skip_missing: bool = True,
    refresh: bool = False,
) -> pd.DataFrame:
    """Fetch several RBI/MOSPI indicators and stack into one long DataFrame.

    Args:
        codes: Subset of :data:`INDICATORS` keys; ``None`` fetches all.
        skip_missing: If ``True`` (default), indicators whose seed file is missing
            are skipped rather than aborting the whole batch — so the LEI is never
            blocked on a single absent input (BRD resilience requirement).
        refresh: Force a re-read, ignoring today's cache.

    Returns:
        Tidy long ``DataFrame[date, code, value]`` across all resolved indicators.
        ``attrs["missing"]`` lists codes that were skipped.
    """
    wanted = codes or list(INDICATORS)
    frames: list[pd.DataFrame] = []
    missing: list[str] = []
    for code in wanted:
        try:
            frames.append(fetch_indicator(code, refresh=refresh))
        except RBIMOSPIError:
            if not skip_missing:
                raise
            missing.append(code)
    if not frames:
        out = pd.DataFrame(columns=["date", "code", "value"])
    else:
        out = pd.concat(frames, ignore_index=True)
    out.attrs["missing"] = missing
    return out


__all__ = [
    "INDICATORS",
    "RBIMOSPIError",
    "list_indicators",
    "fetch_indicator",
    "fetch_all",
]
