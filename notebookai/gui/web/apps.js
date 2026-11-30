/* Pagina Aplicativos: lista ao vivo e ranking historico, ordenacao por coluna, agrupamento e painel por aplicativo. */
"use strict";
const AP = { tab: "now", q: "", only: false, group: false, P: { preset: "168" }, sort: { now: { key: "cpu", dir: -1 }, rank: { key: "secs", dir: -1 } }, cache: [] };
const sortRows = (rows, s, getters) => [...rows].sort((a, b) => { const g = getters[s.key] || ((r) => r[s.key]); const x = g(a), y = g(b);
  if (x == null && y == null) return 0; if (x == null) return 1; if (y == null) return -1; return (typeof x === "string" ? x.localeCompare(y, "pt-BR") : x - y) * s.dir; });
const thSort = (label, key, tab, right) => { const s = AP.sort[tab]; return `<th class="th cursor-pointer select-none ${right ? "text-right" : ""}" data-sort="${key}">${label}${s.key === key ? (s.dir < 0 ? " ▼" : " ▲") : ""}</th>`; };

R.apps = {
  build(el) {
    el.innerHTML = pageHeader("Aplicativos", "ABERTO = existe mas quase não usa recursos. ATIVO = está causando carga agora. Clique em um aplicativo para ver o histórico dele.",
      `<div class="flex overflow-hidden rounded-lg border border-sky-300/25"><button id="t-now" class="px-4 py-1.5 text-[13px]">Agora</button><button id="t-rank" class="px-4 py-1.5 text-[13px]">Ranking histórico</button></div>`) +
      `<div id="ap-tools" class="mb-3 flex flex-wrap items-center gap-3"></div><div class="card !p-0"><div class="max-h-[600px] overflow-auto"><table class="w-full border-collapse"><thead id="ap-head"></thead><tbody id="ap-rows"></tbody></table></div></div>
       <div id="ap-note" class="mt-2 text-[12px] text-slate-400"></div>`;
    $("#t-now").addEventListener("click", () => { AP.tab = "now"; R.apps.render(); });
    $("#t-rank").addEventListener("click", () => { AP.tab = "rank"; R.apps.render(); });
    R.apps.render();
  },
  render() {
    $("#t-now").className = "px-4 py-1.5 text-[13px] " + (AP.tab === "now" ? "bg-cyan-400/20 text-white" : "text-slate-300");
    $("#t-rank").className = "px-4 py-1.5 text-[13px] " + (AP.tab === "rank" ? "bg-cyan-400/20 text-white" : "text-slate-300");
    const tools = $("#ap-tools");
    if (AP.tab === "now") {
      tools.innerHTML = `<div class="relative"><span class="absolute left-2.5 top-2.5 text-slate-400">${ico("search", "h-4 w-4")}</span><input id="ap-q" class="field w-64 pl-9" placeholder="Buscar aplicativo" value="${esc(AP.q)}"></div>
        <label class="flex cursor-pointer items-center gap-2 text-[13px] text-slate-200"><input id="ap-only" type="checkbox" ${AP.only ? "checked" : ""}>Somente ATIVOS</label>
        <label class="flex cursor-pointer items-center gap-2 text-[13px] text-slate-200"><input id="ap-group" type="checkbox" ${AP.group ? "checked" : ""}>Agrupar por estado</label>`;
      $("#ap-q").addEventListener("input", (e) => { AP.q = e.target.value; R.apps.paintNow(); });
      $("#ap-only").addEventListener("change", (e) => { AP.only = e.target.checked; R.apps.paintNow(); });
      $("#ap-group").addEventListener("change", (e) => { AP.group = e.target.checked; R.apps.paintNow(); });
      $("#ap-note").textContent = "Lista ao vivo, calculada por esta janela com os mesmos coletores do Agent (CPU e GPU suavizadas). O histórico só existe para o aplicativo em primeiro plano.";
    } else {
      tools.innerHTML = periodHtml("ap-per", AP.P, ["24", "168", "720", "custom"]); wirePeriod("ap-per", AP.P, () => R.apps.loadRank());
      $("#ap-note").textContent = "Ranking pelo tempo em primeiro plano nos intervalos gravados. O Agent não grava consumo em segundo plano nem início e fim de cada processo.";
    }
    R.apps.update();
  },
  update() { return AP.tab === "now" ? R.apps.loadNow() : R.apps.loadRank(); },
  async loadNow() {
    const d = await api.apps_now(); if (current !== "apps" || AP.tab !== "now") return;
    AP.cache = d; R.apps.paintNow();
  },
  paintNow() {
    const d = AP.cache; if (!d || !d.apps || AP.tab !== "now") return;
    $("#ap-head").innerHTML = `<tr>${thSort("Aplicativo", "name", "now")}${thSort("Estado", "state", "now")}${thSort("Carga", "load", "now")}${thSort("CPU", "cpu", "now", 1)}${thSort("GPU", "gpu", "now", 1)}${thSort("RAM", "ram_mb", "now", 1)}${thSort("Janelas", "windows", "now", 1)}${thSort("Proc.", "procs", "now", 1)}</tr>`;
    const q = AP.q.toLowerCase();
    let rows = d.apps.filter((a) => (!AP.only || a.state === "ACTIVE") && (!q || a.name.toLowerCase().includes(q) || a.exe.toLowerCase().includes(q)));
    const rk = { LOW: 1, MEDIUM: 2, HIGH: 3 };
    rows = sortRows(rows, AP.sort.now, { load: (r) => rk[r.load] || 0, state: (r) => r.state === "ACTIVE" ? 1 : 0 });
    const line = (a) => `<tr class="cursor-pointer hover:bg-white/5" data-n="${esc(a.name)}" data-p="${esc(a.path || "")}">
      <td class="td"><div class="flex items-center gap-3">${tile(a.name, "h-8 w-8", "text-[14px]", a.path || "")}<div class="min-w-0"><div class="truncate text-slate-100">${esc(a.name)}${a.foreground ? ' <span class="chip ml-1 border-cyan-400/40 text-cyan-300">1º plano</span>' : ""}</div><div class="truncate text-[11px] text-slate-500">${esc(a.exe)}</div></div></div></td>
      <td class="td"><span class="chip ${a.state === "ACTIVE" ? "border-emerald-400/40 text-emerald-300" : "border-slate-500/50 text-slate-300"}">${a.state === "ACTIVE" ? "ATIVO" : "ABERTO"}</span></td>
      <td class="td"><span class="chip ${a.load === "HIGH" ? "border-red-400/40 text-red-300" : a.load === "MEDIUM" ? "border-amber-400/40 text-amber-300" : "border-sky-400/30 text-sky-300"}">${loadChip[a.load]}</span></td>
      <td class="td text-right">${pct(a.cpu, 1)}</td><td class="td text-right">${pct(a.gpu, 1)}</td><td class="td text-right">${nf(a.ram_mb, 0)} MB</td><td class="td text-right">${a.windows}</td><td class="td text-right">${a.procs}</td></tr>`;
    let html = "";
    if (!d.available) html = `<tr><td class="td text-slate-400" colspan="8">Coletor de processos sem dados: ${esc(d.reason)}</td></tr>`;
    else if (AP.group) for (const [st, lab] of [["ACTIVE", "ATIVOS"], ["OPEN", "ABERTOS"]]) { const g = rows.filter((a) => (a.state === "ACTIVE") === (st === "ACTIVE")); if (g.length) html += `<tr><td class="td bg-[#0b2a3a] text-[12px] font-semibold uppercase tracking-wide text-slate-300" colspan="8">${lab} (${g.length})</td></tr>` + g.map(line).join(""); }
    else html = rows.map(line).join("");
    $("#ap-rows").innerHTML = html || `<tr><td class="td text-slate-400" colspan="8">Nenhum aplicativo corresponde ao filtro.</td></tr>`;
    R.apps.wire(); hydrateIcons($("#ap-rows"));
  },
  async loadRank() {
    const { since, until } = periodRange(AP.P);
    const rows = await guard($("#ap-rows"), () => api.apps_rank(since, until)); if (!rows || current !== "apps" || AP.tab !== "rank") return;
    $("#ap-head").innerHTML = `<tr><th class="th">#</th>${thSort("Aplicativo", "app", "rank")}${thSort("Tempo em 1º plano", "secs", "rank")}${thSort("Intervalos", "n", "rank", 1)}${thSort("CPU méd./pico", "cpu_avg", "rank", 1)}${thSort("GPU méd./pico", "gpu_avg", "rank", 1)}${thSort("RAM média", "ram_avg", "rank", 1)}</tr>`;
    const sorted = sortRows(rows, AP.sort.rank, { app: (r) => r.app }), mx = Math.max(1, ...rows.map((r) => r.secs));
    const mp = (a, m) => a == null ? "N/D" : `${nf(a, 0)}% / ${nf(m, 0)}%`;
    $("#ap-rows").innerHTML = sorted.length ? sorted.map((r, i) => `<tr class="cursor-pointer hover:bg-white/5" data-n="${esc(r.app)}" data-p="${esc(r.path || "")}"><td class="td text-slate-400">${i + 1}</td>
      <td class="td"><div class="flex items-center gap-3">${tile(r.app, "h-8 w-8", "text-[14px]", r.path || "")}<span class="text-slate-100">${esc(r.app)}</span></div></td>
      <td class="td"><div class="flex items-center gap-3"><span class="w-20 shrink-0">${dur(r.secs)}</span><div class="bar-track max-w-[200px]"><div class="h-full rounded-full bg-cyan-400/70" style="width:${(100 * r.secs / mx).toFixed(0)}%"></div></div></div></td>
      <td class="td text-right">${nf(r.n)}</td><td class="td text-right">${mp(r.cpu_avg, r.cpu_max)}</td><td class="td text-right">${mp(r.gpu_avg, r.gpu_max)}</td><td class="td text-right">${r.ram_avg == null ? "N/D" : nf(r.ram_avg, 0) + " MB"}</td></tr>`).join("")
      : `<tr><td class="td text-slate-400" colspan="7">Nenhum aplicativo em primeiro plano gravado neste período.</td></tr>`;
    R.apps.wire(); hydrateIcons($("#ap-rows"));
  },
  wire() {
    $$("#ap-head [data-sort]").forEach((th) => th.addEventListener("click", () => { const s = AP.sort[AP.tab], k = th.dataset.sort; s.dir = s.key === k ? -s.dir : (k === "name" || k === "app" ? 1 : -1); s.key = k; AP.tab === "now" ? R.apps.paintNow() : R.apps.loadRank(); }));
    $$("#ap-rows tr[data-n]").forEach((tr) => tr.addEventListener("click", () => openAppDrawer(tr.dataset.n, tr.dataset.p, AP.tab === "rank" ? AP.P : { preset: "168" })));
  },
};

// ---------------------------------------------------------------- gaveta: painel por aplicativo
async function openAppDrawer(name, path, P) {
  const body = openDrawer("Aplicativo", loadingHtml("Lendo o histórico do aplicativo..."), { width: 620 });
  const { since, until } = periodRange(P || { preset: "168" });
  const d = await api.app_detail(name, since, until);
  const per = (P && P.preset === "custom") ? `${dDM(since)} a ${dDM(until)}` : ({ "24": "últimas 24 horas", "168": "últimos 7 dias", "720": "últimos 30 dias" }[(P || {}).preset] || "últimos 7 dias");
  const st = (k, f) => d.stats[k] && d.stats[k].avg != null ? `${f(d.stats[k].avg)} / ${f(d.stats[k].max)}` : "N/D";
  body.innerHTML = `<div class="flex items-center gap-4">${tile(name, "h-16 w-16", "text-[28px]", path || d.path || "")}<div class="min-w-0"><div class="truncate text-[22px] text-white">${esc(name)}</div><div class="text-[13px] text-slate-300">Período: ${per}</div></div></div>
    ${d.total_secs <= 0 ? `<div class="card mt-4 text-[13px] text-slate-300">Sem registro deste aplicativo em primeiro plano neste período. O Agent só grava o consumo do aplicativo que está em primeiro plano.</div>` : `
    <div class="mt-4 grid grid-cols-3 gap-2">${[["Tempo em 1º plano", dur(d.total_secs)], ["Intervalos", nf(d.n_intervals)], ["Primeiro / último uso", `${evTime(d.first)} / ${evTime(d.last)}`]].map(([t, v]) => `<div class="card !p-3"><div class="text-[11px] text-slate-400">${t}</div><div class="mt-1 text-[15px] text-white">${v}</div></div>`).join("")}</div>
    <div class="mt-2 grid grid-cols-3 gap-2">${[["CPU méd./pico", st("cpu", (v) => nf(v, 0) + "%")], ["GPU méd./pico", st("gpu", (v) => nf(v, 0) + "%")], ["RAM méd./pico", st("ram", (v) => nf(v / 1024, 1) + " GB")]].map(([t, v]) => `<div class="card !p-3"><div class="text-[11px] text-slate-400">${t}</div><div class="mt-1 text-[15px] text-white">${v}</div></div>`).join("")}</div>
    <div class="mt-4 text-[14px] text-slate-100">Tempo por dia (horas)</div><div id="ad-days" class="mt-1" style="height:150px"></div>
    <div class="mt-3 text-[14px] text-slate-100">Em que horas do dia é usado (minutos acumulados)</div><div id="ad-hours" class="mt-1" style="height:130px"></div>
    <div class="mt-4 text-[14px] text-slate-100">Maiores intervalos</div><div class="mt-1 flex flex-col gap-1">${d.top.map((t) => `<div class="flex items-center gap-3 rounded-lg px-2 py-1.5 hover:bg-white/5"><span class="w-32 text-[13px] text-slate-200">${evTime(t.start_ts)}</span><span class="w-16 text-[13px] text-white">${dur(t.end_ts - t.start_ts)}</span><span class="text-[12px] text-slate-400">${esc(stateTxt(t.state))}</span><button class="btn btn-sm ml-auto" data-id="${t.id}" data-a="${t.start_ts}" data-b="${t.end_ts}">Ver no Histórico</button></div>`).join("")}</div>`}`;
  if (d.total_secs > 0) {
    barChart($("#ad-days", body), { items: d.days.map((x) => ({ label: dDM(x.ts), value: x.secs / 3600, tip: dDM(x.ts) })), color: "#22d3ee", fmt: (v) => nf(v, 1) + " h", empty: "Sem dados" });
    barChart($("#ad-hours", body), { items: d.hours.map((s, h) => ({ label: String(h), value: s / 60, tip: `${d2(h)}h` })), color: "#a78bfa", fmt: (v) => nf(v, 0) + " min" });
    $$("[data-id]", body).forEach((b) => b.addEventListener("click", () => { closeDrawer(); openHistoryAt(+b.dataset.a, +b.dataset.b, +b.dataset.id); }));
  }
  hydrateIcons(body);
}
