"""Market-agnostic seam.

A :class:`~genie.markets.profile.MarketProfile` bundles everything that is
*market-specific* — the investable universe/classification, the regime→favoured
sector map, the concentration caps, currency and regulatory framing — behind one
object. The Portfolio X-Ray and directive logic sit *above* this seam, so adding
a second market (US/global) later is a new profile, not a rewrite.
"""
from genie.markets.profile import MarketProfile, get_profile

__all__ = ["MarketProfile", "get_profile"]
