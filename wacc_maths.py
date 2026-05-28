"""Day 22. WACC maths.

CAPM:
    Ke = Rf + Beta * ERP

Cost of debt (after tax):
    Kd_after = Kd_pre * (1 - tax_rate)

Weights:
    Wd = D / (D + E)
    We = E / (D + E)

WACC = We * Ke + Wd * Kd_after

Plus sanity-check ranges typical for the sector.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from wacc_schema import WaccInput


# Sector-typical ranges (illustrative; for sanity checks only)
SECTOR_BETA_RANGES = {
    "technology":               (0.9, 1.8),
    "consumer_discretionary":   (0.8, 1.4),
    "consumer_staples":         (0.5, 0.9),
    "financials":               (0.9, 1.4),
    "industrials":              (0.8, 1.3),
    "energy":                   (0.9, 1.6),
    "healthcare":               (0.7, 1.2),
    "materials":                (0.9, 1.5),
    "utilities":                (0.3, 0.7),
    "communications":           (0.7, 1.2),
    "real_estate":              (0.6, 1.1),
    "other":                    (0.5, 1.5),
}


@dataclass
class ComputationStep:
    label: str
    value: float
    formula: str = ""
    kind: str = "memo"          # input / step / subtotal / total

    def to_dict(self) -> dict:
        return {"label": self.label, "value": self.value,
                "formula": self.formula, "kind": self.kind}


@dataclass
class WaccResult:
    company_name: str
    ticker: str
    sector: str
    base_currency: str

    # CAPM components
    risk_free_rate: float
    beta: float
    equity_risk_premium: float
    cost_of_equity: float

    # Debt
    pre_tax_cost_of_debt: float
    tax_rate: float
    after_tax_cost_of_debt: float

    # Capital structure
    market_value_equity: float
    market_value_debt: float
    weight_equity: float
    weight_debt: float

    # Output
    wacc: float

    # Sanity-check flags
    beta_in_sector_range: bool
    beta_sector_low: float
    beta_sector_high: float
    leverage_ratio: float       # debt / (debt + equity)
    leverage_extreme: bool       # > 70% debt

    steps: list[ComputationStep] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "company_name": self.company_name,
            "ticker": self.ticker,
            "sector": self.sector,
            "base_currency": self.base_currency,
            "risk_free_rate": self.risk_free_rate,
            "beta": self.beta,
            "equity_risk_premium": self.equity_risk_premium,
            "cost_of_equity": self.cost_of_equity,
            "pre_tax_cost_of_debt": self.pre_tax_cost_of_debt,
            "tax_rate": self.tax_rate,
            "after_tax_cost_of_debt": self.after_tax_cost_of_debt,
            "market_value_equity": self.market_value_equity,
            "market_value_debt": self.market_value_debt,
            "weight_equity": self.weight_equity,
            "weight_debt": self.weight_debt,
            "wacc": self.wacc,
            "beta_in_sector_range": self.beta_in_sector_range,
            "beta_sector_low": self.beta_sector_low,
            "beta_sector_high": self.beta_sector_high,
            "leverage_ratio": self.leverage_ratio,
            "leverage_extreme": self.leverage_extreme,
            "steps": [s.to_dict() for s in self.steps],
            "warnings": self.warnings,
        }


def compute(inp: WaccInput) -> WaccResult:
    """Run the full WACC computation step by step."""
    steps: list[ComputationStep] = []
    warnings: list[str] = []

    # Inputs as steps
    steps.append(ComputationStep("Risk-free rate (Rf)",
                                   inp.risk_free_rate,
                                   inp.rf_source or "",
                                   "input"))
    steps.append(ComputationStep("Beta",
                                   inp.beta,
                                   inp.beta_source or "",
                                   "input"))
    steps.append(ComputationStep("Equity risk premium (ERP)",
                                   inp.equity_risk_premium,
                                   inp.erp_source or "",
                                   "input"))

    # Ke = Rf + Beta * ERP
    ke = inp.risk_free_rate + inp.beta * inp.equity_risk_premium
    steps.append(ComputationStep(
        "Cost of equity (CAPM)", ke,
        f"Rf {inp.risk_free_rate*100:.2f}% + Beta {inp.beta:.2f} * ERP {inp.equity_risk_premium*100:.2f}%",
        "subtotal"))

    # Cost of debt
    steps.append(ComputationStep("Pre-tax cost of debt",
                                   inp.pre_tax_cost_of_debt, "", "input"))
    steps.append(ComputationStep("Tax rate",
                                   inp.tax_rate, "", "input"))
    kd_after = inp.pre_tax_cost_of_debt * (1.0 - inp.tax_rate)
    steps.append(ComputationStep(
        "After-tax cost of debt", kd_after,
        f"Kd_pre {inp.pre_tax_cost_of_debt*100:.2f}% * (1 - t {inp.tax_rate*100:.0f}%)",
        "subtotal"))

    # Weights
    total_cap = inp.market_value_equity + inp.market_value_debt
    we = inp.market_value_equity / total_cap if total_cap else 0.0
    wd = inp.market_value_debt / total_cap if total_cap else 0.0
    steps.append(ComputationStep("Market value of equity (E)",
                                   inp.market_value_equity, "", "input"))
    steps.append(ComputationStep("Market value of debt (D)",
                                   inp.market_value_debt, "", "input"))
    steps.append(ComputationStep("Weight equity (We)", we,
                                   f"E / (E + D) = {inp.market_value_equity:,.0f} / {total_cap:,.0f}",
                                   "subtotal"))
    steps.append(ComputationStep("Weight debt (Wd)", wd,
                                   f"D / (E + D) = {inp.market_value_debt:,.0f} / {total_cap:,.0f}",
                                   "subtotal"))

    # WACC
    wacc = we * ke + wd * kd_after
    steps.append(ComputationStep(
        "WACC", wacc,
        f"We {we*100:.1f}% * Ke {ke*100:.2f}% + Wd {wd*100:.1f}% * Kd {kd_after*100:.2f}%",
        "total"))

    # Sanity flags
    beta_lo, beta_hi = SECTOR_BETA_RANGES.get(inp.sector, (0.5, 1.5))
    beta_in_range = beta_lo <= inp.beta <= beta_hi
    if not beta_in_range:
        if inp.beta < beta_lo:
            warnings.append(
                f"Beta of {inp.beta:.2f} is below the typical "
                f"{inp.sector} range ({beta_lo:.1f}-{beta_hi:.1f}). "
                "Check whether a thin sample window or low trading "
                "volume has flattened the regression slope.")
        else:
            warnings.append(
                f"Beta of {inp.beta:.2f} is above the typical "
                f"{inp.sector} range ({beta_lo:.1f}-{beta_hi:.1f}). "
                "Consider whether a recent corporate event or a "
                "high-beta cohort is distorting the estimate.")

    leverage = wd
    extreme = leverage > 0.70
    if extreme:
        warnings.append(
            f"Extreme leverage: capital structure is {leverage*100:.0f}% "
            "debt. The cost of debt is unlikely to remain stable at this "
            "ratio; consider iterating the WACC after re-pricing the "
            "debt assumption to reflect the credit risk.")
    elif inp.market_value_debt == 0:
        warnings.append(
            "No debt in the capital structure; WACC reduces to the "
            "cost of equity. Sensible for unlevered firms; otherwise "
            "check the data source.")

    if inp.equity_risk_premium < 0.04:
        warnings.append(
            f"Equity risk premium of {inp.equity_risk_premium*100:.2f}% "
            "is below the typical 4-6% range. The output will under-state "
            "the discount rate.")
    elif inp.equity_risk_premium > 0.08:
        warnings.append(
            f"Equity risk premium of {inp.equity_risk_premium*100:.2f}% "
            "is above the typical 4-6% range.")

    return WaccResult(
        company_name=inp.company_name, ticker=inp.ticker,
        sector=inp.sector, base_currency=inp.base_currency,
        risk_free_rate=inp.risk_free_rate, beta=inp.beta,
        equity_risk_premium=inp.equity_risk_premium,
        cost_of_equity=ke,
        pre_tax_cost_of_debt=inp.pre_tax_cost_of_debt,
        tax_rate=inp.tax_rate,
        after_tax_cost_of_debt=kd_after,
        market_value_equity=inp.market_value_equity,
        market_value_debt=inp.market_value_debt,
        weight_equity=we, weight_debt=wd,
        wacc=wacc,
        beta_in_sector_range=beta_in_range,
        beta_sector_low=beta_lo, beta_sector_high=beta_hi,
        leverage_ratio=leverage, leverage_extreme=extreme,
        steps=steps, warnings=warnings,
    )


def sensitivity_table(inp: WaccInput, *,
                       beta_steps: int = 5, leverage_steps: int = 5
                       ) -> list[list[float]]:
    """2D WACC sensitivity: beta on one axis, leverage on another.
    Returns rows of WACC values. The 'centre' is the supplied beta
    and leverage; the table spans +/- 30% on beta and +/- 20pp on
    leverage."""
    base_beta = inp.beta
    base_leverage = (inp.market_value_debt /
                     (inp.market_value_debt + inp.market_value_equity)
                     if (inp.market_value_debt + inp.market_value_equity)
                     else 0)
    total_cap = inp.market_value_debt + inp.market_value_equity

    betas = [base_beta * (1.0 + (i - beta_steps // 2) * 0.15)
             for i in range(beta_steps)]
    levers = [max(0.0, min(0.95,
                              base_leverage + (i - leverage_steps // 2) * 0.10))
              for i in range(leverage_steps)]
    grid: list[list[float]] = []
    for lev in levers:
        row = []
        for b in betas:
            ke = inp.risk_free_rate + b * inp.equity_risk_premium
            kd_after = inp.pre_tax_cost_of_debt * (1.0 - inp.tax_rate)
            we = 1 - lev
            wacc = we * ke + lev * kd_after
            row.append(wacc)
        grid.append(row)
    return {"betas": betas, "levers": levers, "wacc": grid}
