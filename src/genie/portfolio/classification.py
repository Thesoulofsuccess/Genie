"""Step 2 - Industry / sector classification (prompt Step 2, FR-B3).

Maps each security to an industry and parent sector using NSE / GICS / Nifty
taxonomies. The hierarchy mirrors ``core.models`` (``Security -> Industry ->
Sector``) so the in-memory map can be persisted or hydrated from the DB without
shape changes.

This module is data-source agnostic: callers supply the symbol->classification
mapping (from the data layer or seed CSVs), keeping it unit-testable.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True, slots=True)
class SecurityClassification:
    """One security's place in the industry/sector hierarchy.

    Attributes:
        symbol: NSE trading symbol (unique, matches ``Security.symbol``).
        industry: Industry name (matches ``Industry.name``).
        sector: Parent sector name (matches ``Sector.name``).
        gics_code: Optional GICS sub-industry code.
        nse_code: Optional NSE industry code.
    """

    symbol: str
    industry: str
    sector: str
    gics_code: str | None = None
    nse_code: str | None = None


# Required columns for a classification frame.
_REQUIRED_COLS = ("symbol", "industry", "sector")
_OPTIONAL_COLS = ("gics_code", "nse_code")


class ClassificationMap:
    """In-memory security -> industry -> sector lookup.

    Built from a tidy frame with columns ``[symbol, industry, sector,
    (gics_code), (nse_code)]``. Provides the grouping helpers the rotation,
    correlation, ranking and optimizer stages rely on.
    """

    def __init__(self, classifications: list[SecurityClassification]) -> None:
        self._by_symbol: dict[str, SecurityClassification] = {
            c.symbol: c for c in classifications
        }
        self._industry_to_sector: dict[str, str] = {
            c.industry: c.sector for c in classifications
        }

    # ---- constructors ----
    @classmethod
    def from_frame(cls, frame: pd.DataFrame) -> "ClassificationMap":
        """Build from a tidy DataFrame.

        Args:
            frame: Columns must include ``symbol, industry, sector``;
                ``gics_code`` and ``nse_code`` are optional.

        Raises:
            ValueError: If required columns are missing.
        """
        missing = [c for c in _REQUIRED_COLS if c not in frame.columns]
        if missing:
            raise ValueError(f"classification frame missing columns: {missing}")
        records: list[SecurityClassification] = []
        for row in frame.itertuples(index=False):
            data = row._asdict()
            records.append(
                SecurityClassification(
                    symbol=str(data["symbol"]),
                    industry=str(data["industry"]),
                    sector=str(data["sector"]),
                    gics_code=_opt_str(data.get("gics_code")),
                    nse_code=_opt_str(data.get("nse_code")),
                )
            )
        return cls(records)

    # ---- lookups ----
    @property
    def symbols(self) -> list[str]:
        """All classified symbols, sorted for determinism."""
        return sorted(self._by_symbol)

    def get(self, symbol: str) -> SecurityClassification | None:
        """Classification for ``symbol`` or ``None`` if unknown."""
        return self._by_symbol.get(symbol)

    def industry_of(self, symbol: str) -> str | None:
        """Industry name for ``symbol`` (``None`` if unknown)."""
        rec = self._by_symbol.get(symbol)
        return rec.industry if rec else None

    def sector_of(self, symbol: str) -> str | None:
        """Sector name for ``symbol`` (``None`` if unknown)."""
        rec = self._by_symbol.get(symbol)
        return rec.sector if rec else None

    def sector_for_industry(self, industry: str) -> str | None:
        """Parent sector for an ``industry`` (``None`` if unknown)."""
        return self._industry_to_sector.get(industry)

    def symbols_in_industry(self, industry: str) -> list[str]:
        """Symbols belonging to ``industry`` (sorted)."""
        return sorted(s for s, c in self._by_symbol.items() if c.industry == industry)

    def symbols_in_sector(self, sector: str) -> list[str]:
        """Symbols belonging to ``sector`` (sorted)."""
        return sorted(s for s, c in self._by_symbol.items() if c.sector == sector)

    def industries_in_sector(self, sector: str) -> list[str]:
        """Industries under ``sector`` (sorted, de-duplicated)."""
        return sorted(
            {ind for ind, sec in self._industry_to_sector.items() if sec == sector}
        )

    def group_symbols_by_industry(self, symbols: list[str] | None = None) -> dict[str, list[str]]:
        """Map industry -> contained symbols (restricted to ``symbols`` if given)."""
        pool = self.symbols if symbols is None else symbols
        out: dict[str, list[str]] = {}
        for sym in pool:
            ind = self.industry_of(sym)
            if ind is not None:
                out.setdefault(ind, []).append(sym)
        return {k: sorted(v) for k, v in out.items()}

    def to_frame(self) -> pd.DataFrame:
        """Return the classification as a tidy DataFrame (round-trips ``from_frame``)."""
        return pd.DataFrame(
            [
                {
                    "symbol": c.symbol,
                    "industry": c.industry,
                    "sector": c.sector,
                    "gics_code": c.gics_code,
                    "nse_code": c.nse_code,
                }
                for c in self._by_symbol.values()
            ]
        )


def _opt_str(value: object) -> str | None:
    """Coerce to ``str`` unless null/NaN."""
    if value is None:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    text = str(value).strip()
    return text or None


def synthetic_classification(n_sectors: int = 4, industries_per_sector: int = 2,
                             stocks_per_industry: int = 5) -> ClassificationMap:
    """Deterministic synthetic universe for self-tests / offline runs."""
    rows: list[dict[str, str]] = []
    for s in range(n_sectors):
        sector = f"Sector{s}"
        for i in range(industries_per_sector):
            industry = f"Ind_{s}_{i}"
            for k in range(stocks_per_industry):
                rows.append(
                    {
                        "symbol": f"S{s}{i}{k:02d}",
                        "industry": industry,
                        "sector": sector,
                        "gics_code": f"{s}{i}0000",
                        "nse_code": f"NSE{s}{i}",
                    }
                )
    return ClassificationMap.from_frame(pd.DataFrame(rows))


def _self_test() -> None:
    cmap = synthetic_classification()
    assert len(cmap.symbols) == 4 * 2 * 5
    assert cmap.sector_of("S0000") == "Sector0"
    assert cmap.industry_of("S0000") == "Ind_0_0"
    assert cmap.sector_for_industry("Ind_0_0") == "Sector0"
    assert set(cmap.industries_in_sector("Sector0")) == {"Ind_0_0", "Ind_0_1"}
    assert len(cmap.symbols_in_industry("Ind_0_0")) == 5
    grouped = cmap.group_symbols_by_industry()
    assert all(len(v) == 5 for v in grouped.values())
    # round trip
    again = ClassificationMap.from_frame(cmap.to_frame())
    assert again.symbols == cmap.symbols
    print("classification._self_test OK:", len(cmap.symbols), "symbols")


if __name__ == "__main__":
    _self_test()
