// ---------------------------------------------------------------- PAGINA: Painel Principal
let chartHours = 6;
const CH = { data: null, hidden: {} };
R.painel = {
  build(el) {
    const mc = (id, icon, title, color) => `<div class="card flex cursor-pointer flex-col transition-colors hover:border-cyan-300/40" data-g="${id}" title="Ver todos os sensores"><div class="flex items-start justify-between"><div class="flex items-center gap-2.5 text-[17px] text-slate-100"><span style="color:${color}">${ico(icon, "h-6 w-6")}</span>${title}</div>
        <div class="text-right"><div id="v-${id}" class="text-[28px] font-semibold leading-none text-white">N/D</div><div id="v2-${id}" class="mt-1 text-[12px] text-slate-300">&nbsp;</div></div></div>
        <div id="sp-${id}" class="mt-1.5 min-h-[56px] flex-1">${spark([], color)}</div><div id="f-${id}" class="mt-1 truncate text-[11.5px] text-slate-300" title="">&nbsp;</div></div>`;
    el.innerHTML = `<div class="flex min-h-full flex-col gap-3">
    <div id="dashboard-hero" class="card flex shrink-0 items-center gap-6 !rounded-2xl !p-0 px-6 max-[1280px]:gap-3 max-[1280px]:px-4" style="height:128px">
      <div id="hero-ring" class="grid h-[88px] w-[88px] shrink-0 place-items-center rounded-full max-[1280px]:h-[64px] max-[1280px]:w-[64px] border-[3px] border-cyan-300/80 text-cyan-300" style="box-shadow:0 0 22px rgba(34,211,238,.35), inset 0 0 18px rgba(34,211,238,.18)"><span id="hero-ico">${ico("check", "h-12 w-12")}</span></div>
      <div class="min-w-0 flex-1"><div id="hero-t" class="text-[33px] font-semibold leading-tight text-cyan-300 max-[1280px]:text-[24px]">Iniciando...</div><div id="hero-s" class="mt-1 text-[17px] text-slate-200 max-[1280px]:text-[13px]">Aguardando a primeira leitura</div></div>
      <div id="summary-row" class="flex items-center">
        ${[["cpu", "cpu", "CPU"], ["gpu", "gpu", "GPU"], ["ram", "ram", "RAM"], ["temp", "therm", "Temp."]].map(([id, ic, lb], i) => `
        <div class="flex items-center gap-3 ${i ? "border-l border-sky-300/15 pl-5 max-[1280px]:pl-3" : ""} pr-5 max-[1280px]:pr-3"><span class="text-cyan-300 max-[1280px]:hidden">${ico(ic, "h-11 w-11")}</span>
        <div><div class="text-[13px] text-slate-300">${lb}</div><div id="q-${id}" class="text-[21px] leading-tight text-white">N/D</div></div></div>`).join("")}
      </div>
    </div>
    <div id="main-cards" class="grid min-h-[360px] flex-[1.3] grid-cols-4 grid-rows-2 gap-3 max-[1280px]:flex-none max-[1280px]:grid-cols-3 max-[1280px]:grid-rows-none max-[1280px]:auto-rows-[minmax(170px,auto)]">
      ${mc("cpu", "cpu", "CPU", COLORS.cpu)}${mc("gpu", "gpu", "GPU", COLORS.cpu)}${mc("ram", "ram", "RAM", COLORS.cpu)}
      <div id="fgcard" class="card row-span-2 flex flex-col max-[1280px]:order-last max-[1280px]:col-span-3 max-[1280px]:row-span-1"></div>
      ${mc("ssd", "disk", "SSD", COLORS.cpu)}
      <div class="card flex cursor-pointer flex-col transition-colors hover:border-cyan-300/40" data-g="battery" title="Ver todos os sensores"><div class="flex items-start justify-between"><div class="flex items-center gap-2.5 text-[17px] text-slate-100"><span class="text-emerald-300">${ico("bat", "h-6 w-6")}</span>Bateria</div><div id="v-bat" class="text-[28px] font-semibold leading-none text-white">N/D</div></div>
        <div class="bar-track mt-5 !h-[14px]"><div id="bat-bar" class="h-full rounded-full" style="width:0%;background:linear-gradient(90deg,#10b981,#5eead4)"></div></div>
        <div id="bat-l1" class="mt-3 text-[14px] text-slate-200">&nbsp;</div><div id="bat-l2" class="mt-1 text-[14px] text-slate-200">&nbsp;</div></div>
      <div class="card flex flex-col"><div class="flex items-center gap-2.5 text-[17px] text-slate-100"><span class="text-sky-300">${ico("win", "h-6 w-6")}</span>Sistema</div>
        <div id="sys-os" class="mt-4 text-[19px] text-white">N/D</div><div id="sys-b" class="mt-1 text-[14px] text-slate-200">&nbsp;</div><div id="sys-c" class="mt-2 text-[12px] leading-snug text-slate-400">&nbsp;</div></div>
    </div>
    <div id="trend-section" class="grid min-h-[250px] flex-1 grid-cols-4 gap-3 max-[1280px]:flex-none max-[1280px]:grid-cols-1">
      <div class="card col-span-3 flex min-h-[250px] flex-col max-[1280px]:col-span-1">
        <div class="mb-2 flex items-center gap-3"><div class="text-[17px] text-slate-100">Uso ao Longo do Tempo</div>
          <div class="relative"><select id="ch-per" class="field !h-8 appearance-none pr-8 text-[13px]"><option value="1">Última hora</option><option value="6" selected>Últimas 6 horas</option><option value="24">Últimas 24 horas</option></select><span class="pointer-events-none absolute right-2 top-2 text-slate-300">${ico("chev", "h-4 w-4")}</span></div>
          <div id="ch-leg" class="ml-2 flex items-center gap-4 text-[13px] text-slate-200"></div>
          <div id="ch-note" class="ml-auto text-[11px] text-slate-400"></div></div>
        <div id="ch-area" class="min-h-0 flex-1"></div></div>
      <div class="card flex min-h-0 flex-col"><div class="mb-2 flex items-center justify-between"><div class="text-[17px] text-slate-100">Eventos Recentes</div>
        <a id="ev-all" class="flex cursor-pointer items-center gap-1 text-[12px] text-sky-300 hover:text-sky-200">Ver todos ${ico("arr", "h-3.5 w-3.5")}</a></div><div id="ev-list" class="flex min-h-0 flex-1 flex-col justify-between overflow-hidden"></div></div>
    </div></div>`;
    $("#ch-per").value = String(chartHours);
    $("#ch-per").addEventListener("change", (e) => { chartHours = +e.target.value; api.prefs_set({ chart_hours: chartHours }); R.painel.chart(); });
    $$("[data-g]", el).forEach((c) => c.addEventListener("click", () => openSensors(c.dataset.g)));
    $("#ev-all").addEventListener("click", () => go("eventos"));
    R.painel.chart();
    R.painel._ct = setInterval(() => current === "painel" ? R.painel.chart() : clearInterval(R.painel._ct), 20000);
  },
  async chart() {
    const c = await guard($("#ch-area"), () => api.chart(chartHours));
    if (!c || current !== "painel") return;
    CH.data = c; R.painel.drawChart();
  },
  drawChart() {
    const c = CH.data; if (!c) return;
    $("#ch-note").textContent = c.source === "vazio" ? "" : "Dados resumidos por intervalo (gravados pelo Agent)";
    const defs = [["cpu", "CPU", COLORS.cpu], ["gpu", "GPU", COLORS.gpu], ["ram", "RAM", COLORS.ram]];
    $("#ch-leg").innerHTML = defs.map(([k, n, col]) => `<button data-k="${k}" class="flex items-center gap-1.5 ${CH.hidden[k] ? "opacity-40" : ""}" title="Clique para ${CH.hidden[k] ? "mostrar" : "ocultar"}"><i class="h-2.5 w-2.5 rounded-full" style="background:${col}"></i>${n}</button>`).join("");
    $$("#ch-leg button").forEach((b) => b.addEventListener("click", () => { CH.hidden[b.dataset.k] = !CH.hidden[b.dataset.k]; R.painel.drawChart(); }));
    lineChart($("#ch-area"), { gap: (c.step || 0) * 1.6, since: c.since, until: c.until, ymin: 0, ymax: 100, yticks: [0, 50, 100], yfmt: (v) => nf(v, 0) + "%", vfmt: (v) => nf(v, 0) + "%",
      series: defs.map(([k, n, col]) => ({ name: n, pts: c.series[k] || [], color: col, hidden: CH.hidden[k] })),
      empty: "Sem dados gravados neste período. O histórico aparece quando o Agent está gravando." });
  },
  update(L) {
    const st = L.state, ok = st.level === "ok", partial = st.level === "partial";
    $("#hero-t").textContent = st.title; $("#hero-s").textContent = st.subtitle;
    const col = ok ? "#5eead4" : partial ? "#fbbf24" : st.level === "stopped" ? "#f87171" : "#94a3b8";
    $("#hero-ring").style.borderColor = col; $("#hero-ring").style.color = col;
    $("#hero-t").style.color = ok ? "#22d3ee" : col;
    $("#hero-ico").innerHTML = ico(ok ? "check" : st.level === "wait" ? "clock" : "alert", "h-12 w-12");
    const q = L.quick;
    $("#q-cpu").textContent = pct(q.cpu); $("#q-gpu").textContent = pct(q.gpu);
    $("#q-ram").textContent = q.ram_gb == null ? "N/D" : nf(q.ram_gb, 1) + " GB"; $("#q-temp").textContent = q.temp == null ? "N/D" : nf(q.temp, 0) + " °C";
    const C = L.cpu, G = L.gpu, M = L.ram, S = L.ssd, B = L.battery;
    $("#v-cpu").textContent = pct(C.util); $("#sp-cpu").innerHTML = spark(L.spark.cpu, COLORS.cpu);
    $("#f-cpu").innerHTML = `Freq. Atual: ${hz(C.clock_mhz)}${dot}Temp.: ${C.temp == null ? "N/D" : nf(C.temp, 0) + " °C"}${C.power == null ? "" : dot + nf(C.power, 1) + " W"}`;
    $("#v-gpu").textContent = pct(G.util); $("#sp-gpu").innerHTML = spark(L.spark.gpu, COLORS.cpu);
    $("#f-gpu").innerHTML = `Freq. Atual: ${hz(G.clock_mhz)}${dot}` + (G.temp != null ? `Temp.: ${nf(G.temp, 0)} °C` : "Temp.: N/D (sem sensor)");
    const total = M.total_gb ?? null;
    $("#v-ram").textContent = M.used_gb == null ? "N/D" : nf(M.used_gb, 1) + " GB"; $("#v2-ram").textContent = M.pct == null ? "\u00a0" : `(${nf(M.pct, 0)}%)`;
    $("#sp-ram").innerHTML = spark(L.spark.ram, COLORS.cpu);
    $("#f-ram").textContent = total ? `Total: ${nf(total, 0)} GB` : "Total: N/D";
    $("#v-ssd").textContent = pct(S.util); $("#sp-ssd").innerHTML = spark(L.spark.ssd, COLORS.cpu);
    $("#f-ssd").innerHTML = `Leitura: ${nf(S.read_mbps, 0)} MB/s${dot}Escrita: ${nf(S.write_mbps, 0)} MB/s${dot}Temp.: ${S.temp == null ? "N/D" : nf(S.temp, 0) + " °C"}`;
    // bateria
    $("#v-bat").textContent = B.applicable === false ? "Sem bateria" : pct(B.pct); $("#bat-bar").style.width = (B.pct ?? 0) + "%";
    let l1 = "Restante: N/D";
    if (B.ac === true && B.pct != null && B.pct >= 99) l1 = "Carregada, na tomada";
    else if (B.ac === true) l1 = B.to_full_s ? `Carga completa em ~ ${dur(B.to_full_s)} (cálculo)` : "Carregando";
    else if (B.remaining_s) l1 = `Restante: ~ ${dur(B.remaining_s)}`;
    $("#bat-l1").textContent = B.applicable === false ? "Computador sem bateria instalada" : l1;
    $("#bat-l2").innerHTML = B.applicable === false ? "" : `Capacidade Atual: ${B.full_wh == null ? "N/D" : nf(B.full_wh, 1) + " Wh"} <span class="ml-1 cursor-help text-slate-400" title="${B.design_wh ? "Projeto: " + nf(B.design_wh, 1) + " Wh" : ""}${B.health_pct != null ? " • Saúde: " + nf(B.health_pct, 0) + "%" : ""}">${ico("info", "inline h-4 w-4 align-[-3px]")}</span>`;
    // sistema
    $("#sys-os").textContent = L.system.os; $("#sys-b").textContent = "Build: " + L.system.build; $("#sys-c").textContent = L.system.cpu_name || "";
    // primeiro plano
    const F = L.fg, fc = $("#fgcard");
    if (!F) fc.innerHTML = `<div class="text-[17px] text-cyan-200">Aplicativo em Primeiro Plano</div><div class="mt-6 text-[14px] text-slate-400">Nenhum aplicativo em primeiro plano no momento (tela bloqueada, área de trabalho ou coletor sem dados).</div>`;
    else fc.innerHTML = `<div class="text-[17px] text-cyan-200">Aplicativo em Primeiro Plano</div>
      <div class="mt-4 flex items-center gap-3.5">${tile(F.name, "h-14 w-14", "text-[24px]", F.path || "")}<div class="min-w-0"><div class="truncate text-[20px] text-white" title="${esc(F.name)}">${esc(F.name)}</div><div class="text-[14px] text-slate-300">PID: ${F.pid ?? "N/D"}</div>
        <div class="mt-1 flex gap-1.5">${F.state ? `<span class="chip ${F.state === "ACTIVE" ? "border-emerald-400/40 text-emerald-300" : "border-slate-500/50 text-slate-300"}">${F.state === "ACTIVE" ? "ATIVO" : "ABERTO"}</span>` : ""}${F.load ? `<span class="chip ${F.load === "HIGH" ? "border-red-400/40 text-red-300" : "border-sky-400/30 text-sky-300"}">Carga ${loadChip[F.load]}</span>` : ""}</div></div></div>
      <div class="my-4 border-t border-sky-300/15"></div><div class="text-[16px] text-slate-100">Uso Atual</div>
      <div class="mt-2 flex gap-5 text-[18px] text-slate-100"><span>CPU: ${pct(F.cpu)}</span><span>RAM: ${F.ram_mb == null ? "N/D" : nf(F.ram_mb / 1024, 1) + " GB"}</span></div><div class="mt-1.5 text-[18px] text-slate-100">GPU: ${pct(F.gpu)}</div>
      <div class="my-4 border-t border-sky-300/15"></div>
      <div class="flex items-center gap-3"><span class="text-slate-300">${ico("clock", "h-9 w-9")}</span><div><div class="text-[13px] text-slate-300">Sessão Atual</div>
        <div class="text-[24px] leading-tight text-white" ${F.session_s == null ? 'title="Calculada a partir dos intervalos gravados pelo Agent"' : ""}>${F.session_s == null ? "N/D" : hms(F.session_s)}</div></div></div>`;
    hydrateIcons(fc);
    // eventos recentes
    const ev = L.events;
    $("#ev-list").innerHTML = ev.length ? ev.map((e) => `<div class="flex cursor-pointer items-start gap-3 rounded-lg hover:bg-white/5" data-e="${e.id}"><span class="mt-0.5">${evIcon(e.kind, "h-7 w-7")}</span><div class="w-11 shrink-0 pt-0.5 text-[13px] text-slate-300">${evTime(e.ts)}</div>
      <div class="min-w-0"><div class="truncate text-[14px] text-slate-100">${esc(e.title)}</div><div class="truncate text-[12px] text-slate-400">${esc(e.subtitle)}</div></div></div>`).join("")
      : `<div class="text-[13px] text-slate-400">Nenhum evento gravado nos últimos 7 dias.</div>`;
  },
};
// delegacao: clique nos eventos recentes abre o detalhe (o conteudo e recriado a cada atualizacao)
document.addEventListener("click", (ev) => { const r = ev.target.closest("#ev-list [data-e]"); if (r) openEventDrawer(+r.dataset.e); });

// ---------------------------------------------------------------- detalhe dos cartoes: todos os sensores do grupo
const SENS_TITLES = { cpu: "CPU", gpu: "GPU", ram: "Memória RAM", ssd: "SSD", battery: "Bateria" };
async function openSensors(group) {
  const body = openDrawer(`${SENS_TITLES[group] || group}: sensores ao vivo`, loadingHtml("Lendo sensores..."), { width: 640 });
  const draw = async () => {
    if (!$("#sens-body")) return;
    const rows = await api.sensors_live(group);
    $("#sens-body").innerHTML = rows.length ? rows.map((r) => `<tr><td class="td"><div class="text-slate-100">${esc(r.label || r.key)}</div><div class="text-[11px] text-slate-500">${esc(r.key)}</div></td>
      <td class="td whitespace-nowrap text-right text-white">${r.value == null ? "N/D" : nf(r.value, Math.abs(r.value) >= 100 ? 0 : 1)} <span class="text-slate-400">${esc(r.unit || "")}</span></td>
      <td class="td whitespace-nowrap text-right text-slate-400">${r.min == null ? "" : nf(r.min, 1)}</td><td class="td whitespace-nowrap text-right text-slate-400">${r.max == null ? "" : nf(r.max, 1)}</td>
      <td class="td"><span class="chip ${r.kind === "measured" ? "border-emerald-400/40 text-emerald-300" : r.kind === "calculated" ? "border-sky-400/40 text-sky-300" : "border-amber-400/40 text-amber-300"}">${{ measured: "Medido", calculated: "Calculado", estimated: "Estimado" }[r.kind] || esc(r.kind)}</span></td></tr>`).join("")
      : `<tr><td class="td text-slate-400" colspan="5">Nenhum sensor deste grupo no momento.</td></tr>`;
  };
  body.innerHTML = `<div class="mb-3 flex items-center justify-between gap-3"><span class="text-[12px] text-slate-400">Leitura pontual. Mín/Máx são os registrados pela fonte desde que ela iniciou.</span><button id="sens-refresh" type="button" class="field shrink-0 !h-8 px-3 text-[12px]" aria-label="Atualizar leituras dos sensores">Atualizar leituras</button></div>
    <table class="w-full border-collapse"><thead><tr><th class="th">Sensor</th><th class="th text-right">Valor</th><th class="th text-right">Mín</th><th class="th text-right">Máx</th><th class="th">Tipo</th></tr></thead><tbody id="sens-body"></tbody></table>`;
  $("#sens-refresh").addEventListener("click", draw);
  await draw();
}

