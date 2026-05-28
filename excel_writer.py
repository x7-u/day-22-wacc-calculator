"""Day 22. Excel writer for WACC."""
from __future__ import annotations

import datetime as dt
import logging
import re
from io import BytesIO
from pathlib import Path

from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

log = logging.getLogger(__name__)

PCT_FMT = "0.00%"
GBP_FMT = '"GBP "#,##0;[Red]-"GBP "#,##0'

GREEN = "FF1E5631"
RED = "FF8C2128"
AMBER = "FFC49A2A"
INK = "FF1A1F2C"
GREY_LIGHT = "FFEFF1F4"

THIN = Font(name="Georgia", size=10, color=INK)
BOLD = Font(name="Georgia", size=10, bold=True, color=INK)
H1 = Font(name="Georgia", size=18, bold=True, color="FFFFFFFF")
H2 = Font(name="Georgia", size=13, bold=True, color="FFFFFFFF")
SMALL = Font(name="Arial", size=9, bold=True, color="FFFFFFFF")

GREEN_FILL = PatternFill("solid", fgColor=GREEN)
GREY_FILL = PatternFill("solid", fgColor=GREY_LIGHT)
INK_FILL = PatternFill("solid", fgColor=INK)


def _slug(s: str) -> str:
    s = (s or "").strip().lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s or "company"


def _autosize(ws, max_col: int) -> None:
    for col_idx in range(1, max_col + 1):
        letter = get_column_letter(col_idx)
        longest = 0
        for cell in ws[letter]:
            v = cell.value
            if v is None: continue
            longest = max(longest, len(str(v)))
        ws.column_dimensions[letter].width = min(max(12, longest + 2), 55)


def _set_row(ws, row, values, font=None, fill=None, fmts=None):
    for i, v in enumerate(values, 1):
        c = ws.cell(row=row, column=i, value=v)
        if font: c.font = font
        if fill: c.fill = fill
        if fmts and i - 1 < len(fmts) and fmts[i - 1]:
            c.number_format = fmts[i - 1]


def _write_summary(wb: Workbook, analysis, charts: dict[str, Path]) -> None:
    ws = wb.active
    ws.title = "Summary"
    r = analysis.result

    ws.merge_cells("A1:D1")
    c = ws.cell(row=1, column=1, value=f"WACC  /  {r.company_name}")
    c.font = H1; c.fill = INK_FILL
    c.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 30

    ws.cell(row=2, column=1, value=f"Sector: {r.sector.replace('_', ' ').upper()}").font = BOLD
    ws.cell(row=2, column=3, value=f"Ticker: {r.ticker or 'n/a'}").font = BOLD
    ws.cell(row=3, column=1,
             value=f"Generated {dt.datetime.now().strftime('%Y-%m-%d %H:%M')}").font = THIN

    rows = [
        ("Risk-free rate (Rf)",        r.risk_free_rate,            PCT_FMT),
        ("Beta",                        r.beta,                      "0.00"),
        ("Equity risk premium (ERP)",  r.equity_risk_premium,       PCT_FMT),
        ("Cost of equity (Ke)",        r.cost_of_equity,            PCT_FMT),
        ("Pre-tax cost of debt",       r.pre_tax_cost_of_debt,      PCT_FMT),
        ("Tax rate",                    r.tax_rate,                  PCT_FMT),
        ("After-tax cost of debt",     r.after_tax_cost_of_debt,    PCT_FMT),
        ("Market value of equity",     r.market_value_equity,       GBP_FMT),
        ("Market value of debt",        r.market_value_debt,         GBP_FMT),
        ("Weight equity (We)",         r.weight_equity,             PCT_FMT),
        ("Weight debt (Wd)",           r.weight_debt,               PCT_FMT),
        ("WACC",                        r.wacc,                      PCT_FMT),
    ]
    for i, (k, v, fmt) in enumerate(rows, start=5):
        ws.cell(row=i, column=1, value=k).font = BOLD
        cell = ws.cell(row=i, column=2, value=v); cell.font = THIN
        if fmt: cell.number_format = fmt
        if k == "WACC":
            ws.cell(row=i, column=1).fill = GREEN_FILL
            ws.cell(row=i, column=1).font = Font(
                name="Georgia", size=10, bold=True, color="FFFFFFFF")
            cell.fill = GREEN_FILL
            cell.font = Font(name="Georgia", size=10, bold=True,
                              color="FFFFFFFF")

    row = 19
    for key, label in (("walk", "WACC build"),
                        ("capm", "CAPM cost-of-equity breakdown"),
                        ("sensitivity", "WACC sensitivity (beta x leverage)")):
        path = charts.get(key)
        if path and path.exists():
            ws.cell(row=row, column=1, value=label).font = BOLD
            row += 1
            try:
                img = XLImage(BytesIO(path.read_bytes()))
                img.width = 640; img.height = 290
                ws.add_image(img, f"A{row}")
                row += 17
            except Exception as e:
                log.warning("embed failed: %s", e); row += 2
    _autosize(ws, 3)


def _write_steps(wb: Workbook, analysis) -> None:
    ws = wb.create_sheet("Workings")
    headers = ["Step", "Label", "Value", "Formula", "Kind"]
    _set_row(ws, 1, headers, font=SMALL, fill=INK_FILL)
    for i, s in enumerate(analysis.result.steps, start=2):
        fmt = PCT_FMT if s.kind in {"subtotal", "total"} and abs(s.value) < 1 else None
        if "equity" in s.label.lower() and "value" in s.label.lower():
            fmt = GBP_FMT
        if "debt" in s.label.lower() and "value" in s.label.lower():
            fmt = GBP_FMT
        if "Beta" == s.label:
            fmt = "0.00"
        _set_row(ws, i, [i - 1, s.label, s.value, s.formula, s.kind],
                  font=BOLD if s.kind == "total" else THIN,
                  fmts=[None, None, fmt, None, None])
        if s.kind == "total":
            for col in range(1, len(headers) + 1):
                ws.cell(row=i, column=col).fill = GREEN_FILL
                ws.cell(row=i, column=col).font = Font(
                    name="Georgia", size=10, bold=True, color="FFFFFFFF")
    _autosize(ws, len(headers))


def _write_sensitivity(wb: Workbook, analysis) -> None:
    ws = wb.create_sheet("Sensitivity")
    sens = analysis.sensitivity or {}
    betas = sens.get("betas") or []
    levers = sens.get("levers") or []
    grid = sens.get("wacc") or []
    headers = ["Leverage \\ Beta"] + [f"{b:.2f}" for b in betas]
    _set_row(ws, 1, headers, font=SMALL, fill=INK_FILL)
    for i, (lev, row_vals) in enumerate(zip(levers, grid), start=2):
        _set_row(ws, i,
                  [f"{lev*100:.0f}%"] + row_vals,
                  font=THIN,
                  fmts=[None] + [PCT_FMT] * len(row_vals))
    _autosize(ws, len(headers))


def _write_commentary(wb: Workbook, analysis) -> None:
    ws = wb.create_sheet("Commentary")
    c = analysis.commentary
    if not c:
        ws.cell(row=1, column=1, value="No commentary drafted.").font = THIN
        return
    ws.merge_cells("A1:C1")
    cc = ws.cell(row=1, column=1, value="WACC INPUT REVIEW")
    cc.font = H1; cc.fill = INK_FILL
    cc.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 28

    ws.merge_cells("A3:C3")
    h = ws.cell(row=3, column=1, value=c.headline)
    h.font = BOLD
    h.alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[3].height = 36

    row = 5
    for k, v in c.input_review.items():
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=3)
        kk = ws.cell(row=row, column=1, value=k.replace("_", " ").upper())
        kk.font = SMALL; kk.fill = INK_FILL
        row += 1
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=3)
        bc = ws.cell(row=row, column=1, value=v)
        bc.font = THIN
        bc.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[row].height = 40
        row += 2

    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=3)
    h2 = ws.cell(row=row, column=1, value="ALTERNATIVE APPROACHES")
    h2.font = SMALL; h2.fill = INK_FILL
    row += 1
    for alt in c.alternatives:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=3)
        ws.cell(row=row, column=1, value=f"  - {alt}").font = THIN
        ws.cell(row=row, column=1).alignment = Alignment(wrap_text=True)
        ws.row_dimensions[row].height = 28
        row += 1
    for col, w in zip("ABC", (30, 30, 30)):
        ws.column_dimensions[col].width = w


def _write_inputs(wb: Workbook, analysis) -> None:
    ws = wb.create_sheet("Inputs")
    _set_row(ws, 1, ["Key", "Value"], font=SMALL, fill=INK_FILL)
    d = analysis.inputs.to_dict()
    row = 2
    for k, v in d.items():
        _set_row(ws, row, [k, v], font=THIN); row += 1
    _autosize(ws, 2)


def write_workbook(analysis, out_dir: Path,
                   charts: dict[str, Path] | None = None) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = _slug(analysis.result.company_name)
    ticker_slug = _slug(analysis.result.ticker or "untickerd")
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M")
    out = out_dir / f"wacc_{slug}_{ticker_slug}_{stamp}.xlsx"
    wb = Workbook()
    _write_summary(wb, analysis, charts or {})
    _write_steps(wb, analysis)
    _write_sensitivity(wb, analysis)
    _write_commentary(wb, analysis)
    _write_inputs(wb, analysis)
    wb.save(out)
    return out
