"""Day 22. WACC schema tests."""
from __future__ import annotations

import pytest

from wacc_schema import SECTORS, WaccInput, WaccInputError, parse_inputs


def _good():
    return {
        "company_name": "Test plc", "ticker": "TST",
        "sector": "industrials", "base_currency": "GBP",
        "risk_free_rate": 0.045, "beta": 1.10,
        "equity_risk_premium": 0.055,
        "pre_tax_cost_of_debt": 0.06, "tax_rate": 0.25,
        "market_value_equity": 1_000_000_000,
        "market_value_debt": 400_000_000,
    }


def test_happy_path():
    inp = parse_inputs(_good())
    assert isinstance(inp, WaccInput)
    assert inp.beta == 1.10


def test_sector_enum_enforced():
    raw = _good(); raw["sector"] = "agritech"
    with pytest.raises(WaccInputError, match="sector"):
        parse_inputs(raw)


def test_base_currency_enforced():
    raw = _good(); raw["base_currency"] = "INR"
    with pytest.raises(WaccInputError, match="currency"):
        parse_inputs(raw)


def test_rf_range():
    raw = _good(); raw["risk_free_rate"] = 0.30
    with pytest.raises(WaccInputError, match="risk_free_rate"):
        parse_inputs(raw)


def test_beta_range():
    raw = _good(); raw["beta"] = 10
    with pytest.raises(WaccInputError, match="beta"):
        parse_inputs(raw)


def test_erp_range():
    raw = _good(); raw["equity_risk_premium"] = 0.30
    with pytest.raises(WaccInputError, match="equity_risk_premium"):
        parse_inputs(raw)


def test_tax_rate_range():
    raw = _good(); raw["tax_rate"] = 0.80
    with pytest.raises(WaccInputError, match="tax_rate"):
        parse_inputs(raw)


def test_both_zero_capital_rejected():
    raw = _good(); raw["market_value_equity"] = 0
    raw["market_value_debt"] = 0
    with pytest.raises(WaccInputError, match="must be > 0"):
        parse_inputs(raw)


def test_negative_capital_rejected():
    raw = _good(); raw["market_value_debt"] = -100
    with pytest.raises(WaccInputError, match=">= 0"):
        parse_inputs(raw)


def test_sectors_constant_complete():
    assert "technology" in SECTORS
    assert "utilities" in SECTORS
    assert "industrials" in SECTORS


def test_ticker_uppercased():
    raw = _good(); raw["ticker"] = "lmnc"
    inp = parse_inputs(raw)
    assert inp.ticker == "LMNC"
