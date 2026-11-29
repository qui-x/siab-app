"""Motor ao vivo da GUI: roda os MESMOS coletores do Agent enquanto a janela esta aberta. SOMENTE LEITURA:
nunca grava no banco (so o Agent escreve). Nao coleta o Event Log (os eventos vem do SQLite)."""
import copy
import threading
import time
from collections import deque

from agent.pipeline import Frame, Pipeline
from common.config import Config

RECENT_MAX_AGE_S = 15.0


class LiveEngine:
    def __init__(self, cfg: Config | None = None, sample_secs: float = 2.0):
        self._cfg = cfg or Config()
        self._sample = sample_secs
        self._pipe: Pipeline | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._frame: Frame | None = None
        self._latest: dict = {}
        self._hist: dict[str, deque] = {}
        self._status: deque = deque(maxlen=100)
        self.ticks = 0
        self.last_error = ""

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="NotebookAI-live", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    def _loop(self):
        try:
            self._pipe = Pipeline(self._cfg)
            self._pipe.collectors.pop("Event Log", None)          # eventos: leitura do SQLite
            self._pipe.every["LibreHardwareMonitor"] = 0.0         # o coletor so le o snapshot do poller e deduplica
            self._pipe.start()
        except Exception as e:  # noqa: BLE001
            self.last_error = f"{type(e).__name__}: {e}"
            return
        nxt = time.time()
        while not self._stop.is_set():
            t0 = time.time()
            try:
                f = self._pipe.tick(t0)
                for ch in f.status_changes:
                    self._status.append((t0, ch[0], ch[1], ch[2], ch[3]))
                with self._lock:
                    self._frame = f
                    for k, r in f.readings.items():
                        self._latest[k] = (f.ts, r)
                        if r.value is not None:
                            h = self._hist.get(k)
                            if h is None:
                                h = self._hist[k] = deque(maxlen=int(600 / self._sample))      # 10 min: so as mini-graficos usam (4 min)
                            h.append((f.ts, float(r.value)))
                    self.ticks += 1
            except Exception as e:  # noqa: BLE001
                self.last_error = f"{type(e).__name__}: {e}"
            nxt += self._sample
            self._stop.wait(max(0.05, nxt - time.time()))
        self._pipe.close()

    @property
    def active(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def set_active(self, on: bool):
        """Janela minimizada/oculta: para o poller e os coletores (custo zero). Ao voltar, retoma; o historico em memoria e mantido."""
        if on and not self.active:
            self.start()
        elif not on and self.active:
            self.stop()

    def snapshot(self) -> Frame | None:
        with self._lock:
            f = self._frame
            if f is None:
                return None
            now = time.time()
            g = copy.copy(f)
            g.readings = {k: r for k, (ts, r) in self._latest.items() if now - ts <= RECENT_MAX_AGE_S}
            return g

    def series(self, key: str, secs: float = 600.0) -> list[list[float]]:
        with self._lock:
            h = list(self._hist.get(key, ()))
        lim = time.time() - secs
        return [[t, v] for t, v in h if t >= lim]

    def status_log(self, n: int = 20) -> list:
        return list(self._status)[-n:]
