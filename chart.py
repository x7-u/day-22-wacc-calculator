"""Day 22. WACC charts -- valuation working-paper palette.
Crisp white + forest green primary, deep red secondary, serif fonts."""
from __future__ import annotations

import logging
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

log = logging.getLogger(__name__)

PAPER  = "#FFFFFF"
INK    = "#1A1F2C"
GREEN  = "#1E5631"
GREEN_LIGHT = "#A8C5A0"
RED    = "#8C2128"
AMBER  = "#C49A2A"
GOLD   = "#B68B2E"
GREY   = "#6B7280"
GREY_L = "#D6D9DD"

plt.rcParams.update({
    "font.family": ["Georgia", "Cambria", "DejaVu Serif"],
    "font.size": 10,
    "axes.edgecolor": INK,
    "axes.labelcolor": INK,
    "axes.titlesize": 12,
    "xtick.color": INK,
    "ytick.color": INK,
    "grid.color": GREY_L,
    "grid.linewidth": 0.6,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "figure.facecolor": PAPER,
    "axes.facecolor": PAPER,
})


def _save(fig, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=160, bbox_inches="tight", facecolor=PAPER)
    plt.close(fig)
    return path


def render_wacc_walk(result, out_path: Path) -> Path:
    """Waterfall walking weight_equity * Ke + weight_debt * Kd_after = WACC."""
    fig, ax = plt.subplots(figsize=(8.5, 4.4))
    ke_contrib = result.weight_equity * result.cost_of_equity
    kd_contrib = result.weight_debt * result.after_tax_cost_of_debt
    labels = ["Ke contribution", "Kd contribution", "WACC"]
    values = [ke_contrib * 100, kd_contrib * 100, result.wacc * 100]
    colors = [GREEN, AMBER, INK]
    xs = np.arange(len(labels))
    bars = ax.bar(xs, values, color=colors, edgecolor=INK, linewidth=0.8)
    for b, v in zip(bars, values):
        ax.annotate(f"{v:.2f}%", (b.get_x() + b.get_width()/2, v),
                     ha="center", va="bottom", fontsize=11,
                     fontweight="bold", color=INK,
                     xytext=(0, 3), textcoords="offset points")
    ax.set_xticks(xs); ax.set_xticklabels(labels)
    ax.set_ylabel("Contribution (% of WACC)")
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"{x:.1f}%"))
    ax.set_title(
        f"WACC build: {result.weight_equity*100:.0f}% E * "
        f"{result.cost_of_equity*100:.2f}% Ke + "
        f"{result.weight_debt*100:.0f}% D * "
        f"{result.after_tax_cost_of_debt*100:.2f}% Kd = {result.wacc*100:.2f}%",
        loc="left", color=INK, fontsize=10)
    ax.grid(axis="y", linewidth=0.5)
    return _save(fig, out_path)


def render_sensitivity(sens: dict, base_wacc: float, out_path: Path) -> Path:
    """Heatmap of WACC over the beta x leverage grid."""
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    grid = np.array(sens["wacc"]) * 100
    im = ax.imshow(grid, cmap="RdYlGn_r", aspect="auto", origin="lower")
    ax.set_xticks(range(len(sens["betas"])))
    ax.set_xticklabels([f"{b:.2f}" for b in sens["betas"]])
    ax.set_yticks(range(len(sens["levers"])))
    ax.set_yticklabels([f"{l*100:.0f}%" for l in sens["levers"]])
    ax.set_xlabel("Beta")
    ax.set_ylabel("Debt weight")
    ax.set_title("WACC sensitivity (beta x leverage)",
                  loc="left", color=INK)
    for i in range(grid.shape[0]):
        for j in range(grid.shape[1]):
            ax.text(j, i, f"{grid[i, j]:.2f}", ha="center", va="center",
                     color=INK, fontsize=9, fontweight="bold")
    cbar = plt.colorbar(im, ax=ax, shrink=0.85)
    cbar.set_label("WACC (%)", color=INK)
    return _save(fig, out_path)


def render_capm_breakdown(result, out_path: Path) -> Path:
    """Bar showing Rf and the Beta * ERP equity-risk-premium portion."""
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    rf = result.risk_free_rate * 100
    capm_risk = (result.cost_of_equity - result.risk_free_rate) * 100
    ax.barh([0], [rf], color=GREEN_LIGHT, edgecolor=INK, linewidth=0.7,
            label="Risk-free rate")
    ax.barh([0], [capm_risk], left=[rf], color=GREEN, edgecolor=INK,
            linewidth=0.7, label=f"Beta * ERP ({result.beta:.2f} * {result.equity_risk_premium*100:.2f}%)")
    ax.annotate(f"Rf {rf:.2f}%", (rf/2, 0), ha="center", va="center",
                 color=INK, fontsize=10, fontweight="bold")
    ax.annotate(f"+{capm_risk:.2f}%", (rf + capm_risk/2, 0),
                 ha="center", va="center", color="white",
                 fontsize=10, fontweight="bold")
    ax.annotate(f"Ke = {result.cost_of_equity*100:.2f}%",
                 (rf + capm_risk, 0), ha="left", va="center",
                 color=INK, fontsize=11, fontweight="bold",
                 xytext=(8, 0), textcoords="offset points")
    ax.set_yticks([])
    ax.set_xlim(0, max(rf + capm_risk + 4, 12))
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"{x:.1f}%"))
    ax.set_xlabel("Cost of equity build")
    ax.set_title("CAPM cost of equity: Ke = Rf + Beta * ERP",
                  loc="left", color=INK)
    ax.legend(facecolor=PAPER, edgecolor=GREY, framealpha=0.95,
               loc="upper right")
    return _save(fig, out_path)


def render_all(result, sens, out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    out: dict[str, Path] = {}
    try:
        out["walk"] = render_wacc_walk(result, out_dir / "walk.png")
    except Exception as e:
        log.warning("walk chart failed: %s", e)
    try:
        out["sensitivity"] = render_sensitivity(sens, result.wacc,
                                                  out_dir / "sensitivity.png")
    except Exception as e:
        log.warning("sensitivity chart failed: %s", e)
    try:
        out["capm"] = render_capm_breakdown(result, out_dir / "capm.png")
    except Exception as e:
        log.warning("capm chart failed: %s", e)
    return out
