/* Pagina Historico: grafico com faixa min-max, comparacao de metricas, tendencia da bateria, tabela paginada e detalhe de intervalo. */
"use strict";
const HS = { metric: "cpu", metric2: "", P: { preset: "24" }, page: 0, size: 50, hidden: {}, focus: null, data: null, mets: [] };
const GROUP_NAMES = { cpu: "CPU", gpu: "GPU", ram: "Memória", ssd: "SSD", battery: "Bateria", app: "Aplicativo em primeiro plano", state: "Estado do sistema" };
const nfv = (v) => v == null ? "" : nf(v, Math.abs(v) >= 100 ? 0 : 1);

R.historico = {
  async build(el) {
    HS.mets = await api.metrics();
    if (!HS.P.preset) HS.P = { preset: String(PREFS.history_hours || 24) };
    const mopt = (sel, none) => (none ? '<option value="">Sem comparação</option>' : "") + HS.mets.map((m) => `<option value="${m.id}" ${m.id === sel ? "selected" : ""}>${m.label}</option>`).join("");
    el.innerHTML = pageHeader("Histórico", "Dados gravados pelo Agent no SQLite, resumidos por intervalo (só há registro quando algo muda).",
      `<button id="h-exp" class="btn">${ico("dl", "h-4 w-4")}Exportar CSV do período</button>`) +
      `<div class="mb-3 flex flex-wrap items-center gap-3"><div class="relative"><select id="h-met" class="field appearance-none pr-8">${mopt(HS.metric)}</select><span class="pointer-events-none absolute right-2 top-2.5 text-slate-300">${ico("chev", "h-4 w-4")}</span></div>
        <span class="text-[12px] text-slate-400">comparar com</span><div class="relative"><select id="h-met2" class="field appearance-none pr-8">${mopt(HS.metric2, true)}</select><span class="pointer-events-none absolute right-2 top-2.5 text-slate-300">${ico("chev", "h-4 w-4")}</span></div>
        ${periodHtml("h-per", HS.P)}</div>
       <div id="h-sum" class="mb-3 grid grid-cols-4 gap-3"></div>
       <div class="card mb-3"><div class="mb-1 flex items-center gap-4"><div id="h-title" class="text-[15px] text-slate-100"></div><div id="h-leg" class="flex items-center gap-4 text-[13px]"></div>
         <div class="ml-auto text-[11px] text-slate-400">Linha = média ponderada pelo tempo; faixa = mínimo e máximo. Trechos sem gravação ficam em branco.</div></div><div id="h-chart" style="height:280px"></div></div>
       <div id="h-bat" class="card mb-3"></div>
       <div class="card !p-0"><div class="flex items-center justify-between px-4 py-3"><div class="text-[15px] text-slate-100">Intervalos no período <span class="text-[12px] text-slate-400">(clique em uma linha para ver todos os sensores)</span></div><div id="h-pager" class="flex items-center gap-2 text-[13px] text-slate-300"></div></div>
         <div class="max-h-[420px] overflow-auto"><table class="w-full border-collapse"><thead><tr>${["Início", "Fim", "Duração", "Estado", "Aplicativo em 1º plano", "Tomada", "CPU méd./pico", "GPU méd./pico", "RAM méd./pico", "Motivo do corte"].map((h) => `<th class="th">${h}</th>`).join("")}</tr></thead><tbody id="h-rows"></tbody></table></div></div>`;
    $("#h-met").addEventListener("change", (e) => { HS.metric = e.target.value; HS.hidden = {}; R.historico.loadChart(); });
    $("#h-met2").addEventListener("change", (e) => { HS.metric2 = e.target.value; HS.hidden = {}; R.historico.loadChart(); });
    wirePeriod("h-per", HS.P, () => { HS.page = 0; R.historico.load(); });
    $("#h-exp").addEventListener("click", () => exportCsv(HS.P));
    R.historico.load();
  },
  load() { R.historico.loadChart(); R.historico.loadTable(); },
  async loadChart() {
    const { since, until } = periodRange(HS.P);
    const d = await guard($("#h-chart"), () => api.history(HS.metric, since, until, HS.metric2 || null)); if (!d || current !== "historico") return;
    HS.data = d; R.historico.drawChart(); R.historico.drawSummary(d); R.historico.drawBattery(d);
  },
  drawChart() {
    const d = HS.data; if (!d) return;
    const ms = Object.entries(d.metrics);
    const m1 = d.metrics[HS.metric], m2 = HS.metric2 ? d.metrics[HS.metric2] : null;
    const sameUnit = !m2 || m2.unit === m1.unit;
    const series = ms.map(([id, m], i) => ({ id, name: m.label, pts: m.points, color: i === 0 ? (COLORS[id] || COLORS.cpu) : (COLORS[id] && COLORS[id] !== COLORS[HS.metric] ? COLORS[id] : "#f472b6"),
      axis: i === 0 || sameUnit ? "l" : "r", hidden: HS.hidden[id], unit: m.unit, fmt: (v) => nf(v, m.unit === "%" ? 0 : 1) + (m.unit === "%" ? "%" : " " + m.unit) }));
    $("#h-title").textContent = ms.length > 1 ? `${m1.label} e ${m2.label}` : m1.label;
    $("#h-leg").innerHTML = series.map((s) => `<button data-id="${s.id}" class="flex items-center gap-1.5 text-slate-200 ${s.hidden ? "opacity-40" : ""}"><i class="h-2.5 w-2.5 rounded-full" style="background:${s.color}"></i>${esc(s.name)}</button>`).join("");
    $$("#h-leg button").forEach((b) => b.addEventListener("click", () => { HS.hidden[b.dataset.id] = !HS.hidden[b.dataset.id]; R.historico.drawChart(); }));
    const pctL = m1.unit === "%", r = series.find((s) => s.axis === "r");
    lineChart($("#h-chart"), { gap: (m1.step || 0) * 1.6, since: d.since, until: d.until, band: true, series,
      ymin: pctL ? 0 : undefined, ymax: pctL ? 100 : undefined, yticks: pctL ? [0, 25, 50, 75, 100] : undefined,
      yfmt: (v) => nf(v, m1.unit === "%" ? 0 : 1) + (m1.unit === "%" ? "%" : ""),
      y2: r ? { min: 0, max: m2.unit === "%" ? 100 : undefined, fmt: (v) => nf(v, m2.unit === "%" ? 0 : 1) + (m2.unit === "%" ? "%" : "") } : undefined,
      empty: m1.key ? "Sem dados gravados neste período" : "Esta métrica ainda não foi gravada" });
  },
  drawSummary(d) {
    const pw = d.power, bt = d.battery, last = bt.length ? bt[bt.length - 1] : null;
    $("#h-sum").innerHTML = [["Intervalos no período", nf(d.total)], ["Tempo na tomada", pw.ac ? dur(pw.ac) : "N/D"], ["Tempo na bateria", pw.bateria ? dur(pw.bateria) : "N/D"],
      ["Saúde da bateria (último registro)", last && last[3] != null ? nf(last[3], 0) + "%" : "N/D"]]
      .map(([t, v]) => `<div class="card !py-3"><div class="text-[12px] text-slate-400">${t}</div><div class="mt-1 text-[22px] text-white">${v}</div></div>`).join("");
  },
  drawBattery(d) {
    const bt = d.battery, el = $("#h-bat");
    if (!bt.length) { el.innerHTML = `<div class="text-[15px] text-slate-100">Bateria: tendência de capacidade</div><div class="mt-2 text-[13px] text-slate-400">Sem registros de capacidade da bateria neste período. O Agent grava um registro quando a capacidade total ou o estado muda e a cada hora.</div>`; return; }
    const first = bt.find((x) => x[3] != null), last = [...bt].reverse().find((x) => x[3] != null);
    const delta = first && last && first !== last ? last[3] - first[3] : null;
    el.innerHTML = `<div class="mb-1 flex items-center gap-4"><div class="text-[15px] text-slate-100">Bateria: capacidade total e de projeto</div>
      <div class="flex items-center gap-4 text-[13px] text-slate-200"><span class="flex items-center gap-1.5"><i class="h-2.5 w-2.5 rounded-full bg-emerald-400"></i>Capacidade total (Wh)</span><span class="flex items-center gap-1.5"><i class="h-2.5 w-2.5 rounded-full bg-slate-400"></i>Projeto (Wh)</span></div>
      <div class="ml-auto text-[12px] text-slate-300">Saúde atual: <b class="text-white">${last ? nf(last[3], 1) + "%" : "N/D"}</b>${delta != null ? ` • variação no período: ${delta >= 0 ? "+" : ""}${nf(delta, 2)} ponto(s) percentual(is)` : ""} • ${bt.length} registro(s)</div></div><div id="h-bat-c" style="height:150px"></div>`;
    const ok = (i) => bt.filter((x) => x[i] != null).map((x) => [x[0], x[i]]);
    lineChart($("#h-bat-c"), { gap: (d.until - d.since), since: d.since, until: d.until, ymin: 0, yfmt: (v) => nf(v, 0), vfmt: (v) => nf(v, 1) + " Wh",
      series: [{ name: "Capacidade total", pts: ok(1), color: "#34d399" }, { name: "Projeto", pts: ok(2), color: "#94a3b8", dash: true }] });
  },
  async loadTable() {
    const { since, until } = periodRange(HS.P);
    const t = await guard($("#h-rows"), () => api.history_table(since, until, HS.page, HS.size)); if (!t || current !== "historico") return;
    const pages = Math.max(1, Math.ceil(t.total / HS.size));
    $("#h-pager").innerHTML = `<span>${nf(t.total)} intervalo(s)</span><select id="h-size" class="field !h-8 !px-2 text-[12px]">${[25, 50, 100].map((n) => `<option ${n === HS.size ? "selected" : ""}>${n}</option>`).join("")}</select><span>por página</span>
      <button id="h-prev" class="btn btn-sm !px-2" ${HS.page <= 0 ? "disabled" : ""}>${ico("left", "h-4 w-4")}</button><span>${HS.page + 1} / ${pages}</span><button id="h-next" class="btn btn-sm !px-2" ${HS.page + 1 >= pages ? "disabled" : ""}>${ico("right", "h-4 w-4")}</button>`;
    $("#h-size").addEventListener("change", (e) => { HS.size = +e.target.value; HS.page = 0; R.historico.loadTable(); });
    $("#h-prev").addEventListener("click", () => { HS.page--; R.historico.loadTable(); });
    $("#h-next").addEventListener("click", () => { HS.page++; R.historico.loadTable(); });
    const mp = (a, m) => a == null ? "N/D" : `${nf(a, 0)}% / ${nf(m, 0)}%`;
    $("#h-rows").innerHTML = t.rows.length ? t.rows.map((r) => `<tr class="cursor-pointer hover:bg-white/5 ${HS.focus === r.id ? "bg-cyan-400/10" : ""}" data-id="${r.id}"><td class="td whitespace-nowrap">${evTime(r.start_ts)}</td><td class="td whitespace-nowrap">${evTime(r.end_ts)}</td><td class="td whitespace-nowrap">${dur(r.end_ts - r.start_ts)}</td>
      <td class="td">${esc(stateTxt(r.state))}</td><td class="td">${esc(r.app || "N/D")}</td><td class="td">${r.ac === 1 ? "Sim" : r.ac === 0 ? "Não" : "N/D"}</td>
      <td class="td whitespace-nowrap">${mp(r.cpu_avg, r.cpu_max)}</td><td class="td whitespace-nowrap">${mp(r.gpu_avg, r.gpu_max)}</td><td class="td whitespace-nowrap">${mp(r.ram_avg, r.ram_max)}</td><td class="td text-slate-400">${esc(r.close_reason || "em andamento")}</td></tr>`).join("")
      : `<tr><td class="td text-slate-400" colspan="10">Nenhum intervalo gravado neste período.</td></tr>`;
    $$("#h-rows tr[data-id]").forEach((tr) => tr.addEventListener("click", () => openIntervalDrawer(+tr.dataset.id)));
    if (HS.focus) { const f = $(`#h-rows tr[data-id="${HS.focus}"]`); if (f) { f.scrollIntoView({ block: "center" }); openIntervalDrawer(HS.focus); } HS.focus = null; }
  },
};

async function exportCsv(P) {
  const { since, until } = periodRange(P || HS.P || { preset: "24" });
  const r = await api.export_csv(since, until);
  toast(r.ok ? `Exportado: ${nf(r.rows)} intervalos em ${r.path}` : "Falha ao exportar");
  if (r.ok) setTimeout(() => api.open_path(r.path.replace(/[\\/][^\\/]+$/, "")), 400);
}

// ---------------------------------------------------------------- gaveta: detalhe de um intervalo (todos os sensores gravados)
async function openIntervalDrawer(id) {
  const body = openDrawer("Detalhe do intervalo", loadingHtml("Lendo o intervalo..."), { width: 640 });
  const d = await api.interval_detail(id);
  if (d.error) { body.innerHTML = errorHtml(d.error); return; }
  const iv = d.interval, groups = {};
  d.stats.forEach((s) => { const p = s.k.split(".")[0]; (groups[GROUP_NAMES[p] ? p : "outros"] ||= []).push(s); });
  const order = ["cpu", "gpu", "ram", "ssd", "battery", "app", "state", "outros"];
  const nav = (x, lab, icn) => x ? `<button class="btn btn-sm" data-go="${x.id}">${icn === "l" ? ico("left", "h-4 w-4") + lab : lab + ico("right", "h-4 w-4")}</button>` : `<span></span>`;
  body.innerHTML = `<div class="flex items-center gap-3">${tile(iv.app || "?", "h-12 w-12", "text-[20px]", iv.path || "")}<div class="min-w-0"><div class="truncate text-[18px] text-white">${esc(iv.app || "Sem aplicativo em primeiro plano")}</div><div class="text-[13px] text-slate-300">${dFull(iv.start_ts)} até ${iv.open ? "agora" : dFull(iv.end_ts)}</div></div></div>
    <div class="mt-3 flex flex-wrap gap-2"><span class="chip border-sky-400/30 text-sky-300">Duração ${dur(iv.end_ts - iv.start_ts)}</span><span class="chip border-slate-500/50 text-slate-300">${esc(stateTxt(iv.state))}</span><span class="chip border-slate-500/50 text-slate-300">Tomada: ${iv.ac === 1 ? "sim" : iv.ac === 0 ? "não" : "N/D"}</span>
      <span class="chip border-slate-500/50 text-slate-300">${iv.open ? "Em andamento" : "Corte: " + esc(iv.close_reason || "N/D")}</span></div>
    <div class="mt-3 flex items-center justify-between">${nav(d.prev, "Anterior", "l")}<button class="btn btn-sm" id="iv-hist">Mostrar no gráfico</button>${nav(d.next, "Próximo", "r")}</div>
    ${d.events.length ? `<div class="mt-4 text-[14px] text-slate-100">Eventos neste intervalo</div><div class="mt-1 flex flex-col gap-1">${d.events.map((e) => `<div class="flex cursor-pointer items-center gap-3 rounded-lg px-2 py-1.5 hover:bg-white/5" data-ev="${e.id}">${evIcon(e.kind, "h-6 w-6")}<span class="w-12 text-[12px] text-slate-300">${tHM(e.ts)}</span><span class="text-[13px] text-slate-100">${esc(e.title)}</span><span class="truncate text-[12px] text-slate-400">${esc(e.subtitle)}</span></div>`).join("")}</div>` : ""}
    ${order.filter((g) => groups[g]).map((g) => `<div class="mt-4 text-[14px] text-slate-100">${GROUP_NAMES[g] || "Outros sensores"}</div>
      <table class="mt-1 w-full border-collapse"><thead><tr><th class="th">Sensor</th><th class="th text-right">Mín</th><th class="th text-right">Méd</th><th class="th text-right">Máx</th></tr></thead><tbody>${groups[g].map((s) => `<tr><td class="td"><div class="text-slate-100">${esc(s.l || s.k)}</div><div class="text-[11px] text-slate-500">${esc(s.k)}${s.u ? " • " + esc(s.u) : ""}</div></td><td class="td text-right">${nfv(s.mn)}</td><td class="td text-right text-white">${nfv(s.a)}</td><td class="td text-right">${nfv(s.mx)}</td></tr>`).join("")}</tbody></table>`).join("") || '<div class="mt-4 text-[13px] text-slate-400">Este intervalo ainda não tem estatísticas gravadas (está em andamento).</div>'}`;
  $$("[data-go]", body).forEach((b) => b.addEventListener("click", () => openIntervalDrawer(+b.dataset.go)));
  $$("[data-ev]", body).forEach((r) => r.addEventListener("click", () => openEventDrawer(+r.dataset.ev)));
  $("#iv-hist", body).addEventListener("click", () => { closeDrawer(); if (current !== "historico") openHistoryAt(iv.start_ts, iv.end_ts, iv.id); else toast("O intervalo já está na lista; use o período para aproximar o gráfico."); });
  hydrateIcons(body);
}
