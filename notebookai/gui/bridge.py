"""Ponte Python <-> JavaScript (pywebview js_api). Metodos PUBLICOS = API do front-end. Atributos internos comecam com
'_' (o pywebview nao os expoe/introspecta). Tudo devolve tipos JSON; formatacao (pt-BR) fica no JavaScript."""
import csv
import io
import os
import subprocess
import sys
import time
from pathlib import Path

from common.config import Config, DEFAULT_PROFILES, DISCRETE_KEYS
import psutil

from gui import APP_NAME, APP_VERSION, diag, icons, paths, sysinfo
from gui.data import History, METRICS, describe_event
from gui.engine import LiveEngine
from gui.guilog import log

TASKS = ("NotebookAI-Agent", "NotebookAI-LibreHardwareMonitor")
GROUPS = {"cpu": ["cpu."], "gpu": ["gpu."], "ram": ["ram."], "ssd": ["ssd."], "battery": ["battery."]}
SPARK_KEYS = {"cpu": ["cpu.util_pct", "cpu.lhm.util_pct"], "gpu": ["gpu.util_pct", "gpu.lhm.util_pct"],
              "ram": ["ram.used_gb", "ram.lhm.used_gb"], "ssd": ["ssd.activity_pct"]}


def _first(rd: dict, *keys):
    for k in keys:
        r = rd.get(k)
        if r is not None and r.value is not None:
            return float(r.value)
    return None


class Api:
    def __init__(self, root: Path, engine: LiveEngine | None = None, demo: bool = False):
        self._root = Path(root)
        self._engine = engine or LiveEngine()
        self._hist = History(self._root)
        self._probe = sysinfo.AgentProbe()
        self._static = sysinfo.StaticInfo()
        self._os = sysinfo.os_info()
        self._model = sysinfo.model()
        self._window = None
        self._t0 = time.time()
        self._demo = demo
        self._self = psutil.Process()
        self._self.cpu_percent(None)
        self._health = (0.0, {})
        self._seen_init = False

    # ------------------------------------------------------------------ ciclo de vida
    def _attach(self, window):
        self._window = window

    def _start(self):
        self._engine.start()

    def _shutdown(self):
        self._engine.stop()

    # ------------------------------------------------------------------ janela (barra de titulo propria)
    def win_minimize(self):
        if self._window:
            self._window.minimize()

    def win_toggle_maximize(self):
        if self._window:
            if getattr(self._window, "_maximized_flag", False):
                self._window.restore()
                self._window._maximized_flag = False
            else:
                self._window.maximize()
                self._window._maximized_flag = True

    def win_close(self):
        if self._window:
            self._window.destroy()

    # ------------------------------------------------------------------ painel ao vivo
    def live(self) -> dict:
        now = time.time()
        f = self._engine.snapshot()
        rd = f.readings if f else {}
        res = f.results if f else {}
        lhm = res.get("LibreHardwareMonitor")
        agent = self._probe.read()
        # --- estado geral (tres niveis honestos) ---
        details = []
        if f is None:
            level, title, sub = "wait", "Iniciando...", "Aguardando a primeira leitura dos sensores"
        else:
            lhm_ok = bool(lhm and lhm.status == "OK")
            if not lhm_ok:
                details.append("LibreHardwareMonitor indisponível: " + (lhm.reason if lhm and lhm.reason else "sem resposta"))
            bad = [n for n, r in res.items() if n != "LibreHardwareMonitor" and r.status != "OK"]
            if bad:
                details.append("Sem dados de: " + ", ".join(bad))
            if not agent["running"]:
                level, title, sub = "stopped", "Agent parado", "Nada está sendo gravado no histórico"
            elif details:
                level, title, sub = "partial", "Monitorando (parcial)", details[0]
            else:
                level, title, sub = "ok", "Monitorando...", "Coleta de dados ativa e eficiente"
        cpu = {"util": _first(rd, "cpu.util_pct", "cpu.lhm.util_pct"), "clock_mhz": _first(rd, "cpu.clock_mhz", "cpu.windows.freq_mhz"),
               "temp": _first(rd, "cpu.package_temp_c"), "power": _first(rd, "cpu.package_power_w")}
        gpu = {"util": _first(rd, "gpu.util_pct", "gpu.lhm.util_pct"), "clock_mhz": _first(rd, "gpu.clock_mhz"),
               "temp": _first(rd, "gpu.temp_c"), "power": _first(rd, "gpu.power_w"),
               "mem_mb": _first(rd, "gpu.shared_mem_mb", "gpu.lhm.shared_mem")}
        used = _first(rd, "ram.used_gb", "ram.lhm.used_gb")
        ram = {"used_gb": used, "pct": _first(rd, "ram.used_pct", "ram.lhm.util_pct"), "total_gb": _first(rd, "ram.total_gb"),
               "commit_pct": _first(rd, "ram.commit_pct")}
        ssd = {"label": "SSD (" + os.environ.get("SystemDrive", "C:") + ")", "util": _first(rd, "ssd.activity_pct"),
               "read_mbps": _first(rd, "ssd.read_mbps"), "write_mbps": _first(rd, "ssd.write_mbps"),
               "temp": _first(rd, "ssd.temp_c"), "life_pct": _first(rd, "ssd.life_remaining_pct")}
        ac = rd.get("battery.ac")
        bres = res.get("Battery API")
        bat = {"applicable": not (bres and bres.status == "OK" and bres.data.get("applicable") is False),
               "pct": _first(rd, "battery.pct", "battery.lhm.charge_pct"),
               "ac": None if ac is None or ac.value is None else bool(ac.value),
               "status": (bres.data.get("status") if bres and bres.status == "OK" else None),
               "remaining_s": _first(rd, "battery.est_remaining_s_windows", "battery.est_remaining_s_ioctl", "battery.est_remaining_s_calc"),
               "to_full_s": _first(rd, "battery.est_to_full_s_calc"),
               "full_wh": (lambda v: None if v is None else v / 1000.0)(_first(rd, "battery.full_mwh", "battery.lhm.full_mwh")),
               "design_wh": (lambda v: None if v is None else v / 1000.0)(_first(rd, "battery.design_mwh", "battery.lhm.design_mwh")),
               "health_pct": _first(rd, "battery.health_pct"), "wear_pct": _first(rd, "battery.wear_pct", "battery.lhm.wear_pct"),
               "rate_w": _first(rd, "battery.power_w", "battery.lhm.rate_w")}
        if bat["health_pct"] is None and bat["full_wh"] and bat["design_wh"]:
            bat["health_pct"] = 100.0 * bat["full_wh"] / bat["design_wh"]
        # --- primeiro plano ---
        fg = None
        if f and f.foreground:
            a = next((x for x in f.apps if x.get("foreground")), None)
            name = f.foreground.get("friendly") or "N/D"
            sess = self._hist.fg_session_secs(name, now)
            fg = {"name": name, "pid": f.foreground.get("pid"), "path": f.foreground.get("path"),
                  "cpu": a["cpu_smooth"] if a else None, "gpu": a["gpu_smooth"] if a else None,
                  "ram_mb": a["ws_mb"] if a else None, "state": a["state"] if a else None, "load": a["load"] if a else None,
                  "session_s": sess}
        spark = {}
        for name, keys in SPARK_KEYS.items():
            k = next((x for x in keys if self._engine.series(x, 5)), keys[0])
            spark[name] = [v for _, v in self._engine.series(k, 240)]
        ev = self._hist.events(now - 7 * 86400, now, None, 4)
        gui_use = {"cpu_pct": self._self.cpu_percent(None) / (psutil.cpu_count() or 1), "rss_mb": self._self.memory_info().rss / 1048576}
        return {"ts": now, "db": self._db_health(), "gui": gui_use, "events_new": self.events_badge(), "state": {"level": level, "title": title, "subtitle": sub, "details": details,
                                     "since": agent.get("since") if agent["running"] else None},
                "quick": {"cpu": cpu["util"], "gpu": gpu["util"], "ram_gb": used, "temp": cpu["temp"]},
                "cpu": cpu, "gpu": gpu, "ram": ram, "ssd": ssd, "battery": bat,
                "system": {"os": self._os["name"], "build": self._os["build"], "model": self._model["text"],
                           "cpu_name": self._static.cpu_name()},
                "fg": fg, "spark": spark, "events": ev,
                "agent": agent, "sources": {n: {"status": r.status, "reason": r.reason} for n, r in res.items()},
                "footer": {"version": APP_VERSION, "model": self._model["text"]}}

    def chart(self, hours: float = 6) -> dict:
        """Uso ao longo do tempo: degraus gravados pelo Agent + cauda ao vivo da sessao da GUI."""
        now = time.time()
        since = now - hours * 3600
        out = {"since": since, "until": now, "series": {}, "source": "historico"}
        for name in ("cpu", "gpu", "ram"):
            label, unit, keys = METRICS[name]
            k = self._hist.keys_present(keys)
            pts, dt = self._hist.buckets(k, since, now, 150) if k else ([], 0)
            out["series"][name] = [[p[0], p[1]] for p in pts]
            out["step"] = dt
        if not any(out["series"].values()):
            out["source"] = "vazio"
        return out

    # ------------------------------------------------------------------ historico
    def metrics(self) -> list:
        return [{"id": k, "label": v[0], "unit": v[1]} for k, v in METRICS.items()]

    def _db_health(self) -> dict:
        t, h = self._health
        if time.time() - t > 5:
            h = self._hist.health()
            self._health = (time.time(), h)
        return h

    def history(self, metric: str = "cpu", since: float = 0, until: float = 0, metric2: str | None = None) -> dict:
        now = time.time()
        until = until or now
        since = since or until - 24 * 3600
        out = {"since": since, "until": until, "metrics": {}}
        for m in [x for x in (metric, metric2) if x and x in METRICS]:
            label, unit, keys = METRICS[m]
            k = self._hist.keys_present(keys)
            pts, dt = self._hist.buckets(k, since, until, 160) if k else ([], 0)
            out["metrics"][m] = {"label": label, "unit": unit, "key": k, "points": pts, "step": dt}
        out["power"] = self._hist.time_by_power(since, until)
        out["battery"] = self._hist.battery_trend(since, until)
        out["total"] = self._hist.count_intervals(since, until)
        out["counts"] = self._hist.counts()
        return out

    def history_table(self, since: float, until: float, page: int = 0, page_size: int = 50) -> dict:
        page_size = max(10, min(200, int(page_size)))
        return {"rows": self._hist.intervals(since, until, page_size, int(page) * page_size), "total": self._hist.count_intervals(since, until)}

    def interval_detail(self, iid: int) -> dict:
        d = self._hist.interval_detail(int(iid))
        return d or {"error": "intervalo não encontrado"}

    def interval_at(self, ts: float):
        return self._hist.interval_at(float(ts))

    def export_csv(self, since: float, until: float) -> dict:
        rows = self._hist.intervals(float(since), float(until), limit=200000)
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=";")
        w.writerow(["inicio", "fim", "duracao_s", "estado", "app_primeiro_plano", "tomada", "motivo_corte",
                    "cpu_media", "cpu_max", "gpu_media", "gpu_max", "ram_pct_media", "ram_pct_max", "temp_cpu_media", "temp_cpu_max"])
        fm = lambda t: time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))                      # noqa: E731
        n = lambda v: "" if v is None else f"{v:.2f}".replace(".", ",")                          # noqa: E731
        for r in reversed(rows):
            w.writerow([fm(r["start_ts"]), fm(r["end_ts"]), int(r["end_ts"] - r["start_ts"]), r["state"], r["app"] or "",
                        {1: "sim", 0: "nao"}.get(r["ac"], ""), r["close_reason"] or "", n(r["cpu_avg"]), n(r["cpu_max"]),
                        n(r["gpu_avg"]), n(r["gpu_max"]), n(r["ram_avg"]), n(r["ram_max"]), n(r["temp_avg"]), n(r["temp_max"])])
        path = paths.exports_dir(self._root) / time.strftime("historico_%Y%m%d_%H%M%S.csv")
        with path.open("w", encoding="utf-8", newline="") as output:
            output.write("\ufeff" + buf.getvalue())                                                 # BOM: Excel abre com acentos
        return {"ok": True, "path": str(path), "rows": len(rows)}

    # ------------------------------------------------------------------ aplicativos
    def apps_now(self) -> dict:
        f = self._engine.snapshot()
        apps = []
        if f:
            for a in sorted(f.apps, key=lambda x: -(x["cpu_smooth"] + x["gpu_smooth"])):
                apps.append({"key": a["key"], "name": a["friendly"], "exe": a["exe"], "path": a.get("path"), "state": a["state"], "load": a["load"],
                             "cpu": a["cpu_smooth"], "gpu": a["gpu_smooth"], "ram_mb": a["ws_mb"], "windows": a["windows_visible"],
                             "procs": len(a["pids"]), "foreground": bool(a["foreground"])})
        pr = (f.results.get("Processes") if f else None)
        return {"apps": apps, "available": bool(pr and pr.status == "OK"), "reason": (pr.reason if pr else "sem dados")}

    def apps_rank(self, since: float, until: float) -> list:
        return self._hist.app_rank(float(since), float(until))

    def app_detail(self, name: str, since: float, until: float) -> dict:
        return self._hist.app_detail(name, float(since), float(until))

    def app_icon(self, path: str):
        if not paths.load_prefs().get("app_icons", True):
            return None
        return icons.icon_data_url(path)

    # ------------------------------------------------------------------ eventos
    def events(self, since: float, until: float, importance: str = "todos", category: str = "todas", group: bool = True) -> dict:
        rows = self._hist.events(float(since), float(until), None if importance == "todos" else importance, 3000)
        if category != "todas":
            rows = [r for r in rows if r["category"] == category]
        counts = {k: sum(r["importance"] == k for r in rows) for k in ("critico", "alerta", "info")}
        items = self._hist.group_events(rows) if group else rows
        return {"events": items[:400], "total": len(rows), "counts": counts, "grouped": group}

    def events_chart(self, since: float, until: float) -> list:
        return self._hist.events_by_day(float(since), float(until))

    def event_detail(self, eid: int) -> dict:
        return self._hist.event_detail(int(eid)) or {"error": "evento não encontrado"}

    def events_badge(self) -> int:
        pr = paths.load_prefs()
        seen = pr["events_seen_ts"]
        if not seen:
            if not self._seen_init:
                self._seen_init = True
                paths.save_prefs({"events_seen_ts": time.time()})
            return 0
        now = time.time()
        return sum(1 for e in self._hist.events(seen, now, None, 99) if e["importance"] in ("critico", "alerta"))

    def events_seen(self) -> bool:
        paths.save_prefs({"events_seen_ts": time.time()})
        return True

    # ------------------------------------------------------------------ configuracoes / sobre
    def settings(self) -> dict:
        c = Config()
        tasks = self._tasks()
        agent = self._probe.read()
        return {"agent": agent, "tasks": tasks, "autostart": diag._msi_startup(), "lhm_url": c.lhm_url, "root": str(self._root), "db_health": self._hist.health(),
                "prefs": paths.load_prefs(), "exports": str(paths.exports_dir(self._root)),
                "db": {"path": str(self._hist.db_path), "size_mb": (self._hist.db_path.stat().st_size / 1048576
                                                                   if self._hist.db_path.exists() else None), **self._hist.counts()},
                "recording": {"sample_secs": c.sample_secs, "process_secs": c.process_secs, "eventlog_secs": c.eventlog_secs,
                              "confirm_secs": c.confirm_secs, "debounce_secs": c.discrete_debounce_secs,
                              "max_interval_h": c.max_interval_secs / 3600, "ram_critical_pct": c.ram_critical_pct,
                              "battery_critical_pct": c.battery_critical_pct,
                              "profiles": {k: {"small": p.small, "significant": p.significant, "critical": p.critical}
                                           for k, p in DEFAULT_PROFILES.items()}},
                "editable": False}

    def _tasks(self) -> dict:
        out = {}
        for t in TASKS:
            if not sysinfo.IS_WIN:
                out[t] = None
                continue
            try:
                p = subprocess.run(["schtasks", "/Query", "/TN", t], capture_output=True, creationflags=0x08000000, timeout=8)
                out[t] = p.returncode == 0
            except (OSError, subprocess.SubprocessError):
                out[t] = None
        return out

    def test_lhm(self, url: str = "") -> dict:
        from agent.collectors import lhm_poller, lhm_tree
        from agent.collectors.lhm import build_readings
        url = url or Config().lhm_url
        try:
            tree = lhm_tree.parse_tree(lhm_poller.http_fetch(url, 3.0))
            rs = build_readings(lhm_tree.to_rows(tree.sensors), "teste")
            cpu_t = any(r.key.startswith("cpu.") and r.unit == "°C" for r in rs)
            return {"ok": True, "sensors": len(tree.sensors), "readings": len(rs),
                    "mapped": sum(not r.key.startswith("lhm.") for r in rs), "cpu_temp": cpu_t}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"{getattr(e, 'kind', type(e).__name__)}: {e}"}

    def about(self) -> dict:
        s = self._static
        d = s.data or {}
        meta = self._hist.meta()
        return {"name": APP_NAME, "version": APP_VERSION, "os": self._os, "model": self._model,
                "cpu": (d.get("cpu") or [{}])[0] if d else None,
                "gpu": [g.get("Name") for g in (d.get("gpu") or [])] if d else None,
                "ram": [{"gb": (m.get("Capacity") or 0) / 2**30, "mts": m.get("ConfiguredClockSpeed") or m.get("Speed")}
                        for m in (d.get("mem") or [])] if d else None,
                "disks": [{"name": x.get("FriendlyName"), "gb": (x.get("Size") or 0) / 2**30, "health": x.get("HealthStatus")}
                          for x in (d.get("disks") or [])] if d else None,
                "static_error": s.error, "schema": meta.get("schema_version"), "python": sys.version.split()[0]}

    # ------------------------------------------------------------------ acoes
    def open_data_folder(self) -> dict:
        self._root.mkdir(parents=True, exist_ok=True)
        try:
            if sysinfo.IS_WIN:
                os.startfile(str(self._root))        # noqa: S606
            else:
                subprocess.Popen(["xdg-open", str(self._root)])
            return {"ok": True}
        except OSError as e:
            return {"ok": False, "error": str(e)}

    def start_agent(self) -> dict:
        if not sysinfo.IS_WIN:
            return {"ok": False, "error": "disponível apenas no Windows"}
        if getattr(sys, "frozen", False):
            from gui.background import ensure_installed
            started = ensure_installed(self._root)
            return {"ok": started.get("agent") is True, "error": str(started.get("agent") or "Agent não encontrado")}
        try:
            p = subprocess.run(["schtasks", "/Run", "/TN", TASKS[0]], capture_output=True, text=True,
                               creationflags=0x08000000, timeout=10)
            return {"ok": p.returncode == 0, "error": (p.stdout + p.stderr).strip() if p.returncode else ""}
        except (OSError, subprocess.SubprocessError) as e:
            return {"ok": False, "error": str(e)}

    # ------------------------------------------------------------------ painel: detalhe dos cartoes
    def sensors_live(self, group: str) -> list:
        f = self._engine.snapshot()
        pre = GROUPS.get(group, [])
        out = []
        for k, r in sorted((f.readings if f else {}).items()):
            if any(k.startswith(p) for p in pre):
                out.append({"key": k, "label": r.label, "value": r.value, "unit": r.unit, "source": r.source, "kind": r.kind,
                            "min": r.vmin, "max": r.vmax, "note": r.note})
        return out

    # ------------------------------------------------------------------ diagnostico, logs, preferencias
    def diagnostics(self) -> dict:
        f = self._engine.snapshot()
        items = diag.run(self._root, Config().lhm_url, self._probe.read(), self._tasks(), self._hist.health(),
                         set((f.readings if f else {}).keys()))
        return {"items": items, "summary": diag.summarize(items), "ts": time.time()}

    def run_diagnostic(self) -> dict:
        return diag.run_agent_diagnostic()

    def legacy_preview(self) -> dict:
        from agent.legacy_import import preview, status
        try:
            return {"ok":True, "sources":preview(self._root), "status":status(self._root)}
        except Exception as e:
            return {"ok":False,"error":str(e)}

    def legacy_import(self, source_id: str) -> dict:
        from agent.legacy_import import request
        try:
            return request(self._root, source_id)
        except Exception as e:
            return {"ok":False,"error":str(e)}

    def legacy_import_status(self) -> dict:
        from agent.legacy_import import status
        try:
            return status(self._root)
        except Exception as e:
            return {"state":"error","error":str(e)}

    def logs_list(self) -> list:
        d = self._root / "Logs"
        if not d.exists():
            return []
        return [{"name": p.name, "size": p.stat().st_size, "mtime": p.stat().st_mtime}
                for p in sorted(d.glob("*.txt"), key=lambda x: x.stat().st_mtime, reverse=True)[:90]]

    def log_read(self, name: str, query: str = "", tail_kb: int = 512) -> dict:
        p = self._root / "Logs" / Path(name).name
        if p.suffix != ".txt" or not p.is_file():
            return {"error": "arquivo inválido"}
        size = p.stat().st_size
        limit = max(16, min(4096, int(tail_kb))) * 1024
        with open(p, "rb") as fh:
            if size > limit:
                fh.seek(size - limit)
            text = fh.read().decode("utf-8", errors="replace")
        lines = text.splitlines()
        if size > limit and lines:
            lines = lines[1:]
        q = (query or "").strip().lower()
        if q:
            lines = [ln for ln in lines if q in ln.lower()]
        return {"name": p.name, "size": size, "truncated": size > limit, "matches": len(lines), "lines": lines[-3000:]}

    def prefs_get(self) -> dict:
        return paths.load_prefs()

    def prefs_set(self, d: dict) -> dict:
        return paths.save_prefs(d if isinstance(d, dict) else {})

    def open_path(self, path: str) -> dict:
        """Abre arquivo/pasta SOMENTE dentro das pastas do programa (Exportacoes, dados e logs)."""
        try:
            p = Path(path).resolve()
            allowed = [paths.exports_dir(self._root).resolve(), self._root.resolve()]
            if not any(a == p or a in p.parents for a in allowed):
                return {"ok": False, "error": "caminho fora das pastas do programa"}
            if sysinfo.IS_WIN:
                os.startfile(str(p))        # noqa: S606
            else:
                subprocess.Popen(["xdg-open", str(p)])
            return {"ok": True}
        except OSError as e:
            return {"ok": False, "error": str(e)}

    def set_active(self, on: bool) -> bool:
        """Chamado pelo front-end quando a janela fica oculta/minimizada (para a coleta ao vivo) ou volta."""
        self._engine.set_active(bool(on))
        return True

    def log_js(self, msg: str) -> bool:
        log.error("JS: %s", str(msg)[:2000])
        return True

