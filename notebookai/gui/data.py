"""Leitura SOMENTE LEITURA do SQLite gravado pelo Agent (modo WAL permite ler enquanto ele escreve).
Se o banco nao existe ou esta bloqueado, devolve vazio: a GUI mostra estado vazio, nunca dado inventado."""
import json
import sqlite3
import time
from pathlib import Path

# metrica da GUI -> (rotulo, unidade, chaves candidatas em ordem de preferencia)
METRICS = {
    "cpu": ("CPU", "%", ["cpu.util_pct", "cpu.lhm.util_pct"]),
    "gpu": ("GPU", "%", ["gpu.util_pct", "gpu.lhm.util_pct"]),
    "ram": ("RAM", "%", ["ram.used_pct", "ram.lhm.util_pct"]),
    "temp": ("Temperatura da CPU", "°C", ["cpu.package_temp_c"]),
    "power": ("Potência da CPU", "W", ["cpu.package_power_w"]),
    "ssd": ("Atividade do SSD", "%", ["ssd.activity_pct"]),
    "battery": ("Bateria", "%", ["battery.pct", "battery.lhm.charge_pct"]),
}

CATEGORY = {   # tipo do evento -> categoria do filtro
    "carregador_conectado": "energia", "carregador_desconectado": "energia", "bateria_5pct": "energia",
    "battery_design_discrepancy": "energia",
    "temperatura_muito_alta": "termico", "valor_critico": "termico", "ram_acima_de_90": "termico",
    "memoria_comprometida_alta": "termico", "thermal_throttling_cpu": "termico", "thermal_throttling_gpu": "termico",
    "power_limit_cpu": "termico", "current_edp_limit_cpu": "termico",
    "whea": "sistema", "desligamento_inesperado_kernel_power_41": "sistema", "desligamento_anterior_inesperado": "sistema",
    "bsod_bugcheck": "sistema", "sleep": "sistema", "wake": "sistema", "shutdown_ou_restart_solicitado": "sistema",
    "inicio_do_sistema": "sistema", "encerramento_do_sistema": "sistema",
    "encerramento": "coleta",
}


def _f(v, d=0):
    try:
        return f"{float(v):.{d}f}".replace(".", ",")
    except (TypeError, ValueError):
        return "N/D"


def describe_event(etype: str, severity: str, d: dict) -> dict:
    """Titulo/subtitulo em portugues + tom visual (crit, warn, info, ok). So usa campos presentes no detalhe."""
    app = d.get("app")
    sub = None
    # ATENCAO: no Agent, severity="critico" significa "forca o corte do intervalo" (ate a troca de tomada usa isso),
    # NAO "importante". A importancia mostrada na GUI vem do TIPO do evento.
    kind = "info"
    title = etype.replace("_", " ").capitalize()
    if etype in ("temperatura_muito_alta", "valor_critico"):
        key = str(d.get("sensor", ""))
        who = "CPU" if key.startswith("cpu") else ("GPU" if key.startswith("gpu") else key)
        title = "Temperatura muito alta" if etype == "temperatura_muito_alta" else "Valor crítico"
        sub = f"{who}: {_f(d.get('value'))} °C • limite {_f(d.get('limite'))} °C" if "temp" in key else f"{key}: {_f(d.get('value'), 1)}"
        kind = "warn"
    elif etype == "ram_acima_de_90":
        title, sub, kind = "RAM acima do limite", f"{_f(d.get('ram_pct'))}% em uso • {_f(d.get('ram_gb'), 1)} GB", "warn"
    elif etype == "memoria_comprometida_alta":
        title, sub, kind = "Memória comprometida alta", f"Commit em {_f(d.get('commit_pct'))}%", "warn"
    elif etype == "bateria_5pct":
        title, sub, kind = "Bateria baixa", f"Restam {_f(d.get('pct'))}% sem carregador", "warn"
    elif etype == "carregador_conectado":
        title, sub, kind = "Carregador conectado", f"Bateria em {_f(d.get('battery_pct'))}%", "info"
    elif etype == "carregador_desconectado":
        title, sub, kind = "Carregador desconectado", f"Bateria em {_f(d.get('battery_pct'))}%", "info"
    elif etype in ("thermal_throttling_cpu", "thermal_throttling_gpu"):
        title = "Limitação térmica da " + ("CPU" if etype.endswith("cpu") else "GPU")
        sub, kind = f"Temperatura: {_f(d.get('cpu_temp'))} °C", "warn"
    elif etype == "whea":
        title, sub, kind = "Erro de hardware (WHEA)", "Registrado pelo Windows", "crit"
    elif etype in ("desligamento_inesperado_kernel_power_41", "desligamento_anterior_inesperado"):
        title, sub, kind = "Desligamento inesperado", "O Windows não encerrou normalmente", "crit"
    elif etype == "bsod_bugcheck":
        title, sub, kind = "Tela azul (bugcheck)", "Registrado pelo Windows", "crit"
    elif etype == "sleep":
        title, kind = "Suspensão do sistema", "info"
    elif etype == "wake":
        title, kind = "Retomada do sistema", "ok"
    elif etype == "shutdown_ou_restart_solicitado":
        title, kind = "Desligamento ou reinício solicitado", "info"
    elif etype == "inicio_do_sistema":
        title, kind = "Sistema iniciado", "ok"
    elif etype == "encerramento_do_sistema":
        title, kind = "Sistema encerrado", "info"
    elif etype == "encerramento":
        title, sub, kind = "Coleta encerrada", f"Motivo: {d.get('motivo', 'N/D')}", "info"
    elif etype == "battery_design_discrepancy":
        title, kind = "Capacidade de projeto diferente da referência", "info"
        sub = f"Detectado {_f(d.get('detected_mwh'))} mWh"
    if sub is None and app and app != "(nenhum)":
        sub = f"App: {app}"
    return {"title": title, "subtitle": sub or "", "kind": kind, "category": CATEGORY.get(etype, "sistema")}


GLOSSARY = {
    "carregador_conectado": "A alimentação externa foi conectada. O Agent fecha o intervalo atual para separar o uso na tomada do uso na bateria.",
    "carregador_desconectado": "A alimentação externa foi desconectada. O Agent fecha o intervalo atual para separar o uso na tomada do uso na bateria.",
    "bateria_5pct": "O nível da bateria chegou ao limite crítico configurado no Agent sem carregador conectado.",
    "temperatura_muito_alta": "Um sensor de temperatura passou do limite crítico definido no perfil (95 °C para a CPU). O registro não informa a causa nem se o desempenho foi reduzido: o LibreHardwareMonitor deste notebook não expõe indicadores de limitação térmica.",
    "valor_critico": "Um sensor ultrapassou o valor crítico definido para ele no perfil de sensores do Agent.",
    "ram_acima_de_90": "O uso de memória RAM passou do limite crítico configurado no Agent.",
    "memoria_comprometida_alta": "A memória comprometida (commit) do Windows ficou alta em relação ao limite do sistema. Isso indica pressão por memória, não necessariamente falta de RAM física.",
    "whea": "WHEA (Windows Hardware Error Architecture) é o mecanismo do Windows que registra erros de hardware, como falhas corrigidas de memória, processador ou barramento. O registro mostra que houve um erro; sozinho, não identifica o componente defeituoso.",
    "desligamento_inesperado_kernel_power_41": "O Windows registrou o evento 41 (Kernel-Power): o sistema reiniciou sem desligar de forma limpa, como após queda de energia, travamento ou desligamento forçado. O registro não informa a causa.",
    "desligamento_anterior_inesperado": "O Windows informa que o desligamento anterior não foi normal (evento 6008). O registro não informa a causa.",
    "bsod_bugcheck": "O Windows registrou uma tela azul (bugcheck). O código e os parâmetros completos estão no Visualizador de Eventos do Windows.",
    "sleep": "O sistema entrou em suspensão.",
    "wake": "O sistema saiu da suspensão.",
    "shutdown_ou_restart_solicitado": "Um desligamento ou reinício foi solicitado ao Windows.",
    "inicio_do_sistema": "O Windows registrou o início do sistema.",
    "encerramento_do_sistema": "O Windows registrou o encerramento do sistema.",
    "encerramento": "O Agent encerrou a coleta. O motivo informado fica no detalhe.",
    "thermal_throttling_cpu": "O processador sinalizou limitação por temperatura: o clock é reduzido para conter o aquecimento. Este indicador vinha da fonte antiga de sensores; o LibreHardwareMonitor não o expõe, então registros novos não o geram.",
    "thermal_throttling_gpu": "A GPU sinalizou limitação por temperatura. Este indicador vinha da fonte antiga de sensores; o LibreHardwareMonitor não o expõe, então registros novos não o geram.",
    "power_limit_cpu": "O processador sinalizou que atingiu um limite de potência e pode ter reduzido o desempenho. Este indicador vinha da fonte antiga de sensores; o LibreHardwareMonitor não o expõe.",
    "current_edp_limit_cpu": "O processador sinalizou limitação por limite de corrente (EDP). Este indicador vinha da fonte antiga de sensores; o LibreHardwareMonitor não o expõe.",
    "battery_design_discrepancy": "A capacidade de projeto informada pelo firmware difere da referência configurada no Agent.",
}


class History:
    def __init__(self, root: Path):
        self.db_path = Path(root) / "Data" / "notebookai.db"

    def _con(self):
        if not self.db_path.exists():
            return None
        try:
            c = sqlite3.connect(f"file:{self.db_path.as_posix()}?mode=ro", uri=True, timeout=2.0)
            c.row_factory = sqlite3.Row
            return c
        except sqlite3.Error:
            return None

    def _q(self, sql: str, args=()) -> list:
        c = self._con()
        if c is None:
            return []
        try:
            return [dict(r) for r in c.execute(sql, args).fetchall()]
        except sqlite3.Error:
            return []
        finally:
            c.close()

    # ---------------------------------------------------------------- series e intervalos
    def keys_present(self, candidates: list[str]) -> str | None:
        rows = self._q("SELECT key FROM sensors WHERE key IN (%s)" % ",".join("?" * len(candidates)), candidates)
        have = {r["key"] for r in rows}
        return next((k for k in candidates if k in have), None)

    def series(self, key: str, since: float, until: float) -> list[list[float]]:
        """Pontos [ts, avg, min, max] por intervalo (inicio e fim): linha em degraus."""
        rows = self._q(
            "SELECT i.start_ts s, COALESCE(i.end_ts, ?) e, st.avg a, st.min lo, st.max hi FROM intervals i "
            "JOIN interval_stats st ON st.interval_id=i.id JOIN sensors se ON se.id=st.sensor_id "
            "WHERE se.key=? AND COALESCE(i.end_ts, ?)>=? AND i.start_ts<=? ORDER BY i.start_ts",
            (until, key, until, since, until))
        out = []
        for r in rows:
            out.append([max(r["s"], since), r["a"], r["lo"], r["hi"]])
            out.append([min(r["e"], until), r["a"], r["lo"], r["hi"]])
        return out

    def buckets(self, key: str, since: float, until: float, n: int = 160) -> tuple[list[list[float]], float]:
        """Agrega os intervalos gravados em n faixas de tempo: media PONDERADA PELA DURACAO, minimo e maximo.
        Faixa com menos de 30% de cobertura fica de fora (lacuna real: nada foi gravado), nunca interpolada."""
        rows = self._q(
            "SELECT i.start_ts s, COALESCE(i.end_ts, ?) e, st.avg a, st.min lo, st.max hi FROM intervals i "
            "JOIN interval_stats st ON st.interval_id=i.id JOIN sensors se ON se.id=st.sensor_id "
            "WHERE se.key=? AND COALESCE(i.end_ts, ?)>=? AND i.start_ts<=? ORDER BY i.start_ts", (until, key, until, since, until))
        dt = (until - since) / n
        out, j = [], 0
        for b in range(n):
            b0, b1 = since + b * dt, since + (b + 1) * dt
            while j < len(rows) and rows[j]["e"] < b0:
                j += 1
            w = a = 0.0
            lo = hi = None
            k = j
            while k < len(rows) and rows[k]["s"] < b1:
                r = rows[k]
                ov = min(b1, r["e"]) - max(b0, r["s"])
                if ov > 0 and r["a"] is not None:
                    w += ov
                    a += ov * r["a"]
                    lo = r["lo"] if lo is None or (r["lo"] is not None and r["lo"] < lo) else lo
                    hi = r["hi"] if hi is None or (r["hi"] is not None and r["hi"] > hi) else hi
                k += 1
            if w >= 0.3 * dt:
                out.append([b0 + dt / 2, a / w, lo, hi])
        return out, dt

    def count_intervals(self, since: float, until: float) -> int:
        r = self._q("SELECT COUNT(*) n FROM intervals WHERE COALESCE(end_ts,?)>=? AND start_ts<=?", (until, since, until))
        return r[0]["n"] if r else 0

    def intervals(self, since: float, until: float, limit: int = 400, offset: int = 0) -> list[dict]:
        rows = self._q(
            "SELECT i.id, i.start_ts, i.end_ts, i.state, i.ac, i.close_reason, a.friendly_name app FROM intervals i "
            "LEFT JOIN apps a ON a.id=i.fg_app_id WHERE COALESCE(i.end_ts,?)>=? AND i.start_ts<=? "
            "ORDER BY i.start_ts DESC LIMIT ? OFFSET ?", (until, since, until, limit, offset))
        if not rows:
            return []
        ids = [r["id"] for r in rows]
        want = {"cpu": METRICS["cpu"][2], "gpu": METRICS["gpu"][2], "ram": METRICS["ram"][2], "temp": METRICS["temp"][2]}
        flat = [k for v in want.values() for k in v]
        st = self._q(
            "SELECT st.interval_id iid, se.key k, st.avg a, st.max m FROM interval_stats st JOIN sensors se ON se.id=st.sensor_id "
            "WHERE st.interval_id IN (%s) AND se.key IN (%s)" % (",".join("?" * len(ids)), ",".join("?" * len(flat))),
            ids + flat)
        by: dict[int, dict] = {}
        for s in st:
            by.setdefault(s["iid"], {})[s["k"]] = (s["a"], s["m"])
        for r in rows:
            m = by.get(r["id"], {})
            for name, keys in want.items():
                k = next((x for x in keys if x in m), None)
                r[name + "_avg"], r[name + "_max"] = (m[k] if k else (None, None))
            r["end_ts"] = r["end_ts"] or until
        return rows

    # ---------------------------------------------------------------- eventos
    def events(self, since: float, until: float, importance: str | None = None, limit: int = 300) -> list[dict]:
        """importance: None | 'critico' | 'alerta' | 'info' (derivada do tipo do evento, ver describe_event)."""
        rows = self._q("SELECT id, ts, type, severity, detail_json, interval_id FROM events WHERE ts>=? AND ts<=? "
                       "ORDER BY ts DESC LIMIT ?", [since, until, 5000])
        out = []
        for r in rows:
            try:
                d = json.loads(r["detail_json"] or "{}")
            except ValueError:
                d = {}
            e = {"id": r["id"], "ts": r["ts"], "type": r["type"], "interval_id": r["interval_id"], "detail": d,
                 **describe_event(r["type"], r["severity"], d)}
            e["importance"] = {"crit": "critico", "warn": "alerta"}.get(e["kind"], "info")
            if importance and e["importance"] != importance:
                continue
            out.append(e)
            if len(out) >= limit:
                break
        return out

    # ---------------------------------------------------------------- aplicativos
    def app_rank(self, since: float, until: float, limit: int = 60) -> list[dict]:
        rows = self._q(
            "SELECT a.friendly_name app, a.exe_path path, SUM(COALESCE(i.end_ts,?)-i.start_ts) secs, COUNT(*) n "
            "FROM intervals i JOIN apps a ON a.id=i.fg_app_id WHERE COALESCE(i.end_ts,?)>=? AND i.start_ts<=? "
            "GROUP BY a.id ORDER BY secs DESC LIMIT ?", (until, until, since, until, limit))
        if not rows:
            return []
        names = {"cpu": "app.fg_cpu_pct", "gpu": "app.fg_gpu_pct", "ram": "app.fg_ram_mb"}
        for r in rows:
            for short, key in names.items():
                x = self._q(
                    "SELECT SUM(st.avg*(COALESCE(i.end_ts,?)-i.start_ts))/NULLIF(SUM(COALESCE(i.end_ts,?)-i.start_ts),0) a, "
                    "MAX(st.max) m FROM intervals i JOIN apps ap ON ap.id=i.fg_app_id JOIN interval_stats st ON st.interval_id=i.id "
                    "JOIN sensors se ON se.id=st.sensor_id WHERE ap.friendly_name=? AND se.key=? AND COALESCE(i.end_ts,?)>=? AND i.start_ts<=?",
                    (until, until, r["app"], key, until, since, until))
                r[short + "_avg"], r[short + "_max"] = (x[0]["a"], x[0]["m"]) if x else (None, None)
        return rows

    def fg_session_secs(self, app: str, now: float, max_gap: float = 40.0) -> float | None:
        """Ha quanto tempo ESTE app esta em primeiro plano, contando intervalos consecutivos gravados pelo Agent."""
        rows = self._q("SELECT i.start_ts s, COALESCE(i.end_ts,?) e, a.friendly_name app FROM intervals i "
                       "LEFT JOIN apps a ON a.id=i.fg_app_id ORDER BY i.start_ts DESC LIMIT 60", (now,))
        if not rows or now - rows[0]["e"] > max_gap or rows[0]["app"] != app:
            return None
        start = rows[0]["s"]
        for prev, nxt in zip(rows[1:], rows):
            if prev["app"] != app or nxt["s"] - prev["e"] > max_gap:
                break
            start = prev["s"]
        return max(0.0, now - start)

    # ---------------------------------------------------------------- bateria e meta
    def battery(self, since: float) -> list[dict]:
        return self._q("SELECT ts, design_mwh, full_mwh, remaining_mwh, status, ac, cycles, health_pct FROM battery_snapshots "
                       "WHERE ts>=? ORDER BY ts", (since,))

    def time_by_power(self, since: float, until: float) -> dict:
        r = self._q("SELECT ac, SUM(COALESCE(end_ts,?)-start_ts) secs FROM intervals WHERE COALESCE(end_ts,?)>=? AND start_ts<=? GROUP BY ac",
                    (until, until, since, until))
        return {("ac" if x["ac"] == 1 else ("bateria" if x["ac"] == 0 else "n/d")): x["secs"] or 0 for x in r}

    def meta(self) -> dict:
        return {r["key"]: r["value"] for r in self._q("SELECT key, value FROM meta")}

    def counts(self) -> dict:
        c = {}
        for t in ("intervals", "events", "sensors", "apps", "battery_snapshots"):
            r = self._q(f"SELECT COUNT(*) n FROM {t}")
            c[t] = r[0]["n"] if r else 0
        r = self._q("SELECT MIN(start_ts) a, MAX(COALESCE(end_ts,start_ts)) b FROM intervals")
        c["first_ts"], c["last_ts"] = (r[0]["a"], r[0]["b"]) if r else (None, None)
        return c

    # ---------------------------------------------------------------- saude do banco (Fase 0)
    def health(self) -> dict:
        from agent.store import SCHEMA_VERSION
        p = self.db_path
        if not p.exists():
            return {"state": "missing", "message": f"Banco ainda não criado em {p}. O Agent não gravou nada neste caminho.", "path": str(p)}
        try:
            c = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True, timeout=2.0)
            try:
                ver = c.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
            finally:
                c.close()
        except sqlite3.OperationalError as e:
            m = str(e).lower()
            st = "locked" if ("locked" in m or "busy" in m) else ("permission" if "unable to open" in m else "error")
            return {"state": st, "message": {"locked": "Banco bloqueado no momento.", "permission": "Sem permissão para ler o banco (verifique as permissões da pasta de dados).",
                                               "error": f"Erro ao abrir o banco: {e}"}[st], "path": str(p)}
        except sqlite3.DatabaseError as e:
            return {"state": "error", "message": f"Arquivo de banco inválido ou corrompido: {e}", "path": str(p)}
        schema = int(ver[0]) if ver and str(ver[0]).isdigit() else None
        mt = [x.stat().st_mtime for x in (p, p.with_name(p.name + "-wal")) if x.exists()]
        base = {"path": str(p), "schema": schema, "last_write": max(mt) if mt else None, "size_mb": p.stat().st_size / 1048576}
        if schema is not None and schema != SCHEMA_VERSION:
            return {**base, "state": "incompatible", "message": f"Esquema do banco v{schema}, esta versão espera v{SCHEMA_VERSION}. Atualize a GUI e o Agent para a mesma versão."}
        return {**base, "state": "ok", "message": ""}

    # ---------------------------------------------------------------- detalhe de intervalo (Fase 1)
    def interval_detail(self, iid: int) -> dict | None:
        r = self._q("SELECT i.id, i.start_ts, i.end_ts, i.state, i.ac, i.close_reason, a.friendly_name app, a.exe_path path "
                    "FROM intervals i LEFT JOIN apps a ON a.id=i.fg_app_id WHERE i.id=?", (iid,))
        if not r:
            return None
        iv = r[0]
        iv["open"] = iv["end_ts"] is None
        iv["end_ts"] = iv["end_ts"] or time.time()
        stats = self._q("SELECT se.key k, se.label l, se.unit u, st.min mn, st.avg a, st.max mx, st.n n FROM interval_stats st "
                        "JOIN sensors se ON se.id=st.sensor_id WHERE st.interval_id=? ORDER BY se.key", (iid,))
        prev = self._q("SELECT id, start_ts, end_ts, state FROM intervals WHERE start_ts<? ORDER BY start_ts DESC LIMIT 1", (iv["start_ts"],))
        nxt = self._q("SELECT id, start_ts, end_ts, state FROM intervals WHERE start_ts>? ORDER BY start_ts LIMIT 1", (iv["start_ts"],))
        evs = self._q("SELECT id, ts, type, severity, detail_json FROM events WHERE interval_id=? OR (ts>=? AND ts<=?) ORDER BY ts",
                      (iid, iv["start_ts"], iv["end_ts"]))
        events = []
        for e in evs:
            try:
                d = json.loads(e["detail_json"] or "{}")
            except ValueError:
                d = {}
            events.append({"id": e["id"], "ts": e["ts"], "type": e["type"], "detail": d, **describe_event(e["type"], e["severity"], d)})
        return {"interval": iv, "stats": stats, "prev": prev[0] if prev else None, "next": nxt[0] if nxt else None, "events": events}

    def interval_at(self, ts: float) -> int | None:
        r = self._q("SELECT id FROM intervals WHERE start_ts<=? AND (end_ts IS NULL OR end_ts>=?) ORDER BY start_ts DESC LIMIT 1", (ts, ts))
        if r:
            return r[0]["id"]
        r = self._q("SELECT id FROM intervals WHERE start_ts<=? ORDER BY start_ts DESC LIMIT 1", (ts,))
        return r[0]["id"] if r else None

    # ---------------------------------------------------------------- painel por aplicativo (Fase 2)
    def app_detail(self, name: str, since: float, until: float) -> dict:
        now = time.time()
        rows = self._q("SELECT i.id, i.start_ts s, COALESCE(i.end_ts,?) e, i.state FROM intervals i JOIN apps a ON a.id=i.fg_app_id "
                       "WHERE a.friendly_name=? AND COALESCE(i.end_ts,?)>=? AND i.start_ts<=? ORDER BY i.start_ts", (now, name, now, since, until))
        per_day: dict[str, float] = {}
        per_hour = [0.0] * 24
        total = 0.0
        for r in rows:
            a, b = max(r["s"], since), min(r["e"], until)
            t = a
            while t < b:
                lt = time.localtime(t)
                nb = min(b, t - (lt.tm_min * 60 + lt.tm_sec) + 3600)
                if nb <= t:
                    break
                seg = nb - t
                per_hour[lt.tm_hour] += seg
                k = f"{lt.tm_year:04d}-{lt.tm_mon:02d}-{lt.tm_mday:02d}"
                per_day[k] = per_day.get(k, 0.0) + seg
                total += seg
                t = nb
        stats = {}
        for short, key in (("cpu", "app.fg_cpu_pct"), ("gpu", "app.fg_gpu_pct"), ("ram", "app.fg_ram_mb")):
            x = self._q("SELECT SUM(st.avg*(COALESCE(i.end_ts,?)-i.start_ts))/NULLIF(SUM(COALESCE(i.end_ts,?)-i.start_ts),0) a, MAX(st.max) m "
                        "FROM intervals i JOIN apps ap ON ap.id=i.fg_app_id JOIN interval_stats st ON st.interval_id=i.id "
                        "JOIN sensors se ON se.id=st.sensor_id WHERE ap.friendly_name=? AND se.key=? AND COALESCE(i.end_ts,?)>=? AND i.start_ts<=?",
                        (now, now, name, key, now, since, until))
            stats[short] = {"avg": x[0]["a"] if x else None, "max": x[0]["m"] if x else None}
        top = sorted(rows, key=lambda r: r["e"] - r["s"], reverse=True)[:8]
        path = self._q("SELECT exe_path FROM apps WHERE friendly_name=? LIMIT 1", (name,))
        days = []
        d0 = time.localtime(since)
        t = time.mktime((d0.tm_year, d0.tm_mon, d0.tm_mday, 12, 0, 0, 0, 0, -1))
        while t <= until + 86400 and len(days) < 62:
            lt = time.localtime(t)
            k = f"{lt.tm_year:04d}-{lt.tm_mon:02d}-{lt.tm_mday:02d}"
            days.append({"day": k, "ts": t, "secs": per_day.get(k, 0.0)})
            t += 86400
        return {"app": name, "path": path[0]["exe_path"] if path else None, "total_secs": total, "n_intervals": len(rows),
                "first": rows[0]["s"] if rows else None, "last": rows[-1]["e"] if rows else None, "stats": stats,
                "days": [d for d in days if d["ts"] <= until + 43200], "hours": per_hour,
                "top": [{"id": r["id"], "start_ts": r["s"], "end_ts": r["e"], "state": r["state"]} for r in top]}

    # ---------------------------------------------------------------- eventos (Fase 3)
    @staticmethod
    def group_events(events: list[dict], window: float = 600.0) -> list[dict]:
        """Agrupa ocorrencias consecutivas do MESMO tipo separadas por no maximo `window` s (lista em ordem decrescente de tempo)."""
        groups: list[dict] = []
        for e in events:
            g = groups[-1] if groups else None
            if g and g["type"] == e["type"] and g["first_ts"] - e["ts"] <= window:
                g["items"].append(e)
                g["first_ts"] = e["ts"]
                g["count"] += 1
            else:
                groups.append({**e, "count": 1, "first_ts": e["ts"], "last_ts": e["ts"], "items": [e]})
        return groups

    def events_by_day(self, since: float, until: float) -> list[dict]:
        rows = self.events(since, until, None, 20000)
        agg: dict[str, dict] = {}
        for e in rows:
            lt = time.localtime(e["ts"])
            k = f"{lt.tm_year:04d}-{lt.tm_mon:02d}-{lt.tm_mday:02d}"
            a = agg.setdefault(k, {"day": k, "ts": e["ts"], "critico": 0, "alerta": 0, "info": 0})
            a[e["importance"]] += 1
        out = []
        d0 = time.localtime(since)
        t = time.mktime((d0.tm_year, d0.tm_mon, d0.tm_mday, 12, 0, 0, 0, 0, -1))
        while t <= until + 43200 and len(out) < 62:
            lt = time.localtime(t)
            k = f"{lt.tm_year:04d}-{lt.tm_mon:02d}-{lt.tm_mday:02d}"
            out.append(agg.get(k, {"day": k, "ts": t, "critico": 0, "alerta": 0, "info": 0}))
            t += 86400
        return out

    def event_detail(self, eid: int) -> dict | None:
        r = self._q("SELECT id, ts, type, severity, detail_json, interval_id FROM events WHERE id=?", (eid,))
        if not r:
            return None
        e = r[0]
        try:
            d = json.loads(e["detail_json"] or "{}")
        except ValueError:
            d = {}
        iid = e["interval_id"] or self.interval_at(e["ts"])
        ctx = None
        if iid:
            det = self.interval_detail(iid)
            if det:
                want = {k: v[2] for k, v in METRICS.items()}
                have = {x["k"]: x for x in det["stats"]}
                summ = {}
                for name, keys in want.items():
                    k = next((x for x in keys if x in have), None)
                    summ[name] = {"avg": have[k]["a"], "max": have[k]["mx"], "unit": METRICS[name][1]} if k else None
                ctx = {"interval": det["interval"], "summary": summ, "prev": det["prev"], "next": det["next"]}
        out = {"id": e["id"], "ts": e["ts"], "type": e["type"], "detail": d, "interval_id": iid, "context": ctx,
               "glossary": GLOSSARY.get(e["type"], ""), **describe_event(e["type"], e["severity"], d)}
        out["importance"] = {"crit": "critico", "warn": "alerta"}.get(out["kind"], "info")
        return out

    # ---------------------------------------------------------------- bateria (Fase 1)
    def battery_trend(self, since: float, until: float, max_points: int = 240) -> list[list]:
        rows = self._q("SELECT ts, design_mwh, full_mwh, health_pct FROM battery_snapshots WHERE ts>=? AND ts<=? ORDER BY ts", (since, until))
        if len(rows) > max_points:
            step = len(rows) / max_points
            rows = [rows[int(i * step)] for i in range(max_points)]
        out = []
        for r in rows:
            full = (r["full_mwh"] or 0) / 1000.0 or None
            design = (r["design_mwh"] or 0) / 1000.0 or None
            h = r["health_pct"] if r["health_pct"] is not None else (100.0 * full / design if full and design else None)
            out.append([r["ts"], full, design, h])
        return out

