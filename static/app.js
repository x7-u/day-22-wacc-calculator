// Day 22. WACC front-end.
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
const STORAGE_KEY = "day22.lastResult.v1";

function getCsrf() {
  const m = document.cookie.match(/(?:^|;\s*)csrf_token=([^;]+)/);
  return m ? decodeURIComponent(m[1]) : "";
}
function gbp(n, ccy = "GBP") {
  if (n === null || n === undefined || isNaN(n)) return `${ccy} n/a`;
  const sign = n < 0 ? "-" : "";
  return sign + ccy + " " + Math.abs(n).toLocaleString("en-GB",
    { minimumFractionDigits: 0, maximumFractionDigits: 0 });
}
function pct(x, d = 2) {
  if (x === null || x === undefined || isNaN(x)) return "n/a";
  return (x * 100).toFixed(d) + "%";
}
function num(n, d = 2) {
  if (n === null || n === undefined || isNaN(n)) return "n/a";
  return Number(n).toFixed(d);
}

let currentRunId = null;
let currentResult = null;

function setRunStatus(msg, ok = true) {
  const el = $("#run-status");
  if (!el) return;
  el.hidden = !msg;
  el.textContent = msg || "";
  el.style.borderLeftColor = ok ? "var(--green)" : "var(--red)";
}

function readForm() {
  const out = {};
  $$("#wacc-form [name]").forEach(el => {
    out[el.name] = el.type === "checkbox" ? el.checked : el.value;
  });
  return out;
}

function applyForm(values) {
  for (const k in values) {
    const el = $(`#wacc-form [name="${k}"]`);
    if (!el) continue;
    if (el.type === "checkbox") el.checked = !!values[k];
    else el.value = values[k];
  }
}

async function loadSample(sid) {
  setRunStatus("Loading sample...");
  try {
    const r = await fetch(`/api/samples/${encodeURIComponent(sid)}`);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const data = await r.json();
    applyForm(data);
    setRunStatus(`Sample loaded: ${sid}. Press COMPUTE WACC.`);
  } catch (e) {
    setRunStatus("Sample load failed: " + e.message, false);
  }
}

function renderStamp(r) {
  const formula = `W<sub>e</sub> ${pct(r.weight_equity, 1)} &middot; K<sub>e</sub> ${pct(r.cost_of_equity)} + ` +
                  `W<sub>d</sub> ${pct(r.weight_debt, 1)} &middot; K<sub>d</sub> ${pct(r.after_tax_cost_of_debt)} (after-tax)`;
  $("#wacc-stamp").innerHTML = `
    <div>
      <div class="lab">WACC</div>
      <div class="val">${pct(r.wacc)}</div>
    </div>
    <div class="formula">${formula}<br>
      ${r.company_name} (${r.sector.replace(/_/g, ' ')}) ${r.ticker ? `<strong>${r.ticker}</strong>` : ""}
    </div>`;
}

function renderKpis(r) {
  const cards = [
    {lab: "COST OF EQUITY (Ke)", val: pct(r.cost_of_equity),
     sub: `Rf ${pct(r.risk_free_rate)} + Beta ${num(r.beta)} x ERP ${pct(r.equity_risk_premium)}`,
     warning: !r.beta_in_sector_range},
    {lab: "AFTER-TAX Kd", val: pct(r.after_tax_cost_of_debt),
     sub: `${pct(r.pre_tax_cost_of_debt)} x (1 - ${pct(r.tax_rate, 0)})`,
     warning: false},
    {lab: "LEVERAGE (D / E+D)", val: pct(r.leverage_ratio, 1),
     sub: r.leverage_extreme ? "Extreme" : "Within bounds",
     warning: r.leverage_extreme},
    {lab: "SECTOR BETA RANGE",
     val: `${num(r.beta_sector_low, 1)} - ${num(r.beta_sector_high, 1)}`,
     sub: r.beta_in_sector_range ? "Beta in range" : "Beta OUT OF RANGE",
     warning: !r.beta_in_sector_range},
  ];
  $("#kpi-row").innerHTML = cards.map(c => `
    <div class="kpi-card ${c.warning ? 'warning' : ''}">
      <div class="lab">${c.lab}</div>
      <div class="val">${c.val}</div>
      <div class="sub">${c.sub}</div>
    </div>`).join("");
}

function renderCommentary(c) {
  const panel = $("#tab-commentary");
  if (!c) {
    panel.innerHTML = `<div class="empty">No commentary drafted.</div>`;
    return;
  }
  const reviewKeys = ["risk_free_rate", "beta", "equity_risk_premium",
                       "cost_of_debt", "tax_rate", "capital_structure"];
  const reviewHtml = reviewKeys.map(k => `
    <h3>${k.replace(/_/g, ' ')}</h3>
    <p>${c.input_review[k] || "(no comment)"}</p>`).join("");
  const alts = (c.alternatives || []).map(a => `<li>${a}</li>`).join("");
  panel.innerHTML = `
    <div class="commentary">
      <div class="headline">${c.headline || ""}</div>
      ${reviewHtml}
      <h3>Alternative approaches</h3>
      <ul class="alt-list">${alts}</ul>
      <div class="footer">
        Drafted by ${c.provider === "deepseek" ? "DeepSeek V4" : "deterministic fallback"}.
        Cost: USD ${(c.stats?.cost_usd || 0).toFixed(5)}.
      </div>
    </div>`;
}

function renderWorkings(r) {
  const rows = r.steps.map(s => {
    const valDisplay = s.kind === "input" || s.kind === "subtotal" || s.kind === "total"
      ? (Math.abs(s.value) < 10 ? pct(s.value) : gbp(s.value, r.base_currency))
      : num(s.value, 4);
    const fmtVal = s.label === "Beta" ? num(s.value, 2)
      : (Math.abs(s.value) >= 100 ? gbp(s.value, r.base_currency) : pct(s.value));
    return `
      <tr class="${s.kind === 'total' ? 'total' : (s.kind === 'subtotal' ? 'subtotal' : '')}">
        <td>${s.label}</td>
        <td class="num">${fmtVal}</td>
        <td class="formula">${s.formula || ""}</td>
      </tr>`;
  }).join("");
  $("#tab-workings").innerHTML = `
    <table class="fin-table">
      <thead><tr><th>STEP</th><th class="num">VALUE</th><th>FORMULA</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>`;
}

function renderSensitivity(payload) {
  const sens = payload.sensitivity;
  if (!sens) {
    $("#tab-sensitivity").innerHTML = `<div class="empty">No sensitivity data.</div>`;
    return;
  }
  const betas = sens.betas || [];
  const levers = sens.levers || [];
  const grid = sens.wacc || [];
  const ci = Math.floor(betas.length / 2);
  const cj = Math.floor(levers.length / 2);
  const headers = betas.map(b => `<th>Beta ${num(b, 2)}</th>`).join("");
  const rows = grid.map((row, i) => {
    const cells = row.map((v, j) => {
      const cls = (i === cj && j === ci) ? "centre" : "";
      return `<td class="${cls}">${pct(v)}</td>`;
    }).join("");
    return `<tr><th>${(levers[i] * 100).toFixed(0)}% D</th>${cells}</tr>`;
  }).join("");
  $("#tab-sensitivity").innerHTML = `
    <table class="sens-grid">
      <thead><tr><th></th>${headers}</tr></thead>
      <tbody>${rows}</tbody>
    </table>
    <p style="font-size:13px;color:var(--ink-mute);margin-top:14px;font-style:italic">
      Centre cell (highlighted) is the baseline WACC. Rows step the debt
      weight by 10pp; columns step the beta by 15%. The full 5x5 grid is
      exported to CSV.
    </p>`;
}

function renderCharts(rid) {
  $("#ch-walk").src = `/api/charts/${rid}/walk.png?t=${Date.now()}`;
  $("#ch-capm").src = `/api/charts/${rid}/capm.png?t=${Date.now()}`;
  $("#ch-sens").src = `/api/charts/${rid}/sensitivity.png?t=${Date.now()}`;
}

function renderResult(payload) {
  currentRunId = payload.run_id;
  currentResult = payload;
  $("#empty").hidden = true;
  $("#result").hidden = false;
  renderStamp(payload.result);
  renderKpis(payload.result);
  renderCommentary(payload.commentary);
  renderWorkings(payload.result);
  renderSensitivity(payload);
  renderCharts(payload.run_id);
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(payload)); } catch (e) {}
}

function activateTab(name) {
  $$(".tab").forEach(t => t.classList.toggle("active", t.dataset.tab === name));
  ["commentary", "workings", "sensitivity", "charts"].forEach(n => {
    const p = $(`#tab-${n}`);
    if (p) p.hidden = (n !== name);
  });
}

async function runCompute(e) {
  if (e) e.preventDefault();
  const form = readForm();
  const skipAi = $("#f-skip-ai").checked;
  const btn = $("#run-btn");
  btn.disabled = true;
  setRunStatus("Computing WACC...");
  try {
    const r = await fetch("/api/analyse", {
      method: "POST", credentials: "same-origin",
      headers: {"Content-Type": "application/json", "X-CSRF-Token": getCsrf()},
      body: JSON.stringify({wacc: form, skip_ai: skipAi}),
    });
    if (!r.ok) {
      const err = await r.json().catch(() => ({error: r.statusText}));
      throw new Error(err.error || `HTTP ${r.status}`);
    }
    const payload = await r.json();
    renderResult(payload);
    setRunStatus(`OK. Run ${payload.run_id}. ${payload.elapsed_ms} ms.`);
  } catch (err) {
    setRunStatus("Failed: " + err.message, false);
  } finally {
    btn.disabled = false;
  }
}

async function runExport(e) {
  e.preventDefault();
  if (!currentRunId) { setRunStatus("Compute WACC first.", false); return; }
  setRunStatus("Building exports...");
  try {
    const fd = new FormData(); fd.append("run_id", currentRunId);
    const r = await fetch("/api/export", {
      method: "POST", credentials: "same-origin",
      headers: {"X-CSRF-Token": getCsrf()}, body: fd,
    });
    if (!r.ok) {
      const err = await r.json().catch(() => ({error: r.statusText}));
      throw new Error(err.error || `HTTP ${r.status}`);
    }
    const data = await r.json();
    const map = {
      "dl-xlsx": data.xlsx, "dl-steps": data.steps_csv,
      "dl-sens": data.sensitivity_csv, "dl-com": data.commentary_csv,
    };
    const fname = map[e.currentTarget.id];
    if (!fname) { setRunStatus("Export complete."); return; }
    window.location.href = `/api/download/${encodeURIComponent(fname)}`;
    setRunStatus(`Downloaded ${fname}.`);
  } catch (err) {
    setRunStatus("Export failed: " + err.message, false);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  $("#wacc-form").addEventListener("submit", runCompute);
  $$(".chip[data-sample]").forEach(c =>
    c.addEventListener("click", () => loadSample(c.dataset.sample)));
  $$(".tab").forEach(t =>
    t.addEventListener("click", () => activateTab(t.dataset.tab)));
  ["dl-xlsx", "dl-steps", "dl-sens", "dl-com"].forEach(id => {
    const b = $(`#${id}`); if (b) b.addEventListener("click", runExport);
  });
  try {
    const cached = localStorage.getItem(STORAGE_KEY);
    if (cached) {
      const payload = JSON.parse(cached);
      if (payload?.result) {
        applyForm(payload.inputs || {});
        renderResult(payload);
        setRunStatus(`Restored cached run ${payload.run_id}.`);
      }
    }
  } catch (e) {}
});
