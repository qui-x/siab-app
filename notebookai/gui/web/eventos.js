/* Pagina Eventos: filtros, agrupamento de repetidos, grafico por dia, detalhe com contexto e glossario. */
"use strict";
const CATS = [["todas", "Todas as categorias"], ["energia", "Energia e bateria"], ["termico", "Térmico e memória"], ["sistema", "Sistema e Windows"], ["coleta", "Coleta"]];
const EV = { P: { preset: "168" }, imp: "todos", cat: "todas", group: true, open: {}, timer: null };
const catName = (c) => (CATS.find((x) => x[0] === c) || [0, c])[1];

R.eventos = {
  build(el) {
    api.events_seen();
    el.innerHTML = pageHeader("Eventos", "Ocorrências detectadas pelo Agent: temperatura, memória, bateria, energia e erros do Windows. Atualiza sozinha a cada 15 s.") +
      `<div class="mb-3 flex flex-wrap items-center gap-3"><div id="ev-imp" class="flex overflow-hidden rounded-lg border border-sky-300/25"></div>
       <div class="relative"><select id="ev-cat" class="field appearance-none pr-8">${CATS.map(([v, t]) => `<option value="${v}" ${v === EV.cat ? "selected" : ""}>${t}</option>`).join("")}</select><span class="pointer-events-none absolute right-2 top-2.5 text-slate-300">${ico("chev", "h-4 w-4")}</span></div>
       ${periodHtml("ev-per", EV.P, ["24", "168", "720", "custom"])}
       <label class="flex cursor-pointer items-center gap-2 text-[13px] text-slate-200"><input id="ev-grp" type="checkbox" ${EV.group ? "checked" : ""}>Agrupar repetidos</label><div id="ev-cnt" class="ml-auto text-[13px] text-slate-300"></div></div>
       <div class="card mb-3"><div class="mb-1 flex items-center gap-4"><div class="text-[15px] text-slate-100">Ocorrências por dia</div><div class="flex items-center gap-3 text-[12px] text-slate-300"><span class="flex items-center gap-1.5"><i class="h-2.5 w-2.5 rounded-full bg-red-400"></i>Críticos</span><span class="flex items-center gap-1.5"><i class="h-2.5 w-2.5 rounded-full bg-amber-400"></i>Alertas</span><span class="flex items-center gap-1.5"><i class="h-2.5 w-2.5 rounded-full bg-sky-400"></i>Informativos</span></div></div><div id="ev-chart" style="height:130px"></div></div>
       <div id="ev-rows" class="flex flex-col gap-2"></div>`;
    $("#ev-cat").addEventListener("change", (e) => { EV.cat = e.target.value; R.eventos.load(); });
    $("#ev-grp").addEventListener("change", (e) => { EV.group = e.target.checked; R.eventos.load(); });
    wirePeriod("ev-per", EV.P, () => R.eventos.load());
    R.eventos.load();
    clearInterval(EV.timer); EV.timer = setInterval(() => { if (current === "eventos") R.eventos.load(true); else clearInterval(EV.timer); }, 15000);
  },
  async load(quiet) {
    const { since, until } = periodRange(EV.P);
    const rowsEl = $("#ev-rows");
    const d = quiet ? await api.events(since, until, EV.imp, EV.cat, EV.group) : await guard(rowsEl, () => api.events(since, until, EV.imp, EV.cat, EV.group), "Carregando eventos...");
    if (!d || current !== "eventos") return;
    $("#ev-imp").innerHTML = [["todos", "Todos"], ["critico", "Críticos"], ["alerta", "Alertas"], ["info", "Informativos"]].map(([v, t]) => `<button data-v="${v}" class="px-4 py-1.5 text-[13px] ${EV.imp === v ? "bg-cyan-400/20 text-white" : "text-slate-300"}">${t}</button>`).join("");
    $$("#ev-imp button").forEach((b) => b.addEventListener("click", () => { EV.imp = b.dataset.v; R.eventos.load(); }));
    $("#ev-cnt").innerHTML = `${nf(d.total)} ocorrência(s)${dot}${d.counts.critico} crítico(s)${dot}${d.counts.alerta} alerta(s)`;
    api.events_chart(since, until).then((days) => { if (current !== "eventos") return;
      barChart($("#ev-chart"), { items: days.map((x) => ({ label: dDM(x.ts), tip: dDM(x.ts), stack: [{ v: x.critico, color: "#f87171", name: "Críticos" }, { v: x.alerta, color: "#fbbf24", name: "Alertas" }, { v: x.info, color: "#60a5fa", name: "Informativos" }] })), fmt: (v) => nf(v, 0), empty: "Sem ocorrências" }); });
    const one = (e, sub) => `<div class="flex items-center gap-3">${evIcon(e.kind, "h-7 w-7")}<div class="w-36 shrink-0 text-[13px] text-slate-300">${dFull(e.ts)}</div><div class="min-w-0 flex-1"><div class="text-[14px] text-slate-100">${esc(e.title)}</div><div class="text-[12px] text-slate-400">${esc(e.subtitle)}</div></div>${sub || ""}<span class="chip border-sky-400/30 text-sky-300">${esc(catName(e.category))}</span>${impChip(e.importance)}</div>`;
    rowsEl.innerHTML = d.events.length ? d.events.map((g, i) => g.count > 1 && EV.group
      ? `<div class="card !py-2.5"><div class="cursor-pointer" data-g="${i}">${one(g, `<span class="chip border-cyan-400/40 text-cyan-300">x${g.count}</span><span class="text-slate-400">${ico("chev", "h-4 w-4 " + (EV.open[g.id] ? "rotate-180" : ""))}</span>`)}</div>
          <div class="${EV.open[g.id] ? "" : "hidden"} mt-2 flex flex-col gap-1 border-t border-sky-300/10 pt-2">${g.items.map((e) => `<div class="flex cursor-pointer items-center gap-3 rounded-lg px-2 py-1 hover:bg-white/5" data-e="${e.id}"><span class="w-36 text-[12px] text-slate-300">${dFull(e.ts)}</span><span class="text-[12px] text-slate-400">${esc(e.subtitle)}</span></div>`).join("")}</div></div>`
      : `<div class="card cursor-pointer !py-2.5 hover:border-cyan-300/40" data-e="${g.id}">${one(g)}</div>`).join("")
      : `<div class="card text-[14px] text-slate-400">Nenhuma ocorrência neste período e filtro.</div>`;
    $$("#ev-rows [data-g]").forEach((r) => r.addEventListener("click", () => { const g = d.events[+r.dataset.g]; EV.open[g.id] = !EV.open[g.id]; R.eventos.load(true); }));
    $$("#ev-rows [data-e]").forEach((r) => r.addEventListener("click", () => openEventDrawer(+r.dataset.e)));
  },
};

// ---------------------------------------------------------------- gaveta: detalhe do evento com contexto
async function openEventDrawer(id) {
  const body = openDrawer("Detalhe do evento", loadingHtml("Lendo o evento..."), { width: 600 });
  const e = await api.event_detail(id);
  if (e.error) { body.innerHTML = errorHtml(e.error); return; }
  const ctx = e.context, iv = ctx && ctx.interval;
  const det = Object.entries(e.detail || {}).filter(([, v]) => v !== null && typeof v !== "object").map(([k, v]) => `<tr><td class="td w-44 text-slate-400">${esc(k.replace(/_/g, " "))}</td><td class="td text-slate-100">${esc(typeof v === "number" ? nf(v, Number.isInteger(v) ? 0 : 1) : v)}</td></tr>`).join("");
  const sm = (k, lab) => ctx && ctx.summary[k] ? `<div class="card !p-3"><div class="text-[11px] text-slate-400">${lab} no intervalo</div><div class="mt-1 text-[15px] text-white">${nf(ctx.summary[k].avg, 0)}${ctx.summary[k].unit} <span class="text-[12px] text-slate-400">pico ${nf(ctx.summary[k].max, 0)}${ctx.summary[k].unit}</span></div></div>` : "";
  body.innerHTML = `<div class="flex items-start gap-3">${evIcon(e.kind, "h-10 w-10")}<div><div class="text-[20px] text-white">${esc(e.title)}</div><div class="text-[13px] text-slate-300">${esc(e.subtitle)}</div><div class="mt-1 text-[12px] text-slate-400">${dFull(e.ts)}</div></div></div>
    <div class="mt-3 flex gap-2">${impChip(e.importance)}<span class="chip border-sky-400/30 text-sky-300">${esc(catName(e.category))}</span></div>
    ${e.glossary ? `<div class="card mt-4"><div class="text-[13px] font-semibold text-cyan-200">O que significa</div><div class="mt-1 text-[13px] leading-relaxed text-slate-200">${esc(e.glossary)}</div></div>` : ""}
    ${det ? `<div class="mt-4 text-[14px] text-slate-100">Detalhes registrados</div><table class="mt-1 w-full border-collapse"><tbody>${det}</tbody></table>` : ""}
    <div class="mt-4 text-[14px] text-slate-100">Contexto no momento do evento</div>
    ${iv ? `<div class="card mt-1 flex items-center gap-3">${tile(iv.app || "?", "h-10 w-10", "text-[18px]", iv.path || "")}<div class="min-w-0"><div class="truncate text-[15px] text-white">${esc(iv.app || "Sem aplicativo em primeiro plano")}</div><div class="text-[12px] text-slate-400">${evTime(iv.start_ts)} a ${iv.open ? "agora" : evTime(iv.end_ts)}${dot}${esc(stateTxt(iv.state))}${dot}Tomada: ${iv.ac === 1 ? "sim" : iv.ac === 0 ? "não" : "N/D"}</div></div></div>
      <div class="mt-2 grid grid-cols-2 gap-2">${sm("cpu", "CPU")}${sm("gpu", "GPU")}${sm("ram", "RAM")}${sm("temp", "Temp. CPU")}</div>
      <div class="mt-3 flex gap-2"><button id="ed-hist" class="btn btn-sm">Ver no Histórico</button><button id="ed-iv" class="btn btn-sm">Abrir todos os sensores do intervalo</button></div>`
      : `<div class="mt-1 text-[13px] text-slate-400">Este evento não está associado a um intervalo gravado.</div>`}`;
  if (iv) {
    $("#ed-hist", body).addEventListener("click", () => { closeDrawer(); openHistoryAt(iv.start_ts, iv.end_ts, iv.id); });
    $("#ed-iv", body).addEventListener("click", () => openIntervalDrawer(iv.id));
  }
  hydrateIcons(body);
}
