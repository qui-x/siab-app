"""TXT diario legivel por IA. Anexa intervalos fechados e eventos em ordem."""
import os
import uuid
import time
from pathlib import Path

# chave -> (rotulo, unidade, casas decimais)
LINES = [
    ("ram.used_gb", "RAM", "GB", 1),
    ("cpu.util_pct", "CPU", "%", 0),
    ("gpu.util_pct", "GPU", "%", 0),
    ("cpu.package_temp_c", "CPU Temp", "°C", 0),
    ("gpu.temp_c", "GPU Temp", "°C", 0),
    ("cpu.package_power_w", "CPU Potencia", "W", 1),
    ("cpu.clock_mhz", "CPU Clock", "MHz", 0),
    ("fps", "FPS", "", 0),
    ("frametime_ms", "Frametime", "ms", 1),
    ("battery.pct", "Bateria", "%", 0),
    ("battery.power_w", "Bateria potencia", "W", 1),
    ("ssd.activity_pct", "SSD atividade", "%", 0),
    ("app.fg_cpu_pct", "App em 1o plano CPU", "%", 0),
    ("app.fg_gpu_pct", "App em 1o plano GPU", "%", 0),
]


def _n(x: float, d: int) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def _rng(st: dict, d: int, unit: str) -> str:
    lo, hi = _n(st["min"], d), _n(st["max"], d)
    sep = "" if unit in ("%", "°C") else " "
    u = f"{sep}{unit}" if unit else ""
    return f"{lo}{u}" if lo == hi else f"{lo}–{hi}{u}"


def _hms(ts: float) -> str:
    return time.strftime("%H:%M:%S", time.localtime(ts))


class DailyLog:
    def __init__(self, logs_dir: Path):
        self.dir = logs_dir


    def _path(self, ts: float) -> Path:
        return self.dir / (time.strftime("%Y-%m-%d", time.localtime(ts)) + ".txt")

    def _ensure_dir(self):
        if self.dir.is_file():
            # Preserve an obstructing legacy file under a unique name.
            self.dir.rename(self.dir.with_name(self.dir.name + ".blocked-" + uuid.uuid4().hex))
        self.dir.mkdir(parents=True, exist_ok=True)

    def append_once(self, key: str, ts: float, text: str):
        self._ensure_dir()
        p = self._path(ts)
        marker = ("# NAI-record:" + key + "\n").encode("ascii")
        separator = ""
        if p.is_file():
            # The completion marker is last; a restart after a full append is idempotent.
            with p.open("rb") as f:
                if any(line == marker for line in f):
                    return
                if f.tell():
                    f.seek(-1, os.SEEK_END)
                    if f.read(1) != b"\n":
                        separator = "\n"
        new = not p.exists()
        header = time.strftime("%Y-%m-%d", time.localtime(ts)) + "\n\n" if new else separator
        data = (header + text.rstrip("\n") + "\n").encode("utf-8") + marker + b"\n"
        with p.open("ab") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())

    @staticmethod
    def render_interval(closed: dict):
        iv, st = closed["interval"], closed["stats"]
        dur = int(iv["end"] - iv["start"])
        app = iv.get("fg_app") or "desconhecido"
        head = ("Sistema estavel." if iv["state"] == "estavel" else "Carga elevada.")
        lines = [f"[{_hms(iv['start'])}–{_hms(iv['end'])}] ({dur // 60} min {dur % 60} s)",
                 f"{head} Primeiro plano: {app}."]
        for key, label, unit, d in LINES:
            if key in st:
                lines.append(f"{label}: {_rng(st[key], d, unit)}")
        ac = iv.get("ac")
        if ac is not None:
            lines.append("Energia: " + ("tomada" if ac == "1" else "bateria"))
        lines.append(f"(corte: {iv['reason']})")
        return "\n".join(lines)

    @staticmethod
    def render_event(ts: float, etype: str, severity: str, detail: dict):
        d = "; ".join(f"{k}={v}" for k, v in detail.items() if v is not None)
        return f"[{_hms(ts)}]\nEvento ({severity}): {etype}.\n{d}"


    def interval(self, closed: dict):
        self.append_once(uuid.uuid4().hex, closed["interval"]["start"], self.render_interval(closed))

    def event(self, ts: float, etype: str, severity: str, detail: dict):
        self.append_once(uuid.uuid4().hex, ts, self.render_event(ts, etype, severity, detail))
