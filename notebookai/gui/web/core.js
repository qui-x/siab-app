/* NotebookAI GUI - nucleo: ponte, formatacao pt-BR, icones SVG, graficos, gaveta, controle de periodo. Sem frameworks, sem CDN. */
"use strict";

// ---------------------------------------------------------------- ponte com o Python
async function call(name, args) {
  if (window.pywebview && window.pywebview.api && window.pywebview.api[name]) return window.pywebview.api[name](...args);
  const r = await fetch("/api/" + name, { method: "POST", body: JSON.stringify(args) });
  return r.json();
}
const api = new Proxy({}, { get: (_, name) => (...a) => call(name, a) });
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
window.addEventListener("error", (e) => { try { api.log_js(`${e.message} @ ${e.filename}:${e.lineno}`); } catch (_) { /* sem ponte */ } });
window.addEventListener("unhandledrejection", (e) => { try { api.log_js("promessa rejeitada: " + (e.reason && e.reason.message || e.reason)); } catch (_) { /* sem ponte */ } });

// ---------------------------------------------------------------- formatacao pt-BR
const nf = (v, d = 0) => (v == null || isNaN(v)) ? "N/D" : Number(v).toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d });
const pct = (v, d = 0) => v == null ? "N/D" : nf(v, d) + "%";
const hz = (m) => m == null ? "N/D" : (m >= 1000 ? nf(m / 1000, 1) + " GHz" : nf(m, 0) + " MHz");
const dur = (s) => { if (s == null) return "N/D"; s = Math.round(s); const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60);
  if (h >= 48) return `${Math.floor(h / 24)}d ${h % 24}h`; return h > 0 ? `${h}h ${String(m).padStart(2, "0")}min` : (m > 0 ? `${m}min` : `${s}s`); };
const hms = (s) => { s = Math.max(0, Math.round(s)); const p = (n) => String(n).padStart(2, "0"); return `${p(Math.floor(s / 3600))}:${p(Math.floor(s % 3600 / 60))}:${p(s % 60)}`; };
const d2 = (n) => String(n).padStart(2, "0");
const tHM = (ts) => { const d = new Date(ts * 1000); return `${d2(d.getHours())}:${d2(d.getMinutes())}`; };
const tHMS = (ts) => { const d = new Date(ts * 1000); return `${d2(d.getHours())}:${d2(d.getMinutes())}:${d2(d.getSeconds())}`; };
const dDM = (ts) => { const d = new Date(ts * 1000); return `${d2(d.getDate())}/${d2(d.getMonth() + 1)}`; };
const dFull = (ts) => { const d = new Date(ts * 1000); return `${d2(d.getDate())}/${d2(d.getMonth() + 1)}/${d.getFullYear()} • ${tHMS(ts)}`; };
const isToday = (ts) => new Date(ts * 1000).toDateString() === new Date().toDateString();
const evTime = (ts) => isToday(ts) ? tHM(ts) : `${dDM(ts)} ${tHM(ts)}`;
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const dot = '<span class="mx-1 text-slate-500">•</span>';
const toLocalInput = (ts) => { const d = new Date(ts * 1000); return `${d.getFullYear()}-${d2(d.getMonth() + 1)}-${d2(d.getDate())}T${d2(d.getHours())}:${d2(d.getMinutes())}`; };
const fromLocalInput = (v) => v ? new Date(v).getTime() / 1000 : null;
const nowS = () => Date.now() / 1000;

function toast(msg) {
  const t = $("#toast"); t.textContent = msg; t.classList.remove("hidden");
  clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.add("hidden"), 4200);
}

// ---------------------------------------------------------------- icones SVG (traco, 24x24, sem emoji)
const ICONS = {
  home: '<path d="M3 11.5 12 4l9 7.5"/><path d="M5.5 10v9.5h13V10"/><path d="M10 19.5v-5h4v5"/>',
  hist: '<path d="M5 20v-7"/><path d="M10 20V5"/><path d="M15 20v-10"/><path d="M20 20V8"/><path d="M3 20.5h18"/>',
  apps: '<rect x="4" y="4" width="6.5" height="6.5" rx="1.2"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.2"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.2"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.2"/>',
  alert: '<path d="M12 4 21 19.5H3L12 4Z"/><path d="M12 10v4.5"/><path d="M12 17.3v.1"/>',
  gear: '<circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="6.6"/><path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4M5.5 5.5l1.7 1.7M16.8 16.8l1.7 1.7M18.5 5.5l-1.7 1.7M7.2 16.8l-1.7 1.7"/>',
  info: '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.5"/><path d="M12 7.7v.1"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  cpu: '<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="5" height="5" rx=".8"/><path d="M9 3v3M12 3v3M15 3v3M9 18v3M12 18v3M15 18v3M3 9h3M3 12h3M3 15h3M18 9h3M18 12h3M18 15h3"/>',
  gpu: '<rect x="3" y="6.5" width="16" height="10.5" rx="1.8"/><circle cx="11" cy="11.7" r="2.8"/><path d="M19 9h2.2M19 14h2.2M6 17v2.5M10 17v2.5"/>',
  ram: '<rect x="3" y="8" width="18" height="8" rx="1.5"/><path d="M6.5 11.5v1M10 11.5v1M13.5 11.5v1M17 11.5v1M6 16v2.5M10 16v2.5M14 16v2.5M18 16v2.5"/>',
  therm: '<path d="M10 14.6V5.5a2 2 0 0 1 4 0v9.1a4 4 0 1 1-4 0Z"/><path d="M12 9v7.5"/>',
  disk: '<rect x="3.5" y="13" width="17" height="6.5" rx="2"/><path d="M5.5 13 8 5.5h8L18.5 13"/><path d="M7.5 16.3h.1M10 16.3h.1"/>',
  bat: '<rect x="3" y="7.5" width="16.5" height="9" rx="2"/><path d="M21.5 11v2"/><path d="M6 10.5v3M9 10.5v3"/>',
  win: '<path d="M3 5.4 10.6 4.2v7H3zM11.6 4.1 21 2.6v8.6h-9.4zM3 12.2h7.6v7L3 18.1zM11.6 12.2H21v8.7l-9.4-1.4z" fill="currentColor" stroke="none"/>',
  clock: '<circle cx="12" cy="13" r="7.5"/><path d="M12 8.5V13l3 2"/><path d="M9.5 3h5"/>',
  dl: '<path d="M12 4v11"/><path d="M7.5 11 12 15.5 16.5 11"/><path d="M5 19.5h14"/>',
  leaf: '<path d="M5 19c0-8 5-13 14-14 0 9-5 14-13 14"/><path d="M5 19 13 11"/>',
  chev: '<path d="M6 9l6 6 6-6"/>',
  arr: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  folder: '<path d="M3 7.5h6l2 2.5h10v8.5a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 18.5Z"/>',
  play: '<path d="M8 5.5v13l10-6.5z"/>',
  search: '<circle cx="11" cy="11" r="6"/><path d="m20 20-4.2-4.2"/>',
  copy: '<rect x="8" y="8" width="11" height="11" rx="2"/><path d="M5 15V6a1.5 1.5 0 0 1 1.5-1.5H15"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>',
  refresh: '<path d="M20 11a8 8 0 0 0-14.5-3.5L4 9"/><path d="M4 4v5h5"/><path d="M4 13a8 8 0 0 0 14.5 3.5L20 15"/><path d="M20 20v-5h-5"/>',
  left: '<path d="M15 5l-7 7 7 7"/>', right: '<path d="M9 5l7 7-7 7"/>',
  file: '<path d="M7 3.5h7l4 4V20a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4.5a1 1 0 0 1 1-1Z"/><path d="M14 3.5V8h4"/><path d="M9 13h6M9 16.5h6"/>',
};
const ico = (n, cls = "h-5 w-5") => `<svg viewBox="0 0 24 24" class="ico ${cls}">${ICONS[n] || ""}</svg>`;
function evIcon(kind, cls = "h-8 w-8") {
  const c = { crit: "#f87171", warn: "#fbbf24", info: "#60a5fa", ok: "#34d399", na: "#94a3b8" }[kind] || "#60a5fa";
  if (kind === "crit" || kind === "warn")
    return `<svg viewBox="0 0 24 24" class="${cls}"><path d="M12 3.6 21.4 19.6H2.6L12 3.6Z" fill="${c}" stroke="${c}" stroke-width="1.6" stroke-linejoin="round"/><path d="M12 9.8v4.6M12 17v.1" stroke="#0a2230" stroke-width="2" stroke-linecap="round"/></svg>`;
  if (kind === "ok")
    return `<svg viewBox="0 0 24 24" class="${cls}"><circle cx="12" cy="12" r="9" fill="${c}"/><path d="M7.8 12.4l3 3 5.4-6" stroke="#0a2230" stroke-width="2.2" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  if (kind === "na")
    return `<svg viewBox="0 0 24 24" class="${cls}"><circle cx="12" cy="12" r="9" fill="none" stroke="${c}" stroke-width="1.8"/><path d="M8 12h8" stroke="${c}" stroke-width="2" stroke-linecap="round"/></svg>`;
  return `<svg viewBox="0 0 24 24" class="${cls}"><circle cx="12" cy="12" r="9" fill="${c}"/><path d="M12 11v5.2M12 7.6v.1" stroke="#0a2230" stroke-width="2.2" stroke-linecap="round"/></svg>`;
}

// ---------------------------------------------------------------- blocos de aplicativo: letra colorida -> icone real (quando disponivel)
const _iconCache = new Map();
function tile(name, size = "h-14 w-14", text = "text-[24px]", path = "") {
  let h = 0; for (const ch of name || "?") h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  const hue = 170 + (h % 80);
  return `<div class="${size} grid shrink-0 place-items-center overflow-hidden rounded-xl ${text} font-semibold text-white" data-ico="${esc(path)}" style="background:linear-gradient(135deg,hsl(${hue} 65% 42%),hsl(${hue + 25} 70% 28%))">${esc((name || "?").trim()[0] || "?").toUpperCase()}</div>`;
}
async function hydrateIcons(root = document) {
  for (const el of $$("[data-ico]", root)) {
    const p = el.dataset.ico; if (!p || el.dataset.done) continue;
    el.dataset.done = "1";
    if (!_iconCache.has(p)) _iconCache.set(p, api.app_icon(p).catch(() => null));
    const url = await _iconCache.get(p);
    if (url && el.isConnected) { el.style.background = "rgba(255,255,255,.06)"; el.innerHTML = `<img src="${url}" alt="" class="h-[78%] w-[78%] object-contain">`; }
  }
}

// ---------------------------------------------------------------- estados de carregamento e erro
const loadingHtml = (msg = "Carregando...") => `<div class="grid place-items-center py-16 text-[14px] text-slate-400"><div class="flex items-center gap-3"><span class="h-4 w-4 animate-spin rounded-full border-2 border-cyan-300/70 border-t-transparent"></span>${esc(msg)}</div></div>`;
const errorHtml = (msg) => `<div class="card my-4 border-red-400/30 text-[14px]"><div class="flex items-center gap-3 text-red-300">${evIcon("crit", "h-6 w-6")}Não foi possível carregar os dados</div><div class="mt-2 text-[12px] text-slate-400">${esc(msg)}</div></div>`;
async function guard(el, fn, msg) {
  try { if (msg) el.innerHTML = loadingHtml(msg); return await fn(); }
  catch (e) { console.error(e); try { api.log_js("guard: " + (e && e.stack || e)); } catch (_) { /* sem ponte */ } el.innerHTML = errorHtml(e && e.message || String(e)); return null; }
}

// ---------------------------------------------------------------- graficos
const COLORS = { cpu: "#22d3ee", gpu: "#34d399", ram: "#a78bfa", ssd: "#38bdf8", temp: "#fbbf24", power: "#f472b6", battery: "#34d399" };

function spark(vals, color) {
  if (!vals || vals.length < 2) return `<div class="flex h-full min-h-[48px] items-center text-[12px] text-slate-500">coletando dados...</div>`;
  const W = 300, H = 64, n = vals.length, vmin = Math.min(...vals), vmax = Math.max(...vals);
  const span = Math.max(10, vmax - vmin), lo = Math.max(0, vmin - span * 0.18), hi = lo + span * 1.36;
  const pts = vals.map((v, i) => [i / (n - 1) * W, H - 3 - ((v - lo) / (hi - lo)) * (H - 8)]);
  const line = pts.map((p, i) => (i ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1)).join(" ");
  const id = "sg" + Math.random().toString(36).slice(2, 8);
  return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" class="h-full min-h-[48px] w-full"><defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0" stop-color="${color}" stop-opacity=".38"/><stop offset="1" stop-color="${color}" stop-opacity="0"/></linearGradient></defs>
    <path d="${line} L${W} ${H} L0 ${H} Z" fill="url(#${id})"/><path d="${line}" fill="none" stroke="${color}" stroke-width="1.8" vector-effect="non-scaling-stroke" stroke-linejoin="round"/></svg>`;
}

function _niceTicks(lo, hi, n = 4) { const out = []; for (let i = 0; i <= n; i++) out.push(lo + (hi - lo) * i / n); return out; }

/* Grafico de linhas com tooltip. o = { since, until, series:[{name,pts:[[ts,v,min,max]],color,axis:'l'|'r',fmt}], ymin,ymax,yticks,yfmt,
   y2:{min,max,ticks,fmt}, band, gap, empty, height }. Trechos sem dados (lacunas) NAO sao ligados por linha. */
function lineChart(el, o) {
  const W = Math.max(320, el.clientWidth), H = o.height || el.clientHeight || 220;
  const hasR = o.series.some((s) => s.axis === "r" && s.pts.length);
  const L = 46, R = hasR ? 48 : 12, T = 8, B = 24, iw = W - L - R, ih = H - T - B;
  const t0 = o.since, t1 = o.until, span = Math.max(1, t1 - t0);
  const vis = o.series.filter((s) => !s.hidden);
  const all = vis.filter((s) => s.axis !== "r").flatMap((s) => s.pts.map((p) => p[1]));
  const allR = vis.filter((s) => s.axis === "r").flatMap((s) => s.pts.map((p) => p[1]));
  if (!o.series.some((s) => s.pts.length)) { el.innerHTML = `<div class="grid h-full place-items-center text-[13px] text-slate-400">${esc(o.empty || "Sem dados gravados neste período")}</div>`; return; }
  let ymin = o.ymin ?? 0, ymax = o.ymax ?? Math.max(1, Math.max(...(all.length ? all : [1])) * 1.12);
  if (o.band) ymax = Math.max(ymax, ...vis.filter((s) => s.axis !== "r").flatMap((s) => s.pts.map((p) => p[3] ?? p[1])));
  const y2in = o.y2 || {};
  const y2 = { ...y2in, min: y2in.min ?? 0, max: y2in.max ?? Math.max(1, Math.max(...(allR.length ? allR : [1])) * 1.12) };
  const X = (t) => L + (t - t0) / span * iw;
  const Yl = (v) => T + (1 - (v - ymin) / (ymax - ymin || 1)) * ih, Yr = (v) => T + (1 - (v - y2.min) / ((y2.max - y2.min) || 1)) * ih;
  let g = "";
  (o.yticks || _niceTicks(ymin, ymax, 4)).forEach((v) => { g += `<line x1="${L}" x2="${W - R}" y1="${Yl(v)}" y2="${Yl(v)}" stroke="rgba(148,197,230,.14)"/><text x="${L - 7}" y="${Yl(v) + 4}" text-anchor="end" fill="#94a3b8" font-size="11">${esc((o.yfmt || ((x) => nf(x, 0)))(v))}</text>`; });
  if (hasR) (y2.ticks || _niceTicks(y2.min, y2.max, 4)).forEach((v) => { g += `<text x="${W - R + 7}" y="${Yr(v) + 4}" fill="#94a3b8" font-size="11">${esc((y2.fmt || ((x) => nf(x, 0)))(v))}</text>`; });
  const step = o.xstep || (span <= 5400 ? 600 : span <= 25200 ? 3600 : span <= 100000 ? 4 * 3600 : span <= 700000 ? 86400 : 5 * 86400);
  for (let t = Math.ceil(t0 / step) * step; t <= t1; t += step) {
    const lab = step >= 86400 ? dDM(t) : tHM(t);
    g += `<line x1="${X(t)}" x2="${X(t)}" y1="${T}" y2="${T + ih}" stroke="rgba(148,197,230,.07)"/><text x="${X(t)}" y="${H - 6}" text-anchor="middle" fill="#94a3b8" font-size="11">${lab}</text>`;
  }
  const gap = o.gap || Math.max(300, span / 80);
  vis.forEach((s) => {
    const Y = s.axis === "r" ? Yr : Yl;
    const segs = []; let cur = [];
    s.pts.forEach((p, i) => { if (i && p[0] - s.pts[i - 1][0] > gap) { segs.push(cur); cur = []; } cur.push(p); });
    if (cur.length) segs.push(cur);
    segs.forEach((sg) => {
      if (o.band && s.axis !== "r" && sg.length > 1 && sg[0][2] != null) {
        const up = sg.map((p) => `${X(p[0]).toFixed(1)},${Y(p[3] ?? p[1]).toFixed(1)}`).join(" L");
        const lo = [...sg].reverse().map((p) => `${X(p[0]).toFixed(1)},${Y(p[2] ?? p[1]).toFixed(1)}`).join(" L");
        g += `<path d="M${up} L${lo} Z" fill="${s.color}" fill-opacity=".14"/>`;
      }
      const d = sg.map((p, i) => (i ? "L" : "M") + X(p[0]).toFixed(1) + " " + Y(p[1]).toFixed(1)).join(" ");
      g += sg.length > 1 ? `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="1.7" stroke-linejoin="round" ${s.dash ? 'stroke-dasharray="5 4"' : ""}/>`
        : `<circle cx="${X(sg[0][0])}" cy="${Y(sg[0][1])}" r="2.2" fill="${s.color}"/>`;
    });
  });
  el.style.position = "relative";
  el.innerHTML = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${g}<line id="hov-l" y1="${T}" y2="${T + ih}" stroke="rgba(226,232,240,.45)" stroke-dasharray="3 3" style="display:none"/></svg><div id="hov-t" class="pointer-events-none absolute z-10 hidden rounded-lg border border-cyan-300/30 bg-[#06141f]/95 px-3 py-2 text-[12px] shadow-xl"></div>`;
  const tip = $("#hov-t", el), vl = $("#hov-l", el), svg = $("svg", el);
  svg.addEventListener("mousemove", (ev) => {
    const r = svg.getBoundingClientRect(), x = ev.clientX - r.left;
    if (x < L || x > W - R) { tip.classList.add("hidden"); vl.style.display = "none"; return; }
    const t = t0 + (x - L) / iw * span;
    const rows = [];
    vis.forEach((s) => {
      let best = null, bd = Infinity;
      s.pts.forEach((p) => { const d = Math.abs(p[0] - t); if (d < bd) { bd = d; best = p; } });
      if (best && bd <= gap) rows.push(`<div class="flex items-center gap-2"><i class="h-2 w-2 rounded-full" style="background:${s.color}"></i><span class="text-slate-300">${esc(s.name || "")}</span><span class="ml-auto pl-3 text-white">${esc((s.fmt || o.vfmt || o.yfmt || ((v) => nf(v, 1)))(best[1]))}</span></div>` +
        (o.band && best[2] != null && s.axis !== "r" ? `<div class="pl-4 text-[11px] text-slate-400">mín ${esc((s.fmt || o.vfmt || o.yfmt || ((v) => nf(v, 1)))(best[2]))} • máx ${esc((s.fmt || o.vfmt || o.yfmt || ((v) => nf(v, 1)))(best[3]))}</div>` : ""));
    });
    if (!rows.length) { tip.classList.add("hidden"); vl.style.display = "none"; return; }
    tip.innerHTML = `<div class="mb-1 text-slate-300">${dFull(t)}</div>${rows.join("")}`;
    tip.classList.remove("hidden"); vl.style.display = ""; vl.setAttribute("x1", x); vl.setAttribute("x2", x);
    tip.style.left = Math.min(W - 190, Math.max(4, x + 12)) + "px"; tip.style.top = "6px";
  });
  svg.addEventListener("mouseleave", () => { tip.classList.add("hidden"); vl.style.display = "none"; });
}

/* Barras (dias, horas, ocorrencias). o = { items:[{label, value|stack:[{v,color,name}], tip}], color, fmt, height, max } */
function barChart(el, o) {
  const W = Math.max(280, el.clientWidth), H = o.height || el.clientHeight || 140, L = 34, B = 20, T = 6, iw = W - L - 6, ih = H - T - B;
  const items = o.items; if (!items.length) { el.innerHTML = `<div class="grid h-full place-items-center text-[13px] text-slate-400">${esc(o.empty || "Sem dados")}</div>`; return; }
  const tot = (it) => it.stack ? it.stack.reduce((a, x) => a + x.v, 0) : it.value;
  const mx = o.max || Math.max(1e-9, ...items.map(tot)) * 1.08, bw = iw / items.length;
  let g = "";
  [0, .5, 1].forEach((f) => { const y = T + (1 - f) * ih; g += `<line x1="${L}" x2="${W - 6}" y1="${y}" y2="${y}" stroke="rgba(148,197,230,.12)"/><text x="${L - 5}" y="${y + 4}" text-anchor="end" fill="#94a3b8" font-size="10">${esc((o.fmt || ((v) => nf(v, 0)))(mx * f))}</text>`; });
  items.forEach((it, i) => {
    const x = L + i * bw + bw * .14, w = bw * .72; let y = T + ih;
    const segs = it.stack || [{ v: it.value, color: it.color || o.color || "#22d3ee" }];
    segs.forEach((s) => { const h = s.v / mx * ih; if (h > 0) { y -= h; g += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${w.toFixed(1)}" height="${h.toFixed(1)}" rx="2" fill="${s.color}" fill-opacity=".85"><title>${esc((it.tip || it.label) + (s.name ? " • " + s.name : "") + ": " + (o.fmt || ((v) => nf(v, 0)))(s.v))}</title></rect>`; } });
    if (items.length <= 31 ? true : i % Math.ceil(items.length / 16) === 0) g += `<text x="${(L + i * bw + bw / 2).toFixed(1)}" y="${H - 6}" text-anchor="middle" fill="#94a3b8" font-size="10">${esc(it.label)}</text>`;
  });
  el.innerHTML = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">${g}</svg>`;
}

// ---------------------------------------------------------------- gaveta lateral (detalhes)
function openDrawer(title, html, opts = {}) {
  const d = $("#drawer"); $("#drawer-title").innerHTML = title; $("#drawer-body").innerHTML = html;
  $("#drawer-bg").classList.remove("hidden"); d.classList.remove("translate-x-full"); d.style.setProperty("--drawer-width", (opts.width || 560) + "px");
  $("#drawer-body").scrollTop = 0; return $("#drawer-body");
}
function closeDrawer() { $("#drawer").classList.add("translate-x-full"); $("#drawer-bg").classList.add("hidden"); }

// ---------------------------------------------------------------- controle de periodo reutilizavel (predefinido ou personalizado)
const PERIODS = [["1", "Última hora"], ["6", "Últimas 6 horas"], ["24", "Últimas 24 horas"], ["168", "Últimos 7 dias"], ["720", "Últimos 30 dias"], ["custom", "Personalizado"]];
function periodRange(P) { if (P.preset === "custom" && P.since && P.until) return { since: P.since, until: P.until }; const u = nowS(); return { since: u - (+P.preset || 24) * 3600, until: u }; }
/* P = { preset, since, until }. Devolve HTML; wirePeriod(root, P, onChange) liga os eventos. */
function periodHtml(id, P, only) {
  const opts = PERIODS.filter(([v]) => !only || only.includes(v));
  const c = P.preset === "custom";
  return `<div class="flex items-center gap-2"><div class="relative"><select id="${id}-sel" class="field appearance-none pr-8">${opts.map(([v, t]) => `<option value="${v}" ${P.preset === v ? "selected" : ""}>${t}</option>`).join("")}</select><span class="pointer-events-none absolute right-2 top-2.5 text-slate-300">${ico("chev", "h-4 w-4")}</span></div>
    <span id="${id}-c" class="${c ? "flex" : "hidden"} items-center gap-2"><input id="${id}-a" type="datetime-local" class="field !px-2" value="${P.since ? toLocalInput(P.since) : ""}"><span class="text-slate-400">até</span><input id="${id}-b" type="datetime-local" class="field !px-2" value="${P.until ? toLocalInput(P.until) : ""}"></span></div>`;
}
function wirePeriod(id, P, onChange) {
  const sel = $("#" + id + "-sel"), box = $("#" + id + "-c"), a = $("#" + id + "-a"), b = $("#" + id + "-b");
  const apply = () => { const s = fromLocalInput(a.value), u = fromLocalInput(b.value); if (s && u && u > s) { P.since = s; P.until = u; onChange(); } else toast("Informe um intervalo válido (início antes do fim)."); };
  sel.addEventListener("change", () => { P.preset = sel.value; box.classList.toggle("hidden", P.preset !== "custom"); box.classList.toggle("flex", P.preset === "custom");
    if (P.preset === "custom") { const r = periodRange({ preset: "24" }); P.since = P.since || r.since; P.until = P.until || r.until; a.value = toLocalInput(P.since); b.value = toLocalInput(P.until); } else onChange(); });
  a.addEventListener("change", apply); b.addEventListener("change", apply);
}

// ---------------------------------------------------------------- navegacao
const PAGES = [
  { id: "painel", label: "Painel Principal", icon: "home" }, { id: "historico", label: "Histórico", icon: "hist" },
  { id: "apps", label: "Aplicativos", icon: "apps" }, { id: "eventos", label: "Eventos", icon: "alert" },
  { id: "config", label: "Configurações", icon: "gear" }, { id: "sobre", label: "Sobre", icon: "info" },
];
let current = null, LIVE = null, PREFS = {};
const R = {};   // paginas: { build(el), update?(L) }

function buildNav() {
  $("#nav").innerHTML = PAGES.map((p) => `<div class="nav-item" data-p="${p.id}">${ico(p.icon, "h-6 w-6 text-sky-300")}<span class="whitespace-nowrap text-[16px] max-[1280px]:text-[14px]">${p.label}</span>${p.id === "eventos" ? '<span id="nav-badge" class="ml-auto hidden rounded-full bg-amber-400 px-2 py-0.5 text-[11px] font-semibold text-slate-900"></span>' : ""}</div>`).join("");
  $$("#nav .nav-item").forEach((el) => el.addEventListener("click", () => go(el.dataset.p)));
  $("#ico-dl").innerHTML = ICONS.dl;
}
function go(id) {
  closeDrawer(); current = id;
  $$("#nav .nav-item").forEach((el) => el.classList.toggle("active", el.dataset.p === id));
  $("#content").innerHTML = ""; $("#content").scrollTop = 0;
  Promise.resolve(R[id].build($("#content"))).catch((e) => { $("#content").innerHTML = errorHtml(e.message || e); api.log_js("build " + id + ": " + (e.stack || e)); });
  tick();
}
function pageHeader(title, sub, right = "") {
  return `<div class="mb-3 flex items-end justify-between rounded-2xl border border-sky-300/15 bg-[#0a2230]/45 px-6 py-4">
    <div><div class="text-[24px] font-light text-cyan-200">${title}</div><div class="mt-0.5 text-[13px] text-slate-300">${sub}</div></div><div class="flex items-center gap-2">${right}</div></div>`;
}
const loadChip = { LOW: "BAIXA", MEDIUM: "MÉDIA", HIGH: "ALTA" };
const stateTxt = (s) => ({ ESTAVEL: "Estável", CARGA: "Em carga" }[String(s || "").toUpperCase()] || (s || "N/D"));
const impChip = (i) => `<span class="chip ${i === "critico" ? "border-red-400/40 text-red-300" : i === "alerta" ? "border-amber-400/40 text-amber-300" : "border-slate-500/50 text-slate-300"}">${{ critico: "Crítico", alerta: "Alerta", info: "Informativo" }[i]}</span>`;
function openHistoryAt(t0, t1, intervalId) {
  HS.P = { preset: "custom", since: Math.max(0, t0 - 300), until: t1 + 300 }; HS.page = 0; HS.focus = intervalId || null; go("historico");
}

// ---------------------------------------------------------------- shell (barra lateral, rodape, faixa de aviso do banco)
function applyShell(L) {
  const st = L.state, ok = st.level === "ok", partial = st.level === "partial";
  const color = ok ? "bg-emerald-400" : partial ? "bg-amber-400" : st.level === "stopped" ? "bg-red-400" : "bg-slate-500";
  $("#sdot").className = "h-2.5 w-2.5 rounded-full " + color + (ok ? " shadow-[0_0_8px_rgba(52,211,153,.9)]" : "");
  $("#stitle").textContent = ok ? "Monitorando" : partial ? "Monitorando (parcial)" : st.level === "stopped" ? "Agent parado" : "Iniciando";
  $("#ssub").textContent = st.since ? "Desde " + dFull(st.since) : (st.level === "stopped" ? "Nada está sendo gravado" : "Aguardando leitura");
  $("#foot-l").innerHTML = `NotebookAI v${esc(L.footer.version)}${dot}Sistema: ${esc(L.footer.model)}`;
  const a = L.agent, g = L.gui;
  $("#foot-r").className = "flex items-center gap-2 " + (a.running ? "text-emerald-300" : "text-slate-400");
  if (L.demo) { $("#foot-r").className = "flex items-center gap-2 text-amber-300"; $("#foot-r").innerHTML = "Modo demonstração: valores de teste, não são do seu notebook"; }
  else $("#foot-r").innerHTML = `${ico("leaf", "h-4 w-4")}<span>${a.running ? `Agent: ${nf(a.cpu_pct, 1)}% CPU${dot}${nf(a.rss_mb, 0)} MB` : "Agent não está em execução"}${dot}Interface: ${nf(g.cpu_pct, 1)}% CPU${dot}${nf(g.rss_mb, 0)} MB</span>`;
  const bn = $("#banner"), db = L.db || {};
  if (db.state && db.state !== "ok") {
    bn.classList.remove("hidden"); bn.className = "mb-2 mr-4 rounded-xl border px-4 py-2 text-[13px] " + (db.state === "missing" ? "border-sky-300/25 bg-sky-300/5 text-slate-200" : "border-red-400/40 bg-red-400/10 text-red-200");
    bn.textContent = db.message || "Problema ao ler o banco de dados.";
  } else bn.classList.add("hidden");
  const b = $("#nav-badge"); if (b) { b.classList.toggle("hidden", !L.events_new || current === "eventos"); b.textContent = L.events_new > 99 ? "99+" : L.events_new; }
}
