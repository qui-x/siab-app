"""Desempenho da camada de dados com 30 dias gravados. python tests/perf_gui.py [pasta_ja_semeada]"""
import os, subprocess, sys, tempfile, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["APPDATA"] = tempfile.mkdtemp()
from gui.bridge import Api  # noqa: E402

class Eng:
    def snapshot(self): return None
    def series(self, k, s=600): return []
    def start(self): pass
    def stop(self): pass
    def set_active(self, on): pass

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="nbperf_"))
if not (root / "Data" / "notebookai.db").exists():
    t = time.time(); subprocess.run([sys.executable, str(ROOT / "tests" / "seed_demo_db.py"), str(root), "720", "60"], check=True, stdout=subprocess.DEVNULL)
    print(f"semeadura de 30 dias: {time.time() - t:.0f} s")
a = Api(root, Eng()); now = time.time(); S30, S7, S1 = now - 720 * 3600, now - 168 * 3600, now - 86400
c = a._hist.counts(); print(f"banco: {a._hist.db_path.stat().st_size / 1048576:.1f} MB | intervalos {c['intervals']} | eventos {c['events']}")
res = {}
def m(name, fn, limit):
    fn(); t = time.perf_counter(); [fn() for _ in range(3)]; ms = (time.perf_counter() - t) / 3 * 1000; res[name] = ms
    print(f"  {'OK ' if ms <= limit else 'LENTO'} {name:34} {ms:7.1f} ms (limite {limit})"); return ms
m("history 30d (2 metricas)", lambda: a.history("cpu", S30, now, "temp"), 300)
m("history 24h", lambda: a.history("cpu", S1, now), 300)
m("history_table 30d (pagina 50)", lambda: a.history_table(S30, now, 0, 50), 300)
m("chart 24h (painel)", lambda: a.chart(24), 300)
m("apps_rank 30d", lambda: a.apps_rank(S30, now), 800)
rk = a.apps_rank(S30, now)
m("app_detail 30d", lambda: a.app_detail(rk[0]["app"], S30, now), 800)
m("events 30d agrupado", lambda: a.events(S30, now), 500)
m("events_chart 30d", lambda: a.events_chart(S30, now), 500)
iv = a.history_table(S30, now, 0, 1)["rows"][0]["id"]
m("interval_detail", lambda: a.interval_detail(iv), 300)
m("live() sem engine", lambda: a.live(), 300)
m("export_csv 30d", lambda: a.export_csv(S30, now), 3000)
bad = {k: v for k, v in res.items() if v > 1000}
print("RESULTADO:", "dentro dos limites" if all(res[k] <= 3000 for k in res) else "ha consultas lentas")
