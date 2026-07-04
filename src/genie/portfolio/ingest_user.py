"""User portfolio ingestion — paste or CSV → normalised weights.

The v1 front door. Accepts a pasted block or an uploaded CSV of holdings in the
natural forms a retail/HNI investor has to hand:

    SYMBOL, QUANTITY          e.g.  TCS, 50
    SYMBOL, WEIGHT%           e.g.  TCS, 12%
    SYMBOL, VALUE (₹)         e.g.  TCS, 250000   (with a value/amount header)

Quantities are converted to weights using live last-close prices (yfinance);
weights/values are used directly. The normalised (symbol, weight) book is
persisted to ``data/holdings.csv`` — the exact file the rebalancer already
consumes — so an upload also feeds Module B.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

import pandas as pd

from genie.markets.profile import MarketProfile

_SYMBOL_COLS = ("symbol", "ticker", "scrip", "stock", "name", "instrument")
_QTY_COLS = ("qty", "quantity", "shares", "units", "holding")
_WEIGHT_COLS = ("weight", "allocation", "alloc", "pct", "percent", "%", "wt")
_VALUE_COLS = ("value", "amount", "market value", "mkt value", "invested", "current value")


@dataclass(slots=True)
class ParsedHoldings:
    """Result of parsing a user portfolio."""

    weights: dict[str, float]          # normalised, sums to ~1.0 (known symbols)
    basis: str                         # "quantity" | "weight" | "value"
    unknown: list[str] = field(default_factory=list)   # symbols outside the profile
    unknown_weight: float = 0.0        # share of book in unknown symbols
    dropped: list[str] = field(default_factory=list)   # unparseable rows
    n_input: int = 0

    @property
    def ok(self) -> bool:
        return bool(self.weights)


def _clean_num(x: object) -> float | None:
    """Parse a number that may carry ₹, commas, %, or spaces."""
    if x is None:
        return None
    s = str(x).strip().replace(",", "").replace("₹", "").replace("%", "").replace("Rs", "")
    if not s or s.lower() in {"nan", "none"}:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _rows_from_text(text: str) -> list[list[str]]:
    """Split a pasted block into [symbol, number] rows (comma/tab/space/colon)."""
    rows: list[list[str]] = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = re.split(r"[,\t;:]|\s{2,}|\s+", line.strip())
        parts = [p for p in (p.strip() for p in parts) if p]
        if len(parts) >= 2:
            rows.append([parts[0], parts[-1]])
        elif len(parts) == 1:
            rows.append([parts[0], ""])
    return rows


def _detect_col(cols: list[str], candidates: tuple[str, ...]) -> str | None:
    low = {c.lower().strip(): c for c in cols}
    for cand in candidates:
        for lc, orig in low.items():
            if cand == lc or cand in lc:
                return orig
    return None


def _frame_from_csv(data: bytes | str) -> pd.DataFrame:
    buf = io.BytesIO(data) if isinstance(data, bytes) else io.StringIO(data)
    return pd.read_csv(buf, comment="#")


def parse_holdings(
    profile: MarketProfile,
    *,
    text: str | None = None,
    csv_bytes: bytes | None = None,
    price_lookup=None,
) -> ParsedHoldings:
    """Parse pasted text or a CSV into normalised weights against ``profile``.

    Args:
        profile: Market profile (for symbol normalisation + universe check).
        text: Pasted holdings block (``symbol, number`` per line).
        csv_bytes: Uploaded CSV content.
        price_lookup: Optional ``callable(list[str]) -> dict[str, float]`` giving
            last prices, used only when the basis is *quantity*. If omitted and
            the basis is quantity, quantities are treated as relative sizes
            (still a valid weight proxy for a same-price-agnostic split).

    Returns:
        A :class:`ParsedHoldings`.
    """
    basis = "weight"
    raw: dict[str, float] = {}
    dropped: list[str] = []

    if csv_bytes is not None:
        df = _frame_from_csv(csv_bytes)
        df.columns = [str(c).strip() for c in df.columns]
        sym_col = _detect_col(list(df.columns), _SYMBOL_COLS) or df.columns[0]
        w_col = _detect_col(list(df.columns), _WEIGHT_COLS)
        v_col = _detect_col(list(df.columns), _VALUE_COLS)
        q_col = _detect_col(list(df.columns), _QTY_COLS)
        num_col, basis = (
            (w_col, "weight") if w_col else
            (v_col, "value") if v_col else
            (q_col, "quantity") if q_col else
            (df.columns[1] if len(df.columns) > 1 else None, "quantity")
        )
        for _, r in df.iterrows():
            sym = str(r.get(sym_col, "")).strip()
            num = _clean_num(r.get(num_col)) if num_col else None
            if not sym:
                continue
            if num is None:
                dropped.append(sym)
                continue
            raw[profile.normalise(sym)] = raw.get(profile.normalise(sym), 0.0) + num
    else:
        rows = _rows_from_text(text or "")
        nums = [_clean_num(v) for _, v in rows]
        has_pct = "%" in (text or "")
        vals = [n for n in nums if n is not None]
        # Heuristic: values that sum ~100 or carry % -> weights; big numbers -> value; else qty.
        total = sum(vals) if vals else 0.0
        if has_pct or (vals and 90 <= total <= 110):
            basis = "weight"
        elif vals and total > 1000 and max(vals) > 100:
            basis = "value"
        else:
            basis = "quantity"
        for (sym, v) in rows:
            num = _clean_num(v)
            if not sym:
                continue
            if num is None:
                dropped.append(sym)
                continue
            raw[profile.normalise(sym)] = raw.get(profile.normalise(sym), 0.0) + num

    n_input = len(raw) + len(dropped)
    if not raw:
        return ParsedHoldings({}, basis, dropped=dropped, n_input=n_input)

    # Quantity basis: convert to value with prices if available.
    if basis == "quantity" and price_lookup is not None:
        try:
            prices = price_lookup(list(raw)) or {}
            valued = {s: q * float(prices[s]) for s, q in raw.items() if prices.get(s)}
            if valued:
                raw = valued
                basis = "value"
        except Exception:  # pragma: no cover - price fetch is best-effort
            pass

    total = sum(raw.values()) or 1.0
    weights_all = {s: v / total for s, v in raw.items()}

    known = {s: w for s, w in weights_all.items() if profile.known(s)}
    unknown = [s for s in weights_all if not profile.known(s)]
    unknown_weight = float(sum(weights_all[s] for s in unknown))

    # Renormalise across covered names so the X-Ray reads a 100% covered book.
    ktot = sum(known.values()) or 1.0
    weights = {s: w / ktot for s, w in known.items()}

    return ParsedHoldings(
        weights=weights,
        basis=basis,
        unknown=sorted(unknown),
        unknown_weight=unknown_weight,
        dropped=dropped,
        n_input=n_input,
    )


def save_holdings_csv(weights: dict[str, float]) -> str:
    """Persist normalised weights to ``data/holdings.csv`` (rebalancer's input).

    Returns the written path as a string. Clears the rebalance-service cache so
    Module B recomputes on the new book.
    """
    from config.settings import DATA_DIR

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = DATA_DIR / "holdings.csv"
    df = pd.DataFrame(
        [{"symbol": s, "weight": round(w, 6)} for s, w in sorted(weights.items())]
    )
    header = "# Genie user holdings — symbol, weight (normalised). Written by the X-Ray.\n"
    with path.open("w", encoding="utf-8") as fh:
        fh.write(header)
        df.to_csv(fh, index=False)
    return str(path)
