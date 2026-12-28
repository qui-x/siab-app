/* Paginas Configuracoes (checklist, logs, preferencias) e Sobre. */
"use strict";
const LI = {timer:null, busy:false};
const LG = { name: "", q: "", tail: 512, timer: null };
const yn = (v) => v === true ? '<span class="chip border-emerald-400/40 text-emerald-300">Instalada</span>' : v === false ? '<span class="chip border-amber-400/40 text-amber-300">Não instalada</span>' : '<span class="chip border-slate-500/50 text-slate-300">N/D</span>';
const rowKV = (k, v) => `<div class="flex justify-between gap-6 border-t border-sky-300/10 py-2 text-[13px]"><span class="shrink-0 text-slate-400">${k}</span><span class="min-w-0 break-words text-right text-slate-100">${v}</span></div>`;

async function runDiagnosticReport() {
  const body = openDrawer("Relatório de diagnóstico do Agent", loadingHtml("Executando o diagnóstico (até 90 s)..."), { width: 760 });
  const r = await api.run_diagnostic();
  if (!r.text) { body.innerHTML = errorHtml(r.error || "O diagnóstico não produziu relatório."); return; }
  body.innerHTML = `<div class="mb-2 flex items-center gap-2"><span class="chip ${r.ok ? "border-emerald-400/40 text-emerald-300" : "border-amber-400/40 text-amber-300"}">${r.ok ? "Concluído" : "Concluído com avisos"}</span><button id="dg-copy" class="btn btn-sm ml-auto">${ico("copy", "h-4 w-4")}Copiar relatório</button></div>
    <pre class="max-h-[75vh] overflow-auto whitespace-pre-wrap rounded-lg bg-black/30 p-3 text-[12px] leading-relaxed text-slate-200 select-text">${esc(r.text)}</pre>`;
  $("#dg-copy", body).addEventListener("click", async () => { try { await navigator.clipboard.writeText(r.text); toast("Relatório copiado"); } catch (e) { toast("Não foi possível copiar automaticamente"); } });
}

R.config = {
  async build(el) {
    const s = await guard(el, () => api.settings(), "Lendo configurações..."); if (!s || current !== "config") return;
    const a = s.agent, rec = s.recording, dbh = s.db_health || {};
    el.innerHTML = pageHeader("Configurações", "Diagnóstico do ambiente, estado do Agent e do LibreHardwareMonitor, dados gravados, logs e preferências desta janela.") + `<div class="grid grid-cols-2 gap-3">
      <div class="card col-span-2"><div class="mb-1 flex items-center gap-3"><div class="text-[16px] text-slate-100">Diagnóstico do ambiente</div><span id="dg-sum"></span>
        <button id="dg-run" class="btn btn-sm ml-auto">${ico("refresh", "h-4 w-4")}Verificar novamente</button><button id="dg-rep" class="btn btn-sm">${ico("file", "h-4 w-4")}Relatório completo do Agent</button></div><div id="dg-list" class="mt-1"></div></div>
      <div id="legacy-card" class="card col-span-2"><div class="flex flex-wrap items-center gap-3"><div class="text-[16px] text-slate-100">Recuperar histórico</div><button id="li-refresh" class="btn btn-sm ml-auto">${ico("refresh","h-4 w-4")}Verificar pastas antigas</button></div><div id="li-sources" class="mt-2 text-[13px] text-slate-300">Procurando instalações anteriores...</div><div id="li-status" class="mt-2"></div></div>
      <div class="card"><div class="mb-1 text-[16px] text-slate-100">Agent e início automático</div>
        ${rowKV("Agent", a.running ? `<span class="chip border-emerald-400/40 text-emerald-300">Em execução</span> PID ${a.pid}` : '<span class="chip border-red-400/40 text-red-300">Parado</span>')}
        ${a.running ? rowKV("Em execução desde", dFull(a.since)) + rowKV("Consumo do Agent", `${nf(a.cpu_pct, 1)}% de CPU${dot}${nf(a.rss_mb, 0)} MB`) : ""}
        ${rowKV("Início automático com o Windows", s.autostart ? '<span class="chip border-emerald-400/40 text-emerald-300">Configurado pelo instalador</span>' : '<span class="chip border-amber-400/40 text-amber-300">Não configurado</span>')}
        ${s.autostart ? "" : Object.entries(s.tasks).map(([t, v]) => rowKV("Tarefa " + esc(t), yn(v))).join("")}
        ${a.running ? "" : `<div class="mt-3 flex gap-2"><button id="c-start" class="btn btn-sm">${ico("play", "h-4 w-4")}Iniciar Agent</button></div>`}
        <div class="mt-3 text-[12px] leading-relaxed text-slate-400">O instalador inicia o Agent e o LibreHardwareMonitor e os registra no início do Windows.</div></div>
      <div class="card"><div class="mb-1 text-[16px] text-slate-100">LibreHardwareMonitor</div>${rowKV("Endereço dos sensores", esc(s.lhm_url))}
        <div class="mt-3 flex items-center gap-3"><button id="c-test" class="btn btn-sm">Testar conexão</button><span id="c-test-r" class="text-[13px] text-slate-300"></span></div>
        <div class="mt-3 text-[12px] leading-relaxed text-slate-400">O LHM precisa estar em execução como administrador, com o Remote Web Server ligado, para fornecer temperaturas e potência da CPU.</div></div>
      <div class="card"><div class="mb-1 text-[16px] text-slate-100">Dados gravados</div>${rowKV("Pasta de dados", esc(s.root))}${rowKV("Banco SQLite", s.db.size_mb == null ? "ainda não criado" : nf(s.db.size_mb, 1) + " MB")}${rowKV("Estado do banco", dbh.state === "ok" ? "legível" : esc(dbh.message || dbh.state || "N/D"))}
        ${rowKV("Intervalos / eventos", `${nf(s.db.intervals)} / ${nf(s.db.events)}`)}${rowKV("Período gravado", s.db.first_ts ? `${dFull(s.db.first_ts)} até ${dFull(s.db.last_ts)}` : "N/D")}${rowKV("Exportações", esc(s.exports))}
        <div class="mt-3 flex gap-2"><button id="c-fold" class="btn btn-sm">${ico("folder", "h-4 w-4")}Pasta de dados</button><button id="c-exp" class="btn btn-sm">${ico("folder", "h-4 w-4")}Pasta de exportações</button></div></div>
      <div class="card"><div class="mb-1 text-[16px] text-slate-100">Parâmetros de gravação <span class="chip ml-2 border-slate-500/50 text-slate-300">somente leitura</span></div>
        ${rowKV("Amostragem", nf(rec.sample_secs, 0) + " s")}${rowKV("Processos / Event Log", `${nf(rec.process_secs, 0)} s / ${nf(rec.eventlog_secs, 0)} s`)}${rowKV("Confirmação de mudança", nf(rec.confirm_secs, 0) + " s")}
        ${rowKV("Duração máxima de um intervalo", nf(rec.max_interval_h, 0) + " h")}${rowKV("RAM crítica / bateria crítica", `${nf(rec.ram_critical_pct, 0)}% / ${nf(rec.battery_critical_pct, 0)}%`)}
        <div class="mt-3 text-[12px] leading-relaxed text-slate-400">Valores padrão compilados no Agent. Editá-los exige que o Agent leia um arquivo de configuração, o que ainda não existe.</div></div>
      <div class="card"><div class="mb-1 text-[16px] text-slate-100">Preferências desta janela</div><div id="pf" class="mt-2 flex flex-col gap-3"></div></div>
      <div class="card col-span-2"><div class="mb-2 flex items-center gap-3"><div class="text-[16px] text-slate-100">Logs diários (TXT do Agent)</div>
        <div class="relative"><select id="lg-file" class="field !h-8 appearance-none pr-8 text-[12px]"></select><span class="pointer-events-none absolute right-2 top-2 text-slate-300">${ico("chev", "h-4 w-4")}</span></div>
        <div class="relative"><span class="absolute left-2.5 top-2 text-slate-400">${ico("search", "h-4 w-4")}</span><input id="lg-q" class="field !h-8 w-64 pl-9 text-[12px]" placeholder="Buscar no arquivo" value="${esc(LG.q)}"></div>
        <select id="lg-tail" class="field !h-8 text-[12px]">${[[256, "últimos 256 KB"], [512, "últimos 512 KB"], [2048, "últimos 2 MB"]].map(([v, t]) => `<option value="${v}" ${LG.tail === v ? "selected" : ""}>${t}</option>`).join("")}</select>
        <span id="lg-meta" class="ml-auto text-[12px] text-slate-400"></span><button id="lg-copy" class="btn btn-sm">${ico("copy", "h-4 w-4")}Copiar</button><button id="lg-fold" class="btn btn-sm">${ico("folder", "h-4 w-4")}Pasta</button></div>
        <pre id="lg-view" class="max-h-[380px] min-h-[120px] overflow-auto whitespace-pre rounded-lg bg-black/30 p-3 text-[12px] leading-relaxed text-slate-200 select-text"></pre></div></div>`;
    $("#c-fold").addEventListener("click", () => api.open_path(s.root)); $("#c-exp").addEventListener("click", () => api.open_path(s.exports)); $("#lg-fold").addEventListener("click", () => api.open_path(s.root + (s.root.includes("\\") ? "\\Logs" : "/Logs")));
    $("#c-start")?.addEventListener("click", async () => { const r = await api.start_agent(); toast(r.ok ? "Agent iniciado; verificando leituras..." : "Não foi possível iniciar: " + (r.error || "")); });
    $("#c-test").addEventListener("click", async () => {
      $("#c-test-r").textContent = "Testando..."; const r = await api.test_lhm("");
      $("#c-test-r").innerHTML = r.ok ? `<span class="text-emerald-300">OK</span>: ${r.sensors} sensores, ${r.mapped} mapeados${r.cpu_temp ? "" : ' <span class="text-amber-300">(sem temperatura de CPU: LHM sem administrador?)</span>'}` : `<span class="text-red-300">Falhou</span>: ${esc(r.error)}`;
    });
    $("#dg-run").addEventListener("click", () => R.config.diag()); $("#dg-rep").addEventListener("click", runDiagnosticReport);
    $("#li-refresh").addEventListener("click", () => R.config.legacy());
    R.config.prefs(s.prefs); R.config.diag(); R.config.logs(); R.config.legacy();
  },
  async diag() {
    const box = $("#dg-list"); const d = await guard(box, () => api.diagnostics(), "Verificando o ambiente..."); if (!d || current !== "config") return;
    const m = { ok: "ok", warn: "warn", fail: "crit", na: "na" }, sm = d.summary;
    $("#dg-sum").innerHTML = sm.level === "ok" ? '<span class="chip border-emerald-400/40 text-emerald-300">Tudo certo</span>' : `<span class="chip ${sm.fail ? "border-red-400/40 text-red-300" : "border-amber-400/40 text-amber-300"}">${sm.fail ? sm.fail + " falha(s)" : ""}${sm.fail && sm.warn ? " e " : ""}${sm.warn ? sm.warn + " atenção" : ""}</span>`;
    box.innerHTML = d.items.map((i) => `<div class="flex items-start gap-3 border-t border-sky-300/10 py-2">${evIcon(m[i.status], "h-6 w-6")}<div class="min-w-0 flex-1"><div class="text-[14px] text-slate-100">${esc(i.title)}</div><div class="text-[12px] text-slate-400">${esc(i.evidence)}</div>${i.hint ? `<div class="mt-0.5 text-[12px] text-amber-300">${esc(i.hint)}</div>` : ""}</div></div>`).join("");
  },
  async legacy() {
    clearTimeout(LI.timer);
    const slot = $("#li-sources"), statusSlot = $("#li-status");
    if (!slot || current !== "config") return;
    slot.textContent = "Verificando histórico anterior...";
    const r = await guard(slot, () => api.legacy_preview(), "Verificando histórico anterior...");
    if (!r || current !== "config" || $("#li-sources") !== slot) return;
    if (!r.ok) { slot.textContent = r.error || "Não foi possível verificar."; return; }
    const sourceLabels = {ok:"Banco legível",missing:"Somente arquivos (sem SQLite)",incompatible:"Esquema incompatível",damaged:"Banco danificado",unreadable:"Banco ilegível"};
    slot.innerHTML = r.sources.length ? r.sources.map((src) => {
      const c = src.counts || {}, id = esc(src.id);
      return `<div class="rounded-lg border border-sky-300/15 bg-black/15 p-3 mt-2">
        <div class="text-[14px] break-all text-slate-100">${esc(src.path)}</div>
        <div class="mt-1 flex flex-wrap gap-2"><span class="chip ${src.db_state === "ok" ? "border-emerald-400/40 text-emerald-300" : "border-amber-400/40 text-amber-300"}">${esc(sourceLabels[src.db_state] || src.db_state)}</span><span class="chip">${nf(src.txt_files)} TXT</span>${src.db_state === "ok" ? `<span class="chip">${nf(c.intervals || 0)} intervalos</span><span class="chip">${nf(c.events || 0)} eventos</span><span class="chip">${nf(c.battery_snapshots || 0)} registros de bateria</span>` : ""}</div>
        ${src.first_ts != null ? `<div class="mt-2 text-[12px] text-slate-300">Período: ${dFull(src.first_ts)} até ${dFull(src.last_ts)}</div>` : ""}
        <div class="mt-2 text-[12px] text-slate-400">Uma cópia de segurança será criada. Duplicatas serão ignoradas, intervalos sobrepostos ficarão na cópia e nenhum arquivo original será apagado. TXT diferentes do mesmo dia serão mantidos separadamente.</div>
        <div class="mt-3 flex flex-wrap items-center gap-3" data-legacy="${id}"><label class="flex items-center gap-2 text-[12px] text-slate-300"><input type="checkbox" class="li-confirm"> Confirmo a importação desta pasta</label><button class="btn btn-sm li-import ml-auto" disabled>${ico("dl","h-4 w-4")}Importar histórico</button></div>
      </div>`;
    }).join("") : "Nenhuma pasta antiga foi encontrada.";
    function setBusy(busy) {
      if (current !== "config" || $("#li-sources") !== slot) return;
      LI.busy = busy;
      $("#li-refresh").disabled = busy;
      slot.querySelectorAll("[data-legacy]").forEach((row) => {
        const ck = row.querySelector(".li-confirm"), btn = row.querySelector(".li-import");
        ck.disabled = busy; btn.disabled = busy || !ck.checked;
      });
    }
    function renderResult(st) {
      if (current !== "config" || $("#li-status") !== statusSlot) return;
      if (!st || !st.state) { statusSlot.innerHTML = ""; setBusy(false); return; }
      if (st.state === "queued" || st.state === "running") {
        setBusy(true);
        statusSlot.innerHTML = `<div class="rounded-lg border border-cyan-400/30 p-3 text-[13px] text-cyan-200">${st.state === "queued" ? "Importação solicitada. Aguardando o Agent em execução..." : "Importando e preservando os originais. Aguarde a conclusão..."}</div>`;
        LI.timer = setTimeout(async () => {
          if (current !== "config" || $("#li-status") !== statusSlot) return;
          try { renderResult(await api.legacy_import_status()); }
          catch (e) { setBusy(false); statusSlot.textContent = "Não foi possível consultar o estado; verifique novamente."; }
        }, 2000);
        return;
      }
      setBusy(false);
      slot.querySelectorAll(".li-confirm").forEach(ck => ck.checked = false);
      slot.querySelectorAll(".li-import").forEach(btn => btn.disabled = true);
      if (st.state === "error") {
        statusSlot.innerHTML = `<div class="rounded-lg border border-red-400/30 p-3 text-[13px] text-red-200">Importação não concluída: ${esc(st.error || "erro desconhecido")}. Os originais não foram apagados.</div>`;
        return;
      }
      const names = {intervals:"Intervalos",events:"Eventos",battery_snapshots:"Registros de bateria",app_sessions:"Sessões de aplicativos",system_boots:"Inicializações"};
      const entries = Object.entries(st.counts || {});
      const conflict = entries.reduce((n,[,c]) => n+(c.conflict || 0),0);
      statusSlot.innerHTML = `<div class="rounded-lg border ${st.warnings?.length || conflict || st.txt_pending ? "border-amber-400/40" : "border-emerald-400/30"} p-3">
        <div class="flex flex-wrap items-center gap-2"><span class="text-[14px] text-slate-100">Resultado da última importação</span><span class="chip ${st.warnings?.length || conflict || st.txt_pending ? "border-amber-400/40 text-amber-300" : "border-emerald-400/40 text-emerald-300"}">${st.warnings?.length || conflict || st.txt_pending ? "Concluída com avisos" : "Concluída"}</span><button id="li-archive" class="btn btn-sm ml-auto">${ico("folder","h-4 w-4")}Abrir cópia de segurança</button></div>
        <div class="overflow-x-auto mt-2"><table class="w-full border-collapse text-[12px]"><thead><tr><th class="th text-left">Dados</th><th class="th">Importados</th><th class="th">Duplicados</th><th class="th">Conflitos</th></tr></thead><tbody>${entries.map(([key,c]) => `<tr><td class="td">${esc(names[key] || key)}</td><td class="td text-center text-emerald-300">${nf(c.added || 0)}</td><td class="td text-center">${nf(c.duplicate || 0)}</td><td class="td text-center ${c.conflict ? "text-amber-300" : ""}">${nf(c.conflict || 0)}</td></tr>`).join("")}</tbody></table></div>
        <div class="mt-2 flex flex-wrap gap-3 text-[12px] text-slate-300"><span>TXT copiados: ${nf(st.txt_copied || 0)}</span><span>TXT separados: ${nf(st.txt_separate || 0)}</span><span>TXT idênticos: ${nf(st.txt_duplicate || 0)}</span><span>Exportações pendentes: ${nf(st.txt_pending || 0)}</span></div>
        ${conflict ? '<p class="mt-2 text-[12px] text-amber-300">Intervalos conflitantes foram preservados na cópia do banco antigo, sem duplicar o tempo no Histórico.</p>' : ""}
        ${(st.warnings || []).map(w => `<div class="mt-1 text-[12px] text-amber-300">${esc(w)}</div>`).join("")}
        <div class="mt-2 text-[12px] text-slate-400">Os originais foram preservados. Abra novamente o Histórico ou a lista de TXT para consultar os dados atualizados.</div>
      </div>`;
      $("#li-archive")?.addEventListener("click", () => api.open_path(st.archive));
      R.config.diag();
      R.config.logs();
    }
    slot.querySelectorAll("[data-legacy]").forEach(row => {
      const ck = row.querySelector(".li-confirm"), btn = row.querySelector(".li-import");
      ck.addEventListener("change", () => btn.disabled = LI.busy || !ck.checked);
      btn.addEventListener("click", async () => {
        if (!ck.checked || LI.busy) return;
        setBusy(true);
        try {
          const result = await api.legacy_import(row.dataset.legacy);
          if (!result.ok) { setBusy(false); toast(result.error || "Falha ao solicitar importação"); return; }
          renderResult(result);
        } catch (e) { setBusy(false); toast("Não foi possível solicitar a importação."); }
      });
    });
    renderResult(r.status);
  },
  prefs(p) {
    const sel = (id, label, opts, val) => `<div class="flex items-center justify-between gap-4"><span class="text-[13px] text-slate-300">${label}</span><div class="relative"><select id="${id}" class="field !h-8 appearance-none pr-8 text-[12px]">${opts.map(([v, t]) => `<option value="${v}" ${String(val) === String(v) ? "selected" : ""}>${t}</option>`).join("")}</select><span class="pointer-events-none absolute right-2 top-2 text-slate-300">${ico("chev", "h-4 w-4")}</span></div></div>`;
    $("#pf").innerHTML = sel("pf-ch", "Período do gráfico do Painel", [[1, "Última hora"], [6, "Últimas 6 horas"], [24, "Últimas 24 horas"]], p.chart_hours) + sel("pf-hs", "Período inicial do Histórico", [[6, "6 horas"], [24, "24 horas"], [168, "7 dias"], [720, "30 dias"]], p.history_hours) +
      sel("pf-ev", "Período inicial dos Eventos", [[24, "24 horas"], [168, "7 dias"], [720, "30 dias"]], p.events_hours) + sel("pf-sp", "Tela inicial", PAGES.map((x) => [x.id, x.label]), p.start_page) +
      sel("pf-ic", "Ícones reais dos aplicativos", [["1", "Sim"], ["0", "Não (usar letra)"]], p.app_icons === false ? "0" : "1");
    $("#pf").innerHTML += "";
    const save = async () => { PREFS = await api.prefs_set({ chart_hours: +$("#pf-ch").value, history_hours: +$("#pf-hs").value, events_hours: +$("#pf-ev").value, start_page: $("#pf-sp").value, app_icons: $("#pf-ic").value === "1" }); chartHours = PREFS.chart_hours; toast("Preferências salvas"); };
    ["#pf-ch", "#pf-hs", "#pf-ev", "#pf-sp", "#pf-ic"].forEach((id) => $(id).addEventListener("change", save));
  },
  async logs() {
    const files = await api.logs_list(), sel = $("#lg-file");
    sel.innerHTML = files.length ? files.map((f) => `<option value="${esc(f.name)}">${esc(f.name)} (${nf(f.size / 1024, 0)} KB)</option>`).join("") : '<option value="">Nenhum arquivo</option>';
    if (!files.length) { $("#lg-view").textContent = "Nenhum arquivo de log encontrado em Logs/. O Agent cria um TXT por dia quando grava."; return; }
    LG.name = files.some((f) => f.name === LG.name) ? LG.name : files[0].name; sel.value = LG.name;
    const draw = async () => {
      const r = await api.log_read(LG.name, LG.q, LG.tail); if (current !== "config") return;
      if (r.error) { $("#lg-view").textContent = r.error; return; }
      const q = esc(LG.q.trim()), re = q ? new RegExp(q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "gi") : null;
      $("#lg-view").innerHTML = r.lines.map((l) => { const e = esc(l); return re ? e.replace(re, (m) => `<mark class="bg-cyan-400/35 text-white">${m}</mark>`) : e; }).join("\n") || "Nenhuma linha corresponde à busca.";
      $("#lg-meta").innerHTML = `${nf(r.size / 1024, 0)} KB${r.truncated ? " (mostrando o final)" : ""}${dot}${nf(r.lines.length)} linha(s)${LG.q ? " correspondente(s)" : ""}`;
      $("#lg-view").scrollTop = LG.q ? 0 : $("#lg-view").scrollHeight; $("#lg-view").dataset.raw = r.lines.join("\n");
    };
    sel.addEventListener("change", () => { LG.name = sel.value; draw(); });
    $("#lg-tail").addEventListener("change", (e) => { LG.tail = +e.target.value; draw(); });
    $("#lg-q").addEventListener("input", (e) => { LG.q = e.target.value; clearTimeout(LG.timer); LG.timer = setTimeout(draw, 250); });
    $("#lg-copy").addEventListener("click", async () => { try { await navigator.clipboard.writeText($("#lg-view").dataset.raw || ""); toast("Texto copiado"); } catch (e) { toast("Não foi possível copiar automaticamente"); } });
    draw();
  },
};

R.sobre = {
  async build(el) {
    const a = await guard(el, () => api.about(), "Lendo informações do sistema..."); if (!a || current !== "sobre") return;
    const cpu = a.cpu && a.cpu.Name ? esc(a.cpu.Name.trim()) : "N/D";
    const cls = (t, c, d) => `<tr><td class="td w-64 text-slate-100">${t}</td><td class="td"><span class="chip ${c}">${d[0]}</span></td><td class="td text-slate-300">${d[1]}</td></tr>`;
    el.innerHTML = pageHeader("Sobre", `NotebookAI v${esc(a.version)}`, `<button id="s-rep" class="btn">${ico("file", "h-4 w-4")}Gerar relatório de diagnóstico</button>`) + `<div class="grid grid-cols-2 gap-3">
      <div class="card"><div class="mb-1 text-[16px] text-slate-100">Equipamento</div>${rowKV("Modelo", esc(a.model.text))}${rowKV("Sistema", `${esc(a.os.name)}${a.os.display ? " " + esc(a.os.display) : ""} (build ${esc(a.os.build)})`)}${rowKV("Processador", cpu)}
        ${rowKV("Vídeo", a.gpu ? esc(a.gpu.join(", ") || "N/D") : "N/D")}${rowKV("Memória", a.ram ? esc(a.ram.map((m) => nf(m.gb, 0) + " GB" + (m.mts ? " @ " + m.mts + " MT/s" : "")).join(" + ") || "N/D") : "N/D")}
        ${rowKV("Armazenamento", a.disks ? esc(a.disks.map((d) => `${d.name} (${nf(d.gb, 0)} GB)`).join(", ") || "N/D") : "N/D")}${a.static_error ? rowKV("Aviso", esc(a.static_error)) : ""}</div>
      <div class="card"><div class="mb-1 text-[16px] text-slate-100">Versões e licenças</div>${rowKV("Programa", "v" + esc(a.version))}${rowKV("Esquema do banco", esc(a.schema || "N/D"))}${rowKV("Python", esc(a.python))}
        <div class="mt-3 text-[12px] leading-relaxed text-slate-400">O LibreHardwareMonitor é distribuído sem modificações sob a licença MPL-2.0 (github.com/LibreHardwareMonitor/LibreHardwareMonitor); somente o arquivo LibreHardwareMonitor.config vem pré-configurado. Os avisos completos estão em THIRD-PARTY-NOTICES.txt.</div>
        <div class="mt-3"><button id="s-copy" class="btn btn-sm">${ico("copy", "h-4 w-4")}Copiar informações para suporte</button></div></div>
      <div class="card col-span-2"><div class="mb-2 text-[16px] text-slate-100">O que é medido, calculado, estimado ou indisponível</div><div class="max-w-full overflow-x-auto"><table class="w-full border-collapse"><tbody>
        ${cls("Uso de CPU, GPU, RAM, SSD", "border-emerald-400/40 text-emerald-300", ["Medido", "Contadores do Windows (PDH) e LibreHardwareMonitor."])}
        ${cls("Temperaturas, potência, clocks", "border-emerald-400/40 text-emerald-300", ["Medido", "LibreHardwareMonitor (CPU exige LHM como administrador)."])}
        ${cls("Clock médio da CPU", "border-sky-400/40 text-sky-300", ["Calculado", "Média dos clocks por núcleo informados pelo LHM."])}
        ${cls("Saúde da bateria", "border-sky-400/40 text-sky-300", ["Calculado", "Capacidade total dividida pela capacidade de projeto."])}
        ${cls("Tempo restante da bateria", "border-amber-400/40 text-amber-300", ["Estimado", "Estimativa do Windows; varia com a carga."])}
        ${cls("Temperatura da GPU Intel integrada", "border-slate-500/50 text-slate-300", ["Indisponível", "O LHM não expõe sensor de temperatura para esta GPU."])}
        ${cls("Limitação térmica (throttling), PL1/PL2", "border-slate-500/50 text-slate-300", ["Indisponível", "O LHM não expõe esses indicadores; o Agent registra apenas temperatura muito alta."])}
        ${cls("Início e fim de processos", "border-slate-500/50 text-slate-300", ["Não gravado", "O Agent grava o aplicativo em primeiro plano por intervalo, não sessões de processo."])}
      </tbody></table></div></div></div>`;
    $("#s-rep").addEventListener("click", runDiagnosticReport);
    $("#s-copy").addEventListener("click", async () => { try { await navigator.clipboard.writeText(JSON.stringify(a, null, 2)); toast("Informações copiadas"); } catch (e) { toast("Não foi possível copiar automaticamente"); } });
  },
};
