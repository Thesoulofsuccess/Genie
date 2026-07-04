"""Composite India Leading Economic Index (LEI).

Aggregates per-category z-scores into a single weighted index per the Regime spec:

    Composite LEI = Σ (weight_category × category_z)

with category weights loaded from ``config/weights.yaml``
(financial .35 / pmi .25 / credit .20 / consumption .10 / external .10).

Two layers:

- :func:`compute_lei` — pure: takes a category-z DataFrame, returns an LEI DataFrame.
- :func:`persist_lei` — side-effecting: writes :class:`LEISnapshot` rows.

The function depends on the *shape* of the category-z panel, not on how those
z-scores were produced, so it is fully testable with synthetic data.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
import yaml

# Category columns the LEI consumes, and the snapshot fields they map to.
CATEGORIES: Final[tuple[str, ...]] = (
    "financial",
    "pmi",
    "credit",
    "consumption",
    "external",
)
_SNAPSHOT_FIELD: Final[dict[str, str]] = {
    "financial": "fin_z",
    "pmi": "pmi_z",
    "credit": "credit_z",
    "consumption": "consumption_z",
    "external": "external_z",
}

# LEI interpretation bands (Regime spec §"LEI Interpretation").
STRONG_EXPANSION_THRESHOLD: Final[float] = 1.0
EXPANSION_FLOOR: Final[float] = 0.0
CONTRACTION_THRESHOLD: Final[float] = -1.0

_WEIGHTS_PATH: Final[Path] = (
    Path(__file__).resolve().parents[3] / "config" / "weights.yaml"
)


def load_lei_weights(path: Path | None = None) -> dict[str, float]:
    """Load and validate LEI category weights from ``config/weights.yaml``.

    Raises if a category is missing or weights do not sum to ~1.0, so a
    mis-edited config fails loudly rather than silently skewing the index.
    """
    p = path or _WEIGHTS_PATH
    with p.open("r", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    weights = dict(cfg["lei_weights"])
    missing = set(CATEGORIES) - set(weights)
    if missing:
        raise ValueError(f"weights.yaml missing LEI categories: {sorted(missing)}")
    total = float(sum(weights[c] for c in CATEGORIES))
    if not np.isclose(total, 1.0, atol=1e-6):
        raise ValueError(f"LEI weights must sum to 1.0, got {total:.4f}")
    return {c: float(weights[c]) for c in CATEGORIES}


def interpret_lei(lei_value: float) -> str:
    """Map a scalar LEI to its interpretation band (Regime spec)."""
    if np.isnan(lei_value):
        return "Unknown"
    if lei_value > STRONG_EXPANSION_THRESHOLD:
        return "Strong Expansion"
    if lei_value >= EXPANSION_FLOOR:
        return "Expansion"
    if lei_value > CONTRACTION_THRESHOLD:
        return "Slowdown"
    return "Contraction"


def compute_lei(
    category_z: pd.DataFrame,
    weights: dict[str, float] | None = None,
    *,
    renormalize_on_missing: bool = True,
) -> pd.DataFrame:
    """Compute the composite LEI time series from category z-scores.

    Parameters
    ----------
    category_z:
        Date-indexed DataFrame with (a subset of) :data:`CATEGORIES` as columns,
        each a category-level z-score (already aggregated upstream from the
        constituent indicators in that category).
    weights:
        Category weights; defaults to ``config/weights.yaml``.
    renormalize_on_missing:
        If a category is absent/NaN on a given date, re-scale the remaining
        weights to sum to 1 for that date (so a missing PMI print never blanks
        the whole LEI — the spec's "never block LEI on a single input" rule).

    Returns
    -------
    pd.DataFrame
        Columns: ``lei_value`` plus the per-category contributions
        (``fin_z``..``external_z``) and ``interpretation``.
    """
    w = weights or load_lei_weights()
    cols = [c for c in CATEGORIES if c in category_z.columns]
    if not cols:
        raise ValueError(f"category_z has none of {CATEGORIES}; got {list(category_z.columns)}")

    z = category_z[cols].astype(float)
    base_w = pd.Series({c: w[c] for c in cols}, dtype=float)

    if renormalize_on_missing:
        mask = z.notna()
        eff_w = mask.mul(base_w, axis=1)
        denom = eff_w.sum(axis=1).replace(0.0, np.nan)
        contributions = z.fillna(0.0).mul(base_w, axis=1)
        lei = contributions.sum(axis=1) * (base_w.sum() / denom)
    else:
        contributions = z.mul(base_w, axis=1)
        lei = contributions.sum(axis=1)

    out = pd.DataFrame(index=category_z.index)
    out["lei_value"] = lei
    for c in CATEGORIES:
        out[_SNAPSHOT_FIELD[c]] = z[c] if c in z.columns else np.nan
    out["interpretation"] = out["lei_value"].map(interpret_lei)
    return out


@dataclass(frozen=True)
class LEIResult:
    """Scalar snapshot of the LEI on a given date (handy for the ensemble)."""

    date: date
    lei_value: float
    interpretation: str
    category_z: dict[str, float]
    fci: float | None = None


def latest_lei(category_z: pd.DataFrame, weights: dict[str, float] | None = None) -> LEIResult:
    """Return the most recent LEI as a scalar :class:`LEIResult`."""
    df = compute_lei(category_z, weights)
    last = df.dropna(subset=["lei_value"]).iloc[-1]
    idx = df.dropna(subset=["lei_value"]).index[-1]
    cat = {c: float(last[_SNAPSHOT_FIELD[c]]) for c in CATEGORIES if not pd.isna(last[_SNAPSHOT_FIELD[c]])}
    return LEIResult(
        date=_as_date(idx),
        lei_value=float(last["lei_value"]),
        interpretation=str(last["interpretation"]),
        category_z=cat,
    )


def persist_lei(
    lei_df: pd.DataFrame,
    fci: pd.Series | None = None,
    *,
    session=None,
) -> int:
    """Upsert :class:`LEISnapshot` rows from a computed LEI DataFrame.

    Imports of the DB layer are deferred so this module imports cleanly even when
    SQLAlchemy/the DB are unavailable (e.g. during the synthetic self-test).

    Returns the number of rows written.
    """
    from genie.core.db import session_scope  # deferred
    from genie.core.models import LEISnapshot  # deferred

    def _write(s) -> int:
        n = 0
        for idx, row in lei_df.dropna(subset=["lei_value"]).iterrows():
            d = _as_date(idx)
            fci_val = float(fci.loc[idx]) if fci is not None and idx in fci.index else None
            snap = s.get(LEISnapshot, d)
            if snap is None:
                snap = LEISnapshot(date=d, lei_value=float(row["lei_value"]))
                s.add(snap)
            snap.lei_value = float(row["lei_value"])
            for c in CATEGORIES:
                field = _SNAPSHOT_FIELD[c]
                val = row.get(field)
                setattr(snap, field, None if pd.isna(val) else float(val))
            snap.fci = fci_val
            n += 1
        return n

    if session is not None:
        return _write(session)
    with session_scope() as s:
        return _write(s)


def _as_date(idx: object) -> date:
    """Coerce a pandas index label to a plain ``datetime.date``."""
    ts = pd.Timestamp(idx)  # type: ignore[arg-type]
    return ts.date()


def _self_test() -> None:
    """Deterministic synthetic self-test; no DB, no live data."""
    rng = np.random.default_rng(42)
    idx = pd.date_range("2016-01-31", periods=72, freq="ME")
    cyc = np.sin(np.linspace(0, 4 * np.pi, len(idx)))
    category_z = pd.DataFrame(
        {
            "financial": cyc + rng.normal(0, 0.2, len(idx)),
            "pmi": cyc * 0.8 + rng.normal(0, 0.2, len(idx)),
            "credit": cyc * 0.6 + rng.normal(0, 0.2, len(idx)),
            "consumption": cyc * 0.5 + rng.normal(0, 0.2, len(idx)),
            "external": cyc * 0.3 + rng.normal(0, 0.2, len(idx)),
        },
        index=idx,
    )
    w = load_lei_weights()
    assert np.isclose(sum(w.values()), 1.0)

    df = compute_lei(category_z, w)
    assert {"lei_value", "fin_z", "interpretation"} <= set(df.columns)
    assert df["lei_value"].abs().max() < 5

    # Missing-category renormalization keeps LEI finite.
    holed = category_z.copy()
    holed.loc[holed.index[-1], "pmi"] = np.nan
    df2 = compute_lei(holed, w)
    assert not np.isnan(df2["lei_value"].iloc[-1])

    assert interpret_lei(1.5) == "Strong Expansion"
    assert interpret_lei(0.4) == "Expansion"
    assert interpret_lei(-0.4) == "Slowdown"
    assert interpret_lei(-1.5) == "Contraction"

    res = latest_lei(category_z, w)
    print("lei._self_test OK", {"lei": round(res.lei_value, 3), "band": res.interpretation})


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    _self_test()
