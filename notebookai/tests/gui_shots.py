"""Fotografa estados da GUI no Firefox headless via devserver (mesma ponte Api do pywebview).
Uso: python tests/gui_shots.py <saida> <root_demo> [largura altura]   (selenium + firefox + geckodriver)"""
import os, shutil, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
root = sys.argv[2]
W, H = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (1536, 1100)
shutil.rmtree(root, ignore_errors=True)
subprocess.run([sys.executable, str(ROOT / "tests" / "seed_demo_db.py"), root, "8"], check=True, stdout=subprocess.DEVNULL)
env = {**os.environ, "APPDATA": str(Path(root).parent / "appdata_demo")}
procs = [subprocess.Popen([sys.executable, str(ROOT / "tests" / "fake_lhm_server.py"), "8085"], stdout=subprocess.DEVNULL),
         subprocess.Popen([sys.executable, "-m", "gui.devserver", "--root", root, "--port", "8766", "--demo"], cwd=str(ROOT), stdout=subprocess.DEVNULL, env=env)]
try:
    from selenium import webdriver
    from selenium.webdriver.firefox.options import Options
    from selenium.webdriver.firefox.service import Service
    o = Options(); o.add_argument("-headless"); o.binary_location = "/tmp/ffenv/bin/firefox"
    d = webdriver.Firefox(options=o, service=Service("/tmp/ffenv/bin/geckodriver", log_output=os.devnull))
    d.set_window_size(W, H)
    time.sleep(3)
    d.get("http://127.0.0.1:8766/")
    time.sleep(8)
    js = d.execute_script
    def shot(name, wait=2.2):
        time.sleep(wait); d.save_screenshot(str(out / f"{name}.png"))
    def setsel(sel, val):
        js("var e=document.querySelector(arguments[0]); e.value=arguments[1]; e.dispatchEvent(new Event('change'));", sel, val)
    def click(sel, idx=0):
        js("var l=document.querySelectorAll(arguments[0]); if(l[arguments[1]]) l[arguments[1]].click();", sel, idx)
    errs = []
    shot("01_painel", 1)
    js("openSensors('cpu')"); shot("01b_painel_sensores", 2.5); js("closeDrawer()")
    js("go('historico')"); shot("02_historico", 3)
    setsel("#h-met2", "temp"); shot("02b_historico_comparacao", 2.5)
    click("#h-rows tr[data-id]", 2); shot("02c_historico_intervalo", 2.5); js("closeDrawer()")
    js("go('apps')"); shot("03_apps_agora", 2.5)
    click("#t-rank"); shot("03b_apps_ranking", 2.5)
    click("#ap-rows tr[data-n]", 0); shot("03c_app_detalhe", 2.5); js("closeDrawer()")
    js("go('eventos')"); shot("04_eventos", 3)
    click("#ev-rows [data-e]", 1); shot("04b_evento_detalhe", 2.5); js("closeDrawer()")
    js("go('config')"); shot("05_config", 5)
    js("document.querySelector('#content').scrollTop=9999"); shot("05b_config_logs", 1.2)
    js("go('sobre')"); shot("06_sobre", 2.5)
    print("capturas:", sorted(p.name for p in out.iterdir()))
    d.quit()
finally:
    for p in procs: p.terminate()
