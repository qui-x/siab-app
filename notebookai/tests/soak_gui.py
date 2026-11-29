"""Teste de longa duracao da GUI: LiveEngine real + fake LHM + chamadas da API em ritmo de uso real. Mede RSS e CPU do processo.
python tests/soak_gui.py [segundos=150]"""
import os, subprocess, sys, tempfile, time
from pathlib import Path
import psutil
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["APPDATA"] = tempfile.mkdtemp()
secs = float(sys.argv[1]) if len(sys.argv) > 1 else 150
root = Path(tempfile.mkdtemp(prefix="nbsoak_"))
subprocess.run([sys.executable, str(ROOT / "tests" / "seed_demo_db.py"), str(root), "72", "30"], check=True, stdout=subprocess.DEVNULL)
lhm = subprocess.Popen([sys.executable, str(ROOT / "tests" / "fake_lhm_server.py"), "8085"], stdout=subprocess.DEVNULL)
time.sleep(1.2)
from gui.bridge import Api   # noqa: E402
a = Api(root); a._start()
p = psutil.Process(); p.cpu_percent(None)
t0 = time.time(); n = 0; samples = []
try:
    while time.time() - t0 < secs:
        a.live(); n += 1
        if n % 10 == 0:
            now = time.time(); a.chart(6); a.events(now - 168 * 3600, now); a.apps_now(); a.sensors_live("cpu")
        if n % 60 == 0:
            now = time.time(); a.history("cpu", now - 86400, now, "temp"); a.history_table(now - 86400, now, 0, 50); a.diagnostics()
        if n % 20 == 0:
            samples.append((time.time() - t0, p.memory_info().rss / 1048576, p.cpu_percent(None) / psutil.cpu_count()))
        time.sleep(1.0)
finally:
    a._shutdown(); lhm.terminate()
warm = [s for s in samples if s[0] > 30]
print(f"{n} ciclos live() em {time.time() - t0:.0f} s | ticks do motor: {a._engine.ticks}")
for t, r, c in samples[::max(1, len(samples) // 6)]:
    print(f"  t={t:5.0f}s  RSS {r:6.1f} MB  CPU {c:5.2f}%")
growth = warm[-1][1] - warm[0][1] if len(warm) > 1 else 0
print(f"crescimento de RSS apos 30 s de aquecimento: {growth:+.1f} MB | CPU media: {sum(s[2] for s in warm) / max(1, len(warm)):.2f}%")
print("RESULTADO:", "estavel" if growth < 15 else "CRESCIMENTO SUSPEITO")
