"""Day 22. WACC server. Port 1022."""
from __future__ import annotations

import argparse
import json
import logging
import logging.handlers
import os
import re
import secrets
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from chart import render_all
from cost_log import CostLog
from csv_writer import write_commentary_csv, write_sensitivity_csv, write_steps_csv
from excel_writer import write_workbook
from flask import Flask, abort, jsonify, make_response, render_template, request, send_file
from pipeline import analyse
from run_cache import RunCache
from wacc_schema import WaccInputError
from werkzeug.utils import safe_join, secure_filename

from shared.config import DEEPSEEK_API_KEY

HERE = Path(__file__).resolve().parent
SAMPLE_DIR = HERE / "sample_data"
OUTPUTS = HERE / "outputs"
CHART_OUTPUTS = OUTPUTS / "charts"
LOGS = HERE / "logs"

SAMPLES: dict[str, dict] = {
    "tech":      {"label": "Tech firm. High beta, low debt, classic high-growth WACC."},
    "utility":   {"label": "Utility plc. Low beta, high debt, lowest WACC of the four."},
    "leveraged": {"label": "Private-equity-backed industrial. Extreme leverage."},
    "consumer":  {"label": "Consumer-staples plc. Defensive beta, moderate leverage."},
}

CSRF_COOKIE_NAME = "csrf_token"
CSRF_HEADER_NAME = "X-CSRF-Token"
MAX_REQUEST_BYTES = 128 * 1024

app = Flask(__name__,
             template_folder=str(HERE / "templates"),
             static_folder=str(HERE / "static"))
app.config["MAX_CONTENT_LENGTH"] = MAX_REQUEST_BYTES

_analyse_lock = threading.Lock()
_cost_log = CostLog(OUTPUTS / "runs.jsonl")
_run_cache = RunCache(OUTPUTS / "runs")

LOGS.mkdir(parents=True, exist_ok=True)
_handler = logging.handlers.RotatingFileHandler(
    LOGS / "server.log", maxBytes=512_000, backupCount=3, encoding="utf-8",
)
_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
logging.basicConfig(level=logging.INFO, handlers=[_handler, logging.StreamHandler()])
log = logging.getLogger("day22.server")


def _env_key_ok() -> bool:
    return bool(DEEPSEEK_API_KEY) and not DEEPSEEK_API_KEY.startswith("sk-placeholder")


def _ensure_csrf_cookie(resp):
    if not request.cookies.get(CSRF_COOKIE_NAME):
        resp.set_cookie(CSRF_COOKIE_NAME, secrets.token_urlsafe(24),
                         samesite="Strict", httponly=False,
                         secure=False, max_age=24 * 3600)
    return resp


def _csrf_check() -> bool:
    cookie = request.cookies.get(CSRF_COOKIE_NAME, "")
    header = request.headers.get(CSRF_HEADER_NAME, "")
    return bool(cookie) and secrets.compare_digest(cookie, header)


def _samples_for_template():
    return [{"id": sid, "label": meta["label"]} for sid, meta in SAMPLES.items()
            if (SAMPLE_DIR / f"sample_{sid}.json").exists()]


def _scrub_error(exc: Exception) -> str:
    raw = f"{type(exc).__name__}: {exc}".replace("\\", "/")
    raw = re.sub(r"sk-[a-zA-Z0-9_\-]{8,}", "sk-[redacted]", raw)
    raw = re.sub(r"[A-Za-z]:/[^\s]+", "[path]", raw)
    return raw[:300]


def _safe_run_id(rid: str) -> bool:
    return bool(rid) and len(rid) <= 64 and rid.replace("-", "").replace("_", "").isalnum()


@app.route("/")
def index():
    resp = make_response(render_template("index.html",
        env_key_ok=_env_key_ok(), samples=_samples_for_template()))
    return _ensure_csrf_cookie(resp)


@app.route("/api/samples/<sid>")
def api_sample(sid: str):
    sid = (sid or "").strip().lower()
    if sid not in SAMPLES:
        return jsonify(error=f"Unknown sample: {sid}"), 404
    p = SAMPLE_DIR / f"sample_{sid}.json"
    if not p.is_file():
        return jsonify(error="Sample missing"), 404
    return jsonify(json.loads(p.read_text(encoding="utf-8")))


@app.route("/api/analyse", methods=["POST"])
def api_analyse():
    if not _csrf_check():
        return jsonify(error="CSRF token missing or invalid."), 403
    if not _analyse_lock.acquire(blocking=False):
        return jsonify(error="Another analysis is already running."), 429
    try:
        body = request.get_json(silent=True) or {}
        skip_ai = bool(body.get("skip_ai") or False)
        payload = body.get("wacc") or body
        if not isinstance(payload, dict) or not payload:
            return jsonify(error="wacc payload missing"), 400
        try:
            result = analyse(payload, skip_ai=skip_ai)
        except WaccInputError as e:
            return jsonify(error=str(e)), 422
        except Exception as e:
            log.exception("analyse failed")
            return jsonify(error=f"Internal error: {_scrub_error(e)}"), 500

        try:
            render_all(result.result, result.sensitivity,
                        CHART_OUTPUTS / result.run_id)
        except Exception:
            log.exception("chart render failed")

        out_payload = result.to_dict()
        try:
            _run_cache.save(result.run_id, out_payload)
        except Exception:
            log.exception("run cache save failed")
        try:
            com = out_payload.get("commentary") or {}
            stats = com.get("stats") or {}
            _cost_log.append(
                company_name=result.result.company_name,
                ticker=result.result.ticker,
                wacc=result.result.wacc,
                sector=result.result.sector,
                cost_usd=float(stats.get("cost_usd") or 0),
                model=stats.get("model") or "",
                elapsed_ms=result.elapsed_ms,
                skipped_ai=skip_ai,
            )
        except Exception:
            log.exception("cost log append failed")
        return jsonify(out_payload)
    finally:
        try: _analyse_lock.release()
        except RuntimeError: pass


@app.route("/api/export", methods=["POST"])
def api_export():
    if not _csrf_check():
        return jsonify(error="CSRF token missing or invalid."), 403
    rid = (request.form.get("run_id") or "").strip()
    if not _safe_run_id(rid):
        return jsonify(error="Invalid run id."), 400
    payload = _run_cache.get(rid)
    if payload is None:
        return jsonify(error="Run not cached."), 404

    from pipeline import AnalysisResult
    from wacc_ai import CallStats, WaccCommentary
    from wacc_maths import ComputationStep, WaccResult
    from wacc_schema import WaccInput

    inp_d = payload.get("inputs") or {}
    res_d = payload.get("result") or {}
    com_d = payload.get("commentary")

    inp_obj = WaccInput(**{k: inp_d.get(k, getattr(WaccInput, k, None))
                              for k in WaccInput.__dataclass_fields__.keys()
                              if k in inp_d})

    steps = [ComputationStep(**s) for s in (res_d.get("steps") or [])]
    fields = WaccResult.__dataclass_fields__.keys()
    rk = {k: res_d.get(k) for k in fields if k in res_d}
    rk["steps"] = steps
    rk["warnings"] = res_d.get("warnings") or []
    res_obj = WaccResult(**rk)

    com_obj = None
    if com_d:
        com_obj = WaccCommentary(
            headline=com_d.get("headline", ""),
            input_review=com_d.get("input_review", {}),
            alternatives=com_d.get("alternatives", []),
            warnings=com_d.get("warnings", []),
            provider=com_d.get("provider", "fallback"),
            stats=CallStats(**{k: v for k, v in (com_d.get("stats") or {}).items()
                                if k in CallStats.__dataclass_fields__}),
        )
    analysis_obj = AnalysisResult(
        run_id=rid, inputs=inp_obj, result=res_obj,
        sensitivity=payload.get("sensitivity"),
        commentary=com_obj,
        elapsed_ms=payload.get("elapsed_ms", 0),
        warnings=payload.get("warnings") or [],
    )

    chart_paths = {}
    for name in ("walk", "sensitivity", "capm"):
        p = CHART_OUTPUTS / rid / f"{name}.png"
        if p.is_file():
            chart_paths[name] = p

    try:
        xlsx = write_workbook(analysis_obj, OUTPUTS, charts=chart_paths)
        steps_csv = write_steps_csv(res_obj, OUTPUTS / f"workings_{rid}.csv")
        sens_csv = write_sensitivity_csv(payload.get("sensitivity") or {},
            OUTPUTS / f"sensitivity_{rid}.csv")
        com_csv = None
        if com_obj:
            com_csv = write_commentary_csv(com_obj,
                OUTPUTS / f"commentary_{rid}.csv")
    except Exception as e:
        log.exception("export failed")
        return jsonify(error=f"Export failed: {_scrub_error(e)}"), 500
    return jsonify(
        xlsx=xlsx.name, steps_csv=steps_csv.name,
        sensitivity_csv=sens_csv.name,
        commentary_csv=com_csv.name if com_csv else None,
    )


@app.route("/api/charts/<run_id>/<name>")
def api_chart(run_id: str, name: str):
    if not _safe_run_id(run_id):
        abort(400)
    if name not in {"walk.png", "sensitivity.png", "capm.png"}:
        abort(400)
    safe = safe_join(str(CHART_OUTPUTS), run_id, name)
    if not safe or not Path(safe).is_file():
        abort(404)
    return send_file(safe, mimetype="image/png")


@app.route("/api/download/<filename>")
def api_download(filename: str):
    safe = safe_join(str(OUTPUTS), secure_filename(filename))
    if not safe or not Path(safe).is_file():
        abort(404)
    return send_file(safe, as_attachment=True)


@app.errorhandler(413)
def too_large(_e):
    return jsonify(error=f"Request exceeds {MAX_REQUEST_BYTES // 1024} KB cap."), 413


@app.route("/favicon.ico")
def favicon():
    p = HERE / "static" / "favicon.svg"
    if p.is_file():
        return send_file(p)
    return ("", 204)


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=int(os.getenv("DAY22_PORT", "1022")))
    p.add_argument("--debug", action="store_true")
    args = p.parse_args(argv)
    log.info("Day 22 WACC on http://%s:%s", args.host, args.port)
    app.run(host=args.host, port=args.port, debug=args.debug, use_reloader=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
