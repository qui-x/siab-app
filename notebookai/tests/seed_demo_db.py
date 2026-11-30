"""Gera um banco de DEMONSTRACAO com o Recorder real do Agent (valores SINTETICOS, so para desenvolver/fotografar a GUI).
    python tests/seed_demo_db.py <pasta_root> [horas=8]"""
import math
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent.intervals import Sample          # noqa: E402
from agent.recorder import Recorder         # noqa: E402
from common.config import Config            # noqa: E402

root = Path(sys.argv[1])
hours = float(sys.argv[2]) if len(sys.argv) > 2 else 8
STEP = int(sys.argv[3]) if len(sys.argv) > 3 else 15
random.seed(7)
rec = Recorder(root, Config())
APPS = [("Google Chrome", r"C:\Program Files\Google\Chrome\Application\chrome.exe", 18, 6, 900),
        ("Visual Studio Code", r"C:\Users\x\AppData\Local\Programs\Microsoft VS Code\Code.exe", 12, 3, 700),
        ("Minecraft Java", r"C:\Program Files\Java\bin\javaw.exe", 62, 88, 4200),
        ("Spotify", r"C:\Users\x\AppData\Roaming\Spotify\Spotify.exe", 4, 1, 350),
        ("Explorador de Arquivos", r"C:\Windows\explorer.exe", 3, 1, 180)]
for n, p, *_ in APPS:
    rec.register_app(n, p)
now = time.time()
t = now - hours * 3600
end = now - 45
app = 0
next_switch = t
pct = 96.0
ac = 0
temp = 52.0
while t < end:
    if t >= next_switch:
        app = random.choices(range(len(APPS)), weights=[30, 30, 14, 6, 20])[0]
        next_switch = t + random.randint(240, 2400)
    nm, _, c0, g0, r0 = APPS[app]
    cpu = max(1, min(100, c0 + 14 * math.sin(t / 311) + random.uniform(-6, 6)))
    gpu = max(0, min(100, g0 + 6 * math.sin(t / 170) + random.uniform(-3, 3)))
    temp += (40 + cpu * 0.55 - temp) * 0.06 + random.uniform(-1.2, 1.2)
    if abs(t - (now - 2.3 * 3600)) < 70:
        temp = 96.0
    if int((t - (now - hours * 3600)) / 3600) % 3 == 2:
        ac = 1
    else:
        ac = 0
    pct = min(100, pct + 0.012 * STEP) if ac else max(8, pct - 0.0055 * STEP)
    ram_gb = 6.2 + (r0 / 1024) + 0.8 * math.sin(t / 900)
    vals = {"cpu.util_pct": cpu, "gpu.util_pct": gpu, "ram.used_pct": ram_gb / 16 * 100, "ram.used_gb": ram_gb,
            "cpu.package_temp_c": temp, "cpu.package_power_w": 4 + cpu * 0.28, "ssd.activity_pct": random.uniform(1, 30),
            "battery.pct": pct, "app.fg_cpu_pct": cpu * 0.7, "app.fg_gpu_pct": gpu, "app.fg_ram_mb": r0 + random.uniform(-40, 40)}
    def unit(k):
        return "°C" if k.endswith("_c") else "W" if k.endswith("_w") else "GB" if k.endswith("_gb") else "MB" if k.endswith("_mb") else "%"
    names = {"cpu.util_pct": "CPU Total", "gpu.util_pct": "GPU Core", "ram.used_pct": "Memória em uso", "ram.used_gb": "Memória usada",
             "cpu.package_temp_c": "CPU Package", "cpu.package_power_w": "CPU Package", "ssd.activity_pct": "Atividade do SSD",
             "battery.pct": "Nível da bateria", "app.fg_cpu_pct": "CPU do aplicativo", "app.fg_gpu_pct": "GPU do aplicativo", "app.fg_ram_mb": "RAM do aplicativo"}
    meta = {k: {"label": names.get(k, k), "unit": unit(k), "source": "demo"} for k in vals}
    rec.feed(Sample(t, vals, {"state.fg_app": nm, "state.ac": str(ac)}, meta), [])
    if int((t - (now - hours * 3600)) / 60) % 60 == 0 and int(t - (now - hours * 3600)) % 60 < STEP:     # 1 registro por hora
        full = 40310 - int((t - (now - hours * 3600)) / 3600) * 8
        rec.store.save_battery_snapshot(t, {"design_mwh": 58003, "full_mwh": full, "remaining_mwh": int(full * pct / 100), "voltage_mv": 12100,
                                            "rate_mw": 6000, "status": "charging" if ac else "discharging", "ac": ac, "cycles": None,
                                            "health_pct": 100.0 * full / 58003})
    t += STEP
rec.store.db.commit()
rec.store.checkpoint_and_close()
print("banco de demonstracao criado em", root)
