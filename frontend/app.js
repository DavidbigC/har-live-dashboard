// HAR Application dashboard — auto-refreshing client.
const REFRESH_MS = 60_000;

const fmt = {
  money: (x) => x == null ? "—" : Number(x).toLocaleString(undefined, {maximumFractionDigits: 2}),
  pct:   (x, d=2) => x == null ? "—" : (Number(x) >= 0 ? "+" : "") + Number(x).toFixed(d) + "%",
  num:   (x, d=2) => x == null ? "—" : Number(x).toFixed(d),
  ts:    (ms) => ms ? new Date(ms).toISOString().replace("T"," ").substr(0,16) + " UTC" : "—",
};

function intentClass(side, struct) {
  if (side === "LONG"  && struct === "STRADDLE") return "long-strad";
  if (side === "SHORT" && struct === "STRADDLE") return "short-strad";
  if (side === "LONG"  && struct === "STRANGLE") return "long-strang";
  if (side === "SHORT" && struct === "STRANGLE") return "short-strang";
  return "";
}
function intentColor(side, struct) {
  if (side === "LONG"  && struct === "STRADDLE") return "#16a34a";
  if (side === "SHORT" && struct === "STRADDLE") return "#dc2626";
  if (side === "LONG"  && struct === "STRANGLE") return "#0891b2";
  return "#7c3aed";
}

function renderTicket(div, pick) {
  if (!pick) {
    div.innerHTML = `<div class="stand-aside"><b>Stand aside.</b> No qualifying trade right now (no regime cell passed the trustworthy + VRP-direction gate).</div>`;
    return;
  }
  const c = intentClass(pick.side, pick.structure);
  const col = intentColor(pick.side, pick.structure);
  const action = pick.side === "LONG" ? "BUY" : "SELL";
  const strikes = pick.structure === "STRADDLE"
    ? `<b>K (ATM)</b>: ${fmt.money(pick.strike_atm)}`
    : `<b>K_call</b>: ${fmt.money(pick.strike_up)} &nbsp; <b>K_put</b>: ${fmt.money(pick.strike_dn)}`;
  const exitMs = pick.ts_ms + pick.horizon_h * 3600 * 1000;
  div.innerHTML = `
    <div class="ticket ${c}">
      <div class="tk-head">
        <span class="tk-asset">${pick.asset}</span>
        <span class="tk-intent" style="background:${col}">${pick.intent}</span>
        <span class="tk-h">${pick.horizon_d}d</span>
        <span class="tk-when">opened ${fmt.ts(pick.ts_ms)} → expires ${fmt.ts(exitMs)}</span>
      </div>
      <div class="tk-row"><b>Action</b>: <code>${action} ${pick.structure}</code> @ spot ${fmt.money(pick.spot)}</div>
      <div class="tk-row">${strikes}</div>
      <div class="tk-row"><b>IV at entry</b>: ${fmt.num(pick.iv_atm_pct,1)}% &nbsp; <b>HAR forecast RV</b>: ${fmt.num(pick.forecast_rv_pct,1)}% &nbsp; <b>VRP</b>: ${fmt.pct(pick.vrp_vol_pts/1,1).replace("%"," vol pts")}</div>
      <div class="tk-row"><b>Expected edge</b>: ${fmt.pct(pick.expected_edge_pct_spot,3)} of spot &nbsp; <b>Hist. win</b>: ${fmt.num(pick.expected_win_rate*100,0)}% &nbsp; <b>Sharpe/trade</b>: ${fmt.num(pick.sharpe_per_trade,2)} &nbsp; <b>n</b>: ${pick.historical_n}</div>
      <div class="tk-row"><b>Regime</b>: <code>${pick.regime}</code></div>
      <div class="tk-rationale">${pick.rationale ?? ""}</div>
    </div>`;
}

async function loadAsset(asset, chartDiv, ticketDiv, source = "hyperliquid") {
  const r = await fetch(`/api/candles?asset=${asset}&source=${source}&minutes=240`);
  const j = await r.json();
  const x = j.rows.map(d => new Date(d.ts_ms));
  const trace = {
    x, open: j.rows.map(d=>d.open), high: j.rows.map(d=>d.high),
    low: j.rows.map(d=>d.low), close: j.rows.map(d=>d.close),
    type: "candlestick", name: asset,
    increasing: { line: { color: "#16a34a" } },
    decreasing: { line: { color: "#dc2626" } },
  };
  Plotly.newPlot(chartDiv, [trace], {
    margin: {l:48,r:18,t:18,b:36}, template: "plotly_white",
    xaxis: { rangeslider: { visible: false } },
    yaxis: { title: "spot" },
  }, {displayModeBar: false, responsive: true});
}

async function loadDvol() {
  const r1 = await fetch(`/api/dvol?asset=BTC&minutes=240`);
  const r2 = await fetch(`/api/dvol?asset=ETH&minutes=240`);
  const a = (await r1.json()).rows;
  const b = (await r2.json()).rows;
  Plotly.newPlot("dvol-chart", [
    { x: a.map(d=>new Date(d.ts_ms)), y: a.map(d=>d.close),
      mode: "lines", name: "BTC DVOL", line: {color: "#f59e0b", width: 2} },
    { x: b.map(d=>new Date(d.ts_ms)), y: b.map(d=>d.close),
      mode: "lines", name: "ETH DVOL", line: {color: "#2563eb", width: 2} },
  ], {
    margin: {l:48,r:18,t:18,b:36}, template: "plotly_white",
    yaxis: { title: "vol % ann" }, legend: { orientation: "h", y: 1.1 },
  }, {displayModeBar: false, responsive: true});
}

async function loadStrategy() {
  const r = await fetch(`/api/strategy/latest`);
  const j = await r.json();
  const rows = j.rows || [];
  const top = { ETH: null, BTC: null };
  for (const row of rows) {
    if (row.rank === 1 && top[row.asset] == null) top[row.asset] = row;
  }
  renderTicket(document.getElementById("eth-ticket"), top.ETH);
  renderTicket(document.getElementById("btc-ticket"), top.BTC);

  const t = document.getElementById("strategy-table");
  if (!rows.length) { t.innerHTML = `<div class="muted">No strategy snapshot yet.</div>`; return; }
  let html = `<table><thead><tr>
    <th>Asset</th><th>Rank</th><th>Intent</th><th>Horizon (d)</th>
    <th>VRP (pts)</th><th>Edge</th><th>Win</th><th>Sharpe</th><th>n</th><th>Regime</th>
  </tr></thead><tbody>`;
  for (const r of rows) {
    html += `<tr>
      <td>${r.asset}</td><td>${r.rank}</td><td>${r.intent}</td>
      <td>${fmt.num(r.horizon_d,1)}</td>
      <td>${fmt.num(r.vrp_vol_pts,1)}</td>
      <td>${fmt.pct(r.expected_edge_pct_spot,3)}</td>
      <td>${fmt.num((r.expected_win_rate||0)*100,0)}%</td>
      <td>${fmt.num(r.sharpe_per_trade,2)}</td>
      <td>${r.historical_n}</td>
      <td><code>${r.regime}</code></td>
    </tr>`;
  }
  html += `</tbody></table>`;
  t.innerHTML = html;
}

async function loadRuns() {
  const r = await fetch(`/api/runs?limit=12`);
  const rows = (await r.json()).rows || [];
  const t = document.getElementById("runs-table");
  if (!rows.length) { t.innerHTML = `<div class="muted">No runs yet.</div>`; return; }
  let h = `<table><thead><tr><th>Job</th><th>When</th><th>Status</th><th>Rows</th><th>Detail</th></tr></thead><tbody>`;
  for (const r of rows) {
    const colour = r.status === "ok" ? "#065f46" : "#92400e";
    h += `<tr>
      <td><code>${r.job}</code></td>
      <td>${fmt.ts(r.ts_ms)}</td>
      <td style="color:${colour}">${r.status}</td>
      <td>${r.rows ?? 0}</td>
      <td class="muted" style="text-align:left">${r.detail ?? ""}</td>
    </tr>`;
  }
  h += `</tbody></table>`;
  t.innerHTML = h;
}

async function loadHealth() {
  const pill = document.getElementById("health-pill");
  const tickEl = document.getElementById("last-tick");
  try {
    const r = await fetch(`/api/health`);
    const j = await r.json();
    pill.textContent = `OK · ${j.stats.candles_1m} candles · ${j.stats.dvol_1m} DVOL`;
    pill.classList.add("status-ok"); pill.classList.remove("status-bad");
    tickEl.textContent = `last candle: ${fmt.ts(j.stats.latest_candle_ts)}`;
  } catch (e) {
    pill.textContent = "API error"; pill.classList.add("status-bad");
  }
}

async function refreshAll() {
  await loadHealth();
  await Promise.all([
    loadAsset("ETH", "eth-chart", "eth-ticket"),
    loadAsset("BTC", "btc-chart", "btc-ticket"),
    loadDvol(),
    loadStrategy(),
    loadRuns(),
  ]);
}

document.getElementById("refresh-btn").addEventListener("click", async (e) => {
  e.target.disabled = true; e.target.textContent = "Evaluating…";
  try {
    await fetch(`/api/strategy/refresh`, { method: "POST" });
    await refreshAll();
  } finally {
    e.target.disabled = false; e.target.textContent = "Re-evaluate strategy now";
  }
});

refreshAll();
setInterval(refreshAll, REFRESH_MS);
