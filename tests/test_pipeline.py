"""Day 22. Pipeline + writer tests."""
from __future__ import annotations

import json
from pathlib import Path

from openpyxl import load_workbook

from chart import render_all
from csv_writer import write_commentary_csv, write_sensitivity_csv, write_steps_csv
from excel_writer import write_workbook
from pipeline import analyse


def _load(name: str) -> dict:
    p = Path(__file__).resolve().parent.parent / "sample_data" / f"sample_{name}.json"
    return json.loads(p.read_text(encoding="utf-8"))


def test_tech_high_wacc():
    out = analyse(_load("tech"), skip_ai=True)
    # Tech with high beta + low debt -> WACC pushed by Ke
    assert out.result.wacc > 0.07
    assert out.commentary is not None


def test_utility_low_wacc():
    out = analyse(_load("utility"), skip_ai=True)
    # Utility with low beta + high debt -> lower WACC
    assert out.result.wacc < 0.08


def test_leveraged_extreme_warning():
    out = analyse(_load("leveraged"), skip_ai=True)
    assert out.result.leverage_extreme is True


def test_consumer_moderate_wacc():
    out = analyse(_load("consumer"), skip_ai=True)
    assert 0.05 < out.result.wacc < 0.10


def test_run_id_deterministic():
    a = analyse(_load("tech"), skip_ai=True)
    b = analyse(_load("tech"), skip_ai=True)
    assert a.run_id == b.run_id


def test_workbook_has_five_sheets(tmp_path):
    out = analyse(_load("tech"), skip_ai=True)
    charts = render_all(out.result, out.sensitivity, tmp_path / "charts")
    p = write_workbook(out, tmp_path, charts=charts)
    wb = load_workbook(p)
    assert wb.sheetnames == ["Summary", "Workings", "Sensitivity",
                              "Commentary", "Inputs"]


def test_csvs_round_trip(tmp_path):
    out = analyse(_load("tech"), skip_ai=True)
    steps = write_steps_csv(out.result, tmp_path / "steps.csv")
    assert steps.read_bytes().startswith(b"\xef\xbb\xbf")
    sens = write_sensitivity_csv(out.sensitivity, tmp_path / "sens.csv")
    assert "beta_" in sens.read_text(encoding="utf-8-sig")
    if out.commentary:
        com = write_commentary_csv(out.commentary, tmp_path / "com.csv")
        assert "headline" in com.read_text(encoding="utf-8-sig")


def test_charts_render(tmp_path):
    out = analyse(_load("leveraged"), skip_ai=True)
    paths = render_all(out.result, out.sensitivity, tmp_path / "charts")
    for k in ("walk", "sensitivity", "capm"):
        assert k in paths and paths[k].stat().st_size > 1000


def test_csv_injection_safety():
    from csv_writer import _safe
    assert _safe("=DANGER").startswith("'=")
    assert _safe("normal") == "normal"
