/* Live TokenBoard bindings — override screenshot-frozen renderers. */
/* DOM helper */
const $ = (id) => document.getElementById(id);

/* Tooltip helper */
const tooltipEl = $("global-tooltip");
function showTooltip(html, x, y) {
  if (!tooltipEl) return;
  tooltipEl.innerHTML = html;
  tooltipEl.style.opacity = "1";
  const rect = tooltipEl.getBoundingClientRect();
  const posX = Math.min(x + 14, window.innerWidth - rect.width - 16);
  const posY = Math.min(y + 14, window.innerHeight - rect.height - 16);
  tooltipEl.style.left = Math.max(12, posX) + "px";
  tooltipEl.style.top = Math.max(12, posY) + "px";
}
function hideTooltip() {
  if (tooltipEl) tooltipEl.style.opacity = "0";
}

/* Exact formatters */
function formatTokens(n) {
  if (n === undefined || n === null) return "0";
  if (n >= 1e12) return (n / 1e12).toFixed(2) + " T";
  if (n >= 1e9) return (n / 1e9).toFixed(2) + " B";
  if (n >= 1e6) return (n / 1e6).toFixed(1) + " M";
  if (n >= 1e3) return (n / 1e3).toFixed(1) + " k";
  return String(n);
}
function formatExactNumber(n) {
  return Number(n || 0).toLocaleString("en-US");
}
function triggerBarAnimations() {
  document.querySelectorAll("[data-target-width]").forEach((el) => {
    el.style.width = el.dataset.targetWidth + "%";
  });
}

let DATA = (typeof EMBEDDED_DATA !== "undefined") ? EMBEDDED_DATA : { summary: {}, entries: [], daily: [], monthly: [], hourly: [] };
const chartState = { gran: "day", win: "30" };

function fmtUsd(n) {
  const v = Number(n || 0);
  return (v < 0 ? "-$" : "$") + Math.abs(v).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function fmtDuration(ms) {
  const h = (Number(ms || 0) / 3600000);
  if (h >= 100) return h.toFixed(0);
  return h.toFixed(1);
}

function parseTs(raw) {
  if (!raw) return 0;
  if (raw instanceof Date) return raw.getTime();
  const s = String(raw);
  if (/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/.test(s)) return Date.parse(s.replace(" ", "T") + ":00Z");
  if (/^\d{4}-\d{2}$/.test(s)) return Date.parse(s + "-01T00:00:00Z");
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return Date.parse(s + "T00:00:00Z");
  const t = Date.parse(s);
  return Number.isNaN(t) ? 0 : t;
}

function windowStartMs() {
  if (chartState.win === "all") return 0;
  const days = Number(chartState.win);
  return Date.now() - days * 86400000;
}

function windowLabel() {
  return {
    "7": "7D", "30": "30D", "90": "90D", "180": "180D", "all": "ALL TIME",
  }[chartState.win] || chartState.win;
}

function getHeroWindowData() {
  const start = windowStartMs();
  let tokens = 0, msgs = 0, list = 0;
  (DATA.daily || []).forEach((d) => {
    if (parseTs(d.date) < start) return;
    tokens += Number(d.tokens || 0);
    msgs += Number(d.messages || 0);
    list += Number(d.cost || 0);
  });
  const s = DATA.summary || {};
  const a = s.analytics || {};
  const ratio = a.absorbed_ratio != null ? Number(a.absorbed_ratio) : 0;
  return { tokens, msgs, list, absorbed: list * ratio };
}

function isoWeekKey(ms) {
  const d = new Date(ms);
  const utc = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()));
  const day = utc.getUTCDay() || 7;
  utc.setUTCDate(utc.getUTCDate() + 4 - day);
  const yearStart = new Date(Date.UTC(utc.getUTCFullYear(), 0, 1));
  const week = Math.ceil((((utc - yearStart) / 86400000) + 1) / 7);
  return `${utc.getUTCFullYear()}-W${String(week).padStart(2, "0")}`;
}

function niceTicks(maxVal) {
  if (!(maxVal > 0)) return { max: 1, ticks: [{ v: 0, label: "0" }] };
  const exp = Math.pow(10, Math.floor(Math.log10(maxVal)));
  const stepCandidates = [1, 2, 2.5, 5, 10].map((n) => n * exp);
  let step = stepCandidates[0];
  for (const c of stepCandidates) {
    if (maxVal / c <= 4) { step = c; break; }
    step = c;
  }
  const top = Math.ceil(maxVal / step) * step;
  const ticks = [];
  for (let v = top; v >= 0; v -= step) ticks.push({ v, label: formatTokens(v) });
  return { max: top, ticks };
}

function bindSeg(id, attr, stateKey, onChange) {
  const root = $(id);
  if (!root) return;
  root.addEventListener("click", (e) => {
    const btn = e.target.closest(".seg-btn");
    if (!btn || btn.disabled) return;
    const val = btn.dataset[attr];
    if (!val) return;
    chartState[stateKey] = val;
    root.querySelectorAll(".seg-btn").forEach((b) => b.classList.toggle("active", b === btn));
    onChange(val);
  });
}

async function loadLiveData() {
  try {
    const res = await fetch("/api/data", { cache: "no-store" });
    if (!res.ok) throw new Error(String(res.status));
    const json = await res.json();
    if (json && !json.error) DATA = json;
  } catch (_) {
    /* keep fallback snapshot */
  }
}

function renderHeroAndMoneyStory() {
  const s = DATA.summary || {};
  const w = getHeroWindowData();
  const tokens = w.tokens;
  const winLabel = windowLabel();
  const unitEl = document.querySelector(".hero-unit");
  if (tokens >= 1e9) {
    $("kpi-total-tokens").textContent = (tokens / 1e9).toFixed(2);
    if (unitEl) unitEl.textContent = "B tokens";
  } else if (tokens >= 1e6) {
    $("kpi-total-tokens").textContent = (tokens / 1e6).toFixed(1);
    if (unitEl) unitEl.textContent = "M tokens";
  } else {
    $("kpi-total-tokens").textContent = formatTokens(tokens);
    if (unitEl) unitEl.textContent = "tokens";
  }
  const heroLabel = document.querySelector(".hero-label");
  if (heroLabel) heroLabel.textContent = `Tokens consumed · ${winLabel}`;
  const sources = s.sources_detected ?? Object.keys(s.clients || {}).length;
  $("kpi-messages-sources").innerHTML = `${formatExactNumber(w.msgs)} messages · <strong>${sources} sources</strong> detected`;
  $("kpi-list-price").textContent = fmtUsd(w.list);
  $("kpi-absorbed-value").textContent = fmtUsd(w.absorbed);
  $("kpi-out-of-pocket").textContent = fmtUsd(Math.max(0, w.list - w.absorbed));
  const stamp = $("scan-timestamp");
  if (stamp && s.generated_at) {
    const d = new Date(s.generated_at);
    stamp.textContent = Number.isNaN(d.getTime())
      ? `last scan · ${s.generated_at}`
      : `last scan · ${d.toLocaleString()}`;
  }
}

function getConsumptionSeries() {
  const start = windowStartMs();
  const gran = chartState.gran;
  if (gran === "hour") {
    return (DATA.hourly || []).map((row) => {
      const ts = Array.isArray(row) ? row[0] : row.ts || row.hour;
      const tokens = Array.isArray(row) ? row[1] : row.tokens;
      const messages = Array.isArray(row) ? row[2] : row.messages;
      return { date: String(ts), label: String(ts).slice(5, 16), tokens: Number(tokens || 0), messages: Number(messages || 0), ms: parseTs(ts) };
    }).filter((x) => x.ms >= start);
  }
  if (gran === "month") {
    return (DATA.monthly || []).map((m) => {
      const ms = parseTs(m.month);
      const tokens = Number(m.tokens ?? ((m.input || 0) + (m.output || 0) + (m.cacheRead || 0) + (m.cacheWrite || 0) + (m.reasoning || 0)));
      return { date: m.month, label: m.month, tokens, messages: Number(m.messageCount || m.messages || 0), ms };
    }).filter((x) => x.ms >= start);
  }
  const daily = (DATA.daily || []).map((d) => ({
    date: d.date,
    label: d.date.slice(5),
    tokens: Number(d.tokens || 0),
    messages: Number(d.messages || 0),
    ms: parseTs(d.date),
  })).filter((x) => x.ms >= start);
  if (gran !== "week") return daily;
  const weeks = new Map();
  daily.forEach((d) => {
    const key = isoWeekKey(d.ms);
    const cur = weeks.get(key) || { date: key, label: key, tokens: 0, messages: 0, ms: d.ms };
    cur.tokens += d.tokens;
    cur.messages += d.messages;
    if (d.ms < cur.ms) cur.ms = d.ms;
    weeks.set(key, cur);
  });
  return [...weeks.values()].sort((a, b) => a.ms - b.ms);
}

function renderConsumptionChart() {
  const container = $("consumption-chart-box");
  const series = getConsumptionSeries();
  const n = series.length;
  const sub = document.querySelector(".panel-subtitle");
  const granLabel = { hour: "Hourly", day: "Daily", week: "Weekly", month: "Monthly" }[chartState.gran] || "Daily";
  if (sub) sub.textContent = `${granLabel} token volume (linear scale)`;
  if (!n) {
    container.innerHTML = '<div style="padding:40px;text-align:center;color:var(--text-muted);">No data available for this range</div>';
    $("chart-meta-hint").textContent = `${granLabel} · empty`;
    return;
  }
  const first = series[0].date;
  $("chart-meta-hint").textContent = `${n} ${chartState.gran} buckets · since ${first}`;

  const W = 960;
  const H = 220;
  const padLeft = 60;
  const padRight = 20;
  const padTop = 20;
  const padBottom = 28;
  const innerW = W - padLeft - padRight;
  const innerH = H - padTop - padBottom;
  const peak = Math.max(...series.map((s) => s.tokens), 0);
  const { max: maxVal, ticks: yTicks } = niceTicks(peak * 1.05);

  let gridSvg = "";
  yTicks.forEach((tick) => {
    const yPos = padTop + innerH - (tick.v / maxVal) * innerH;
    const lineClass = tick.v === 0 ? "chart-baseline" : "chart-grid-line";
    gridSvg += `<line x1="${padLeft}" x2="${W - padRight}" y1="${yPos.toFixed(1)}" y2="${yPos.toFixed(1)}" class="${lineClass}" />`;
    gridSvg += `<text class="chart-axis-text" x="${padLeft - 12}" y="${(yPos + 4).toFixed(1)}" text-anchor="end">${tick.label}</text>`;
  });

  const slotWidth = innerW / n;
  const barWidth = Math.max(1.5, slotWidth * 0.65);
  const labelCount = Math.min(6, n);
  const labelStep = Math.max(1, Math.floor((n - 1) / Math.max(1, labelCount - 1)));
  let xLabelsSvg = "";
  for (let idx = 0; idx < n; idx += labelStep) {
    const item = series[idx];
    const xPos = padLeft + idx * slotWidth + slotWidth / 2;
    xLabelsSvg += `<text class="chart-axis-text" x="${xPos.toFixed(1)}" y="${(H - 6).toFixed(1)}" text-anchor="middle">${item.label}</text>`;
  }

  let barsSvg = "";
  series.forEach((item, i) => {
    const xPos = padLeft + i * slotWidth + (slotWidth - barWidth) / 2;
    const isPeak = peak > 0 && item.tokens === peak;
    const isZero = item.tokens === 0;
    const barH = isZero ? 2 : Math.max(3, (item.tokens / maxVal) * innerH);
    const yPos = padTop + innerH - barH;
    const barClass = isPeak ? "chart-bar-peak" : (isZero ? "chart-bar-stub" : "chart-bar-active");
    barsSvg += `
      <g class="chart-bar-group" data-idx="${i}">
        <rect x="${xPos.toFixed(1)}" y="${yPos.toFixed(1)}" width="${barWidth.toFixed(1)}" height="${barH.toFixed(1)}" rx="2" class="${barClass}" />
        <rect x="${(padLeft + i * slotWidth).toFixed(1)}" y="${padTop}" width="${slotWidth.toFixed(1)}" height="${innerH}" fill="transparent" class="hover-hitbox" data-idx="${i}" />
      </g>`;
  });

  container.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" id="main-consumption-svg">
      ${gridSvg}
      ${barsSvg}
      ${xLabelsSvg}
      <line id="chart-crosshair" y1="${padTop}" y2="${padTop + innerH}" stroke="rgba(52,211,153,0.4)" stroke-width="1.5" stroke-dasharray="3 3" style="display:none" />
    </svg>`;

  const crosshair = $("chart-crosshair");
  container.querySelectorAll(".hover-hitbox").forEach((hitbox) => {
    hitbox.addEventListener("mousemove", (e) => {
      const idx = Number(hitbox.dataset.idx);
      const item = series[idx];
      if (!item) return;
      const slotCenter = padLeft + idx * slotWidth + slotWidth / 2;
      crosshair.setAttribute("x1", slotCenter);
      crosshair.setAttribute("x2", slotCenter);
      crosshair.style.display = "block";
      showTooltip(
        `<strong>${item.date}</strong><br><span class="tip-accent">${formatTokens(item.tokens)}</span> tokens · ${formatExactNumber(item.messages)} messages`,
        e.clientX,
        e.clientY,
      );
    });
    hitbox.addEventListener("mouseleave", () => {
      crosshair.style.display = "none";
      hideTooltip();
    });
  });
}

function renderRuntimeMetrics() {
  const a = DATA.summary?.analytics || {};
  const tm = a.time_metrics || {};
  const peak = a.peak_day || {};
  const tiles = [
    { label: "Active streak", value: String(a.active_day_streak ?? 0), unit: "days", valClass: "mint", note: "consecutive active days" },
    { label: "Peak day", value: formatTokens(peak.tokens || 0), unit: "", valClass: "", note: peak.date ? `${peak.date} · ${formatExactNumber(peak.messages || 0)} msgs` : "no peak" },
    { label: "Agent runtime", value: fmtDuration(tm.totalActiveTimeMs), unit: "hours", valClass: "sky", note: `${formatExactNumber(tm.sessionCount || 0)} sessions recorded` },
    { label: "Concurrency", value: String(tm.maxConcurrentSessions ?? 0), unit: "agents", valClass: "", note: "peak parallel sessions" },
    { label: "Longest session", value: fmtDuration(tm.longestContinuousMs), unit: "hours", valClass: "", note: "continuous run duration" },
    { label: "Usage velocity", value: `×${Number(a.burn_ratio || 0).toFixed(2)}`, unit: "", valClass: "amber", note: "7d vs 30d daily burn" },
  ];
  $("runtime-metrics-grid").innerHTML = tiles.map((t) => `
    <div class="stat-tile">
      <div class="stat-label">${t.label}</div>
      <div class="stat-value ${t.valClass}">${t.value}${t.unit ? `<span class="stat-unit">${t.unit}</span>` : ""}</div>
      <div class="stat-note">${t.note}</div>
    </div>`).join("");
}

const TOKEN_TYPES = [
  { key: "cacheRead", label: "Cache Read", color: "var(--cat-cache-read)", css: "#34D399" },
  { key: "input", label: "Input", color: "var(--cat-input)", css: "#38BDF8" },
  { key: "output", label: "Output", color: "var(--cat-output)", css: "#FBBF24" },
  { key: "cacheWrite", label: "Cache Write", color: "var(--cat-cache-write)", css: "#A78BFA" },
  { key: "reasoning", label: "Reasoning", color: "var(--cat-reasoning)", css: "#F472B6" },
];

function renderTokenComposition() {
  const t = DATA.summary?.totals || {};
  const parts = [
    { name: "cache read", count: Number(t.cacheRead || 0), color: "var(--cat-cache-read)" },
    { name: "input", count: Number(t.input || 0), color: "var(--cat-input)" },
    { name: "output", count: Number(t.output || 0), color: "var(--cat-output)" },
    { name: "cache write", count: Number(t.cacheWrite || 0), color: "var(--cat-cache-write)" },
    { name: "reasoning", count: Number(t.reasoning || 0), color: "var(--cat-reasoning)" },
  ];
  const total = parts.reduce((s, p) => s + p.count, 0) || 1;
  const categories = parts.map((p) => ({ ...p, pct: (p.count / total) * 100 }));
  const radius = 62;
  const circumference = 2 * Math.PI * radius;
  let accumulatedOffset = 0;
  let pathsSvg = "";
  categories.forEach((cat) => {
    const strokeDash = (cat.pct / 100) * circumference;
    const strokeGap = circumference - strokeDash;
    pathsSvg += `<circle class="donut-seg" cx="80" cy="80" r="${radius}" fill="none" stroke="${cat.color}" stroke-width="18" stroke-dasharray="${strokeDash} ${strokeGap}" stroke-dashoffset="${-accumulatedOffset}" transform="rotate(-90 80 80)"></circle>`;
    accumulatedOffset += strokeDash;
  });
  const donut = $("composition-donut-svg");
  if (donut) donut.innerHTML = `<g>${pathsSvg}</g>`;
  const centerVal = $("donut-center-val");
  const centerLbl = $("donut-center-lbl");
  if (centerVal) centerVal.textContent = formatTokens(total);
  if (centerLbl) centerLbl.textContent = "All Tokens";
  const table = $("composition-table-rows");
  if (table) {
    table.innerHTML = categories.map((cat) => `
      <div class="comp-row">
        <span class="comp-dot" style="background:${cat.color}"></span>
        <span class="comp-name">${cat.name}</span>
        <span class="comp-val">${formatTokens(cat.count)}</span>
        <span class="comp-pct">${cat.pct.toFixed(1)}%</span>
      </div>`).join("");
  }
}

function renderCompositionSourceMatrix() {
  const wrap = $("composition-source-view");
  if (!wrap) return;
  const byClient = new Map();
  (DATA.entries || []).forEach((e) => {
    const k = e.client || "unknown";
    let row = byClient.get(k);
    if (!row) {
      row = { cacheRead: 0, input: 0, output: 0, cacheWrite: 0, reasoning: 0, total: 0 };
      byClient.set(k, row);
    }
    TOKEN_TYPES.forEach((t) => { row[t.key] += Number(e[t.key] || 0); });
    row.total += Number(e.tokens || 0);
  });
  const rows = [...byClient.entries()]
    .map(([name, r]) => ({ name, ...r }))
    .sort((a, b) => b.total - a.total);
  const totals = TOKEN_TYPES.map((t) => rows.reduce((s, r) => s + r[t.key], 0));
  const grandTotal = rows.reduce((s, r) => s + r.total, 0) || 1;
  const maxCell = Math.max(...totals, 1);

  const head = `<tr><th class="col-src">Source</th>${TOKEN_TYPES.map((t) => `<th>${t.label}</th>`).join("")}<th>Total</th><th>Share</th></tr>`;
  const body = rows.map((r) => {
    const cells = TOKEN_TYPES.map((t, i) => {
      const v = r[t.key];
      const barW = Math.round((v / maxCell) * 40);
      return `<td>${barW > 0 ? `<span class="cell-bar" style="width:${barW}px;background:${t.css}"></span>` : ""}${v > 0 ? formatTokens(v) : "—"}</td>`;
    }).join("");
    return `<tr><td class="col-src">${r.name}</td>${cells}<td>${formatTokens(r.total)}</td><td>${((r.total / grandTotal) * 100).toFixed(1)}%</td></tr>`;
  }).join("");
  const totalRow = `<tr class="comp-row-total"><td class="col-src">Total</td>${TOKEN_TYPES.map((t, i) => `<td>${formatTokens(totals[i])}</td>`).join("")}<td>${formatTokens(grandTotal)}</td><td>100%</td></tr>`;
  wrap.innerHTML = `<table class="comp-matrix">${head}${body}${totalRow}</table>`;
}

function setCompositionView(view) {
  const typeView = $("composition-type-view");
  const srcView = $("composition-source-view");
  const sub = $("composition-subtitle");
  const isSource = view === "source";
  if (typeView) typeView.hidden = isSource;
  if (srcView) srcView.hidden = !isSource;
  if (sub) sub.textContent = isSource ? "Token types by source" : "Breakdown by type";
}

function renderSources() {
  const byClient = new Map();
  (DATA.entries || []).forEach((e) => {
    const k = e.client || "unknown";
    const s = byClient.get(k) || {
      name: k, tokens: 0, messages: 0, cost: 0, models: new Set(),
      cacheRead: 0, input: 0, output: 0, cacheWrite: 0, reasoning: 0,
    };
    s.tokens += Number(e.tokens || 0);
    s.messages += Number(e.messages || 0);
    s.cost += Number(e.cost_corrected || e.cost_estimate || 0);
    s.models.add(e.model || e.model_raw || "unknown");
    s.cacheRead += Number(e.cacheRead || 0);
    s.input += Number(e.input || 0);
    s.output += Number(e.output || 0);
    s.cacheWrite += Number(e.cacheWrite || 0);
    s.reasoning += Number(e.reasoning || 0);
    byClient.set(k, s);
  });
  const sourcesData = [...byClient.values()].sort((a, b) => b.tokens - a.tokens);
  const all = sourcesData.reduce((s, x) => s + x.tokens, 0) || 1;
  const maxTokens = sourcesData[0]?.tokens || 1;
  $("sources-list-container").innerHTML = sourcesData.map((s) => {
    const pct = (s.tokens / all) * 100;
    const shareText = pct < 0.1 ? "<0.1%" : pct.toFixed(1) + "%";
    const barScale = (s.tokens / maxTokens) * 100;
    const segments = TOKEN_TYPES
      .filter((t) => s[t.key] > 0)
      .map((t) => {
        const w = (s[t.key] / s.tokens) * barScale;
        return `<div class="source-bar-seg" style="width:${w.toFixed(2)}%;background:${t.color}" title="${t.label}: ${formatTokens(s[t.key])}"></div>`;
      })
      .join("");
    const cachePct = (s.cacheRead / s.tokens) * 100;
    const cacheText = cachePct < 0.1 ? "\u2014" : cachePct.toFixed(0) + "%";
    return `
      <div class="source-block">
        <div class="source-row" title="${s.name}: ${formatTokens(s.tokens)} (${shareText})">
          <span class="source-name">${s.name}</span>
          <div class="source-track">${segments}</div>
          <span class="source-val">${formatTokens(s.tokens)}</span>
          <span class="source-pct">${shareText}</span>
        </div>
        <div class="source-stats">
          <span class="ss-item">${formatTokens(s.messages)} msgs</span>
          <span class="ss-item">${s.models.size} models</span>
          <span class="ss-item">${fmtUsd(s.cost)} list</span>
          <span class="ss-item ss-cache">cache ${cacheText}</span>
        </div>
      </div>`;
  }).join("");
}

function renderTopModels() {
  const byModel = new Map();
  (DATA.entries || []).forEach((e) => {
    const k = e.model || e.model_raw || "unknown";
    byModel.set(k, (byModel.get(k) || 0) + Number(e.tokens || 0));
  });
  const modelsData = [...byModel.entries()].map(([name, tokens]) => ({ name, tokens })).sort((a, b) => b.tokens - a.tokens).slice(0, 12);
  const all = (DATA.summary?.total_tokens) || modelsData.reduce((s, m) => s + m.tokens, 0) || 1;
  const maxModelTokens = modelsData[0]?.tokens || 1;
  $("top-models-tbody").innerHTML = modelsData.map((m, i) => `
    <tr>
      <td class="col-rank">#${i + 1}</td>
      <td class="col-name">${m.name}</td>
      <td class="col-bar">
        <div class="model-inline-track">
          <div class="model-inline-bar" data-target-width="${((m.tokens / maxModelTokens) * 100).toFixed(2)}"></div>
        </div>
      </td>
      <td class="col-val">${formatTokens(m.tokens)}</td>
      <td class="col-share">${((m.tokens / all) * 100).toFixed(1)}%</td>
    </tr>`).join("");
}

function renderEfficiencySignals() {
  const a = DATA.summary?.analytics || {};
  const hit = Number(a.cache_hit_rate || 0);
  const top3 = Number(a.top3_models_share || 0);
  const names = (a.top3_models || []).map((m) => m.model).join(" · ");
  const burn = Number(a.burn_tokens_per_day_30d || 0);
  const cards = [
    { label: "Cache Hit Rate", value: `${(hit * 100).toFixed(1)} %`, meter: hit, meterClass: "mint", note: "prompt prefix reuse" },
    { label: "Top-3 Concentration", value: `${(top3 * 100).toFixed(0)} %`, meter: top3, meterClass: "amber", note: names || "share of tokens" },
    { label: "Plan Coverage", value: Object.keys(DATA.summary?.subscription_plans || {}).length ? "Active" : "None", meter: null, meterClass: "mint", note: "subscriptions & gateway rules absorb list-price usage" },
    { label: "30-Day Daily Burn", value: `${formatTokens(burn)} / day`, meter: null, meterClass: "", note: "baseline consumption rate over the past month" },
  ];
  $("efficiency-signals-grid").innerHTML = cards.map((c) => `
    <div class="stat-tile">
      <div class="stat-label">${c.label}</div>
      <div class="stat-value ${c.meterClass === "mint" ? "mint" : (c.meterClass === "amber" ? "amber" : "")}">${c.value}</div>
      ${c.meter !== null ? `<div class="meter-track"><div class="meter-fill ${c.meterClass}" data-target-width="${(c.meter * 100).toFixed(1)}"></div></div>` : ""}
      <div class="stat-note">${c.note}</div>
    </div>`).join("");
}

function renderActivityHeatmap() {
  const matrixGrid = $("heatmap-matrix-grid");
  const monthsWrap = $("heatmap-months-labels");
  if (!matrixGrid || !monthsWrap) return;
  const contribs = (DATA.activityGraph && DATA.activityGraph.contributions) || (DATA.daily || []);
  if (!contribs || !contribs.length) return;
  const dateMap = new Map();
  let maxTokens = 1;
  let firstMs = Infinity;
  let lastMs = 0;
  let activeDays = 0;
  contribs.forEach((c) => {
    const iso = c.date;
    if (!iso) return;
    const tok = c.totals ? c.totals.tokens : (c.tokens || 0);
    const msgs = c.totals ? c.totals.messages : (c.messages || 0);
    dateMap.set(iso, { tokens: tok, messages: msgs });
    if (tok > maxTokens) maxTokens = tok;
    const ms = Date.parse(iso + "T00:00:00Z");
    if (ms < firstMs) firstMs = ms;
    if (ms > lastMs) lastMs = ms;
    if (tok > 0) activeDays += 1;
  });
  if (!Number.isFinite(firstMs)) return;
  const startDate = new Date(firstMs);
  const endDate = new Date(lastMs);
  const padStart = (startDate.getUTCDay() + 6) % 7;
  const cur = new Date(startDate);
  cur.setUTCDate(cur.getUTCDate() - padStart);
  const padEnd = (7 - ((endDate.getUTCDay() + 6) % 7) - 1) % 7;
  const endLimit = new Date(endDate);
  endLimit.setUTCDate(endLimit.getUTCDate() + padEnd);
  matrixGrid.innerHTML = "";
  monthsWrap.innerHTML = "";
  const colors = [
    "var(--bg-card-raised)",
    "rgba(52, 211, 153, 0.25)",
    "rgba(52, 211, 153, 0.45)",
    "rgba(52, 211, 153, 0.65)",
    "rgba(52, 211, 153, 0.85)",
    "var(--accent-mint)",
  ];
  function getLevel(tok) {
    if (!tok || tok <= 0) return 0;
    const ratio = Math.sqrt(tok / maxTokens);
    return Math.min(5, Math.max(1, 1 + Math.floor(ratio * 4.99)));
  }
  const monthNames = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  let lastMonth = -1;
  let weekIdx = 0;
  while (cur <= endLimit) {
    const col = document.createElement("div");
    col.className = "heatmap-col";
    const midWeek = new Date(cur);
    midWeek.setUTCDate(midWeek.getUTCDate() + 3);
    const m = midWeek.getUTCMonth();
    if (m !== lastMonth) {
      const ml = document.createElement("span");
      ml.className = "heatmap-month-label";
      ml.style.left = weekIdx * 17 + "px";
      ml.textContent = monthNames[m];
      monthsWrap.appendChild(ml);
      lastMonth = m;
    }
    for (let d = 0; d < 7; d++) {
      const iso = cur.toISOString().slice(0, 10);
      const entry = dateMap.get(iso);
      const tok = entry ? entry.tokens : 0;
      const msgs = entry ? entry.messages : 0;
      const lvl = getLevel(tok);
      const cell = document.createElement("div");
      cell.className = "heatmap-cell";
      cell.style.background = colors[lvl];
      if (lvl === 0) cell.style.border = "1px solid var(--border-subtle)";
      const weekdayStr = cur.toLocaleDateString("en-US", { weekday: "short", timeZone: "UTC" });
      cell.addEventListener("mousemove", (e) => {
        if (tok > 0) {
          showTooltip(`<strong>${iso} (${weekdayStr})</strong><br><span class="tip-accent">${formatTokens(tok)}</span> tokens &bull; ${formatExactNumber(msgs)} msgs`, e.clientX, e.clientY);
        } else {
          showTooltip(`<strong>${iso} (${weekdayStr})</strong><br><span style="color:var(--text-muted)">No recorded activity</span>`, e.clientX, e.clientY);
        }
      });
      cell.addEventListener("mouseleave", hideTooltip);
      col.appendChild(cell);
      cur.setUTCDate(cur.getUTCDate() + 1);
    }
    matrixGrid.appendChild(col);
    weekIdx += 1;
  }
  const hint = $("matrix-active-hint");
  if (hint) hint.textContent = `${activeDays} active days · hover for details`;
  const range = $("heatmap-date-range");
  if (range) range.textContent = `${startDate.toISOString().slice(0, 10)} → ${endDate.toISOString().slice(0, 10)}`;
}

function renderAll() {
  renderHeroAndMoneyStory();
  renderConsumptionChart();
  renderActivityHeatmap();
  renderRuntimeMetrics();
  renderTokenComposition();
  renderCompositionSourceMatrix();
  renderSources();
  renderTopModels();
  renderEfficiencySignals();
  requestAnimationFrame(() => setTimeout(triggerBarAnimations, 50));
}

async function initDashboard() {
  await loadLiveData();
  bindSeg("granularity-control", "gran", "gran", renderConsumptionChart);
  bindSeg("window-control", "win", "win", () => {
    renderHeroAndMoneyStory();
    renderConsumptionChart();
  });
  bindSeg("composition-view", "view", "view", (view) => setCompositionView(view));
  renderAll();
}

async function rescanSources() {
  const btn = $("scan-btn");
  const status = $("scan-status");
  btn.disabled = true;
  const messages = ["Scanning agent logs…", "Reading billing metadata…", "Recomputing pricing…"];
  let idx = 0;
  status.textContent = messages[0];
  const timer = setInterval(() => {
    idx = (idx + 1) % messages.length;
    status.textContent = messages[idx];
  }, 2000);
  try {
    const res = await fetch("/api/refresh", { method: "POST" });
    const json = await res.json();
    clearInterval(timer);
    if (json.ok) {
      await loadLiveData();
      renderAll();
      status.textContent = "Scan complete";
    } else {
      status.textContent = "Scan failed";
    }
  } catch (e) {
    clearInterval(timer);
    status.textContent = "Scan failed — server busy or timed out";
  }
  setTimeout(() => { status.textContent = ""; btn.disabled = false; }, 2500);
}

initDashboard();
