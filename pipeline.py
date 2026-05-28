"""Day 22. WACC orchestrator."""
from __future__ import annotations

import hashlib
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any

from wacc_ai import WaccCommentary, commentary as draft_commentary
from wacc_maths import WaccResult, compute, sensitivity_table
from wacc_schema import WaccInput, parse_inputs

log = logging.getLogger(__name__)


@dataclass
class AnalysisResult:
    run_id: str
    inputs: WaccInput
    result: WaccResult
    sensitivity: dict | None = None
    commentary: WaccCommentary | None = None
    elapsed_ms: int = 0
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "inputs": self.inputs.to_dict(),
            "result": self.result.to_dict(),
            "sensitivity": self.sensitivity,
            "commentary": self.commentary.to_dict() if self.commentary else None,
            "elapsed_ms": self.elapsed_ms,
            "warnings": self.warnings,
        }


def _deterministic_run_id(inp: WaccInput) -> str:
    d = inp.to_dict()
    d.pop("notes", None)
    blob = json.dumps(d, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:12]


def analyse(raw: dict[str, Any] | WaccInput, *,
            skip_ai: bool = False,
            api_key: str | None = None,
            model: str | None = None,
            run_id: str | None = None) -> AnalysisResult:
    t0 = time.monotonic()
    inp = raw if isinstance(raw, WaccInput) else parse_inputs(raw)
    rid = run_id or _deterministic_run_id(inp)
    res = compute(inp)
    sens = sensitivity_table(inp)

    com: WaccCommentary | None = None
    if skip_ai:
        from wacc_ai import fallback_commentary
        com = fallback_commentary(res)
    else:
        com = draft_commentary(res, api_key=api_key, model=model)

    elapsed = int((time.monotonic() - t0) * 1000)
    warnings = list(res.warnings)
    if com and com.warnings:
        warnings.extend(com.warnings)
    return AnalysisResult(
        run_id=rid, inputs=inp, result=res,
        sensitivity=sens, commentary=com,
        elapsed_ms=elapsed, warnings=warnings,
    )
