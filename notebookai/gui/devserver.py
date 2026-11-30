"""Servidor de DESENVOLVIMENTO: serve gui/web e expoe a mesma ponte Api via POST /api/<metodo> (corpo = lista JSON de
argumentos). Permite abrir a interface num navegador comum e testar/fotografar sem Windows nem pywebview.
    python -m gui.devserver --root PASTA [--port 8765] [--demo]
--demo marca o Agent como 'em execucao' (valores de teste); so existe para o desenvolvimento."""
import argparse
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from gui.bridge import Api
from gui.main import web_dir

TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".svg": "image/svg+xml", ".png": "image/png"}


def make_handler(api: Api):
    web = web_dir()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body: bytes, ctype="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            p = self.path.split("?")[0]
            p = "/index.html" if p == "/" else p
            f = (web / p.lstrip("/")).resolve()
            if web.resolve() not in f.parents or not f.is_file():
                return self._send(404, b"nao encontrado", "text/plain")
            self._send(200, f.read_bytes(), TYPES.get(f.suffix, "application/octet-stream"))

        def do_POST(self):
            name = self.path.removeprefix("/api/")
            fn = getattr(api, name, None)
            if name.startswith("_") or not callable(fn):
                return self._send(404, b'{"error":"metodo inexistente"}')
            try:
                args = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"[]")
                self._send(200, json.dumps(fn(*args), default=str).encode("utf-8"))
            except Exception as e:  # noqa: BLE001
                self._send(500, json.dumps({"error": f"{type(e).__name__}: {e}"}).encode("utf-8"))
    return H


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args(argv)
    from gui import guilog
    guilog.setup()
    api = Api(Path(a.root))
    if a.demo:
        t0 = time.time() - (1 * 3600 + 14 * 60 + 27)
        api._probe.read = lambda: {"running": True, "pid": 4242, "since": t0, "cpu_pct": 0.3, "rss_mb": 58.0}   # so em demo
        orig = api.live

        def live_demo():                         # SO desenvolvimento: completa campos que o Windows forneceria
            import math
            L = orig()
            t = time.time()
            wave = lambda base, amp, per: max(0, base + amp * math.sin(t / per))       # noqa: E731
            L["demo"] = True
            L["state"].update({"level": "ok", "title": "Monitorando...", "subtitle": "Coleta de dados ativa e eficiente", "since": t0})
            if L["gpu"]["util"] is None:
                L["gpu"]["util"] = wave(3, 2, 9)
            L["quick"]["gpu"] = L["gpu"]["util"]
            if L["ram"]["total_gb"] is None:
                L["ram"]["total_gb"] = 16.0
            s = L["ssd"]
            for k, v in (("util", wave(24, 6, 7)), ("read_mbps", 12.0), ("write_mbps", 8.0)):
                s[k] = s[k] if s[k] is not None else v
            b = L["battery"]
            b["ac"] = False if b["ac"] is None else b["ac"]
            b["remaining_s"] = b["remaining_s"] or (2 * 3600 + 47 * 60)
            b["full_wh"] = b["full_wh"] or 40.3
            b["design_wh"] = b["design_wh"] or 58.0
            L["system"].update({"os": "Windows 11 Pro", "build": "26100.6584",
                                "cpu_name": L["system"]["cpu_name"] or "12th Gen Intel(R) Core(TM) i5-1235U"})
            L["footer"]["model"] = "Dell Latitude 5430"
            L["fg"] = L["fg"] or {"name": "Minecraft Java", "pid": 7840, "path": "", "cpu": 62.0, "gpu": 91.0, "ram_mb": 4300.0,
                                   "state": "ACTIVE", "load": "HIGH", "session_s": 1 * 3600 + 14 * 60 + 27}
            for k, base in (("gpu", 3), ("ssd", 24)):
                if len(L["spark"].get(k, [])) < 5:
                    L["spark"][k] = [wave(base, base * .8, 11 + i / 3) for i in range(60)]
            return L
        api.live = live_demo
    api._start()
    print(f"GUI em http://127.0.0.1:{a.port}/  (Ctrl+C para sair)", flush=True)
    try:
        ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(api)).serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        api._shutdown()


if __name__ == "__main__":
    sys.exit(main())
