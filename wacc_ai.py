"""Day 22. WACC AI commentary."""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field

log = logging.getLogger(__name__)


SYSTEM_PROMPT = """You are a senior equity-research analyst writing a
brief sanity-check on a WACC calculation. Plain English, factual
tone. Cite the specific input figures. No marketing language.

You are given a digest of every input + the calculated WACC. You do
NOT recompute anything. You comment on the assumptions.

For each component (Rf, Beta, ERP, Kd, tax rate, capital structure)
either:
   - say it looks reasonable and why, or
   - flag the specific concern (unusual sector beta, extreme
     leverage, ERP outside the typical 4-6% range, Kd higher than
     expected for the credit rating implied by leverage).

Return STRICT JSON only. Shape:

{
  "headline": "one sentence citing the WACC figure",
  "input_review": {
    "risk_free_rate": "one or two sentences",
    "beta": "one or two sentences",
    "equity_risk_premium": "one or two sentences",
    "cost_of_debt": "one or two sentences",
    "tax_rate": "one or two sentences",
    "capital_structure": "one or two sentences"
  },
  "alternatives": ["string", "string"],
  "warnings": ["string"]
}
"""


@dataclass
class CallStats:
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    model: str = ""
    cache_hit_tokens: int = 0
    latency_ms: int = 0


@dataclass
class WaccCommentary:
    headline: str = ""
    input_review: dict[str, str] = field(default_factory=dict)
    alternatives: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    stats: CallStats = field(default_factory=CallStats)
    provider: str = "fallback"

    def to_dict(self) -> dict:
        return {
            "headline": self.headline,
            "input_review": self.input_review,
            "alternatives": self.alternatives,
            "warnings": self.warnings,
            "provider": self.provider,
            "stats": {
                "input_tokens": self.stats.input_tokens,
                "output_tokens": self.stats.output_tokens,
                "cost_usd": self.stats.cost_usd,
                "model": self.stats.model,
                "cache_hit_tokens": self.stats.cache_hit_tokens,
                "latency_ms": self.stats.latency_ms,
            },
        }


def _pct(x: float) -> str:
    return f"{x*100:.2f}%"


def _digest(r) -> str:
    lines = [
        f"Company: {r.company_name}",
        f"Ticker: {r.ticker or 'n/a'}",
        f"Sector: {r.sector}",
        f"Base currency: {r.base_currency}",
        "",
        f"CAPM cost of equity:",
        f"  Rf = {_pct(r.risk_free_rate)}",
        f"  Beta = {r.beta:.2f} (sector range {r.beta_sector_low:.1f}-{r.beta_sector_high:.1f}; in range: {r.beta_in_sector_range})",
        f"  ERP = {_pct(r.equity_risk_premium)}",
        f"  Ke = {_pct(r.cost_of_equity)}",
        "",
        f"Cost of debt:",
        f"  Pre-tax Kd = {_pct(r.pre_tax_cost_of_debt)}",
        f"  Tax rate = {_pct(r.tax_rate)}",
        f"  After-tax Kd = {_pct(r.after_tax_cost_of_debt)}",
        "",
        f"Capital structure:",
        f"  Equity (E) = {r.base_currency} {r.market_value_equity:,.0f}",
        f"  Debt (D)   = {r.base_currency} {r.market_value_debt:,.0f}",
        f"  We = {_pct(r.weight_equity)}",
        f"  Wd = {_pct(r.weight_debt)} (leverage; extreme: {r.leverage_extreme})",
        "",
        f"WACC = {_pct(r.wacc)}",
    ]
    return "\n".join(lines)


def fallback_commentary(r) -> WaccCommentary:
    headline = (
        f"WACC computes to {_pct(r.wacc)} for {r.company_name} "
        f"({r.sector}), with cost of equity {_pct(r.cost_of_equity)} "
        f"and after-tax cost of debt {_pct(r.after_tax_cost_of_debt)}."
    )
    review = {
        "risk_free_rate": (
            f"Rf of {_pct(r.risk_free_rate)} is "
            + ("within" if 0.02 <= r.risk_free_rate <= 0.06 else "outside")
            + " the typical 2-6% range for a developed-market 10-year government bond."
        ),
        "beta": (
            f"Beta of {r.beta:.2f} versus the typical "
            f"{r.sector} range of {r.beta_sector_low:.1f}-{r.beta_sector_high:.1f}: "
            + ("in range" if r.beta_in_sector_range else "OUT OF RANGE")
            + ". Check the regression window and the trading-volume sample."
        ),
        "equity_risk_premium": (
            f"ERP of {_pct(r.equity_risk_premium)} is "
            + ("typical" if 0.04 <= r.equity_risk_premium <= 0.07 else "atypical")
            + " for developed equity markets. Damodaran maintains an "
            "implied-ERP series updated quarterly that is worth cross-referencing."
        ),
        "cost_of_debt": (
            f"Pre-tax Kd of {_pct(r.pre_tax_cost_of_debt)} implies a "
            + ("investment-grade" if r.pre_tax_cost_of_debt < 0.07 else "non-investment-grade")
            + " credit profile. Cross-check against the company's most "
            "recent bond yields or the implied yield on its bank facility."
        ),
        "tax_rate": (
            f"Tax rate of {_pct(r.tax_rate)} should reflect the company's "
            "marginal effective rate. UK main rate is 25% from April 2023 "
            "(post-Day-17 work)."
        ),
        "capital_structure": (
            f"Capital structure is {_pct(r.weight_debt)} debt. "
            + ("Extreme leverage; the Kd assumption needs to flex with risk."
                if r.leverage_extreme else
                "Within reasonable bounds. Use MARKET values where possible, "
                "not book values.")
        ),
    }
    alternatives = [
        "Iterate Kd against the leverage; capital structure feeds back into debt cost.",
        "Sensitivity-test the WACC over a +/- 30% beta range and a +/- 20pp leverage range.",
        "Cross-reference with the sector median WACC from a peer-comp template.",
    ]
    return WaccCommentary(
        headline=headline, input_review=review, alternatives=alternatives,
        warnings=["Deterministic fallback. No DEEPSEEK_API_KEY set; "
                   "the live AI would tailor the language to the "
                   "specific facts of the case."],
        provider="fallback",
    )


def commentary(result, *, api_key: str | None = None,
               model: str | None = None,
               timeout: float = 30.0) -> WaccCommentary:
    key = api_key or os.getenv("DEEPSEEK_API_KEY", "")
    if not key:
        return fallback_commentary(result)
    try:
        import sys
        from pathlib import Path
        root = Path(__file__).resolve().parent
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        from shared.deepseek_client import ask_deepseek_json_with_stats
    except ImportError as e:
        log.warning("deepseek client unavailable: %s; falling back.", e)
        out = fallback_commentary(result)
        out.warnings.insert(0, f"deepseek client import failed: {e}")
        return out

    user_prompt = (
        f"WACC digest:\n\n{_digest(result)}\n\n"
        "Write the input review per the system instructions."
    )

    try:
        data, stats = ask_deepseek_json_with_stats(
            user_prompt, system=SYSTEM_PROMPT, max_tokens=1200,
            model=model, api_key=key, timeout=timeout,
        )
    except Exception as e:  # noqa: BLE001
        log.warning("DeepSeek call failed: %s; falling back.", e)
        out = fallback_commentary(result)
        out.warnings.insert(0, f"AI call failed: {e}")
        return out

    call_stats = CallStats(
        input_tokens=getattr(stats, "input_tokens", 0),
        output_tokens=getattr(stats, "output_tokens", 0),
        cost_usd=getattr(stats, "cost_usd", 0.0),
        model=getattr(stats, "model", model or ""),
        cache_hit_tokens=getattr(stats, "cache_hit_tokens", 0),
        latency_ms=getattr(stats, "latency_ms", 0),
    )
    return WaccCommentary(
        headline=str(data.get("headline") or "").strip(),
        input_review=dict(data.get("input_review") or {}),
        alternatives=list(data.get("alternatives") or []),
        warnings=list(data.get("warnings") or []),
        stats=call_stats,
        provider="deepseek",
    )
