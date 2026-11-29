"""Teste de fumaca dos EXECUTAVEIS congelados (PyInstaller), rodando no Windows. Nao altera nada do projeto.

Usa o servidor falso de LHM do proprio projeto (tests/fake_lhm_server.py, JSON REAL capturado) so como FONTE de dados,
e executa os .exe de verdade, com PATH minimo e sem variaveis do Python (prova que nao depende de Python instalado).

    python packaging\\smoke_frozen.py --dist <pasta com NotebookAI.exe> --project <raiz do projeto>

Verifica: GUI abre janela visivel e sobe o Agent sozinha; sensores chegam (leituras canonicas); SQLite + TXT gravados;
Data/Logs/Config gravaveis; fechar a GUI nao para o Agent; segunda instancia recusada (codigo 3); parada limpa pela API;
NotebookAIAgent.exe --status e (se a porta 8085 estiver livre) --list-sensors.
"""
import argparse
import ctypes
import http.client
import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

API_PORT, FAKE_PORT = 18765, 18185
FAILS: list[str] = []


def check(cond, msg):
    print(("OK    " if cond else "FALHA ") + msg, flush=True)
    if not cond:
        FAILS.append(msg)
    return bool(cond)


def api(method, path, body=None):
    c = http.client.HTTPConnection("127.0.0.1", API_PORT, timeout=3)
    h = {"Host": f"127.0.0.1:{API_PORT}"}
    if method == "POST":
        h.update({"Content-Type": "application/json", "X-NotebookAI": "1"})
    c.request(method, path, body=json.dumps(body) if body is not None else None, headers=h)
    r = c.getresponse()
    return r.status, json.loads(r.read() or b"{}")


def wait(cond, secs, what):
    end = time.time() + secs
    while time.time() < end:
        try:
            v = cond()
            if v:
                return v
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.4)
    check(False, f"timeout esperando: {what}")
    return None


def alive():
    try:
        return api("GET", "/api/live?since=999999999")[0] == 200
    except Exception:  # noqa: BLE001
        return False


def visible_windows(pid):
    """Titulos das janelas visiveis do processo (Windows)."""
    u = ctypes.windll.user32
    u.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    u.IsWindowVisible.argtypes = [ctypes.c_void_p]
    u.GetWindowTextLengthW.argtypes = [ctypes.c_void_p]
    u.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    found = []
    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(hwnd, _):
        p = ctypes.c_ulong()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid and u.IsWindowVisible(hwnd):
            n = u.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(hwnd, buf, n + 1)
            found.append(buf.value)
        return True

    u.EnumWindows(proc(cb), 0)
    return found


def port_free(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dist", required=True, help="pasta que contem NotebookAI.exe e NotebookAIAgent.exe")
    ap.add_argument("--project", required=True, help="raiz do projeto (para tests/fake_lhm_server.py)")
    a = ap.parse_args()
    dist, proj = Path(a.dist).resolve(), Path(a.project).resolve()
    gui_exe, cli_exe = dist / "NotebookAI.exe", dist / "NotebookAIAgent.exe"
    if not (check(gui_exe.exists(), f"existe {gui_exe}") and check(cli_exe.exists(), f"existe {cli_exe}")):
        return 1
    if os.name != "nt":
        print("Este teste so roda no Windows.")
        return 2

    root = Path(tempfile.mkdtemp(prefix="nbai_smoke_"))
    (root / "Config").mkdir(parents=True)
    (root / "Config" / "config.json").write_text(json.dumps({
        "lhm_url": f"http://127.0.0.1:{FAKE_PORT}/data.json", "api_port": API_PORT, "sample_secs": 1,
        "heartbeat_secs": 2, "flush_secs": 2, "confirm_secs": 2}), encoding="utf-8")
    sysroot = os.environ.get("SystemRoot", r"C:\Windows")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PYTHON") and k.upper() != "PATH"}
    env["PATH"] = rf"{sysroot}\System32;{sysroot}"
    env["NOTEBOOKAI_ROOT"] = str(root)
    print(f"pasta de dados do teste: {root}\n")

    procs = []
    fake = subprocess.Popen([sys.executable, str(proj / "tests" / "fake_lhm_server.py"), str(FAKE_PORT)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    procs.append(fake)
    fake8085 = None
    if port_free(8085):
        fake8085 = subprocess.Popen([sys.executable, str(proj / "tests" / "fake_lhm_server.py"), "8085"],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs.append(fake8085)
    gui = None
    try:
        time.sleep(1.5)
        r = subprocess.run([str(cli_exe), "--status", "--root", str(root)], env=env, capture_output=True, text=True,
                           timeout=60, encoding="utf-8", errors="replace")
        check(r.returncode == 0 and "Tarefa agendada" in r.stdout, "NotebookAIAgent.exe --status executa (sem Python instalado no PATH)")

        # --- GUI sozinha: deve abrir janela e subir o Agent ---
        gui = subprocess.Popen([str(gui_exe)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        titles = wait(lambda: visible_windows(gui.pid), 40, "janela visivel da GUI")
        check(bool(titles), f"GUI abriu janela visivel: {titles}")
        check(gui.poll() is None, "processo da GUI continua vivo")
        check(not (root / "Logs" / "gui_error.log").exists(), "sem Logs\\gui_error.log")
        live = wait(lambda: (lambda j: j if j["agent"]["ticks"] >= 4 else None)(api("GET", "/api/live")[1]), 40,
                    "Agent iniciado pela GUI com 4+ ticks")
        if live:
            rd = live["frame"]["readings"]
            check(live["agent"]["rec_state"] == "ligada", "gravacao ligada desde o inicio")
            check("cpu.package_temp_c" in rd and "gpu.lhm.util_pct" in rd and "ssd.temp_c" in rd,
                  f"sensores do LHM chegaram ({len(rd)} leituras)")

        # --- fechar a GUI nao para o Agent ---
        t0 = live["agent"]["ticks"] if live else 0
        gui.terminate()
        gui.wait(15)
        time.sleep(4)
        check(alive() and api("GET", "/api/live")[1]["agent"]["ticks"] > t0, "fechar a GUI nao parou o Agent")

        # --- instancia unica ---
        r2 = subprocess.run([str(gui_exe), "--background"], env=env, timeout=60)
        check(r2.returncode == 3, f"segunda instancia do Agent recusada (codigo {r2.returncode} == 3)")

        # --- SQLite / TXT / diretorios ---
        db = root / "Data" / "notebookai.db"
        check(db.exists(), "Data\\notebookai.db criado")
        con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True, timeout=5)
        meta = dict(con.execute("SELECT key,value FROM meta").fetchall())
        check(meta.get("run_state") == "running" and meta.get("heartbeat"), f"SQLite: run_state={meta.get('run_state')} + heartbeat")
        con.close()
        for d in ("Data", "Logs", "Config"):
            p = root / d
            try:
                p.mkdir(parents=True, exist_ok=True)
                (p / ".w").write_text("x")
                (p / ".w").unlink()
                check(True, f"pasta {d} gravavel")
            except OSError as e:
                check(False, f"pasta {d} gravavel ({e})")
        if fake8085 is not None:
            r3 = subprocess.run([str(cli_exe), "--list-sensors", "--root", str(root)], env=env, capture_output=True,
                                text=True, timeout=90, encoding="utf-8", errors="replace")
            check(r3.returncode == 0 and "sensors detected" in r3.stdout, "NotebookAIAgent.exe --list-sensors lista sensores")
        else:
            print("PULOU --list-sensors (porta 8085 ocupada neste PC, provavelmente por um LHM real)")

        # --- parada limpa e gravacao final ---
        time.sleep(6)
        check(api("POST", "/api/stop", {})[0] == 200, "POST /api/stop aceito")
        wait(lambda: not alive(), 30, "Agent encerrar")
        time.sleep(1)
        con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True, timeout=5)
        meta = dict(con.execute("SELECT key,value FROM meta").fetchall())
        n_iv = con.execute("SELECT COUNT(*) FROM intervals").fetchone()[0]
        con.close()
        check(meta.get("run_state") == "stopped" and meta.get("stop_reason") == "parado_pela_interface",
              f"parada limpa gravada ({meta.get('run_state')}/{meta.get('stop_reason')})")
        check(n_iv >= 1, f"SQLite com {n_iv} intervalo(s)")
        txts = list((root / "Logs").glob("*.txt"))
        check(bool(txts) and any(t.stat().st_size > 0 for t in txts), f"TXT diario gravado: {[t.name for t in txts]}")
    finally:
        try:
            if alive():
                api("POST", "/api/stop", {})
                time.sleep(3)
        except Exception:  # noqa: BLE001
            pass
        for p in [gui, *procs]:
            if p is not None and p.poll() is None:
                p.kill()
    print("\n" + ("SMOKE OK" if not FAILS else f"SMOKE FALHOU ({len(FAILS)}): " + "; ".join(FAILS)))
    return 0 if not FAILS else 1


if __name__ == "__main__":
    sys.exit(main())
