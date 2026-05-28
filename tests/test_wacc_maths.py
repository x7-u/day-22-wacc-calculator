"""Day 22. WACC maths tests."""
from __future__ import annotations

import math
import pytest

from wacc_maths import (
    SECTOR_BETA_RANGES, compute, sensitivity_table,
)
from wacc_schema import WaccInput


def _inp(**overrides) -> WaccInput:
    base = dict(
        company_name="Test plc", ticker="TST",
        sector="industrials", base_currency="GBP",
        risk_free_rate=0.045, beta=1.10,
        equity_risk_premium=0.055,
        pre_tax_cost_of_debt=0.06, tax_rate=0.25,
        market_value_equity=1_000_000_000,
        market_value_debt=400_000_000,
    )
    base.update(overrides)
    return WaccInput(**base)


def test_capm_textbook():
    # Ke = Rf + Beta * ERP = 0.045 + 1.10 * 0.055 = 0.1055
    res = compute(_inp())
    assert math.isclose(res.cost_of_equity, 0.1055, abs_tol=1e-9)


def test_after_tax_kd():
    # 0.06 * (1 - 0.25) = 0.045
    res = compute(_inp())
    assert math.isclose(res.after_tax_cost_of_debt, 0.045, abs_tol=1e-9)


def test_weights_sum_to_one():
    res = compute(_inp())
    assert math.isclose(res.weight_equity + res.weight_debt, 1.0, abs_tol=1e-9)


def test_wacc_textbook():
    # We=0.714, Wd=0.286
    # WACC = 0.714 * 0.1055 + 0.286 * 0.045 = 0.07535 + 0.01286 = 0.08821
    res = compute(_inp())
    expected = (1e9 / 1.4e9) * 0.1055 + (4e8 / 1.4e9) * 0.045
    assert math.isclose(res.wacc, expected, rel_tol=1e-6)


def test_beta_in_sector_range_when_industrials_at_1_0():
    res = compute(_inp(beta=1.0))
    assert res.beta_in_sector_range is True


def test_beta_out_of_sector_range_when_extreme():
    res = compute(_inp(beta=3.5))
    assert res.beta_in_sector_range is False
    assert any("beta" in w.lower() for w in res.warnings)


def test_extreme_leverage_warning():
    res = compute(_inp(
        market_value_equity=100_000_000,
        market_value_debt=900_000_000,
    ))
    assert res.leverage_extreme is True
    assert any("leverage" in w.lower() for w in res.warnings)


def test_no_debt_warning():
    res = compute(_inp(market_value_debt=0))
    assert res.weight_debt == 0
    assert any("no debt" in w.lower() for w in res.warnings)


def test_erp_low_warning():
    res = compute(_inp(equity_risk_premium=0.025))
    assert any("equity risk premium" in w.lower() for w in res.warnings)


def test_erp_high_warning():
    res = compute(_inp(equity_risk_premium=0.10))
    assert any("equity risk premium" in w.lower() for w in res.warnings)


def test_sector_beta_ranges_complete():
    """Every sector in the enum has a beta range."""
    from wacc_schema import SECTORS
    for s in SECTORS:
        assert s in SECTOR_BETA_RANGES


def test_steps_include_total():
    res = compute(_inp())
    assert any(s.kind == "total" and s.label == "WACC" for s in res.steps)


def test_sensitivity_table_centre_matches_wacc():
    inp = _inp()
    sens = sensitivity_table(inp)
    centre_i = len(sens["levers"]) // 2
    centre_j = len(sens["betas"]) // 2
    res = compute(inp)
    # The centre cell uses the inp.beta and current leverage; should
    # match WACC to within rounding tolerance.
    assert math.isclose(sens["wacc"][centre_i][centre_j], res.wacc,
                          rel_tol=1e-6)


def test_to_dict_round_trip():
    res = compute(_inp())
    d = res.to_dict()
    assert d["wacc"] == res.wacc
    assert len(d["steps"]) >= 10
