"""Day 22. WACC calculator inputs.

Captures the components needed for a full Weighted Average Cost of
Capital calculation:

    Cost of equity (CAPM):
        Ke = Rf + Beta * ERP
    Cost of debt (after tax):
        Kd = pre_tax_kd * (1 - tax_rate)
    Weights:
        We = Equity / (Equity + Debt)
        Wd = Debt   / (Equity + Debt)
    WACC = We * Ke + Wd * Kd

The user can supply each input directly (manual mode), or provide a
ticker that the live-data fetcher will try to populate. We don't
guarantee live fetch works without yfinance / FRED installed; the
schema accepts manual values as the default.
"""
from __future__ import annotations

from dataclasses import dataclass


class WaccInputError(ValueError):
    pass


SECTORS = (
    "technology", "consumer_discretionary", "consumer_staples",
    "financials", "industrials", "energy", "healthcare",
    "materials", "utilities", "communications",
    "real_estate", "other",
)


@dataclass
class WaccInput:
    company_name: str = "Untitled Company plc"
    ticker: str = ""
    sector: str = "industrials"
    base_currency: str = "GBP"

    # Cost of equity (CAPM)
    risk_free_rate: float = 0.045         # annual decimal, e.g. 4.5% = 0.045
    beta: float = 1.0
    equity_risk_premium: float = 0.055    # annual decimal, e.g. 5.5%

    # Cost of debt
    pre_tax_cost_of_debt: float = 0.06    # annual decimal
    tax_rate: float = 0.25                # corporate tax rate

    # Capital structure (market values, in base currency)
    market_value_equity: float = 0.0
    market_value_debt: float = 0.0

    # Optional metadata
    rf_source: str = ""                    # e.g. "FRED DGS10"
    beta_source: str = ""                  # e.g. "yfinance"
    erp_source: str = ""                   # e.g. "Damodaran 2025"

    notes: str = ""

    def to_dict(self) -> dict:
        return {
            "company_name": self.company_name,
            "ticker": self.ticker,
            "sector": self.sector,
            "base_currency": self.base_currency,
            "risk_free_rate": self.risk_free_rate,
            "beta": self.beta,
            "equity_risk_premium": self.equity_risk_premium,
            "pre_tax_cost_of_debt": self.pre_tax_cost_of_debt,
            "tax_rate": self.tax_rate,
            "market_value_equity": self.market_value_equity,
            "market_value_debt": self.market_value_debt,
            "rf_source": self.rf_source,
            "beta_source": self.beta_source,
            "erp_source": self.erp_source,
            "notes": self.notes,
        }


def _f(d: dict, key: str, default: float = 0.0) -> float:
    v = d.get(key, default)
    if v is None or v == "":
        return float(default)
    try:
        return float(v)
    except (TypeError, ValueError) as e:
        raise WaccInputError(f"{key} not a number: {v!r}") from e


def parse_inputs(d: dict) -> WaccInput:
    if not isinstance(d, dict):
        raise WaccInputError(f"expected dict, got {type(d).__name__}")

    sector = str(d.get("sector", "industrials")).lower().strip()
    if sector not in SECTORS:
        raise WaccInputError(
            f"sector must be one of {SECTORS}; got {sector!r}")

    base_currency = str(d.get("base_currency", "GBP")).upper().strip()
    if base_currency not in {"GBP", "USD", "EUR"}:
        raise WaccInputError(
            f"base_currency must be GBP / USD / EUR; got {base_currency!r}")

    rf = _f(d, "risk_free_rate", 0.045)
    if not (-0.05 <= rf <= 0.20):
        raise WaccInputError(
            f"risk_free_rate {rf!r} outside reasonable range [-0.05, 0.20]")

    beta = _f(d, "beta", 1.0)
    if not (-5.0 <= beta <= 5.0):
        raise WaccInputError(
            f"beta {beta!r} outside reasonable range [-5, 5]")

    erp = _f(d, "equity_risk_premium", 0.055)
    if not (0.0 <= erp <= 0.20):
        raise WaccInputError(
            f"equity_risk_premium {erp!r} outside reasonable range [0, 0.20]")

    pre_tax_kd = _f(d, "pre_tax_cost_of_debt", 0.06)
    if not (0.0 <= pre_tax_kd <= 0.50):
        raise WaccInputError(
            f"pre_tax_cost_of_debt {pre_tax_kd!r} outside [0, 0.50]")

    tax_rate = _f(d, "tax_rate", 0.25)
    if not (0.0 <= tax_rate <= 0.60):
        raise WaccInputError(
            f"tax_rate {tax_rate!r} outside reasonable range [0, 0.60]")

    eq = _f(d, "market_value_equity", 0.0)
    debt = _f(d, "market_value_debt", 0.0)
    if eq < 0 or debt < 0:
        raise WaccInputError(
            "market_value_equity and market_value_debt must be >= 0")
    if eq == 0 and debt == 0:
        raise WaccInputError(
            "At least one of market_value_equity / market_value_debt "
            "must be > 0")

    ticker = str(d.get("ticker") or "").upper().strip()[:10]
    return WaccInput(
        company_name=str(d.get("company_name") or "Untitled Company plc").strip()[:120],
        ticker=ticker,
        sector=sector,
        base_currency=base_currency,
        risk_free_rate=rf,
        beta=beta,
        equity_risk_premium=erp,
        pre_tax_cost_of_debt=pre_tax_kd,
        tax_rate=tax_rate,
        market_value_equity=eq,
        market_value_debt=debt,
        rf_source=str(d.get("rf_source") or "").strip()[:60],
        beta_source=str(d.get("beta_source") or "").strip()[:60],
        erp_source=str(d.get("erp_source") or "").strip()[:60],
        notes=str(d.get("notes") or "").strip()[:500],
    )
