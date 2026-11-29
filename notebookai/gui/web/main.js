/* Ciclo de atualizacao, preferencias, pausa da coleta com a janela oculta e inicializacao. */
"use strict";
let busy = false;
async function tick() {
  if (busy) return; busy = true;
  try { LIVE = await api.live(); applyShell(LIVE); if (R[current] && R[current].update && current === "painel") R[current].update(LIVE); }
  catch (e) { console.error(e); } finally { busy = false; }
}
async function init() {
  PREFS = await api.prefs_get().catch(() => ({}));
  chartHours = PREFS.chart_hours || 6;
  HS.P = { preset: String(PREFS.history_hours || 24) }; EV.P = { preset: String(PREFS.events_hours || 168) };
  buildNav();
  $("#wmin").addEventListener("click", () => api.win_minimize());
  $("#wmax").addEventListener("click", () => api.win_toggle_maximize());
  $("#wclose").addEventListener("click", () => api.win_close());
  $("#btn-export").addEventListener("click", () => exportCsv(current === "historico" ? HS.P : { preset: "24" }));
  $("#drawer-x").addEventListener("click", closeDrawer); $("#drawer-bg").addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });
  // janela minimizada/oculta: para a coleta ao vivo (custo zero); ao voltar, retoma
  document.addEventListener("visibilitychange", () => { api.set_active(!document.hidden); if (!document.hidden) tick(); });
  go(PAGES.some((p) => p.id === PREFS.start_page) ? PREFS.start_page : "painel");
  setInterval(tick, 2000);
  setInterval(() => { if (current === "apps" && AP.tab === "now" && !document.hidden) R.apps.loadNow(); }, 2500);
}
if (window.pywebview) window.addEventListener("pywebviewready", init); else document.addEventListener("DOMContentLoaded", init);
