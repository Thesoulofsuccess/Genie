"""Market profiles — the market-agnostic seam for the Portfolio X-Ray.

Everything market-specific lives on a :class:`MarketProfile`: the security
classification (symbol → name/sector/industry), the regime→favoured-sector map,
the concentration caps, currency, and regulatory framing. The X-Ray and
directive engine consume a profile and never hard-code India, so a US/global
profile can be added later without touching that logic.

India (``"IN"``) is profile #1. Its caps and favoured-sector map are sourced
from ``config/weights.yaml`` (the same contract the rebalancer uses); the
classification is a curated Nifty-100-leaders table so a real retail/HNI book is
mostly covered at the sector level even though the *optimiser's* investable
universe is narrower.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from genie.portfolio.config import load_portfolio_config

# ---------------------------------------------------------------------------
# India large-cap classification: symbol -> (display name, sector, industry).
# Sector labels are canonical so they match the weights.yaml favoured-sector map
# (with the alias table below bridging "Banks"->Financials, etc.).
# ---------------------------------------------------------------------------
_IN_CLASSIFICATION: dict[str, tuple[str, str, str]] = {
    # Financials
    "HDFCBANK": ("HDFC Bank", "Financials", "Private Banks"),
    "ICICIBANK": ("ICICI Bank", "Financials", "Private Banks"),
    "AXISBANK": ("Axis Bank", "Financials", "Private Banks"),
    "KOTAKBANK": ("Kotak Mahindra Bank", "Financials", "Private Banks"),
    "INDUSINDBK": ("IndusInd Bank", "Financials", "Private Banks"),
    "SBIN": ("State Bank of India", "Financials", "Public Banks"),
    "BANKBARODA": ("Bank of Baroda", "Financials", "Public Banks"),
    "PNB": ("Punjab National Bank", "Financials", "Public Banks"),
    "BAJFINANCE": ("Bajaj Finance", "Financials", "NBFC"),
    "BAJAJFINSV": ("Bajaj Finserv", "Financials", "NBFC"),
    "SBILIFE": ("SBI Life", "Financials", "Insurance"),
    "HDFCLIFE": ("HDFC Life", "Financials", "Insurance"),
    "ICICIGI": ("ICICI Lombard", "Financials", "Insurance"),
    "SHRIRAMFIN": ("Shriram Finance", "Financials", "NBFC"),
    "CHOLAFIN": ("Cholamandalam", "Financials", "NBFC"),
    # IT
    "TCS": ("Tata Consultancy", "IT", "IT Services"),
    "INFY": ("Infosys", "IT", "IT Services"),
    "WIPRO": ("Wipro", "IT", "IT Services"),
    "HCLTECH": ("HCL Technologies", "IT", "IT Services"),
    "TECHM": ("Tech Mahindra", "IT", "IT Services"),
    "LTIM": ("LTIMindtree", "IT", "IT Services"),
    "PERSISTENT": ("Persistent Systems", "IT", "IT Services"),
    "COFORGE": ("Coforge", "IT", "IT Services"),
    # Auto
    "MARUTI": ("Maruti Suzuki", "Auto", "Auto OEM"),
    "TATAMOTORS": ("Tata Motors", "Auto", "Auto OEM"),
    "M&M": ("Mahindra & Mahindra", "Auto", "Auto OEM"),
    "EICHERMOT": ("Eicher Motors", "Auto", "Auto OEM"),
    "BAJAJ-AUTO": ("Bajaj Auto", "Auto", "Two-Wheelers"),
    "HEROMOTOCO": ("Hero MotoCorp", "Auto", "Two-Wheelers"),
    "TVSMOTOR": ("TVS Motor", "Auto", "Two-Wheelers"),
    "BOSCHLTD": ("Bosch", "Auto", "Auto Ancillary"),
    # FMCG / Consumer
    "HINDUNILVR": ("Hindustan Unilever", "FMCG", "Household"),
    "ITC": ("ITC", "FMCG", "Tobacco & Foods"),
    "NESTLEIND": ("Nestle India", "FMCG", "Packaged Foods"),
    "BRITANNIA": ("Britannia", "FMCG", "Packaged Foods"),
    "DABUR": ("Dabur", "FMCG", "Household"),
    "TATACONSUM": ("Tata Consumer", "FMCG", "Packaged Foods"),
    "GODREJCP": ("Godrej Consumer", "FMCG", "Household"),
    "VARBEV": ("Varun Beverages", "FMCG", "Beverages"),
    "TITAN": ("Titan", "Consumer", "Retail"),
    "TRENT": ("Trent", "Consumer", "Retail"),
    "DMART": ("Avenue Supermarts", "Consumer", "Retail"),
    "ASIANPAINT": ("Asian Paints", "Consumer", "Paints"),
    "BERGEPAINT": ("Berger Paints", "Consumer", "Paints"),
    # Pharma / Healthcare
    "SUNPHARMA": ("Sun Pharma", "Pharma", "Pharma"),
    "CIPLA": ("Cipla", "Pharma", "Pharma"),
    "DRREDDY": ("Dr Reddy's", "Pharma", "Pharma"),
    "DIVISLAB": ("Divi's Labs", "Pharma", "Pharma"),
    "APOLLOHOSP": ("Apollo Hospitals", "Pharma", "Healthcare"),
    "LUPIN": ("Lupin", "Pharma", "Pharma"),
    "AUROPHARMA": ("Aurobindo Pharma", "Pharma", "Pharma"),
    # Metals & Materials
    "TATASTEEL": ("Tata Steel", "Metals", "Steel"),
    "JSWSTEEL": ("JSW Steel", "Metals", "Steel"),
    "HINDALCO": ("Hindalco", "Metals", "Aluminium"),
    "VEDL": ("Vedanta", "Metals", "Diversified Metals"),
    "COALINDIA": ("Coal India", "Metals", "Mining"),
    "JINDALSTEL": ("Jindal Steel", "Metals", "Steel"),
    "ULTRACEMCO": ("UltraTech Cement", "Materials", "Cement"),
    "GRASIM": ("Grasim", "Materials", "Cement"),
    "SHREECEM": ("Shree Cement", "Materials", "Cement"),
    "AMBUJACEM": ("Ambuja Cement", "Materials", "Cement"),
    # Energy / Utilities
    "RELIANCE": ("Reliance Industries", "Energy", "Refining"),
    "ONGC": ("ONGC", "Energy", "Oil & Gas"),
    "BPCL": ("BPCL", "Energy", "Oil & Gas"),
    "IOC": ("Indian Oil", "Energy", "Oil & Gas"),
    "GAIL": ("GAIL", "Energy", "Gas"),
    "NTPC": ("NTPC", "Utilities", "Power"),
    "POWERGRID": ("Power Grid", "Utilities", "Power"),
    "TATAPOWER": ("Tata Power", "Utilities", "Power"),
    "ADANIGREEN": ("Adani Green", "Utilities", "Renewables"),
    # Industrials / Infra
    "LT": ("Larsen & Toubro", "Industrials", "Capital Goods"),
    "SIEMENS": ("Siemens", "Industrials", "Capital Goods"),
    "ABB": ("ABB India", "Industrials", "Capital Goods"),
    "BEL": ("Bharat Electronics", "Industrials", "Defence"),
    "HAL": ("Hindustan Aeronautics", "Industrials", "Defence"),
    "ADANIPORTS": ("Adani Ports", "Industrials", "Infrastructure"),
    "ADANIENT": ("Adani Enterprises", "Industrials", "Conglomerate"),
    # Realty / Telecom / Chemicals
    "DLF": ("DLF", "Realty", "Realty"),
    "GODREJPROP": ("Godrej Properties", "Realty", "Realty"),
    "OBEROIRLTY": ("Oberoi Realty", "Realty", "Realty"),
    "BHARTIARTL": ("Bharti Airtel", "Telecom", "Telecom"),
    "PIDILITIND": ("Pidilite", "Materials", "Chemicals"),
    "SRF": ("SRF", "Materials", "Chemicals"),
    "UPL": ("UPL", "Materials", "Agrochem"),
}

# Favoured-list token -> canonical sectors it should match.
_IN_FAVOURED_ALIASES: dict[str, set[str]] = {
    "Banks": {"Financials"},
    "Capital Goods": {"Industrials"},
    "Industrials": {"Industrials"},
    "Metals": {"Metals", "Materials"},
    "Energy": {"Energy"},
    "IT": {"IT"},
    "FMCG": {"FMCG", "Consumer"},
    "Pharma": {"Pharma"},
    "Utilities": {"Utilities"},
    "Realty": {"Realty"},
    "Auto": {"Auto"},
    "Midcaps": set(),  # size bucket, not a sector — no direct match
}


@dataclass(frozen=True, slots=True)
class MarketProfile:
    """Everything market-specific the X-Ray needs, behind one seam."""

    key: str
    name: str
    currency: str
    benchmark: str
    classification: dict[str, tuple[str, str, str]]
    favoured_by_regime: dict[str, list[str]]
    favoured_aliases: dict[str, set[str]]
    max_stock_weight: float
    max_industry_weight: float
    max_sector_weight: float
    min_holdings: int
    max_holdings: int
    regulatory_note: str
    symbol_suffix: str = ""  # e.g. ".NS" for yfinance India tickers
    _sector_index: dict[str, str] = field(default_factory=dict)

    # ---- lookups ----
    def known(self, symbol: str) -> bool:
        return self.normalise(symbol) in self.classification

    def normalise(self, symbol: str) -> str:
        """Uppercase, strip, and drop a trailing exchange suffix (.NS/.BO)."""
        s = (symbol or "").strip().upper()
        for suf in (".NS", ".BO", ".NSE", ".BSE"):
            if s.endswith(suf):
                s = s[: -len(suf)]
        return s

    def name_of(self, symbol: str) -> str:
        rec = self.classification.get(self.normalise(symbol))
        return rec[0] if rec else self.normalise(symbol)

    def sector_of(self, symbol: str) -> str | None:
        rec = self.classification.get(self.normalise(symbol))
        return rec[1] if rec else None

    def industry_of(self, symbol: str) -> str | None:
        rec = self.classification.get(self.normalise(symbol))
        return rec[2] if rec else None

    def favoured_sectors(self, regime: str) -> list[str]:
        for name, sectors in self.favoured_by_regime.items():
            if name.lower() == (regime or "").lower():
                return list(sectors)
        return []

    def favoured_sector_set(self, regime: str) -> set[str]:
        """Canonical sectors favoured in ``regime`` (aliases resolved)."""
        out: set[str] = set()
        for tok in self.favoured_sectors(regime):
            out |= self.favoured_aliases.get(tok, {tok})
        return out


def _india_profile() -> MarketProfile:
    cfg = load_portfolio_config()
    c = cfg.constraints
    return MarketProfile(
        key="IN",
        name="India",
        currency="₹",
        benchmark="NIFTY 50",
        classification=_IN_CLASSIFICATION,
        favoured_by_regime=cfg.sector_rotation,
        favoured_aliases=_IN_FAVOURED_ALIASES,
        max_stock_weight=c.max_stock_weight,
        max_industry_weight=c.max_industry_weight,
        max_sector_weight=c.max_sector_weight,
        min_holdings=c.min_holdings,
        max_holdings=c.max_holdings,
        regulatory_note=(
            "Decision-support & education under SEBI norms — not investment advice. "
            "Directives are scenarios, not instructions to trade."
        ),
        symbol_suffix=".NS",
    )


_PROFILES = {"IN": _india_profile}


def get_profile(key: str = "IN") -> MarketProfile:
    """Return a market profile by key (``"IN"`` today; US/global later)."""
    factory = _PROFILES.get(key.upper())
    if factory is None:
        raise KeyError(f"unknown market profile: {key!r} (have {list(_PROFILES)})")
    return factory()
