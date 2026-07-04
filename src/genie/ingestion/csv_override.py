"""Generic manual / CSV-override ingestion for alt-data with no programmatic feed.

Several activity indicators (Manufacturing/Services PMI, GST collections, e-way
bill volumes, SIAM auto sales) have no free API (BRD §7). For these, the operator
drops a CSV into ``data/seed/<indicator>.csv`` each month and this module reads it
into tidy ``indicator_value``-shaped rows for the LEI pipeline.

CSV format (header required)::

    date,value
    2026-01-01,54.2
    2026-02-01,55.9

Rules:
* ``date`` — any pandas-parseable date (``YYYY-MM-DD`` recommended; month-start
  for monthly series). Parsed and normalised to midnight, tz-naive.
* ``value`` — numeric. Non-numeric rows are dropped (with the count surfaced in
  ``df.attrs["dropped"]``).
* Optional extra columns are preserved as-is.
* A wide multi-series file (``date, pmi_mfg, pmi_svc, ...``) can be melted to long
  via :func:`read_wide_csv`.

The indicator ``code`` (used downstream to join to the ``indicator`` table) is the
file stem unless overridden.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from config.settings import SEED_DIR  # noqa: E402

from genie.ingestion.registry import cached_fetch  # noqa: E402

_REQUIRED_LONG = {"date", "value"}


class CSVOverrideError(RuntimeError):
    """Raised when a seed CSV is missing or does not match the documented format."""


def _seed_path(indicator: str) -> Path:
    """Resolve ``data/seed/<indicator>.csv`` (accepts a stem or a filename)."""
    name = indicator if indicator.endswith(".csv") else f"{indicator}.csv"
    return SEED_DIR / name


def _read_and_validate(path: Path, code: str) -> pd.DataFrame:
    """Read a long-format seed CSV and coerce to ``[date, code, value]``."""
    if not path.exists():
        raise CSVOverrideError(
            f"Seed CSV not found: {path}. Expected columns: date,value "
            "(see csv_override module docstring for the format)."
        )
    raw = pd.read_csv(path)
    cols = {c.strip().lower(): c for c in raw.columns}
    missing = _REQUIRED_LONG - set(cols)
    if missing:
        raise CSVOverrideError(
            f"{path.name} missing required column(s): {sorted(missing)}. "
            f"Found columns: {list(raw.columns)}. Required: date,value."
        )
    df = raw.rename(columns={cols["date"]: "date", cols["value"]: "value"})
    df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.tz_localize(None)
    df["value"] = pd.to_numeric(df["value"], errors="coerce")

    before = len(df)
    df = df.dropna(subset=["date", "value"]).reset_index(drop=True)
    dropped = before - len(df)

    df.insert(1, "code", code)
    out = df[["date", "code", "value"] + [c for c in df.columns if c not in {"date", "code", "value"}]]
    out = out.sort_values("date").reset_index(drop=True)
    out.attrs["dropped"] = dropped
    out.attrs["source_file"] = str(path)
    return out


def read_indicator_csv(
    indicator: str,
    *,
    code: str | None = None,
    refresh: bool = False,
) -> pd.DataFrame:
    """Read a manual indicator from ``data/seed/<indicator>.csv``.

    Args:
        indicator: File stem (or filename) under ``data/seed/`` — e.g. ``"pmi_mfg"``
            reads ``data/seed/pmi_mfg.csv``.
        code: Indicator code stamped into the output (joins to the ``indicator``
            table). Defaults to the file stem.
        refresh: Force a re-read, ignoring today's cache.

    Returns:
        Tidy ``DataFrame[date, code, value, ...]`` sorted by date. ``attrs`` carries
        ``dropped`` (rows discarded for bad date/value) and ``source_file``.

    Raises:
        CSVOverrideError: if the file is missing or lacks required columns.
    """
    path = _seed_path(indicator)
    resolved_code = code or path.stem
    return cached_fetch(
        "csv_override",
        lambda: _read_and_validate(path, resolved_code),
        params={"file": path.name, "code": resolved_code},
        refresh=refresh,
    )


def read_wide_csv(
    indicator: str,
    *,
    id_vars: str = "date",
    refresh: bool = False,
) -> pd.DataFrame:
    """Read a *wide* multi-series seed CSV and melt it to long tidy rows.

    Example input ``activity.csv``::

        date,pmi_mfg,pmi_svc,gst
        2026-01-01,54.2,56.1,1720000

    Args:
        indicator: File stem (or filename) under ``data/seed/``.
        id_vars: The date column name to keep as the identifier.
        refresh: Force a re-read, ignoring today's cache.

    Returns:
        Tidy long ``DataFrame[date, code, value]`` — one row per (series, date),
        where ``code`` is the source column name.

    Raises:
        CSVOverrideError: if the file is missing or has no value columns.
    """
    path = _seed_path(indicator)

    def _melt() -> pd.DataFrame:
        if not path.exists():
            raise CSVOverrideError(f"Seed CSV not found: {path}.")
        raw = pd.read_csv(path)
        if id_vars not in raw.columns:
            raise CSVOverrideError(f"{path.name} has no '{id_vars}' column for melting.")
        value_cols = [c for c in raw.columns if c != id_vars]
        if not value_cols:
            raise CSVOverrideError(f"{path.name} has no value columns to melt.")
        raw[id_vars] = pd.to_datetime(raw[id_vars], errors="coerce").dt.tz_localize(None)
        long = raw.melt(id_vars=[id_vars], var_name="code", value_name="value")
        long = long.rename(columns={id_vars: "date"})
        long["value"] = pd.to_numeric(long["value"], errors="coerce")
        long = long.dropna(subset=["date", "value"]).reset_index(drop=True)
        return long[["date", "code", "value"]].sort_values(["code", "date"]).reset_index(drop=True)

    return cached_fetch(
        "csv_override",
        _melt,
        params={"file": path.name, "shape": "wide", "id_vars": id_vars},
        refresh=refresh,
    )


__all__ = ["CSVOverrideError", "read_indicator_csv", "read_wide_csv"]
