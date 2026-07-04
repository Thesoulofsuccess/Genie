"""The A -> B regime contract (ERD.md sec.4).

Module B never imports Module A. The regime arrives as a plain mapping::

    {"date": ISO-8601 str, "regime": str, "confidence": 0-100}

:class:`RegimeInput` normalizes that mapping (or an equivalent dataclass /
object) into a validated value object the rest of Module B consumes.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Mapping

#: The four regimes recognised by the platform (BRD.md sec.3, prompt Inputs).
VALID_REGIMES: tuple[str, ...] = ("Recovery", "Expansion", "Slowdown", "Contraction")

_CONFIDENCE_MIN = 0.0
_CONFIDENCE_MAX = 100.0


def _canonical_regime(value: str) -> str:
    """Return the canonical capitalisation of ``value`` or raise ``ValueError``."""
    for regime in VALID_REGIMES:
        if regime.lower() == value.strip().lower():
            return regime
    raise ValueError(f"unknown regime {value!r}; expected one of {VALID_REGIMES}")


def _parse_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        # date.fromisoformat handles "YYYY-MM-DD"; fall back for full timestamps.
        try:
            return date.fromisoformat(value)
        except ValueError:
            return datetime.fromisoformat(value).date()
    raise TypeError(f"cannot parse date from {value!r} ({type(value).__name__})")


@dataclass(frozen=True, slots=True)
class RegimeInput:
    """Validated regime signal handed from Module A to Module B.

    Attributes:
        regime: One of :data:`VALID_REGIMES` (canonical capitalisation).
        confidence: Confidence score in ``[0, 100]``.
        as_of: The date the regime was assessed (defaults to today if absent).
    """

    regime: str
    confidence: float
    as_of: date

    def __post_init__(self) -> None:
        if self.regime not in VALID_REGIMES:
            raise ValueError(f"regime must be one of {VALID_REGIMES}, got {self.regime!r}")
        if not (_CONFIDENCE_MIN <= self.confidence <= _CONFIDENCE_MAX):
            raise ValueError(
                f"confidence must be in [{_CONFIDENCE_MIN}, {_CONFIDENCE_MAX}], "
                f"got {self.confidence}"
            )

    @property
    def confidence_fraction(self) -> float:
        """Confidence expressed in ``[0, 1]`` for blending into scores."""
        return self.confidence / _CONFIDENCE_MAX

    @classmethod
    def from_contract(cls, payload: Mapping[str, Any] | "RegimeInput") -> "RegimeInput":
        """Build from the ERD A->B contract mapping (or pass-through an instance).

        Args:
            payload: Either an existing :class:`RegimeInput`, or a mapping with
                keys ``regime`` (required), ``confidence`` (optional, default
                ``100``) and ``date`` (optional, default today).

        Returns:
            A validated :class:`RegimeInput`.
        """
        if isinstance(payload, RegimeInput):
            return payload
        if "regime" not in payload:
            raise KeyError("regime contract missing required key 'regime'")
        regime = _canonical_regime(str(payload["regime"]))
        confidence = float(payload.get("confidence", _CONFIDENCE_MAX))
        raw_date = payload.get("date")
        as_of = _parse_date(raw_date) if raw_date is not None else date.today()
        return cls(regime=regime, confidence=confidence, as_of=as_of)


def _self_test() -> None:
    a = RegimeInput.from_contract({"date": "2026-06-27", "regime": "expansion", "confidence": 82})
    assert a.regime == "Expansion"
    assert a.confidence == 82.0
    assert abs(a.confidence_fraction - 0.82) < 1e-9
    assert a.as_of == date(2026, 6, 27)
    # Defaults when keys absent.
    b = RegimeInput.from_contract({"regime": "Recovery"})
    assert b.confidence == 100.0 and b.as_of == date.today()
    # Pass-through.
    assert RegimeInput.from_contract(a) is a
    for bad in [{"regime": "Boom"}, {"regime": "Expansion", "confidence": 150}]:
        try:
            RegimeInput.from_contract(bad)
        except (ValueError, KeyError):
            pass
        else:  # pragma: no cover
            raise AssertionError(f"expected rejection for {bad}")
    print("regime._self_test OK:", a)


if __name__ == "__main__":
    _self_test()
