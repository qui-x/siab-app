"""Servidor FALSO do LHM em http://127.0.0.1:8085/data.json usando o JSON REAL capturado no notebook
(data_sample.json) com valores oscilando. Serve para ver a interface/Agent funcionando sem LHM.
    python tests/fake_lhm_server.py [porta]
Os valores oscilantes sao inventados; a ESTRUTURA/rotulos sao reais."""
import copy
import json
import math
import random
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = json.loads((Path(__file__).resolve().parents[1] / "data_sample.json").read_text(encoding="utf-8-sig"))
_NUM = re.compile(r"^(-?\d[\d.,]*)(\s*.*)$")
_VARY = ("%", "°C", "W", "MHz")


def vary(txt: str, f: float) -> str:
    m = _NUM.match(txt or "")
    if not m or not any(u in m.group(2) for u in _VARY):
        return txt
    num, rest = m.group(1), m.group(2)
    sep = "," if "," in num else "."
    dec = len(num.split(sep)[1]) if sep in num else 0
    try:
        v = float(num.replace(".", "").replace(",", ".")) if sep == "," else float(num.replace(",", ""))
    except ValueError:
        return txt
    v = max(0.0, v * f)
    if "%" in rest:
        v = min(v, 100.0)
    out = f"{v:.{dec}f}"
    return (out.replace(".", ",") if sep == "," else out) + rest


def jitter(node, t, h=0):
    if "Value" in node and not node.get("Children"):
        f = 1 + 0.30 * math.sin(t / 9 + (hash(node.get("SensorId", "")) % 13)) + random.uniform(-0.04, 0.04)
        node["Value"] = vary(node["Value"], f)
    for k in node.get("Children", []):
        jitter(k, t)


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        doc = copy.deepcopy(BASE)
        jitter(doc, time.time())
        body = json.dumps(doc).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8085
    print(f"LHM falso (dados reais do notebook, valores oscilando) em http://127.0.0.1:{port}/data.json")
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
