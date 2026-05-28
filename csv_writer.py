"""Day 22. CSV writers."""
from __future__ import annotations

import csv
from pathlib import Path

_DANGEROUS = ("=", "+", "-", "@", "\t", "\r")


def _safe(s: str) -> str:
    if not s:
        return s
    if s[0] in _DANGEROUS:
        return "'" + s
    return s


def write_steps_csv(result, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["step", "label", "value", "formula", "kind"])
        for i, s in enumerate(result.steps, 1):
            w.writerow([i, _safe(s.label), f"{s.value:.6f}",
                          _safe(s.formula), _safe(s.kind)])
    return out_path


def write_sensitivity_csv(sens: dict, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    betas = sens["betas"]
    levers = sens["levers"]
    grid = sens["wacc"]
    with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["leverage_pct"] + [f"beta_{b:.2f}" for b in betas])
        for lev, row in zip(levers, grid):
            w.writerow([f"{lev*100:.0f}"] + [f"{v:.6f}" for v in row])
    return out_path


def write_commentary_csv(commentary, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["section", "content"])
        w.writerow(["headline", _safe(commentary.headline)])
        for k, v in commentary.input_review.items():
            w.writerow([f"input_review_{k}", _safe(v)])
        for i, a in enumerate(commentary.alternatives, 1):
            w.writerow([f"alternative_{i}", _safe(a)])
    return out_path
