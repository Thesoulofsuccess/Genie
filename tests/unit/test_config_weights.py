"""Contract tests for ``config/weights.yaml``.

These guard the frozen numbers every downstream agent compiles against:
LEI category weights, optimizer lambdas, portfolio constraints, correlation
gates, and the regime->sector rotation map. PyYAML is a hard dependency and is
already present, so these run immediately (no skip).
"""
from __future__ import annotations

import math

import pytest

pytestmark = pytest.mark.contract

FOUR_REGIMES = {"Expansion", "Slowdown", "Contraction", "Recovery"}


def test_lei_weights_sum_to_one(weights_yaml):
    w = weights_yaml["lei_weights"]
    total = sum(w.values())
    assert math.isclose(total, 1.0, abs_tol=1e-9), f"LEI weights must sum to 1.0, got {total}"


def test_lei_weights_match_spec(weights_yaml):
    """FR-A2: Fin 35 / PMI 25 / Credit 20 / Consumption 10 / External 10."""
    w = weights_yaml["lei_weights"]
    assert w == {
        "financial": 0.35,
        "pmi": 0.25,
        "credit": 0.20,
        "consumption": 0.10,
        "external": 0.10,
    }


def test_lei_weights_all_non_negative(weights_yaml):
    assert all(v >= 0 for v in weights_yaml["lei_weights"].values())


def test_constraints_are_sane(weights_yaml):
    c = weights_yaml["constraints"]
    # Spec: stock<=10%, industry<=25%, sector<=35%, cash 0-20%, holdings 10-30.
    assert math.isclose(c["max_stock_weight"], 0.10)
    assert math.isclose(c["max_industry_weight"], 0.25)
    assert math.isclose(c["max_sector_weight"], 0.35)
    assert math.isclose(c["cash_min"], 0.00)
    assert math.isclose(c["cash_max"], 0.20)
    assert c["min_holdings"] == 10
    assert c["max_holdings"] == 30


def test_constraint_ordering_is_consistent(weights_yaml):
    """Stock cap < industry cap < sector cap, cash band valid, holdings band valid."""
    c = weights_yaml["constraints"]
    assert c["max_stock_weight"] < c["max_industry_weight"] < c["max_sector_weight"]
    assert 0.0 <= c["cash_min"] <= c["cash_max"] <= 1.0
    assert 0 < c["min_holdings"] < c["max_holdings"]


def test_constraints_are_feasible(weights_yaml):
    """A portfolio of min_holdings stocks at max_stock_weight must be able to
    reach >= (1 - cash_max) total weight, else the optimizer is infeasible.
    """
    c = weights_yaml["constraints"]
    max_investable = c["max_holdings"] * c["max_stock_weight"]
    required = 1.0 - c["cash_max"]
    assert max_investable >= required, (
        f"max_holdings*max_stock_weight={max_investable} < required investable "
        f"{required}: constraints are jointly infeasible"
    )
    # And min_holdings at the stock cap must not be forced to exceed 100%.
    assert c["min_holdings"] * c["max_stock_weight"] <= 1.0


def test_lambdas_present_and_non_negative(weights_yaml):
    lam = weights_yaml["lambdas"]
    for key in ("variance", "turnover", "concentration"):
        assert key in lam, f"missing lambda: {key}"
        assert lam[key] >= 0, f"lambda {key} must be non-negative"


def test_correlation_gates(weights_yaml):
    corr = weights_yaml["correlation"]
    assert math.isclose(corr["inter_industry_max"], 0.70)
    assert math.isclose(corr["intra_industry_min"], 0.60)
    # Intra (cohesion) threshold must sit below inter (separation) ceiling,
    # otherwise the two gates contradict each other.
    assert corr["intra_industry_min"] < corr["inter_industry_max"]


def test_sector_rotation_covers_all_regimes(weights_yaml):
    rot = weights_yaml["sector_rotation"]
    assert set(rot.keys()) == FOUR_REGIMES, "rotation map must define all 4 regimes"
    for regime, sectors in rot.items():
        assert isinstance(sectors, list) and sectors, f"{regime} has no favoured sectors"
