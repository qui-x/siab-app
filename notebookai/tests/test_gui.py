"""Testes da camada de dados e da ponte da GUI (sem display). python tests/test_gui.py"""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["APPDATA"] = tempfile.mkdtemp(prefix="nbappdata_")           # prefs/log da GUI isolados
from agent.readings import Reading                  # noqa: E402
from gui import icons, paths                         # noqa: E402
from gui.bridge import Api                           # noqa: E402
from gui.data import GLOSSARY, History, describe_event  # noqa: E402


def seeded(hours=3, step=15):
    root = Path(tempfile.mkdtemp(prefix="nbgui_"))
    subprocess.run([sys.executable, str(ROOT / "tests" / "seed_demo_db.py"), str(root), str(hours), str(step)], check=True, stdout=subprocess.DEVNULL)
    return root


class StubEngine:
    def __init__(self, frame=None):
        self.f, self.active_calls = frame, []
    def snapshot(self): return self.f
    def series(self, key, secs=600): return []
    def start(self): pass
    def stop(self): pass
    def set_active(self, on): self.active_calls.append(on)


def frame(lhm="OK", extra=None):
    rd = {k: Reading(key=k, value=v, unit="", source="t", label=k) for k, v in {
        "cpu.lhm.util_pct": 12.0, "cpu.package_temp_c": 45.0, "cpu.clock_mhz": 1200.0, "ram.lhm.used_gb": 7.6, "ram.lhm.util_pct": 47.0,
        "battery.pct": 82.0, "battery.full_mwh": 46800.0, "battery.design_mwh": 58003.0, **(extra or {})}.items()}
    res = {"LibreHardwareMonitor": SimpleNamespace(status=lhm, reason="" if lhm == "OK" else "sem resposta"),
           "Processes": SimpleNamespace(status="OK", reason="")}
    return SimpleNamespace(readings=rd, results=res, apps=[], foreground=None, ts=time.time())


def test_describe_event_and_glossary():
    assert describe_event("carregador_conectado", "critico", {"battery_pct": 60})["kind"] == "info"      # severity do Agent NAO e importancia
    t = describe_event("temperatura_muito_alta", "critico", {"sensor": "cpu.package_temp_c", "value": 96, "limite": 95})
    assert t["kind"] == "warn" and "CPU" in t["subtitle"] and "96" in t["subtitle"]
    assert describe_event("whea", "critico", {})["kind"] == "crit"
    assert describe_event("tipo_desconhecido", "critico", {})["kind"] == "info"
    assert describe_event("temperatura_muito_alta", "critico", {})["subtitle"] != ""
    from gui.data import CATEGORY
    assert not [k for k in CATEGORY if k not in GLOSSARY], "tipo conhecido sem texto no glossario"
    assert not [k for k, v in GLOSSARY.items() if "causa" in v.lower() and "não informa" not in v.lower() and "nao informa" not in v.lower() and "não identifica" not in v.lower() and k in ("whea", "temperatura_muito_alta")], "glossario nao pode afirmar causa"
    print("OK    test_describe_event_and_glossary")


def test_history_buckets_and_pagination():
    root = seeded(3)
    h = History(root)
    now = time.time()
    k = h.keys_present(["cpu.util_pct"])
    pts, dt = h.buckets(k, now - 24 * 3600, now, 150)
    assert 0 < len(pts) < 150 and min(p[0] for p in pts) > now - 4 * 3600, "nao pode inventar dados antes da gravacao"
    assert all(0 <= p[1] <= 100 and p[2] <= p[1] + 1e-6 and p[1] <= p[3] + 1e-6 for p in pts)
    assert h.buckets("nao.existe", now - 3600, now)[0] == []
    total = h.count_intervals(now - 86400, now)
    p1 = h.intervals(now - 86400, now, 5, 0); p2 = h.intervals(now - 86400, now, 5, 5)
    assert total > 10 and len(p1) == 5 and {r["id"] for r in p1}.isdisjoint({r["id"] for r in p2})
    print(f"OK    test_history_buckets_and_pagination ({len(pts)}/150 faixas, {total} intervalos)")


def test_interval_and_app_detail():
    root = seeded(3)
    h = History(root); now = time.time()
    iv = h.intervals(now - 86400, now, 3)[1]
    d = h.interval_detail(iv["id"])
    assert d["interval"]["id"] == iv["id"] and any(s["k"] == "cpu.util_pct" for s in d["stats"])
    assert all(s["mn"] <= s["a"] + 1e-6 <= s["mx"] + 2e-6 for s in d["stats"] if None not in (s["mn"], s["a"], s["mx"]))
    assert d["next"] is not None and d["prev"] is not None
    assert h.interval_at(iv["start_ts"] + 1) == iv["id"] and h.interval_detail(10**9) is None
    rank = h.app_rank(now - 86400, now)
    ad = h.app_detail(rank[0]["app"], now - 86400, now)
    assert abs(sum(x["secs"] for x in ad["days"]) - ad["total_secs"]) < 1 and abs(sum(ad["hours"]) - ad["total_secs"]) < 1, "dia e hora devem somar o total"
    assert abs(ad["total_secs"] - rank[0]["secs"]) < 2 and len(ad["top"]) >= 1
    assert h.app_detail("Programa Inexistente", now - 86400, now)["total_secs"] == 0
    print(f"OK    test_interval_and_app_detail ({rank[0]['app']}: {ad['total_secs'] / 60:.0f} min, dia/hora conferem com o total)")


def test_events_grouping_and_context():
    root = seeded(3)
    h = History(root); now = time.time()
    ev = h.events(now - 86400, now)
    assert ev and all(e["importance"] in ("critico", "alerta", "info") for e in ev)
    assert not [e for e in ev if e["type"].startswith("carregador") and e["importance"] != "info"]
    synth = [{"type": "a", "ts": 1000, "id": 1}, {"type": "a", "ts": 800, "id": 2}, {"type": "a", "ts": 100, "id": 3}, {"type": "b", "ts": 90, "id": 4}]
    g = History.group_events(synth, 600)
    assert [(x["type"], x["count"]) for x in g] == [("a", 2), ("a", 1), ("b", 1)], g
    days = h.events_by_day(now - 3 * 86400, now)
    assert len(days) >= 3 and sum(d["critico"] + d["alerta"] + d["info"] for d in days) == len(h.events(now - 3 * 86400, now, None, 20000))
    one = next(e for e in ev if e["type"] == "temperatura_muito_alta")
    det = h.event_detail(one["id"])
    assert det["glossary"] and det["context"] and det["context"]["interval"]["app"] and det["importance"] == "alerta"
    assert h.event_detail(10**9) is None
    print(f"OK    test_events_grouping_and_context ({len(ev)} eventos, contexto e glossario presentes)")


def test_health_states():
    empty = History(Path(tempfile.mkdtemp()))
    assert empty.health()["state"] == "missing"
    root = seeded(1)
    h = History(root)
    assert h.health()["state"] == "ok" and h.health()["schema"] == 1
    c = sqlite3.connect(root / "Data" / "notebookai.db"); c.execute("UPDATE meta SET value='99' WHERE key='schema_version'"); c.commit(); c.close()
    assert h.health()["state"] == "incompatible" and "99" in h.health()["message"]
    bad = Path(tempfile.mkdtemp()); (bad / "Data").mkdir(); (bad / "Data" / "notebookai.db").write_bytes(b"isto nao e um banco sqlite" * 50)
    assert History(bad).health()["state"] == "error"
    print("OK    test_health_states (missing / ok / incompatible / corrompido)")


def test_export_range_and_prefs():
    root = seeded(2)
    api = Api(root, StubEngine()); now = time.time()
    r = api.export_csv(now - 86400, now)
    txt = Path(r["path"]).read_text(encoding="utf-8")
    assert txt.startswith("\ufeffinicio;fim;duracao_s") and len(txt.strip().splitlines()) == r["rows"] + 1 and r["rows"] >= 1
    assert Path(r["path"]).parent.resolve() == paths.exports_dir(root).resolve() and ".exe" not in str(Path(r["path"]).parent).lower()
    r2 = api.export_csv(now - 600, now - 300)
    assert r2["rows"] < r["rows"], "o periodo do filtro deve limitar o CSV"
    p = api.prefs_set({"chart_hours": 24, "lixo": 1})
    assert p["chart_hours"] == 24 and "lixo" not in p and api.prefs_get()["chart_hours"] == 24
    print(f"OK    test_export_range_and_prefs ({r['rows']} linhas no periodo cheio, {r2['rows']} no recorte)")


def test_logs_and_open_path_safety():
    root = seeded(1)
    (root / "Logs" / "2099-01-01.txt").write_text("linha um\nERRO critico aqui\nlinha tres\n", encoding="utf-8")
    api = Api(root, StubEngine())
    names = [f["name"] for f in api.logs_list()]
    assert "2099-01-01.txt" in names
    r = api.log_read("2099-01-01.txt", "erro")
    assert r["matches"] == 1 and "ERRO" in r["lines"][0]
    assert api.log_read("../../etc/passwd")["error"] and api.log_read("..\\..\\x.txt")["error"] and api.log_read("x.exe")["error"]
    big = root / "Logs" / "grande.txt"; big.write_text("\n".join(f"linha {i}" for i in range(200000)), encoding="utf-8")
    g = api.log_read("grande.txt", "", 64)
    assert g["truncated"] and len(g["lines"]) < 20000 and g["lines"][-1] == "linha 199999"
    assert api.open_path("/etc")["ok"] is False and api.open_path(str(Path(tempfile.gettempdir()) / "x"))["ok"] is False
    print("OK    test_logs_and_open_path_safety (traversal bloqueado, cauda de arquivo grande, open_path restrito)")


def test_live_states_and_active():
    root = Path(tempfile.mkdtemp())
    running = lambda: {"running": True, "pid": 1, "since": time.time() - 100, "cpu_pct": 0.2, "rss_mb": 50.0}      # noqa: E731
    a = Api(root, StubEngine(None)); a._probe.read = running
    assert a.live()["state"]["level"] == "wait"
    a = Api(root, StubEngine(frame())); a._probe.read = running
    L = a.live()
    assert L["state"]["level"] == "ok" and L["quick"]["cpu"] == 12.0 and L["battery"]["full_wh"] == 46.8
    assert L["ram"]["total_gb"] is None and L["gpu"]["util"] is None and L["db"]["state"] == "missing" and L["gui"]["rss_mb"] > 0
    json.dumps(L)
    a = Api(root, StubEngine(frame("UNAVAILABLE"))); a._probe.read = running
    assert a.live()["state"]["level"] == "partial"
    a = Api(root, StubEngine(frame())); a._probe.read = lambda: {"running": False}
    assert a.live()["state"]["level"] == "stopped"
    eng = StubEngine(frame()); a = Api(root, eng); a.set_active(False); a.set_active(True)
    assert eng.active_calls == [False, True]
    print("OK    test_live_states_and_active (wait / ok / partial / stopped; pausa propaga ao motor)")


def test_desktop_battery_is_not_a_failure():
    from agent import winapi
    from agent.collectors.battery import BatteryCollector
    from agent.readings import Unavailable
    original_require, original_device = winapi.require_windows, winapi.BatteryDevice
    try:
        winapi.require_windows = lambda: None
        def no_battery():
            raise Unavailable("nenhuma bateria encontrada (SetupAPI nao listou dispositivos)")
        winapi.BatteryDevice = no_battery
        result = BatteryCollector().run()
        assert result.status == "OK" and result.data["applicable"] is False
        f = frame()
        f.results["Battery API"] = result
        a = Api(Path(tempfile.mkdtemp()), StubEngine(f))
        a._probe.read = lambda: {"running": True, "pid": 1, "since": time.time(), "cpu_pct": 0.0, "rss_mb": 10.0}
        live = a.live()
        assert live["state"]["level"] == "ok" and live["battery"]["applicable"] is False
        def broken_device():
            raise Unavailable("CreateFile na bateria falhou")
        winapi.BatteryDevice = broken_device
        assert BatteryCollector().run().status != "OK"
    finally:
        winapi.require_windows, winapi.BatteryDevice = original_require, original_device
    print("OK    test_desktop_battery_is_not_a_failure")


def test_diagnostics_structure():
    root = seeded(1)
    a = Api(root, StubEngine(frame())); a._probe.read = lambda: {"running": True, "pid": 7, "since": time.time(), "cpu_pct": 0.1, "rss_mb": 40.0}
    d = a.diagnostics()
    ids = {i["id"] for i in d["items"]}
    assert {"lhm_proc", "lhm_http", "cpu_temp", "pawnio", "agent", "db", "exposure", "disk"} <= ids
    assert all(i["status"] in ("ok", "warn", "fail", "na") and i["title"] and i["evidence"] for i in d["items"])
    assert d["summary"]["level"] in ("ok", "warn", "fail")
    assert next(i for i in d["items"] if i["id"] == "agent")["status"] == "ok" and next(i for i in d["items"] if i["id"] == "db")["status"] == "ok"
    print(f"OK    test_diagnostics_structure ({len(d['items'])} itens, resumo: {d['summary']['level']})")


def test_pawnio_only_alerts_with_evidence():
    from gui import diag
    orig = diag._service_state
    try:
        root = seeded(1)
        for state, keys, want in (("ausente", {"cpu.package_temp_c"}, "na"), ("ausente", set(), "warn"), ("rodando", set(), "ok"), (None, set(), "na")):
            diag._service_state = lambda n, s=state: s
            items = diag.run(root, "http://127.0.0.1:9/data.json", {"running": True, "pid": 1, "cpu_pct": 0.1, "rss_mb": 1.0}, {}, History(root).health(), keys)
            got = next(i for i in items if i["id"] == "pawnio")
            assert got["status"] == want, (state, keys, got)
            if want == "warn":
                assert "não o inclui" in got["hint"] and "instalador" in got["hint"]
    finally:
        diag._service_state = orig
    print("OK    test_pawnio_only_alerts_with_evidence (sem alarme falso quando a CPU ja entrega temperatura)")


def test_icons_png_and_api_surface():
    import io
    from PIL import Image
    im = Image.open(io.BytesIO(icons.png_rgba(2, 2, icons.bgra_to_rgba(bytes([255, 0, 0, 255, 0, 255, 0, 255, 0, 0, 255, 128, 1, 2, 3, 0])))))
    im.load()
    assert list(im.get_flattened_data() if hasattr(im, "get_flattened_data") else im.getdata())[0] == (0, 0, 255, 255)
    assert icons.icon_data_url(r"C:\Windows\notepad.exe") is None or sys.platform.startswith("win")    # fora do Windows: None (cai na letra)
    if sys.platform.startswith("win"):
        real_icon = icons.icon_data_url(sys.executable)
        assert real_icon and real_icon.startswith("data:image/png;base64,"), "icone do executavel nao extraido no Windows"
    pub = [m for m in dir(Api) if not m.startswith("_")]
    api = Api(Path(tempfile.mkdtemp()), StubEngine())
    assert all(callable(getattr(api, m)) for m in pub) and not [a for a in vars(api) if not a.startswith("_")]
    need = {"live", "chart", "history", "history_table", "interval_detail", "apps_now", "apps_rank", "app_detail", "app_icon", "events", "events_chart", "event_detail",
            "sensors_live", "diagnostics", "run_diagnostic", "logs_list", "log_read", "prefs_get", "prefs_set", "settings", "about", "export_csv", "set_active"}
    assert need <= set(pub), need - set(pub)
    print(f"OK    test_icons_png_and_api_surface ({len(pub)} metodos publicos; PNG de icone decodifica)")


if __name__ == "__main__":
    for t in (test_describe_event_and_glossary, test_history_buckets_and_pagination, test_interval_and_app_detail, test_events_grouping_and_context,
              test_health_states, test_export_range_and_prefs, test_logs_and_open_path_safety, test_live_states_and_active,
              test_desktop_battery_is_not_a_failure, test_diagnostics_structure, test_pawnio_only_alerts_with_evidence, test_icons_png_and_api_surface):
        t()
